"""FastAPI router exposing workflow execution (spec-08 TC3, AD-10).

Entry/integration point of the workflow engine; this module is the sole
spec-08 component allowed to import ``app.core.*`` (AD-02 composition root
exception). It reuses the CLI's frozen ``ApiResponse`` envelope internally
(CONTRACT §4.12) and projects it at the HTTP egress into the host unified
envelope ``{code, message, data}`` (see spec-08 §6 "HTTP wire 形态"); the
synchronous ``execute_workflow`` runs inside a threadpool worker.

The registry is injected by the host composition root on
``app.state.workflow_registry`` (spec-09 TC1, H4/G7): the engine module keeps
no module-level cache or mutable globals.
"""

from __future__ import annotations

import os
import re
import uuid
import asyncio
import json
import math
from copy import deepcopy
from dataclasses import dataclass
from datetime import UTC, datetime, time, timedelta
from email.utils import format_datetime
from collections.abc import AsyncIterator, Callable
from typing import Any, Literal, cast
from functools import partial

import structlog
from fastapi import APIRouter, Body, Depends, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from sqlalchemy import distinct, func, or_, text
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import Session as DBSession
from sqlmodel import col, select
from sqlmodel.sql.expression import SelectOfScalar
from starlette.types import ASGIApp, Message, Receive, Scope, Send
from yaml import safe_dump as yaml_safe_dump

from app.api.v1.agent_assets_common import _db_session_factory, get_db_session
from app.api.v1.auth import get_current_user
from app.core.config import settings
from app.core.cache import InMemoryCacheService, ValkeyCacheService
from app.core.limiter import limiter
from app.models.session import Session as SessionRow
from app.models.user import User
from app.models.workflow_definition import WorkflowDefinitionAsset, WorkflowVersionAsset
from app.models.workflow_run import WorkflowNodeRunAsset, WorkflowRun
from app.schemas.base import ApiResponse as HostApiResponse
from app.schemas.base import PageResult
from app.schemas.workflow_snippet import SnippetExportRequest, SnippetPrepareRequest
from app.services.workflow.snippet import export_workflow_snippet, prepare_workflow_snippet
from app.workflow.snippet_models import SnippetLimits, JsonObject, _snippet_wire
from app.schemas.workflow_debug import DebugExecuteRequest, DebugLimits, DebugPrepareRequest
from app.schemas.workflow_editor import WorkflowPreviewRequest, WorkflowValidationPreview, WorkflowVersionContract
from app.services.workflow.version_contract import read_version_contract
from app.workflow.editor_contracts import VariableCandidates, VariableConsumer
from app.workflow.variable_candidates import build_variable_candidates
from app.services.workflow.node_debug import (
    NodeDebugExecution,
    NodeDebugWorkers,
    PreparedNodeDebug,
    _assemble_node_debug,
    _debug_prepare_response,
    _execute_node_debug,
    _prepare_node_debug_execution,
    _resolved_tool_facts,
)
from app.services.agents.workflow_bridge import (
    _execute_current_workflow_details,
    _execute_prepared_workflow,
    _load_current_definitions,
    _prepare_current_workflow,
    _refresh_current_definition,
    PreparedWorkflowRun,
)
from app.services.agents.stream_bridge import RunEventBridge
from app.services.agents import task_buffer
from app.services.llm.provider_service import validate_reference, validate_reference_in_session
from app.services.workflow.node_admission import (
    _enforce_python_node_policy as _enforce_python_node_policy,
    _validate_http_node_url as _shared_validate_http_node_url,
    _safe_shape_locator as _safe_shape_locator,
    _safe_issue_locator as _safe_issue_locator,
    _provider_facts_report,
    _snippet_safe_issue_locator,
)
from app.workflow import dsl
from app.workflow._events import use_run_event_sink
from app.workflow.catalog import build_catalog
from app.workflow.cli import ApiResponse
from app.workflow.logging_conf import redact, redact_processor
from app.workflow.models import (
    ExecutionLog,
    WorkflowNotFoundError,
    WorkflowValidationError,
)
from app.workflow.outputs_contract import FieldError, _normalize_task_inputs, validate_inputs
from app.workflow.ports import NodeDeps, RunContext
from app.workflow.node_configs import HTTPConfig
from app.workflow.node_descriptors import NodeDescriptorCollection
from app.workflow.node_types import check_node_static, list_node_descriptors
from app.workflow.registry import WorkflowRegistry
from app.workflow.store import (
    _DeleteResult,
    _SaveResult,
    _SaveValidationRejected,
    _ReferencedWorkflowError,
    _delete_current_definition,
    _load_version_definition,
    _VersionSnapshotNotFound,
    _VersionSnapshotInvalid,
    _pin_warnings,
    _publish_definition_committed,
    _preview_definition,
    _preview_definition_with_context,
    _remove_definition_mirror,
    _save_definition_committed,
    _validate_workflow_id,
    _workflow_lock,
    load_definition,
    sync_workflow_mirrors,
)
from app.workflow.security import validate_http_url
from app.workflow.rules import MAX_DEPTH
from app.workflow.validation import ISSUE_CODES, ValidationIssue, ValidationReport, _check_loop_configs

logger = structlog.get_logger(__name__)

router = APIRouter()


class WorkflowExecuteDeprecationMiddleware:
    """Stamp compatibility headers on every response from the old execute route."""

    def __init__(self, app: ASGIApp) -> None:
        """Wrap the host application without changing route dispatch."""
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        """Attach headers to the matching route's response start message."""
        if scope["type"] != "http" or scope.get("method") != "POST" or not _is_execute_path(scope.get("path", "")):
            await self.app(scope, receive, send)
            return

        async def send_with_deprecation(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = [
                    (key, value)
                    for key, value in message.get("headers", [])
                    if key.lower() not in {b"deprecation", b"sunset"}
                ]
                headers.append((b"deprecation", b'version="workflow.execute"'))
                if settings.WORKFLOW_EXECUTE_SUNSET_AT is not None:
                    headers.append(
                        (b"sunset", format_datetime(settings.WORKFLOW_EXECUTE_SUNSET_AT, usegmt=True).encode("ascii"))
                    )
                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_deprecation)


def _is_execute_path(path: str) -> bool:
    """Match only the legacy task route, with or without the host API prefix."""
    bases = ("/workflows/", f"{settings.API_V1_STR.rstrip('/')}/workflows/")
    return any(path.startswith(base) and re.fullmatch(r"[^/]+/execute", path[len(base) :]) for base in bases)


def get_registry(request: Request) -> WorkflowRegistry:
    """Provide the host-injected registry from app.state (H4/G7: no module-level cache)."""
    registry = getattr(request.app.state, "workflow_registry", None)
    if registry is None:
        msg = "app.state.workflow_registry is not set; the host must inject a WorkflowRegistry"
        raise RuntimeError(msg)
    return registry


def _redacted_summary(message: str) -> str:
    """Redact secret-looking fragments from an error summary (H6)."""
    return str(redact_processor(None, "error", {"event": message})["event"])


def _host_envelope_content(response: ApiResponse, status_code: int) -> dict[str, Any]:
    """Build the host unified envelope content ``{code, message, data}`` (spec-08 §6).

    Success: ``code`` mirrors the HTTP status and ``message`` is ``"success"``; when the
    workflow output is a dict the run metadata is folded into it, otherwise it travels
    beside the raw output under ``{"result": ..., "metadata": ...}``.
    Errors: ``message`` carries the redacted error summary, ``data`` is null.
    """
    if response.success:
        data: Any
        if isinstance(response.data, dict):
            data = {**response.data, "metadata": response.metadata}
        elif isinstance(response.data, list):
            data = response.data
        else:
            data = {"result": response.data, "metadata": response.metadata}
        return {"code": status_code, "message": "success", "data": data}
    error_data = {"metadata": response.metadata} if response.metadata else None
    return {"code": status_code, "message": response.error or "error", "data": error_data}


def _project_to_host_envelope(response: ApiResponse, status_code: int) -> JSONResponse:
    """Egress mapping: internal ApiResponse (CONTRACT §4.12) -> host unified envelope.

    The CLI stdout keeps the untouched §4.12 envelope (regression line, test_cli.py).
    """
    return JSONResponse(status_code=status_code, content=_host_envelope_content(response, status_code))


def _definition_summary(definition: dsl.WorkflowDefinition) -> dict[str, Any]:
    """Build a list-view summary for a registered DSL definition (CONTRACT §4.13)."""
    return {
        "workflow_id": definition.workflow_id,
        "node_count": len(definition.nodes),
        "entry_point": definition.entry_point,
        "schema_version": definition.schema_version,
        "kind": definition.kind,
        "name": definition.name,
        "description": definition.description,
        "status": definition.status,
        "version": definition.version,
    }


def _dsl_to_view(definition: dsl.WorkflowDefinition, *, as_yaml: bool = False) -> dict[str, Any]:
    """Project a DSL definition for the wire: JSON dict, or ``{"yaml_text": ...}``."""
    view = cast(dict[str, Any], _snippet_wire(definition))
    if as_yaml:
        return {"yaml_text": yaml_safe_dump(view, allow_unicode=True, sort_keys=False)}
    return view


def _serialize_execution_logs(logs: list[ExecutionLog]) -> list[dict[str, Any]]:
    """Serialize execution logs with redaction (H6) and truncation (max_len=500)."""
    return [redact(log.model_dump(mode="json"), max_len=500) for log in logs]


def _dumps_outputs(output: dict[str, Any]) -> str:
    """Render a projected output dict as JSON text, alongside the dict itself.

    ``ensure_ascii=False`` keeps non-ASCII values readable for consumers that
    display the string verbatim. ``default=str`` degrades an unexpected
    non-serializable value rather than turning a successful run into a 500.
    """
    return json.dumps(output, ensure_ascii=False, default=str)


_UNSUPPORTED_SCHEMA_HINT = (
    "this endpoint only accepts the workflow DSL (schema_version '2'); recreate the definition in the new DSL"
)

# Unified value syntax (CONTRACT §4.3): ``${...}`` marks a template whose host is
# only known once the run renders it, so a registration-time SSRF check has
# nothing to resolve.


def _validation_error_summary(exc: ValidationError) -> str:
    """Flatten a pydantic ValidationError into loc+msg pairs, never echoing inputs (H6).

    ``include_input=False`` matters: the raw rendering of an ``extra_forbidden``
    error carries the offending value, which for ``secrets`` would be plaintext.
    """
    return "; ".join(
        f"{'.'.join(str(part) for part in error['loc'])}: {error['msg']}"
        for error in exc.errors(include_url=False, include_context=False, include_input=False)
    )


def _parse_dsl_payload(payload: dict[str, Any], workflow_id: str) -> dsl.WorkflowDefinition:
    """Parse a PUT body as a schema-2 DSL document and check it against the path id.

    Raises:
        ValueError: If schema_version is not ``"2"`` or the body id mismatches.
        ValidationError: If the document violates the DSL model constraints.
    """
    schema_version = payload.get("schema_version")
    if schema_version != "2":
        msg = f"unsupported schema_version {schema_version!r}: {_UNSUPPORTED_SCHEMA_HINT}"
        raise ValueError(msg)
    definition = dsl.WorkflowDefinition.model_validate(payload)
    if definition.workflow_id != workflow_id:
        msg = f"body workflow_id '{definition.workflow_id}' does not match path id '{workflow_id}'"
        raise ValueError(msg)
    return definition


def _request_issue(code: str, path: tuple[str, ...], message: str) -> ValidationReport:
    """Build a safe field locator without putting submitted values in messages."""
    return ValidationReport(issues=[ValidationIssue(code=code, path=path, message=message)])


def _validate_preview_request(payload: Any) -> tuple[WorkflowPreviewRequest | None, ValidationReport]:
    """Parse the single current wrapper while retaining safe DSL-relative diagnostics."""
    if not isinstance(payload, dict) or "definition" not in payload:
        return None, _request_issue("DSL_SHAPE_INVALID", ("definition",), "preview requires definition")
    if set(payload) - {"definition", "consumer", "accepted_types"}:
        return None, _request_issue("DSL_SHAPE_INVALID", (), "preview contains unsupported fields")
    definition, report = _validate_request_definition(payload["definition"])
    if definition is None:
        return None, report
    try:
        request = WorkflowPreviewRequest.model_validate({**payload, "definition": definition})
    except ValidationError as exc:
        issues: list[ValidationIssue] = []
        for error in exc.errors(include_url=False, include_input=False, include_context=False):
            location = error["loc"]
            if not location:
                location = ("accepted_types",)
            if error["type"] == "extra_forbidden":
                location = location[:-1]
            # Only schema-owned field names and numeric positions may reach the wire.
            allowed = {"consumer", "node_key", "field_path", "phase", "binding_mode", "accepted_types"}
            path = tuple(str(segment) for segment in location if segment in allowed or isinstance(segment, int))
            issues.append(
                ValidationIssue(
                    code="VARIABLE_CONSUMER_INVALID",
                    path=path,
                    message="preview consumer or accepted_types shape invalid",
                )
            )
        return None, ValidationReport(issues=issues)
    return request, report


def _validate_request_definition(
    payload: Any, workflow_id: str | None = None
) -> tuple[dsl.WorkflowDefinition | None, ValidationReport]:
    """Shared, nonpersisting PUT/preview parsing and pure node admission checks."""
    if not isinstance(payload, dict):
        return None, _request_issue("DSL_SHAPE_INVALID", (), "DSL document must be an object")
    if payload.get("schema_version") != "2":
        return None, _request_issue(
            "DSL_SHAPE_INVALID", ("schema_version",), "DSL schema_version must be 2; recreate in DSL v2"
        )
    try:
        definition = dsl.WorkflowDefinition.model_validate(payload)
    except ValidationError as exc:
        issues = []
        for error in exc.errors(include_url=False, include_context=False, include_input=False):
            loc = error["loc"]
            if not loc and payload.get("nodes") == []:
                loc = ("nodes",)
            # An extra key is user-controlled and may itself contain a credential.
            if error["type"] == "extra_forbidden":
                loc = loc[:-1]
            safe_path = _safe_shape_locator(loc)
            issues.append(
                ValidationIssue(
                    code="DSL_SHAPE_INVALID",
                    path=tuple(safe_path.split("/")) if safe_path else (),
                    message=f"DSL field shape invalid at {safe_path or 'document'}",
                )
            )
        return None, ValidationReport(issues=issues)
    if workflow_id is not None and definition.workflow_id != workflow_id:
        return None, _request_issue("DSL_SHAPE_INVALID", ("workflow_id",), "workflow_id does not match path")
    try:
        _validate_workflow_id(definition.workflow_id)
    except ValueError:
        return None, _request_issue("DSL_SHAPE_INVALID", ("workflow_id",), "workflow_id format invalid")

    for index, node in enumerate(definition.nodes):
        path = ("nodes", str(index))
        try:
            if node.type == "http":
                _validate_http_node_url(node, allow_private_networks=definition.features.allow_private_networks)
            elif node.type == "python":
                _enforce_python_node_policy(node)
        except (ValueError, WorkflowValidationError) as exc:
            field = (
                (*path, "inputs", "url")
                if node.type == "http"
                else (*path, "config", "entry" if "entry" in node.config else "code")
            )
            reason = "node policy invalid"
            if node.type == "http" and "scheme" in str(exc):
                reason = "URL scheme invalid"
            elif node.type == "http" and "private/loopback" in str(exc):
                reason = "URL private/loopback address blocked"
            return None, _request_issue("NODE_POLICY_INVALID", field, f"{reason} at {'/'.join(field)}")
    issues = [
        ValidationIssue(code=issue.code, path=("nodes", str(index), *issue.path), message=issue.message)
        for index, node in enumerate(definition.nodes)
        for issue in check_node_static(node)
    ]
    return definition, ValidationReport(issues=[*_check_loop_configs(definition), *issues])


def _request_rejection(report: ValidationReport, definition: dsl.WorkflowDefinition | None = None) -> JSONResponse:
    """Project a safe 422 issue list through the existing host envelope."""
    issues = report.to_http_422()
    for issue in issues:
        issue["field"] = _safe_issue_locator(issue["field"], definition)
        if issue["code"] not in {"DSL_SHAPE_INVALID", "NODE_POLICY_INVALID"}:
            issue["message"] = f"workflow validation failed: {issue['code']}"
    return _project_to_host_envelope(
        ApiResponse(success=False, error=_redacted_summary(issues[0]["message"]), metadata={"issues": issues}), 422
    )


def _validate_http_node_url(node: dsl.Node, *, allow_private_networks: bool) -> None:
    """Retain the old API validator seam while sharing the security policy."""
    _shared_validate_http_node_url(node, allow_private_networks=allow_private_networks, validator=validate_http_url)


def _guard_dsl_nodes(definition: dsl.WorkflowDefinition) -> None:
    """Per-node save guards: the SSRF check for http, the sandbox policy for python.

    Node types are deliberately *not* whitelisted here (R4): plugin types are
    unconstrained, and unknown types are rejected by the compiler in spec-p2.

    Raises:
        ValueError: If a python node violates the S18 code-only rule.
        WorkflowValidationError: If an http URL fails SSRF validation (spec-20)
            or python code fails the AST pre-check (S18/S22).
    """
    for node in definition.nodes:
        if node.type == "http":
            _validate_http_node_url(node, allow_private_networks=definition.features.allow_private_networks)
        elif node.type == "python":
            _enforce_python_node_policy(node)


def _validate_provider_refs(definition: dsl.WorkflowDefinition) -> None:
    """Reject model nodes whose provider_ref cannot resolve (S6 build-time first, S20).

    Kept separate from ``_guard_dsl_nodes`` because it performs sync DB I/O
    through the provider service facade, whereas those guards stay pure.

    Raises:
        ValueError: Naming the offending node and reference.
    """
    for node in definition.nodes:
        if node.type not in {"llm", "react"}:
            continue
        ref = node.config.get("provider_ref")
        if not ref:
            continue
        try:
            validate_reference(str(ref))
        except ValueError as exc:
            msg = f"node '{node.key}': provider_ref '{ref}' is not usable: {exc}"
            raise ValueError(msg) from exc


def _provider_ref_report(db: DBSession, definition: dsl.WorkflowDefinition, *, lock: bool) -> ValidationReport:
    """Preserve the request validator seam and existing PUT row-lock behavior."""
    return _provider_facts_report(db, definition, lock=lock, validator=validate_reference_in_session)


def _preview_with_provider_facts(
    db: DBSession,
    definition: dsl.WorkflowDefinition,
    *,
    max_nesting_depth: int,
    consumer: VariableConsumer | None = None,
    accepted_types: list[dsl.FieldType] | None = None,
) -> tuple[dsl.WorkflowDefinition, ValidationReport, VariableCandidates | None]:
    """Read provider and dependency facts from one read-only transaction snapshot."""
    if db.get_bind().dialect.name == "postgresql":
        db.connection().execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"))
    with db.no_autoflush:
        report = _provider_ref_report(db, definition, lock=False)
        if not report.ok:
            return definition.model_copy(deep=True), report, None
        if consumer is None:
            prepared, report = _preview_definition(db, definition, max_nesting_depth=max_nesting_depth)
            return prepared, report, None
        prepared, report, ctx = _preview_definition_with_context(db, definition, max_nesting_depth=max_nesting_depth)
        if not report.ok:
            return prepared, report, None
        candidates, candidate_report = build_variable_candidates(
            prepared, consumer, ctx=ctx, accepted_types=accepted_types
        )
        report.issues.extend(candidate_report.issues)
        return prepared, report, candidates


def _save_and_reload(
    db: DBSession, definition: dsl.WorkflowDefinition, *, max_nesting_depth: int = MAX_DEPTH
) -> _SaveResult:
    """Recheck provider facts under the save lock, then commit on the same session."""
    with _workflow_lock(db, definition.workflow_id):
        report = _provider_ref_report(db, definition, lock=True)
        if not report.ok:
            raise _SaveValidationRejected(report)
        return _save_definition_committed(definition, session=db, max_nesting_depth=max_nesting_depth)


def _publish_current_definition(db: DBSession, registry: WorkflowRegistry, workflow_id: str) -> None:
    """Late completion always reloads current DB truth while coordinating publication."""
    with _workflow_lock(db, workflow_id):
        if db.get(WorkflowDefinitionAsset, workflow_id) is None:
            registry.delete_workflow(workflow_id)
            return
        registry.register_uncompiled(load_definition(db, workflow_id))


async def _snippet_require_bearer(request: Request) -> None:
    """Give missing credentials the read/fragment contract's 401 before HTTPBearer."""
    scheme, _, credentials = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not credentials.strip():
        raise HTTPException(401, "authentication required", headers={"WWW-Authenticate": "Bearer"})


@router.get(
    "/workflows/node-types",
    response_model=HostApiResponse[NodeDescriptorCollection],
    dependencies=[Depends(_snippet_require_bearer)],
)
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["workflows_detail"][0])
async def node_types(request: Request, _user: User = Depends(get_current_user)) -> JSONResponse:
    """Read authenticated static node semantics without a database dependency."""
    return _project_to_host_envelope(
        ApiResponse(success=True, data=list_node_descriptors().model_dump(mode="json")), 200
    )


@router.get(
    "/workflows",
    response_model=HostApiResponse[list[dict[str, Any]]],
    responses={
        500: {
            "model": HostApiResponse[None],
            "description": "Missing registry injection: envelope with code=500, data=null",
        },
    },
)
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["workflows_list"][0])
async def list_workflows(
    request: Request,
    _user: User = Depends(get_current_user),
    db: DBSession = Depends(get_db_session),
) -> JSONResponse:
    """List all registered workflows as summaries (CONTRACT §4.13).

    Args:
        request: FastAPI request object required by the slowapi limiter and registry lookup.
        _user: Current authenticated user (auth gate).
        db: Request-scoped session for authoritative definition reads.

    Returns:
        JSONResponse carrying the host unified envelope with ``data`` as a list of summaries.
    """
    try:
        registry = get_registry(request)
    except RuntimeError as exc:
        logger.exception("api_workflow_registry_missing")
        return _project_to_host_envelope(ApiResponse(success=False, error=str(exc)), 500)
    try:
        definitions = await run_in_threadpool(_load_current_definitions, db, registry)
    except SQLAlchemyError:
        logger.exception("api_workflow_database_unavailable")
        return _project_to_host_envelope(ApiResponse(success=False, error="WORKFLOW_DATABASE_UNAVAILABLE"), 503)
    summaries = [_definition_summary(definition) for definition in definitions]
    return _project_to_host_envelope(ApiResponse(success=True, data=summaries), 200)


@router.get(
    "/workflows/capabilities",
    response_model=HostApiResponse[dict[str, Any]],
)
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["workflows_list"][0])
async def workflow_capabilities(
    request: Request,
    user: User = Depends(get_current_user),
) -> JSONResponse:
    """Return current user's workflow editing capabilities (spec-19).

    Args:
        request: FastAPI request object (limiter).
        user: Current authenticated user.

    Returns:
        JSONResponse with ``{can_edit: True}`` for every authenticated user.
    """
    return _project_to_host_envelope(ApiResponse(success=True, data={"can_edit": True}), 200)


class WorkflowSyncRequest(BaseModel):
    """Select managed IDs for one manual sync, with no arbitrary path input."""

    model_config = ConfigDict(extra="forbid")
    workflow_ids: list[str] | None = None
    dry_run: bool = False

    @field_validator("workflow_ids")
    @classmethod
    def validate_workflow_ids(cls, value: list[str] | None) -> list[str] | None:
        """Reject unsafe/empty selections and normalize duplicates before any I/O."""
        if value is None:
            return None
        if not value:
            raise ValueError("workflow_ids must not be empty")
        for workflow_id in value:
            try:
                _validate_workflow_id(workflow_id)
            except ValueError:
                raise ValueError("invalid workflow_id") from None
        return sorted(set(value))


@router.post("/workflows/sync", response_model=HostApiResponse[dict[str, Any]])
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["workflows_sync"][0])
async def sync_workflows(
    request: Request,
    payload: Any = Body(...),
    _user: User = Depends(get_current_user),
    db: DBSession = Depends(get_db_session),
) -> JSONResponse:
    """Synchronize managed mirrors from committed DB rows in an executor worker."""
    try:
        selection = WorkflowSyncRequest.model_validate(payload)
    except ValidationError as exc:
        issues = [
            {
                "field": "/".join(str(part) for part in error["loc"]),
                "message": _redacted_summary(error["msg"]),
                "code": error["type"],
            }
            for error in exc.errors(include_url=False, include_context=False, include_input=False)
        ]
        return _project_to_host_envelope(
            ApiResponse(
                success=False,
                error=_redacted_summary("invalid workflow sync request"),
                metadata={"issues": issues},
            ),
            422,
        )
    try:
        report = await run_in_threadpool(sync_workflow_mirrors, db, selection.workflow_ids, dry_run=selection.dry_run)
    except SQLAlchemyError:
        logger.exception("api_workflow_sync_unavailable")
        return _project_to_host_envelope(ApiResponse(success=False, error="WORKFLOW_DATABASE_UNAVAILABLE"), 503)
    except Exception:
        logger.exception("api_workflow_sync_failed")
        return _project_to_host_envelope(ApiResponse(success=False, error="SYNC_FAILED"), 500)
    return _project_to_host_envelope(ApiResponse(success=True, data=report.model_dump(mode="json")), 200)


@router.get(
    "/workflows/{workflow_id}",
    response_model=HostApiResponse[dict[str, Any]],
    responses={
        404: {
            "model": HostApiResponse[None],
            "description": "Unknown workflow_id: envelope with code=404, data=null",
        },
        500: {
            "model": HostApiResponse[None],
            "description": "Missing registry injection: envelope with code=500, data=null",
        },
    },
)
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["workflows_detail"][0])
async def get_workflow(
    request: Request,
    workflow_id: str,
    format: Literal["json", "yaml"] = "json",
    _user: User = Depends(get_current_user),
    db: DBSession = Depends(get_db_session),
) -> JSONResponse:
    """Return a single workflow definition (CONTRACT §4.13).

    Args:
        request: FastAPI request (limiter + registry lookup).
        workflow_id: Registered workflow to inspect.
        format: ``"json"`` (default) or ``"yaml"`` for read-only preview.
        _user: Current authenticated user (auth gate).
        db: Request-scoped session for authoritative definition reads.

    Returns:
        JSONResponse carrying the host unified envelope.
    """
    try:
        registry = get_registry(request)
    except RuntimeError as exc:
        logger.exception("api_workflow_registry_missing")
        return _project_to_host_envelope(ApiResponse(success=False, error=str(exc)), 500)

    try:
        definition = await run_in_threadpool(_refresh_current_definition, db, registry, workflow_id)
    except SQLAlchemyError:
        logger.exception("api_workflow_database_unavailable", workflow_id=workflow_id)
        return _project_to_host_envelope(ApiResponse(success=False, error="WORKFLOW_DATABASE_UNAVAILABLE"), 503)
    except ValueError:
        return _project_to_host_envelope(ApiResponse(success=False, error="DEFINITION_INVALID"), 500)
    if definition is None:
        logger.warning("api_workflow_definition_not_found", workflow_id=workflow_id)
        return _project_to_host_envelope(
            ApiResponse(success=False, error=_redacted_summary(f"workflow not found: {workflow_id}")),
            404,
        )
    return _project_to_host_envelope(
        ApiResponse(success=True, data=_dsl_to_view(definition, as_yaml=format == "yaml")), 200
    )


@router.get(
    "/workflows/{workflow_id}/catalog",
    response_model=HostApiResponse[dict[str, Any]],
    responses={
        404: {
            "model": HostApiResponse[None],
            "description": "Unknown workflow_id: envelope with code=404, data=null",
        },
        500: {
            "model": HostApiResponse[None],
            "description": "Missing registry injection: envelope with code=500, data=null",
        },
    },
)
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["workflows_detail"][0])
async def get_workflow_catalog(
    request: Request,
    workflow_id: str,
    _user: User = Depends(get_current_user),
    db: DBSession = Depends(get_db_session),
) -> JSONResponse:
    """Return the variable catalog of one definition (spec-p2 §3.6, TC-P2-13).

    The editor's variable picker data source: full ref paths per entry, the
    effective outputs contract per node, and loop-body scoping. Computed from
    the committed DB definition without compilation, including plugin drafts.

    Args:
        request: FastAPI request (limiter + registry lookup).
        workflow_id: Registered workflow to catalogue.
        _user: Current authenticated user (auth gate).
        db: Request-scoped session for authoritative definition reads.

    Returns:
        JSONResponse carrying the host unified envelope with the catalog as data.
    """
    try:
        registry = get_registry(request)
    except RuntimeError as exc:
        logger.exception("api_workflow_registry_missing")
        return _project_to_host_envelope(ApiResponse(success=False, error=str(exc)), 500)

    try:
        definition = await run_in_threadpool(_refresh_current_definition, db, registry, workflow_id)
    except SQLAlchemyError:
        logger.exception("api_workflow_database_unavailable", workflow_id=workflow_id)
        return _project_to_host_envelope(ApiResponse(success=False, error="WORKFLOW_DATABASE_UNAVAILABLE"), 503)
    except ValueError:
        return _project_to_host_envelope(ApiResponse(success=False, error="DEFINITION_INVALID"), 500)
    if definition is None:
        logger.warning("api_workflow_catalog_not_found", workflow_id=workflow_id)
        return _project_to_host_envelope(
            ApiResponse(success=False, error=_redacted_summary(f"workflow not found: {workflow_id}")),
            404,
        )
    return _project_to_host_envelope(
        ApiResponse(success=True, data=build_catalog(definition).model_dump(mode="json")), 200
    )


@router.post(
    "/workflows/{workflow_id}/tasks",
    response_model=HostApiResponse[dict[str, Any]],
)
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["workflows_tasks"][0])
async def run_task(
    request: Request,
    workflow_id: str,
    payload: Any = Body(default=None),
    db: DBSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> JSONResponse:
    """Execute a task against the current committed definition."""
    return await _run_task(request, workflow_id, payload, db, user)


@router.post(
    "/workflows/{workflow_id}/execute",
    # Documentation-only contract (spec-08 §6): the route returns JSONResponse
    # instances, so FastAPI skips serialization and the wire shape is produced
    # exclusively by ``_project_to_host_envelope``; ``response_model``/``responses``
    # never alter runtime behavior, they only express the envelope in OpenAPI.
    response_model=HostApiResponse[dict[str, Any]],
    responses={
        404: {
            "model": HostApiResponse[None],
            "description": "Unknown workflow_id: envelope with code=404, message=redacted summary, data=null",
        },
        500: {
            "model": HostApiResponse[None],
            "description": "Execution failure: envelope with code=500, message=redacted summary, data=null",
        },
    },
)
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["workflows_execute"][0])
async def execute_workflow(
    request: Request,
    workflow_id: str,
    payload: Any = Body(default=None),
    db: DBSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> JSONResponse:
    """Deprecated task entry using the same execution service as ``/tasks``."""
    return await _run_task(request, workflow_id, payload, db, user)


class _TaskInputRejected(Exception):
    """Carry sanitized field issues from the selected definition's preflight."""

    def __init__(self, issues: list[FieldError]) -> None:
        self.issues = issues
        super().__init__("invalid task inputs")


class _TaskKindRejected(Exception):
    """Signal that the selected definition requires the chat session entry."""


def _task_preflight_error(exc: Exception, workflow_id: str) -> JSONResponse:
    """Return the same pre-run task envelope as the JSON endpoint."""
    if isinstance(exc, _TaskKindRejected):
        return _project_to_host_envelope(
            ApiResponse(success=False, error="chat workflows require the AgentApp session endpoint"), 409
        )
    if isinstance(exc, _TaskInputRejected):
        return _project_to_host_envelope(
            ApiResponse(
                success=False,
                error="invalid task inputs",
                metadata={"issues": [issue.model_dump() for issue in exc.issues]},
            ),
            422,
        )
    if isinstance(exc, WorkflowNotFoundError):
        return _project_to_host_envelope(
            ApiResponse(success=False, error=_redacted_summary(f"workflow not found: {exc}")), 404
        )
    if isinstance(exc, SQLAlchemyError):
        logger.exception("api_workflow_database_unavailable", workflow_id=workflow_id)
        return _project_to_host_envelope(ApiResponse(success=False, error="WORKFLOW_DATABASE_UNAVAILABLE"), 503)
    logger.exception("api_workflow_preflight_failed", workflow_id=workflow_id)
    return _project_to_host_envelope(ApiResponse(success=False, error="workflow preflight failed"), 500)


def _stream_cache_available() -> bool:
    """Production and configured Valkey streaming require an initialized shared backend."""
    cache = task_buffer.cache_service
    if isinstance(cache, ValkeyCacheService):
        return cache._client is not None
    return (
        isinstance(cache, InMemoryCacheService)
        and settings.ENVIRONMENT.value in {"development", "test"}
        and not settings.VALKEY_HOST
    )


def _execute_stream_worker(
    prepared: PreparedWorkflowRun, registry: WorkflowRegistry, ctx: RunContext, bridge: RunEventBridge
) -> Any:
    """Bind the run-scoped sink inside the worker carrying engine ContextVars."""
    with use_run_event_sink(bridge):
        return _execute_prepared_workflow(prepared, registry, ctx)


async def _pump_task_stream(
    prepared: PreparedWorkflowRun, registry: WorkflowRegistry, ctx: RunContext, bridge: RunEventBridge
) -> None:
    """Finish one business execution independently of the SSE connection."""
    workflow_status: Literal["success", "failed"] | None = None
    try:
        result = await run_in_threadpool(_execute_stream_worker, prepared, registry, ctx, bridge)
        workflow_status = result.status
        if result.status == "success":
            await bridge.publish(
                {
                    "type": "task_result",
                    "run_id": result.run_id,
                    "workflow_version": result.workflow_version,
                    "duration_ms": result.duration_ms,
                    "outputs": result.output,
                    "output_json": _dumps_outputs(result.output),
                }
            )
            await bridge.finish({"type": "done", "status": "success", "workflow_status": "success"})
            return
        await bridge.publish({"type": "error", "message": "workflow execution failed"})
        await bridge.finish({"type": "done", "status": "failed", "workflow_status": "failed"})
    except Exception:  # noqa: BLE001 — detached delivery failure must not spawn a second run
        logger.exception("api_workflow_stream_pump_failed", workflow_id=ctx.workflow_id, run_id=ctx.run_id)
        try:
            await bridge.publish({"type": "error", "message": "workflow execution failed"})
            done = {"type": "done", "status": "failed"}
            if workflow_status is not None:
                done["workflow_status"] = workflow_status
            await bridge.finish(done)
        except Exception:
            logger.exception("api_workflow_stream_finalization_failed", run_id=ctx.run_id)


async def _stream_frames(bridge: RunEventBridge) -> AsyncIterator[str]:
    async for frame in bridge.events():
        yield f"data: {json.dumps(frame, ensure_ascii=False, default=str)}\n\n"


@router.post("/workflows/{workflow_id}/tasks/stream")
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["workflows_tasks_stream"][0])
async def stream_task(
    request: Request,
    workflow_id: str,
    payload: Any = Body(default=None),
    db: DBSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> JSONResponse | StreamingResponse:
    """Select, initialize replay, and then launch a detached one-shot task run."""
    raw = payload if payload is not None or await request.body() else {}
    try:
        registry = get_registry(request)
        prepared = await run_in_threadpool(
            _prepare_current_workflow,
            db,
            registry,
            workflow_id,
            lambda definition: _task_preflight(definition, raw),
        )
    except Exception as exc:  # noqa: BLE001 — no run exists yet
        return _task_preflight_error(exc, workflow_id)
    if not _stream_cache_available():
        return _project_to_host_envelope(ApiResponse(success=False, error="stream buffer unavailable"), 503)
    run_id = uuid.uuid4().hex
    ctx = RunContext(
        run_id=run_id,
        workflow_id=workflow_id,
        workflow_version=prepared.definition.version,
        created_by=user.username or str(user.id),
        input_data=deepcopy(prepared.payload),
    )
    try:
        bridge = await RunEventBridge.create(
            task_buffer.StreamTaskInit(
                uuid.uuid4().hex, user.id, None, workflow_id, run_id, prepared.definition.version
            )
        )
    except Exception:
        logger.exception("api_workflow_stream_buffer_unavailable", workflow_id=workflow_id)
        return _project_to_host_envelope(ApiResponse(success=False, error="stream buffer unavailable"), 503)
    pump = asyncio.create_task(_pump_task_stream(prepared, registry, ctx, bridge))
    pumps: set[asyncio.Task[None]] = getattr(request.app.state, "workflow_task_stream_pumps", set())
    request.app.state.workflow_task_stream_pumps = pumps
    pumps.add(pump)
    pump.add_done_callback(pumps.discard)
    return StreamingResponse(
        _stream_frames(bridge),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/workflows/{workflow_id}/tasks/updates")
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["workflows_tasks_updates"][0])
async def task_updates(
    request: Request,
    workflow_id: str,
    task_id: str = Query(..., min_length=1),
    cursor: int = Query(0, ge=0),
    user: User = Depends(get_current_user),
) -> JSONResponse:
    """Read only the creator's matching task replay."""
    try:
        metadata = await task_buffer.get_stream_task_metadata(task_id)
        if metadata.workflow_id != workflow_id or metadata.owner_id != user.id:
            return _project_to_host_envelope(ApiResponse(success=False, error="task not found"), 404)
        snapshot = await task_buffer.read_stream_task(task_id, cursor)
    except LookupError:
        return _project_to_host_envelope(ApiResponse(success=False, error="task not found"), 404)
    except Exception:
        logger.exception("api_workflow_task_updates_unavailable", workflow_id=workflow_id)
        return _project_to_host_envelope(ApiResponse(success=False, error="stream buffer unavailable"), 503)
    return JSONResponse(
        status_code=200,
        content={
            "code": 200,
            "message": "success",
            "data": {
                "events": snapshot.events,
                "status": snapshot.status,
                "next_cursor": snapshot.next_cursor,
                "replay_state": snapshot.replay_state,
                "replay_incomplete": snapshot.replay_incomplete,
                "run_id": snapshot.run_id,
            },
        },
    )


def _task_preflight(definition: dsl.WorkflowDefinition, raw: Any) -> dict[str, Any]:
    """Check the exact selected definition and return detached normalized input."""
    if definition.kind != "task":
        raise _TaskKindRejected
    if not isinstance(raw, dict):
        raise _TaskInputRejected([FieldError(field="", message="expects object")])
    issues = validate_inputs(definition, raw)
    if issues:
        raise _TaskInputRejected(issues)
    return _normalize_task_inputs(definition, raw)


async def _run_task(
    request: Request,
    workflow_id: str,
    payload: Any,
    db: DBSession,
    user: User,
) -> JSONResponse:
    """Validate the direct input object before starting a run, then execute it."""
    logger.info("api_workflow_execution_requested", workflow_id=workflow_id)
    raw = payload if payload is not None or await request.body() else {}
    candidate = raw if isinstance(raw, dict) else {}
    try:
        registry = get_registry(request)
        run_ctx = RunContext(
            run_id=uuid.uuid4().hex,
            workflow_id=workflow_id,
            created_by=user.username or str(user.id),
            input_data=deepcopy(candidate),
        )
        result, definition = await run_in_threadpool(
            _execute_current_workflow_details,
            db,
            registry,
            workflow_id,
            candidate,
            run_ctx=run_ctx,
            preflight=lambda definition: _task_preflight(definition, raw),
        )
    except _TaskKindRejected:
        return _project_to_host_envelope(
            ApiResponse(success=False, error="chat workflows require the AgentApp session endpoint"), 409
        )
    except _TaskInputRejected as exc:
        return _project_to_host_envelope(
            ApiResponse(
                success=False,
                error="invalid task inputs",
                metadata={"issues": [issue.model_dump() for issue in exc.issues]},
            ),
            422,
        )
    except SQLAlchemyError:
        logger.exception("api_workflow_database_unavailable", workflow_id=workflow_id)
        return _project_to_host_envelope(ApiResponse(success=False, error="WORKFLOW_DATABASE_UNAVAILABLE"), 503)
    except WorkflowNotFoundError as exc:
        logger.warning("api_workflow_not_found", workflow_id=workflow_id)
        return _project_to_host_envelope(
            ApiResponse(success=False, error=_redacted_summary(f"workflow not found: {exc}")), 404
        )
    except Exception as exc:  # noqa: BLE001 — explicit catch-all layer per R6
        logger.exception("api_workflow_execution_failed", workflow_id=workflow_id)
        summary = f"workflow execution failed for '{workflow_id}': {type(exc).__name__}: {exc}"
        return _project_to_host_envelope(ApiResponse(success=False, error=_redacted_summary(summary)), 500)

    if result.status == "failed":
        logger.warning("api_workflow_execution_failed", workflow_id=workflow_id, run_id=result.run_id)
        return _project_to_host_envelope(
            ApiResponse(
                success=False,
                error="workflow execution failed",
                metadata={
                    "workflow_id": workflow_id,
                    "run_id": result.run_id,
                    "duration_ms": result.duration_ms,
                    "node_count": len(definition.nodes),
                    "execution_logs": _serialize_execution_logs(result.execution_logs),
                },
            ),
            500,
        )
    return JSONResponse(
        status_code=200,
        content={
            "code": 200,
            "message": "success",
            "data": {
                "outputs": result.output,
                "output_json": _dumps_outputs(result.output),
                "run_id": result.run_id,
                "workflow_version": result.workflow_version,
                "duration_ms": result.duration_ms,
            },
        },
    )


def _run_to_summary(row: WorkflowRun) -> dict[str, Any]:
    """Project a WorkflowRun row into a list-view summary dict."""
    return {
        "id": row.id,
        "workflow_id": row.workflow_id,
        "run_id": row.run_id,
        "status": row.status,
        "duration_ms": row.duration_ms,
        "node_count": row.node_count,
        "error_message": row.error_message,
        "created_by": row.created_by,
        "created_at": row.created_at.isoformat() if row.created_at else None,
        "root_run_id": row.root_run_id,
        "parent_run_id": row.parent_run_id,
        "parent_node_key": row.parent_node_key,
        "session_id": row.session_id,
        "trace_id": row.trace_id,
        "workflow_version": row.workflow_version,
        "kind": row.kind,
        "mode": row.mode,
        "trigger": row.trigger,
    }


def _run_to_detail(row: WorkflowRun, nodes: list[WorkflowNodeRunAsset]) -> dict[str, Any]:
    """Project a WorkflowRun row into a detail dict with full execution logs."""
    return {
        **_run_to_summary(row),
        "input_data": row.input_data,
        "output_data": row.output_data,
        "output_json": _dumps_outputs(row.output_data),
        "execution_logs": row.execution_logs,
        "definition_snapshot": row.definition_snapshot,
        "nodes": [_node_run_to_detail(node) for node in nodes],
    }


def _node_run_to_detail(row: WorkflowNodeRunAsset) -> dict[str, Any]:
    """Stable node audit projection, retaining invocation identity and metadata."""
    return {
        "id": row.id,
        "run_id": row.run_id,
        "node_key": row.node_key,
        "node_type": row.node_type,
        "attempt": row.attempt,
        "iteration_index": row.iteration_index,
        "sub_run_id": row.sub_run_id,
        "status": row.status,
        "inputs": row.inputs,
        "outputs": row.outputs,
        "error": row.error,
        "span_id": row.span_id,
        "started_at": row.started_at.isoformat() if row.started_at else None,
        "finished_at": row.finished_at.isoformat() if row.finished_at else None,
        "duration_ms": row.duration_ms,
        "tokens": row.tokens,
        "meta": row.meta,
    }


RunStatusFilter = Literal["running", "success", "failed"]

_LIKE_ESCAPE = "/"


@dataclass(frozen=True, slots=True)
class WorkflowRunQuery:
    """Optional narrowing for the run-log listing.

    Filters never widen authorization: they are applied on top of
    ``_visible_runs_stmt``. The unfiltered newest-first page is the legacy
    contract shape, so it keeps the deprecation hint while a filtered request
    is the supported run-log query.
    """

    status: RunStatusFilter | None = None
    term: str | None = None
    start_time: datetime | None = None
    end_time: datetime | None = None

    @property
    def is_legacy_page(self) -> bool:
        """True when no filter is set, i.e. the deprecated flat newest-first page."""
        return not any((self.status, self.term, self.start_time, self.end_time))


def _like_pattern(term: str) -> str:
    """Escape LIKE metacharacters so a search term can never act as a wildcard."""
    escaped = term.replace(_LIKE_ESCAPE, _LIKE_ESCAPE * 2)
    escaped = escaped.replace("%", f"{_LIKE_ESCAPE}%").replace("_", f"{_LIKE_ESCAPE}_")
    return f"%{escaped}%"


def _run_filter_conditions(query: WorkflowRunQuery) -> list[Any]:
    """Translate run-log filters into SQL conditions (authorization stays separate)."""
    conditions: list[Any] = []
    if query.status is not None:
        conditions.append(col(WorkflowRun.status) == query.status)
    if query.term:
        pattern = _like_pattern(query.term)
        conditions.append(
            or_(
                col(WorkflowRun.run_id).ilike(pattern, escape=_LIKE_ESCAPE),
                col(WorkflowRun.error_message).ilike(pattern, escape=_LIKE_ESCAPE),
            )
        )
    if query.start_time is not None:
        conditions.append(col(WorkflowRun.created_at) >= query.start_time)
    if query.end_time is not None:
        conditions.append(col(WorkflowRun.created_at) <= query.end_time)
    return conditions


def _as_utc(value: datetime | None) -> datetime | None:
    """Read timezone-less query timestamps as UTC; created_at is timezone-aware."""
    if value is None or value.tzinfo is not None:
        return value
    return value.replace(tzinfo=UTC)


def _visible_runs_stmt(user: User) -> SelectOfScalar[WorkflowRun]:
    """Apply the same DB authorization before every count, page, or projection.

    NULL session IDs retain historical visibility. Dangling non-NULL session
    IDs never gain access; created_by is display-only and cannot grant it.
    """
    stmt = select(WorkflowRun)
    owned_sessions = select(SessionRow.id).where(SessionRow.user_id == user.id)
    return stmt.where(or_(col(WorkflowRun.session_id).is_(None), col(WorkflowRun.session_id).in_(owned_sessions)))


def _query_workflow_runs(
    db: DBSession,
    user: User,
    workflow_id: str,
    root_run_id: str | None,
    page: int,
    page_size: int,
    query: WorkflowRunQuery | None = None,
) -> dict[str, Any] | list[dict[str, Any]] | None:
    """Read authorized pages or a complete tree in one request worker."""
    visible = _visible_runs_stmt(user)
    workflow = visible.where(WorkflowRun.workflow_id == workflow_id)
    if root_run_id is not None:
        root = db.exec(workflow.where(WorkflowRun.run_id == root_run_id)).first()
        if root is None or root.parent_run_id is not None:
            return None
        # Parent workflow identity gates entry, but children may use other definitions.
        rows = db.exec(
            visible.where(
                or_(col(WorkflowRun.run_id) == root_run_id, col(WorkflowRun.root_run_id) == root_run_id)
            ).order_by(col(WorkflowRun.created_at), col(WorkflowRun.id))
        ).all()
        return [_run_to_summary(row) for row in rows]
    conditions = _run_filter_conditions(query or WorkflowRunQuery())
    if conditions:
        workflow = workflow.where(*conditions)
    total = db.exec(select(func.count()).select_from(workflow.subquery())).one()
    rows = db.exec(
        workflow.order_by(col(WorkflowRun.created_at).desc(), col(WorkflowRun.id).desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return PageResult(
        items=[_run_to_summary(row) for row in rows], total=total, page=page, page_size=page_size
    ).model_dump(by_alias=True)


def _query_session_runs(db: DBSession, user: User, session_id: str) -> list[dict[str, Any]]:
    """Read all authorized session runs across definitions, in chronological order."""
    rows = db.exec(
        _visible_runs_stmt(user)
        .where(WorkflowRun.session_id == session_id)
        .order_by(col(WorkflowRun.created_at), col(WorkflowRun.id))
    ).all()
    return [_run_to_summary(row) for row in rows]


def _query_run_detail(db: DBSession, user: User, workflow_id: str, run_id: str) -> dict[str, Any] | None:
    """Authorize a run before reading or projecting its node payloads."""
    row = db.exec(
        _visible_runs_stmt(user).where(WorkflowRun.workflow_id == workflow_id, WorkflowRun.run_id == run_id)
    ).first()
    if row is None:
        return None
    nodes = db.exec(
        select(WorkflowNodeRunAsset)
        .where(WorkflowNodeRunAsset.run_id == run_id)
        .order_by(col(WorkflowNodeRunAsset.started_at).asc().nulls_last(), col(WorkflowNodeRunAsset.id))
    ).all()
    return _run_to_detail(row, list(nodes))


@router.get("/runs", response_model=HostApiResponse[list[dict[str, Any]]])
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["workflows_detail"][0])
async def list_session_runs(
    request: Request,
    session_id: str = Query(..., min_length=1),
    db: DBSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> JSONResponse:
    """Return the authorized cross-workflow session data flow in the unified envelope."""
    try:
        data = await run_in_threadpool(_query_session_runs, db, user, session_id)
    except SQLAlchemyError:
        logger.exception("api_workflow_runs_database_unavailable")
        return _project_to_host_envelope(ApiResponse(success=False, error="WORKFLOW_DATABASE_UNAVAILABLE"), 503)
    return _project_to_host_envelope(ApiResponse(success=True, data=data), 200)


@router.get(
    "/workflows/{workflow_id}/runs",
    response_model=HostApiResponse[PageResult[dict[str, Any]] | list[dict[str, Any]]],
)
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["workflows_detail"][0])
async def list_workflow_runs(
    request: Request,
    workflow_id: str,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100, alias="pageSize"),
    root_run_id: str | None = Query(None, min_length=1),
    # Spelled inline: the limiter decorator rebinds this endpoint, so FastAPI resolves
    # its postponed annotations against slowapi's globals, not this module's.
    status: Literal["running", "success", "failed"] | None = Query(None),
    q: str | None = Query(None, min_length=1, max_length=200),
    start_time: datetime | None = Query(None),
    end_time: datetime | None = Query(None),
    db: DBSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> JSONResponse:
    """Return the run tree, the legacy newest-first page, or a filtered run-log page."""
    query = WorkflowRunQuery(status=status, term=q, start_time=_as_utc(start_time), end_time=_as_utc(end_time))
    if query.start_time is not None and query.end_time is not None and query.start_time > query.end_time:
        return _project_to_host_envelope(
            ApiResponse(success=False, error="start_time must not be after end_time"), 422
        )
    headers = {}
    if root_run_id is None and query.is_legacy_page:
        headers["Deprecation"] = "true"
        if settings.WORKFLOW_RUNS_SUNSET_AT is not None:
            headers["Sunset"] = format_datetime(settings.WORKFLOW_RUNS_SUNSET_AT, usegmt=True)
    try:
        data = await run_in_threadpool(
            _query_workflow_runs, db, user, workflow_id, root_run_id, page, page_size, query
        )
    except SQLAlchemyError:
        logger.exception("api_workflow_runs_database_unavailable")
        response = _project_to_host_envelope(ApiResponse(success=False, error="WORKFLOW_DATABASE_UNAVAILABLE"), 503)
    else:
        if data is None:
            response = _project_to_host_envelope(ApiResponse(success=False, error="run not found"), 404)
        else:
            response = _project_to_host_envelope(ApiResponse(success=True, data=data), 200)
    response.headers.update(headers)
    return response


@router.get(
    "/workflows/{workflow_id}/runs/{run_id}",
    response_model=HostApiResponse[dict[str, Any]],
    responses={404: {"model": HostApiResponse[None], "description": "Unknown or unauthorized run"}},
)
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["workflows_detail"][0])
async def get_workflow_run(
    request: Request,
    workflow_id: str,
    run_id: str,
    db: DBSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> JSONResponse:
    """Fetch authorized run detail with node invocations and legacy execution logs."""
    try:
        data = await run_in_threadpool(_query_run_detail, db, user, workflow_id, run_id)
    except SQLAlchemyError:
        logger.exception("api_workflow_runs_database_unavailable")
        return _project_to_host_envelope(ApiResponse(success=False, error="WORKFLOW_DATABASE_UNAVAILABLE"), 503)
    if data is None:
        return _project_to_host_envelope(ApiResponse(success=False, error="run not found"), 404)
    return _project_to_host_envelope(ApiResponse(success=True, data=data), 200)


_STATISTICS_MAX_DAYS = 90


class WorkflowStatisticsTotals(BaseModel):
    """Whole-window roll-up; distinct users are counted once, not summed per day."""

    runs: int = 0
    active_users: int = 0
    token_cost: int = 0
    avg_runs_per_user: float = 0.0


class WorkflowStatistics(BaseModel):
    """Daily monitoring series for one workflow, aligned to UTC calendar days."""

    model_config = ConfigDict(populate_by_name=True)

    workflow_id: str
    days: int
    labels: list[str] = Field(default_factory=list)
    runs: list[int] = Field(default_factory=list)
    active_users: list[int] = Field(default_factory=list)
    token_cost: list[int] = Field(default_factory=list)
    avg_runs_per_user: list[float] = Field(default_factory=list)
    totals: WorkflowStatisticsTotals = Field(default_factory=WorkflowStatisticsTotals)


def _statistics_window(days: int, *, now: datetime) -> tuple[datetime, list[str]]:
    """Return the UTC start of the window and its day labels, oldest first."""
    today = now.astimezone(UTC).date()
    first = today - timedelta(days=days - 1)
    return (
        datetime.combine(first, time.min, tzinfo=UTC),
        [(first + timedelta(days=offset)).isoformat() for offset in range(days)],
    )


def _runs_per_user(runs: int, users: int) -> float:
    """Average calls per distinct caller; a window without runs has no average."""
    return round(runs / users, 2) if users else 0.0


def _query_workflow_statistics(
    db: DBSession, user: User, workflow_id: str, days: int, now: datetime
) -> dict[str, Any]:
    """Aggregate authorized runs into per-day series and window totals.

    ``_visible_runs_stmt`` is reused as the FROM clause so monitoring can never
    expose runs the caller is not allowed to read. Day buckets are UTC calendar
    days; days without traffic are filled with zeros so the chart axis is dense.
    ``date(timestamptz)`` follows the PostgreSQL session timezone, so the labels
    only line up while the server runs UTC — the pgvector image does, and
    ``test_statistics_pg`` fails loudly if that ever changes.
    """
    start, labels = _statistics_window(days, now=now)
    end = start + timedelta(days=days)
    runs = (
        _visible_runs_stmt(user)
        .where(
            WorkflowRun.workflow_id == workflow_id,
            col(WorkflowRun.created_at) >= start,
            col(WorkflowRun.created_at) < end,
        )
        .subquery()
    )
    day = func.date(runs.c.created_at)
    # SQLModel annotates tokens as dict | None; at the query layer it is a JSON column whose
    # comparator renders the portable path accessor (PG ->>, SQLite JSON_EXTRACT).
    token_total = cast(Any, WorkflowNodeRunAsset.tokens)["total"].as_integer()
    callers = func.count(distinct(runs.c.created_by))

    per_day = {
        str(row[0]): (int(row[1]), int(row[2]))
        for row in db.exec(select(day, func.count(), callers).group_by(day)).all()
    }
    per_day_tokens = {
        str(row[0]): int(row[1])
        for row in db.exec(
            select(day, func.coalesce(func.sum(token_total), 0))
            .select_from(runs.join(WorkflowNodeRunAsset, col(WorkflowNodeRunAsset.run_id) == runs.c.run_id))
            .group_by(day)
        ).all()
    }
    total_row = db.exec(select(func.count(), callers)).one()
    total_runs, total_users = int(total_row[0]), int(total_row[1])

    counts = [per_day.get(label, (0, 0))[0] for label in labels]
    users = [per_day.get(label, (0, 0))[1] for label in labels]
    tokens = [per_day_tokens.get(label, 0) for label in labels]
    return WorkflowStatistics(
        workflow_id=workflow_id,
        days=days,
        labels=labels,
        runs=counts,
        active_users=users,
        token_cost=tokens,
        avg_runs_per_user=[
            _runs_per_user(count, callers_count) for count, callers_count in zip(counts, users, strict=True)
        ],
        totals=WorkflowStatisticsTotals(
            runs=total_runs,
            active_users=total_users,
            token_cost=sum(tokens),
            avg_runs_per_user=_runs_per_user(total_runs, total_users),
        ),
    ).model_dump(by_alias=True)


@router.get(
    "/workflows/{workflow_id}/statistics",
    response_model=HostApiResponse[dict[str, Any]],
)
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["workflows_statistics"][0])
async def get_workflow_statistics(
    request: Request,
    workflow_id: str,
    days: int = Query(7, ge=1, le=_STATISTICS_MAX_DAYS),
    db: DBSession = Depends(get_db_session),
    user: User = Depends(get_current_user),
) -> JSONResponse:
    """Return daily run counts, distinct callers, token cost and their totals."""
    now = datetime.now(UTC)
    try:
        data = await run_in_threadpool(_query_workflow_statistics, db, user, workflow_id, days, now)
    except SQLAlchemyError:
        logger.exception("api_workflow_statistics_database_unavailable")
        return _project_to_host_envelope(ApiResponse(success=False, error="WORKFLOW_DATABASE_UNAVAILABLE"), 503)
    return _project_to_host_envelope(ApiResponse(success=True, data=data), 200)


@router.post("/workflows/validate", response_model=HostApiResponse[dict[str, Any]])
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["workflows_validate"][0])
async def validate_workflow(
    request: Request,
    payload: Any = Body(...),
    db: DBSession = Depends(get_db_session),
    _user: User = Depends(get_current_user),
) -> JSONResponse:
    """Preview a complete DSL definition using current facts without saving it."""
    try:
        preview_request, request_report = await run_in_threadpool(_validate_preview_request, payload)
        if preview_request is None:
            return _request_rejection(request_report)
        definition = preview_request.definition
        prepared, report, candidates = await run_in_threadpool(
            _preview_with_provider_facts,
            db,
            definition,
            max_nesting_depth=settings.WORKFLOW_SUBWORKFLOW_MAX_DEPTH,
            consumer=preview_request.consumer,
            accepted_types=preview_request.accepted_types,
        )
    except SQLAlchemyError:
        logger.exception("api_workflow_preview_database_unavailable")
        return _project_to_host_envelope(ApiResponse(success=False, error="database unavailable"), 503)
    if not report.ok:
        return _request_rejection(report, definition)
    warnings = list(_pin_warnings(prepared, report))
    data = WorkflowValidationPreview(
        definition=prepared, catalog=build_catalog(prepared), warnings=warnings, candidates=candidates
    ).model_dump(mode="json")
    return JSONResponse(status_code=200, content={"code": 200, "message": "success", "data": data})


@router.put(
    "/workflows/{workflow_id}",
    response_model=HostApiResponse[dict[str, Any]],
    responses={
        422: {
            "model": HostApiResponse[None],
            "description": (
                "Validation error: envelope with code=422, message=redacted summary, "
                "data={'metadata': {'issues': [...]}} when the DSL validator reported issues"
            ),
        },
        500: {
            "model": HostApiResponse[None],
            "description": "Persistence failure: envelope with code=500, message=redacted summary, data=null",
        },
    },
)
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["workflows_save"][0])
async def save_workflow(
    workflow_id: str,
    request: Request,
    payload: Any = Body(...),
    registry: WorkflowRegistry = Depends(get_registry),
    db: DBSession = Depends(get_db_session),
    _user: User = Depends(get_current_user),
) -> JSONResponse:
    """Full-replace save a workflow DSL definition (spec-16, S13 atomic replacement).

    Processing order: parse DSL → per-type guards (http SSRF, python sandbox
    policy) → provider_ref → transaction-scoped validation and pinning → persist
    (three tables + snapshot + references) → register as uncompiled.
    Registering uncompiled defers compilation
    to the first execution (spec-p2 lazy compile), keeping the save path fast.
    No registry rollback is needed: registration happens only after persistence
    succeeded.
    """
    definition, request_report = await run_in_threadpool(_validate_request_definition, payload, workflow_id)
    if definition is None:
        logger.warning("api_save_workflow_validation_failed", workflow_id=workflow_id)
        return _request_rejection(request_report)

    try:
        stored = await run_in_threadpool(
            _save_and_reload, db, definition, max_nesting_depth=settings.WORKFLOW_SUBWORKFLOW_MAX_DEPTH
        )
    except _SaveValidationRejected as exc:
        issues = exc.report.to_http_422()
        logger.warning("api_save_workflow_issues", workflow_id=workflow_id, issue_count=len(issues))
        return _request_rejection(exc.report, definition)
    except SQLAlchemyError:
        logger.exception("api_save_workflow_database_unavailable", workflow_id=workflow_id)
        return _project_to_host_envelope(ApiResponse(success=False, error="database unavailable"), 503)
    except Exception as exc:  # noqa: BLE001 — any persist failure surfaces as 500
        logger.exception("api_save_workflow_persist_failed", workflow_id=workflow_id)
        summary = f"persistence failed for '{workflow_id}': {type(exc).__name__}: {exc}"
        return _project_to_host_envelope(ApiResponse(success=False, error=_redacted_summary(summary)), 500)

    try:
        await run_in_threadpool(_publish_current_definition, db, registry, workflow_id)
    except Exception:  # DB is already committed; cache publication cannot turn it into a failed save.
        logger.exception("workflow_registry_publish_failed", workflow_id=workflow_id)
    metadata: dict[str, Any] = {}
    warnings = list(stored.pin_warnings)
    if stored.mirror_warning:
        warnings.append(
            {"code": stored.mirror_warning, "workflow_id": workflow_id, "version": stored.definition.version}
        )
    if warnings:
        metadata["warnings"] = warnings
    logger.info("api_workflow_saved", workflow_id=workflow_id, version=stored.definition.version)
    return _project_to_host_envelope(
        ApiResponse(success=True, data=_snippet_wire(stored.definition), metadata=metadata), 200
    )


class WorkflowPublishRequest(BaseModel):
    """Optional immutable publication comment."""

    model_config = ConfigDict(extra="forbid")
    comment: str | None = Field(default=None, max_length=512)


@router.post("/workflows/{workflow_id}/publish", response_model=HostApiResponse[dict[str, Any]])
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["workflows_publish"][0])
async def publish_workflow(
    workflow_id: str,
    request: Request,
    payload: Any = Body(default=None),
    registry: WorkflowRegistry = Depends(get_registry),
    db: DBSession = Depends(get_db_session),
    _user: User = Depends(get_current_user),
) -> JSONResponse:
    """Publish atomically; repeated publication leaves all projections untouched."""
    try:
        selection = WorkflowPublishRequest.model_validate({} if payload is None else payload)
    except ValidationError as exc:
        issues = [
            {
                "field": "/".join(str(part) for part in error["loc"]),
                "message": _redacted_summary(error["msg"]),
                "code": error["type"],
            }
            for error in exc.errors(include_url=False, include_context=False, include_input=False)
        ]
        return _project_to_host_envelope(
            ApiResponse(success=False, error="invalid publication request", metadata={"issues": issues}), 422
        )
    try:
        result = await run_in_threadpool(_publish_definition_committed, db, workflow_id, selection.comment)
    except WorkflowNotFoundError:
        return _project_to_host_envelope(ApiResponse(success=False, error="workflow not found"), 404)
    except _SaveValidationRejected as exc:
        issues = exc.report.to_http_422()
        return _project_to_host_envelope(
            ApiResponse(success=False, error=_redacted_summary(issues[0]["message"]), metadata={"issues": issues}), 422
        )
    except Exception:
        logger.exception("api_workflow_publish_failed", workflow_id=workflow_id)
        return _project_to_host_envelope(ApiResponse(success=False, error="workflow publication failed"), 500)
    if not result.no_change:
        try:
            await run_in_threadpool(_publish_current_definition, db, registry, workflow_id)
        except Exception:
            logger.exception("workflow_registry_publish_failed", workflow_id=workflow_id)
    data: dict[str, Any] = {"version": result.version, "published_at": result.published_at.isoformat()}
    if result.no_change:
        data["no_change"] = True
    metadata = {}
    if result.warning:
        metadata["warnings"] = [{"code": result.warning, "workflow_id": workflow_id, "version": result.version}]
    return _project_to_host_envelope(ApiResponse(success=True, data=data, metadata=metadata), 200)


def _query_workflow_versions(db: DBSession, workflow_id: str, page: int, page_size: int) -> dict[str, Any]:
    """Read a stable page under the shared lock and validate each immutable body."""
    with _workflow_lock(db, workflow_id):
        versions = select(WorkflowVersionAsset).where(WorkflowVersionAsset.workflow_id == workflow_id)
        total = db.exec(select(func.count()).select_from(versions.subquery())).one()
        if total == 0 and db.get(WorkflowDefinitionAsset, workflow_id) is None:
            raise WorkflowNotFoundError(workflow_id)
        rows = db.exec(
            versions.order_by(col(WorkflowVersionAsset.version).desc()).offset((page - 1) * page_size).limit(page_size)
        ).all()
        items = []
        for row in rows:
            definition = _load_version_definition(db, workflow_id, row.version)
            items.append(
                {
                    "version": row.version,
                    "kind": definition.kind,
                    "created_at": row.created_at.isoformat(),
                    "comment": row.comment,
                    "status": definition.status,
                }
            )
        return PageResult(items=items, total=total, page=page, page_size=page_size).model_dump(by_alias=True)


@router.get("/workflows/{workflow_id}/versions", response_model=HostApiResponse[PageResult[dict[str, Any]]])
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["workflows_versions"][0])
async def list_workflow_versions(
    workflow_id: str,
    request: Request,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, alias="pageSize", ge=1, le=100),
    db: DBSession = Depends(get_db_session),
    _user: User = Depends(get_current_user),
) -> JSONResponse:
    """List immutable draft and published versions for authenticated users."""
    try:
        data = await run_in_threadpool(_query_workflow_versions, db, workflow_id, page, page_size)
    except WorkflowNotFoundError:
        return _project_to_host_envelope(ApiResponse(success=False, error="workflow not found"), 404)
    except Exception:
        logger.exception("api_workflow_versions_failed", workflow_id=workflow_id)
        return _project_to_host_envelope(ApiResponse(success=False, error="workflow versions unavailable"), 500)
    return _project_to_host_envelope(ApiResponse(success=True, data=data), 200)


@router.get(
    "/workflows/{workflow_id}/versions/{version}/contract",
    response_model=HostApiResponse[WorkflowVersionContract],
    dependencies=[Depends(_snippet_require_bearer)],
)
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["workflows_version_contract"][0])
async def get_workflow_version_contract(
    workflow_id: str,
    version: str,
    request: Request,
    db: DBSession = Depends(get_db_session),
    _user: User = Depends(get_current_user),
) -> JSONResponse:
    """Expose immutable I/O to authenticated editors without a runtime or current fallback."""
    normalized_version = version.lstrip("0")
    if re.fullmatch(r"[0-9]+", version) is None or not normalized_version:
        return _project_to_host_envelope(
            ApiResponse(success=False, error="invalid workflow version", metadata={"code": "VALIDATION_FAILED"}), 422
        )
    # The persisted version column is a PostgreSQL INTEGER. Larger positive
    # decimal identities cannot exist and must not reach a DB/Python overflow.
    if len(normalized_version) > 10 or len(normalized_version) == 10 and normalized_version > "2147483647":
        return _project_to_host_envelope(
            ApiResponse(success=False, error="workflow version not found", metadata={"code": "WORKFLOW_VERSION_NOT_FOUND"}), 404
        )
    try:
        contract = await run_in_threadpool(read_version_contract, db, workflow_id, int(normalized_version))
    except _VersionSnapshotNotFound:
        return _project_to_host_envelope(
            ApiResponse(success=False, error="workflow version not found", metadata={"code": "WORKFLOW_VERSION_NOT_FOUND"}), 404
        )
    except _VersionSnapshotInvalid:
        logger.exception("workflow_version_contract_snapshot_invalid", workflow_id=workflow_id)
        return _project_to_host_envelope(
            ApiResponse(success=False, error="workflow snapshot invalid", metadata={"code": "WORKFLOW_SNAPSHOT_INVALID"}), 500
        )
    except SQLAlchemyError:
        logger.exception("workflow_version_contract_store_unavailable", workflow_id=workflow_id)
        return _project_to_host_envelope(
            ApiResponse(success=False, error="workflow store unavailable", metadata={"code": "WORKFLOW_STORE_UNAVAILABLE"}), 503
        )
    return JSONResponse(status_code=200, content={"code": 200, "message": "success", "data": contract.model_dump(mode="json")})


def _remove_workflow(registry: WorkflowRegistry, workflow_id: str, *, session: DBSession) -> _DeleteResult:
    """DB existence governs deletion, including when the process cache is empty."""
    with _workflow_lock(session, workflow_id):
        existed = _delete_current_definition(session, workflow_id)
        registry.delete_workflow(workflow_id)
        if not existed:
            return _DeleteResult(False, False)
        return _remove_definition_mirror(workflow_id, existed=existed)


@router.delete(
    "/workflows/{workflow_id}",
    response_model=HostApiResponse[None],
    responses={
        404: {
            "model": HostApiResponse[None],
            "description": "Unknown workflow_id: envelope with code=404, data=null",
        },
    },
)
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["workflows_delete"][0])
async def delete_workflow_endpoint(
    workflow_id: str,
    request: Request,
    registry: WorkflowRegistry = Depends(get_registry),
    db: DBSession = Depends(get_db_session),
    _user: User = Depends(get_current_user),
) -> JSONResponse:
    """Delete a workflow from registry, disk and DB; 404 if unknown (spec-18)."""
    logger.info("api_workflow_delete_requested", workflow_id=workflow_id)
    try:
        removed = await run_in_threadpool(_remove_workflow, registry, workflow_id, session=db)
    except _ReferencedWorkflowError as exc:
        return _project_to_host_envelope(
            ApiResponse(
                success=False,
                error="workflow is referenced",
                metadata={"referenced_by": [item.model_dump() for item in exc.referenced_by]},
            ),
            409,
        )
    except Exception as exc:
        logger.exception("api_delete_workflow_persist_failed", workflow_id=workflow_id)
        return _project_to_host_envelope(ApiResponse(success=False, error=_redacted_summary(str(exc))), 500)
    if not removed.existed:
        logger.warning("api_workflow_not_found_for_delete", workflow_id=workflow_id)
        return _project_to_host_envelope(
            ApiResponse(success=False, error=_redacted_summary(f"workflow not found: {workflow_id}")),
            404,
        )
    metadata = {}
    if removed.mirror_warning:
        metadata["warnings"] = [{"code": removed.mirror_warning, "workflow_id": workflow_id}]
    return _project_to_host_envelope(ApiResponse(success=True, data=None, metadata=metadata), 200)


async def get_node_debug_session_factory() -> Callable[[], DBSession]:
    """Supply fresh owned sessions without touching global startup or provider catalogs."""
    return _db_session_factory()


async def get_node_debug_deps(request: Request) -> NodeDeps:
    """Read the existing host capabilities; never inherit persistence or SSE sinks."""
    registry = getattr(request.app.state, "workflow_registry", None)
    if registry is None:
        raise HTTPException(503, "workflow debug capabilities unavailable")
    deps = registry._deps
    return NodeDeps(
        chat_model_factory=deps.chat_model_factory,
        tool_resolver=deps.tool_resolver,
        callbacks=list(deps.callbacks) if deps.callbacks is not None else None,
        neo4j=deps.neo4j,
        workflow_runner=None,
        recorder=None,
        event_sink=None,
    )


async def get_node_debug_workers(request: Request) -> NodeDebugWorkers:
    """Keep live tasks on the hosting app; no results, lookup API or task history."""
    workers = getattr(request.app.state, "node_debug_workers", None)
    if workers is None:
        workers = NodeDebugWorkers()
        request.app.state.node_debug_workers = workers
    return workers


async def _read_debug_body(request: Request, *, max_bytes: int) -> bytes:
    """Count actual streamed bytes, stopping before decoding an oversized document."""
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > max_bytes:
            raise HTTPException(413, "workflow debug request exceeds byte limit")
        body.extend(chunk)
    return bytes(body)


def _node_debug_limits() -> DebugLimits:
    return DebugLimits(
        timeout_seconds=settings.WORKFLOW_NODE_DEBUG_MAX_TIMEOUT_SECONDS,
        request_bytes=settings.WORKFLOW_NODE_DEBUG_MAX_REQUEST_BYTES,
        process_nodes=settings.WORKFLOW_NODE_DEBUG_MAX_PROCESS_NODES,
        process_bytes=settings.WORKFLOW_NODE_DEBUG_MAX_PROCESS_BYTES,
        result_bytes=settings.WORKFLOW_NODE_DEBUG_MAX_RESULT_BYTES,
    )


def _debug_rejection(report: ValidationReport, definition: dsl.WorkflowDefinition | None = None) -> JSONResponse:
    """Allow only declared DTO paths and safe DSL locators, with fixed messages."""
    issues = []
    allowed = {
        "bindings",
        "context",
        "definition_hash",
        "path",
        "value",
        "iteration_index",
        "iteration_item",
        "history",
        "role",
        "content",
    }
    for issue in report.to_http_422():
        parts = issue["field"].split("/")
        if parts[0] == "definition":
            field = "definition/" + _safe_issue_locator("/".join(parts[1:]), definition)
        else:
            safe = []
            for part in parts:
                if part not in allowed and not (part.isdecimal() and safe and safe[-1] in {"bindings", "history"}):
                    break
                safe.append(part)
            field = "/".join(safe) or "document"
        issues.append(
            {"field": field, "code": issue["code"], "message": f"workflow debug validation failed: {issue['code']}"}
        )
    return _project_to_host_envelope(
        ApiResponse(success=False, error="workflow debug validation failed", metadata={"issues": issues}), 422
    )


def _assemble_debug_request(
    session_factory: Callable[[], DBSession],
    body: DebugPrepareRequest,
    *,
    workflow_id: str,
    node_key: str,
    limits: DebugLimits,
    created_by: str,
) -> tuple[PreparedNodeDebug | None, NodeDebugExecution | None, ValidationReport]:
    """Own the complete fact transaction in one worker and release before execution."""
    with session_factory() as db:
        prepared, report = _assemble_node_debug(
            db,
            body.definition,
            workflow_id=workflow_id,
            node_key=node_key,
            allow_pin=not isinstance(body, DebugExecuteRequest),
            limits=limits,
            max_nesting_depth=settings.WORKFLOW_SUBWORKFLOW_MAX_DEPTH,
        )
        if prepared is None or not report.ok or not isinstance(body, DebugExecuteRequest):
            return prepared, None, report
        execution, report = _prepare_node_debug_execution(
            prepared, body, secrets_env=os.environ, created_by=created_by
        )
        if execution is not None and report.ok and prepared.target.node.type == "react":
            node = prepared.target.node
            index = next(i for i, item in enumerate(prepared.target.definition.nodes) if item.key == node.key)
            report.issues.extend(
                _resolved_tool_facts(
                    db,
                    execution.state["_debug_resolved_inputs"].get("tools"),
                    node.config.get("mcp_servers", []),
                    path=("definition", "nodes", str(index)),
                )
            )
        if execution is not None and report.ok and prepared.target.node.type == "http":
            node = prepared.target.node
            if not HTTPConfig.model_validate(node.config).mock_enabled:
                try:
                    validate_http_url(
                        execution.state["_debug_resolved_inputs"]["url"],
                        allow_private_networks=prepared.target.definition.features.allow_private_networks,
                    )
                except WorkflowValidationError:
                    index = next(i for i, item in enumerate(prepared.target.definition.nodes) if item.key == node.key)
                    report.issues.append(
                        ValidationIssue(
                            code="NODE_POLICY_INVALID",
                            message="invalid HTTP URL policy",
                            path=("definition", "nodes", str(index), "inputs", "url"),
                        )
                    )
        return prepared, execution, report


async def _node_debug_request(
    request: Request,
    workflow_id: str,
    node_key: str,
    user: User,
    session_factory: Callable[[], DBSession],
    *,
    execute: bool,
    deps: NodeDeps | None = None,
    workers: NodeDebugWorkers | None = None,
) -> JSONResponse:
    limits = _node_debug_limits()
    try:
        raw = await _read_debug_body(request, max_bytes=limits.request_bytes)
    except HTTPException as exc:
        return _project_to_host_envelope(
            ApiResponse(success=False, error="workflow debug request exceeds byte limit"), exc.status_code
        )
    try:
        model = DebugExecuteRequest if execute else DebugPrepareRequest
        body = model.model_validate_json(raw)
    except ValidationError as exc:
        report = ValidationReport(
            issues=[
                ValidationIssue(
                    code="DSL_SHAPE_INVALID", message="invalid debug request", path=tuple(str(x) for x in item["loc"])
                )
                for item in exc.errors(include_input=False, include_context=False)
            ]
        )
        return _debug_rejection(report)
    try:
        prepared, execution, report = await run_in_threadpool(
            _assemble_debug_request,
            session_factory,
            body,
            workflow_id=workflow_id,
            node_key=node_key,
            limits=limits,
            created_by=user.username or str(user.id),
        )
    except WorkflowNotFoundError:
        return _project_to_host_envelope(ApiResponse(success=False, error="workflow or debug node not found"), 404)
    except Exception:  # noqa: BLE001 — all fact/assembly failures precede execution
        logger.exception("workflow_node_debug_preparation_failed")
        return _project_to_host_envelope(
            ApiResponse(success=False, error="workflow debug preparation unavailable"), 503
        )
    if not report.ok:
        return _debug_rejection(report, body.definition)
    try:
        if execute:
            if execution is None or deps is None or workers is None:
                raise RuntimeError("debug execution dependencies missing")
            task = workers.submit(
                partial(
                    _execute_node_debug,
                    execution,
                    deps=deps,
                    max_nesting_depth=settings.WORKFLOW_SUBWORKFLOW_MAX_DEPTH,
                )
            )
            result = await workers.wait(task)
        else:
            if prepared is None:
                raise RuntimeError("debug preparation result missing")
            result = _debug_prepare_response(prepared, report)
        # Serialize the complete DTO: its codec preserves FieldDef absence/null.
        return JSONResponse({"code": 200, "message": "success", "data": result.model_dump(mode="json")})
    except Exception:  # noqa: BLE001 — terminal protocol failure must remain a safe 500
        logger.exception("workflow_node_debug_response_failed")
        return _project_to_host_envelope(ApiResponse(success=False, error="workflow debug response unavailable"), 500)


@router.post("/workflows/{workflow_id}/nodes/{node_key}/debug/prepare")
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["workflows_node_debug_prepare"][0])
async def prepare_node_debug(
    request: Request,
    workflow_id: str,
    node_key: str,
    user: User = Depends(get_current_user),
    session_factory: Callable[[], DBSession] = Depends(get_node_debug_session_factory),
) -> JSONResponse:
    """Prepare an isolated temporary draft without starting any node or recorder."""
    return await _node_debug_request(request, workflow_id, node_key, user, session_factory, execute=False)


@router.post("/workflows/{workflow_id}/nodes/{node_key}/debug")
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["workflows_node_debug"][0])
async def execute_node_debug(
    request: Request,
    workflow_id: str,
    node_key: str,
    user: User = Depends(get_current_user),
    session_factory: Callable[[], DBSession] = Depends(get_node_debug_session_factory),
    deps: NodeDeps = Depends(get_node_debug_deps),
    workers: NodeDebugWorkers = Depends(get_node_debug_workers),
) -> JSONResponse:
    """Run exactly one prevalidated node and deliver its temporary terminal result."""
    return await _node_debug_request(
        request, workflow_id, node_key, user, session_factory, execute=True, deps=deps, workers=workers
    )


def _snippet_limits() -> SnippetLimits:
    return SnippetLimits(
        request_bytes=settings.WORKFLOW_SNIPPET_MAX_REQUEST_BYTES,
        response_bytes=settings.WORKFLOW_SNIPPET_MAX_RESPONSE_BYTES,
        nodes=settings.WORKFLOW_SNIPPET_MAX_NODES,
        graph_nodes=settings.WORKFLOW_SNIPPET_MAX_GRAPH_NODES,
        graph_edges=settings.WORKFLOW_SNIPPET_MAX_GRAPH_EDGES,
        json_depth=settings.WORKFLOW_SNIPPET_MAX_JSON_DEPTH,
    )


def _decode_snippet_request(body: bytes, *, limits: SnippetLimits) -> JsonObject:
    """Reject original JSON ambiguity and capacity before any model/graph work."""

    def reject(code: str, field: str, status: int = 422) -> None:
        raise HTTPException(status, [{"code": code, "field": field}])

    if len(body) > limits.request_bytes:
        reject("SNIPPET_LIMIT_EXCEEDED", "request_bytes", 413)
    try:
        text_body = body.decode("utf-8", errors="strict")
        depth, quoted, escaped = 0, False, False
        for character in text_body:
            if quoted:
                if escaped:
                    escaped = False
                elif character == "\\":
                    escaped = True
                elif character == '"':
                    quoted = False
            elif character == '"':
                quoted = True
            elif character in "[{":
                depth += 1
                if depth > limits.json_depth:
                    reject("SNIPPET_LIMIT_EXCEEDED", "json_depth", 413)
            elif character in "]}":
                depth -= 1

        def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
            result: dict[str, Any] = {}
            for key, value in items:
                if key in result:
                    raise ValueError("duplicate JSON key")
                result[key] = value
            return result

        def nonfinite(_value: str) -> Any:
            raise ValueError("nonfinite JSON number")

        result = json.loads(text_body, object_pairs_hook=pairs, parse_constant=nonfinite)
        if not isinstance(result, dict):
            raise ValueError("JSON object required")
        pending: list[Any] = [result]
        while pending:
            item = pending.pop()
            if isinstance(item, str):
                item.encode("utf-8", errors="strict")
            elif isinstance(item, float) and not math.isfinite(item):
                raise ValueError("nonfinite JSON number")
            elif isinstance(item, dict):
                pending.extend(item.keys())
                pending.extend(item.values())
            elif isinstance(item, list):
                pending.extend(item)
    except (ValueError, UnicodeError, RecursionError):
        reject("DSL_SHAPE_INVALID", "document")
        raise AssertionError("unreachable")
    for origin in ("definition", "snippet"):
        graph = result.get(origin)
        if not isinstance(graph, dict):
            continue
        for name, maximum in (
            ("nodes", limits.nodes if origin == "snippet" else limits.graph_nodes),
            ("edges", limits.graph_edges),
        ):
            values = graph.get(name)
            if isinstance(values, list) and len(values) > maximum:
                reject("SNIPPET_LIMIT_EXCEEDED", origin + "/" + name, 413)
    return cast(JsonObject, result)


def _snippet_http_response(status: int, data: Any, *, limits: SnippetLimits) -> JSONResponse:
    content = {"code": status, "message": "success" if status == 200 else "snippet request rejected", "data": data}
    response = JSONResponse(status_code=status, content=content)
    if status in {500, 503} or len(response.body) <= limits.response_bytes:
        return response
    return JSONResponse(
        status_code=413,
        content={
            "code": 413,
            "message": "snippet limit exceeded",
            "data": {
                "metadata": {
                    "issues": [
                        {
                            "code": "SNIPPET_LIMIT_EXCEEDED",
                            "field": "response_bytes",
                            "message": "snippet limit exceeded",
                        }
                    ]
                }
            },
        },
    )


def _snippet_http_rejection(exc: HTTPException, *, limits: SnippetLimits) -> JSONResponse:
    issues = []
    if isinstance(exc.detail, list):
        for item in exc.detail:
            if not isinstance(item, dict):
                continue
            code = item.get("code", "DSL_SHAPE_INVALID")
            if code not in ISSUE_CODES:
                code = "DSL_SHAPE_INVALID"
            raw_field = str(item.get("field", "document"))
            prefix, separator, field = raw_field.partition("/")
            if prefix in {"definition", "snippet"}:
                field = prefix + ("/" + _snippet_safe_issue_locator(field) if separator else "")
            elif prefix in {"bindings", "node_keys", "request_bytes", "response_bytes", "json_depth"}:
                field = prefix
                if separator and prefix == "bindings":
                    index, _, side = raw_field[len(prefix) + 1 :].partition("/")
                    if index.isdecimal():
                        field += "/" + index
                        if side in {"source", "target"}:
                            field += "/" + side
            else:
                field = _snippet_safe_issue_locator(raw_field)
            issues.append({"code": code, "field": field, "message": f"snippet validation failed: {code}"})
    return _snippet_http_response(exc.status_code, {"metadata": {"issues": issues}} if issues else None, limits=limits)


def _snippet_request_issue(exc: ValidationError, *, prepare: bool) -> HTTPException:
    issues = []
    for error in exc.errors(include_input=False, include_context=False, include_url=False):
        loc = error["loc"]
        code = "DSL_SHAPE_INVALID"
        if not prepare and (not loc or loc[0] == "node_keys"):
            code = "SNIPPET_SELECTION_INVALID"
        if prepare and loc and loc[0] == "bindings":
            code = "SNIPPET_BINDING_INVALID"
        issues.append(
            {
                "code": code,
                "field": str(loc[0])
                if loc and loc[0] in {"definition", "snippet", "node_keys", "bindings"}
                else "document",
            }
        )
    return HTTPException(422, issues)


async def _snippet_http_request(request: Request, workflow_id: str, db: DBSession, *, prepare: bool) -> JSONResponse:
    limits = _snippet_limits()
    try:
        chunks = bytearray()
        async for chunk in request.stream():
            if len(chunks) + len(chunk) > limits.request_bytes:
                raise HTTPException(413, [{"code": "SNIPPET_LIMIT_EXCEEDED", "field": "request_bytes"}])
            chunks.extend(chunk)
        raw = _decode_snippet_request(bytes(chunks), limits=limits)
        try:
            selection = (
                SnippetPrepareRequest.model_validate(raw) if prepare else SnippetExportRequest.model_validate(raw)
            )
        except ValidationError as exc:
            raise _snippet_request_issue(exc, prepare=prepare) from None
        if selection.definition.get("workflow_id") != workflow_id:
            raise HTTPException(422, [{"code": "SNIPPET_DEFINITION_MISMATCH", "field": "definition/workflow_id"}])
        try:
            _validate_workflow_id(workflow_id)
        except ValueError:
            raise HTTPException(
                422, [{"code": "SNIPPET_DEFINITION_MISMATCH", "field": "definition/workflow_id"}]
            ) from None
        if isinstance(selection, SnippetPrepareRequest):
            result = await run_in_threadpool(
                prepare_workflow_snippet,
                db,
                selection,
                limits=limits,
                max_nesting_depth=settings.WORKFLOW_SUBWORKFLOW_MAX_DEPTH,
            )
        else:
            result = await run_in_threadpool(
                export_workflow_snippet,
                db,
                selection,
                limits=limits,
                max_nesting_depth=settings.WORKFLOW_SUBWORKFLOW_MAX_DEPTH,
            )
        return _snippet_http_response(200, _snippet_wire(result), limits=limits)
    except HTTPException as exc:
        return _snippet_http_rejection(exc, limits=limits)
    except Exception:
        logger.exception("workflow_snippet_request_failed")
        return _snippet_http_response(500, None, limits=limits)


@router.post("/workflows/{workflow_id}/snippet", dependencies=[Depends(_snippet_require_bearer)])
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["workflows_snippet_export"][0])
async def export_snippet(
    request: Request,
    workflow_id: str,
    user: User = Depends(get_current_user),
    db: DBSession = Depends(get_db_session),
) -> JSONResponse:
    """Export an authenticated user's selected temporary draft without side effects."""
    return await _snippet_http_request(request, workflow_id, db, prepare=False)


@router.post("/workflows/{workflow_id}/snippet/prepare", dependencies=[Depends(_snippet_require_bearer)])
@limiter.limit(settings.RATE_LIMIT_ENDPOINTS["workflows_snippet_prepare"][0])
async def prepare_snippet(
    request: Request,
    workflow_id: str,
    user: User = Depends(get_current_user),
    db: DBSession = Depends(get_db_session),
) -> JSONResponse:
    """Prepare a portable patch; actual application remains a local edit."""
    return await _snippet_http_request(request, workflow_id, db, prepare=True)
