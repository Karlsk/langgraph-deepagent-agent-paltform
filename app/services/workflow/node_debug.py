"""Read-only snapshot and capability preparation for temporary node debug.

The request session owns the fact transaction. This module never commits it,
constructs capabilities, or publishes definitions to the process registry.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import os
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from copy import deepcopy
from typing import Any, cast

from pydantic import BaseModel, JsonValue, ValidationError
from sqlalchemy import func, text
from sqlmodel import Session, select

from app.core.workflow_tracing import _workflow_trace
from app.core.langgraph.builtin_tool_names import BUILTIN_TOOL_NAMES
from app.core.mcp_client import MCPServerSpec, build_connection
from app.models.agent_assets import McpServerConfig
from app.models.provider import ModelConfig, Provider
from app.models.workflow_definition import WorkflowDefinitionAsset, WorkflowVersionAsset
from app.schemas.workflow_debug import (
    DebugLimits,
    DebugExecuteRequest,
    DebugResult,
    DebugProcessSnapshot,
    DebugPrepareResponse,
    DebugRequirement,
    DebugWarning,
    _DebugLoopContext,
)
from app.services.workflow.debug_projection import _project_debug_payload
from app.services.workflow.memory_run_recorder import MemoryRunRecorder
from app.services.provider_facts import validate_reference_in_session as _validate_reference_in_session
from app.services.workflow.node_admission import (
    _enforce_python_node_policy,
    _provider_facts_report,
    _safe_issue_locator,
    _safe_shape_locator,
    _validate_http_node_url,
)
from app.workflow.dsl import Node, WorkflowDefinition
from app.workflow.graph_builder import _initial_system, _resolved_secrets
from app.workflow.ports import NodeDeps, RunContext
from app.workflow.single_node import _execute_single_node
from app.workflow.outputs_contract import _state_var_default
from app.workflow.var_pool import VarPool
from app.workflow.node_configs import OutputConfig
from app.workflow.loop_config import LoopConfig
from app.workflow.models import ConfigError, InvalidRefError, WorkflowNotFoundError, WorkflowValidationError
from app.workflow.nodes.http_node import HTTPConfig, _normalize_request
from app.workflow.nodes.llm_node import LLMConfig, MESSAGE_TYPES, build_chat_messages, resolve_api_key
from app.workflow.nodes.python_node import PythonConfig
from app.workflow.nodes.react_node import ReactConfig
from app.workflow.store import _load_version_definition, _validate_workflow_id
from app.workflow.value_resolver import extract_ref_paths, resolve_value
from app.workflow.validation import (
    Severity,
    ValidationContext,
    ValidationIssue,
    ValidationReport,
    WorkflowMeta,
    _analyze_debug_target,
    _DebugTarget,
    _debug_definition_issues,
    _debug_related_node_keys,
    _subworkflow_config,
    _validate_debug_values,
)

_CONFIG_MODELS: dict[str, type[BaseModel]] = {
    "python": PythonConfig,
    "http": HTTPConfig,
    "llm": LLMConfig,
    "react": ReactConfig,
    "loop": LoopConfig,
    "output": OutputConfig,
}


@dataclass(frozen=True)
class PreparedNodeDebug:
    """Detached request facts; no session, clients, cache or registry references."""

    target: _DebugTarget
    selected: dict[tuple[str, int], WorkflowDefinition]
    definition_hash: str
    limits: DebugLimits


@contextmanager
def _debug_fact_reader(caller: Session) -> Iterator[Session]:
    """Borrow the caller transaction with an isolated, non-flushing identity map.

    Connection binding and rollback_only leave its transaction/connection owned
    by the caller even when this local reader closes after an error.
    """
    with caller.no_autoflush:
        with Session(bind=caller.connection(), autoflush=False, join_transaction_mode="rollback_only") as reader:
            yield reader


def validate_reference_in_session(session: Session, reference: str) -> tuple[Provider, ModelConfig]:
    """Read formal provider facts without accepting caller-local pending rows."""
    with _debug_fact_reader(session) as reader:
        return _validate_reference_in_session(reader, reference)


def _debug_definition_hash(definition: WorkflowDefinition) -> str:
    """Hash the frozen DSL dump only after actual JSON/copy representability checks."""
    if _debug_definition_issues(definition):
        raise ValueError("debug definition is not finite representable JSON")
    body = json.dumps(
        definition.model_dump(mode="json"), ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def _located_issue(code: str, path: tuple[str, ...]) -> ValidationIssue:
    return ValidationIssue(code=code, path=path, message=f"workflow validation failed: {code}")


def _load_debug_context(
    session: Session,
    definition: WorkflowDefinition,
    *,
    node_key: str,
    allow_pin: bool,
    max_nesting_depth: int,
) -> tuple[ValidationContext, set[tuple[str, int]]]:
    """Load only source declarations and the selected call's immutable closure."""
    ctx = ValidationContext(max_nesting_depth=max_nesting_depth)
    _, needed = _debug_related_node_keys(definition, node_key=node_key)
    pending = [
        (node, node.key == node_key, True)
        for node in definition.nodes
        if node.key in needed and node.type == "subworkflow"
    ]
    loaded: set[tuple[str, int]] = set()
    executed: set[tuple[str, int]] = set()
    while pending:
        node, actual, direct = pending.pop()
        if not actual:
            identity = {key: node.config[key] for key in ("workflow_id", "version") if key in node.config}
            identity["inputs_mapping"] = {}
            node = node.model_copy(update={"config": identity})
        config = _subworkflow_config(node)
        if config is None:
            continue
        child_id = config.workflow_id
        if child_id not in ctx.known_workflows:
            # Scalar projection deliberately avoids ORM selectin relationships.
            row = session.exec(
                select(
                    WorkflowDefinitionAsset.workflow_id, WorkflowDefinitionAsset.kind, WorkflowDefinitionAsset.status
                ).where(WorkflowDefinitionAsset.workflow_id == child_id)
            ).one_or_none()
            if row is None:
                continue
            latest = session.exec(
                select(func.max(WorkflowVersionAsset.version)).where(WorkflowVersionAsset.workflow_id == child_id)
            ).one()
            ctx.known_workflows[child_id] = WorkflowMeta(
                workflow_id=child_id, kind=row[1], status=row[2], versions=[latest] if latest else []
            )
        version = config.version
        if version is None and direct and allow_pin:
            version = max(ctx.known_workflows[child_id].versions, default=None)
        if version is None:
            continue
        identity_key = (child_id, version)
        if identity_key not in loaded:
            loaded.add(identity_key)
            try:
                child = _load_version_definition(session, child_id, version)
            except ValueError:
                continue
            ctx.workflow_versions.setdefault(child_id, {})[version] = child
        child = ctx.workflow_versions.get(child_id, {}).get(version)
        if child is None or not actual or identity_key in executed:
            continue
        executed.add(identity_key)
        pending.extend((node, True, False) for node in child.nodes if node.type == "subworkflow")
    return ctx, executed


def _configured_mcp_facts(session: Session, servers: set[str], path: tuple[str, ...]) -> list[ValidationIssue]:
    """Read only specifically required enabled transport configurations."""
    with _debug_fact_reader(session) as reader:
        for name in sorted(servers):
            row = reader.exec(select(McpServerConfig).where(McpServerConfig.name == name)).one_or_none()
            if row is None or not row.enabled:
                return [_located_issue("NODE_POLICY_INVALID", (*path, "config", "mcp_servers"))]
            spec = MCPServerSpec(
                name=row.name,
                transport=row.transport,
                command=row.command,
                args=list(row.args),
                env=dict(row.env),
                url=row.url,
                headers=dict(row.headers),
            )
            if build_connection(spec) is None:
                return [_located_issue("NODE_POLICY_INVALID", (*path, "config", "mcp_servers"))]
    return []


def _resolved_tool_facts(
    session: Session, tool_names: Any, mcp_server_names: list[str], *, path: tuple[str, ...]
) -> list[ValidationIssue]:
    """Check literal resolved names without evaluating their contents again.

    Task 5 consumes the pure Task 4 preparse result inside its execute fact
    transaction, before releasing Session and starting the worker. Advertised
    remote MCP names/reachability remain runtime facts, not configuration facts.
    """
    servers = set(mcp_server_names)
    if tool_names is not None and not isinstance(tool_names, list):
        return [_located_issue("NODE_POLICY_INVALID", (*path, "inputs", "tools"))]
    for index, name in enumerate(tool_names or []):
        if not isinstance(name, str) or not name:
            return [_located_issue("NODE_POLICY_INVALID", (*path, "inputs", "tools", str(index)))]
        if name in BUILTIN_TOOL_NAMES:
            continue
        server, separator, tool_name = name.partition("__")
        if not separator or not server or not tool_name:
            return [_located_issue("NODE_POLICY_INVALID", (*path, "inputs", "tools", str(index)))]
        if _configured_mcp_facts(session, {server}, path):
            return [_located_issue("NODE_POLICY_INVALID", (*path, "inputs", "tools", str(index)))]
    if not tool_names and not servers:
        return [_located_issue("NODE_POLICY_INVALID", (*path, "inputs", "tools"))]
    return _configured_mcp_facts(session, servers, path)


def _tool_facts(session: Session, node: Node, cfg: ReactConfig, path: tuple[str, ...]) -> list[ValidationIssue]:
    """Separate original expressions from literal admission; no tools are built."""
    names = node.inputs.get("tools")
    if isinstance(names, list) and names:
        for index, name in enumerate(names):
            try:
                dynamic = bool(extract_ref_paths(name))
            except InvalidRefError:
                return [_located_issue("REF_INVALID", (*path, "inputs", "tools", str(index)))]
            if not dynamic:
                issues = _resolved_tool_facts(session, [name], [], path=path)
                if issues:
                    return [_located_issue(issues[0].code, (*path, "inputs", "tools", str(index)))]
        return _configured_mcp_facts(session, set(cfg.mcp_servers), path)
    try:
        dynamic = bool(extract_ref_paths(names))
    except InvalidRefError:
        return [_located_issue("REF_INVALID", (*path, "inputs", "tools"))]
    if dynamic:
        # Only configured servers are knowable before input bindings exist.
        return _configured_mcp_facts(session, set(cfg.mcp_servers), path)
    return _resolved_tool_facts(session, names, cfg.mcp_servers, path=path)


def _secret_facts(definition: WorkflowDefinition, names: set[str], path: tuple[str, ...]) -> list[ValidationIssue]:
    """Reuse formal secret source resolution, discard values immediately."""
    issues = []
    for name in sorted(names):
        selected = definition.model_copy(update={"secrets": {name: definition.secrets[name]}})
        try:
            _resolved_secrets(selected, os.environ)
        except ConfigError:
            issues.append(_located_issue("NODE_POLICY_INVALID", (*path, "secrets", "*")))
    return issues


def _node_facts(
    session: Session, definition: WorkflowDefinition, node: Node, path: tuple[str, ...]
) -> list[ValidationIssue]:
    """Formal config models and shared policies, without node/client construction."""
    if node.type == "subworkflow":
        return []  # The engine target/nesting adapter owns this formal model.
    model = _CONFIG_MODELS.get(node.type)
    if model is None:
        return [_located_issue("NODE_POLICY_INVALID", (*path, "type"))]
    try:
        if node.type == "python":
            _enforce_python_node_policy(node)
        elif node.type == "http":
            _validate_http_node_url(node, allow_private_networks=definition.features.allow_private_networks)
        cfg = model.model_validate(node.config)
    except ValidationError as exc:
        issues = []
        for error in exc.errors(include_input=False, include_context=False, include_url=False):
            loc = error["loc"][:-1] if error["type"] == "extra_forbidden" else error["loc"]
            safe = _safe_shape_locator(loc)
            issues.append(
                _located_issue(
                    "NODE_POLICY_INVALID", (*path, "config", *safe.split("/")) if safe else (*path, "config")
                )
            )
        return issues
    except (ValueError, WorkflowValidationError):
        field = ("inputs", "url") if node.type == "http" else ("config", "entry" if "entry" in node.config else "code")
        return [_located_issue("NODE_POLICY_INVALID", (*path, *field))]
    if not isinstance(cfg, (LLMConfig, ReactConfig)):
        return []
    if not cfg.model_name:
        return [_located_issue("NODE_POLICY_INVALID", (*path, "config", "model_name"))]
    messages = node.inputs.get("messages")
    if isinstance(messages, list):
        for index, item in enumerate(messages):
            role = item.get("role") if isinstance(item, dict) else None
            if isinstance(role, str) and role not in MESSAGE_TYPES:
                return [_located_issue("NODE_POLICY_INVALID", (*path, "inputs", "messages", str(index)))]
    if "messages" not in node.inputs and "user_prompt" not in node.inputs:
        return [_located_issue("NODE_POLICY_INVALID", (*path, "inputs", "user_prompt"))]
    if cfg.provider_ref:
        facts = _provider_facts_report(
            session,
            definition.model_copy(update={"nodes": [node]}),
            lock=False,
            validator=validate_reference_in_session,
        )
        if not facts.ok:
            return [_located_issue(issue.code, (*path, "config", "provider_ref")) for issue in facts.issues]
    else:
        try:
            resolve_api_key(cfg, key=node.key)
        except ConfigError:
            return [_located_issue("NODE_POLICY_INVALID", (*path, "config", "api_key_env"))]
    return _tool_facts(session, node, cfg, path) if isinstance(cfg, ReactConfig) else []


def _assemble_node_debug(
    session: Session,
    definition: WorkflowDefinition,
    *,
    workflow_id: str,
    node_key: str,
    allow_pin: bool,
    limits: DebugLimits,
    max_nesting_depth: int,
) -> tuple[PreparedNodeDebug | None, ValidationReport]:
    """Read one consistent snapshot and detach only relevant facts; never flush."""
    try:
        _validate_workflow_id(workflow_id)
        if definition.workflow_id != workflow_id or type(definition.version) is not int or definition.version < 1:
            raise ValueError("invalid draft identity")
    except ValueError:
        return None, ValidationReport(
            issues=[_located_issue("DEBUG_DEFINITION_MISMATCH", ("definition", "workflow_id"))]
        )
    try:
        if type(definition.features.timeout) is not int:
            raise ValueError("invalid timeout")
        effective_limits = DebugLimits.model_validate(
            {**limits.model_dump(), "timeout_seconds": min(limits.timeout_seconds, definition.features.timeout)}
        )
    except ValueError:
        return None, ValidationReport(
            issues=[_located_issue("NODE_POLICY_INVALID", ("definition", "features", "timeout"))]
        )
    preflight = _debug_definition_issues(definition)
    if preflight:
        return None, ValidationReport(issues=preflight)
    with session.no_autoflush:
        if session.get_bind().dialect.name == "postgresql":
            session.connection().execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY"))
        with _debug_fact_reader(session) as reader:
            current = reader.exec(
                select(WorkflowDefinitionAsset.workflow_id).where(WorkflowDefinitionAsset.workflow_id == workflow_id)
            ).one_or_none()
            if current is None:
                raise WorkflowNotFoundError("workflow not found")
            if not any(node.key == node_key for node in definition.nodes):
                raise WorkflowNotFoundError("debug node not found")
            try:
                _load_version_definition(reader, workflow_id, definition.version)
            except ValueError:
                return None, ValidationReport(
                    issues=[_located_issue("DEBUG_DEFINITION_MISMATCH", ("definition", "version"))]
                )
            isolated = definition.model_copy(deep=True)
            index = next(i for i, node in enumerate(isolated.nodes) if node.key == node_key)
            if isolated.nodes[index].type not in {"python", "http", "llm", "react", "subworkflow", "output"}:
                _, report = _analyze_debug_target(
                    isolated,
                    node_key=node_key,
                    ctx=ValidationContext(max_nesting_depth=max_nesting_depth),
                    allow_pin=allow_pin,
                )
                return None, report
            issues = _node_facts(reader, isolated, isolated.nodes[index], ("definition", "nodes", str(index)))
            if issues:
                return None, ValidationReport(issues=issues)
            ctx, executed = _load_debug_context(
                reader, isolated, node_key=node_key, allow_pin=allow_pin, max_nesting_depth=max_nesting_depth
            )
            for child_id, version in sorted(executed):
                child = ctx.workflow_versions[child_id][version]
                issues.extend(
                    _secret_facts(child, set(child.secrets), ("definition", "nodes", str(index), "config", "version"))
                )
                # Private snapshot copies may enforce sandbox policy; DB remains immutable.
                for child_index, node in enumerate(child.nodes):
                    path = (
                        "definition",
                        "nodes",
                        str(index),
                        "config",
                        "version",
                        child_id,
                        str(version),
                        "nodes",
                        str(child_index),
                    )
                    issues.extend(_node_facts(reader, child, node, path))
            if issues:
                return None, ValidationReport(issues=issues)
            target, report = _analyze_debug_target(isolated, node_key=node_key, ctx=ctx, allow_pin=allow_pin)
            if target is None:
                return None, report
            issues = _secret_facts(
                target.definition,
                {item.path[1] for item in target.requirements if item.source == "host"},
                ("definition",),
            )
            if issues:
                return None, ValidationReport(issues=[*report.issues, *issues])
            selected = {
                (child_id, version): child.model_copy(deep=True)
                for child_id, versions in ctx.workflow_versions.items()
                for version, child in versions.items()
            }
            return PreparedNodeDebug(
                target, selected, _debug_definition_hash(target.definition), effective_limits
            ), report


def _debug_prepare_response(prepared: PreparedNodeDebug, report: ValidationReport) -> DebugPrepareResponse:
    """Map engine descriptions to the full DTO wire codec, retaining absence/null."""
    target = prepared.target
    warnings = []
    for issue in report.by_severity(Severity.warning):
        raw_path = issue.path or ("definition",)
        path = raw_path[1:] if raw_path[0] == "definition" else raw_path
        locator = _safe_issue_locator("/".join(path), target.definition)
        warnings.append(
            DebugWarning(
                code=issue.code, field=f"definition/{locator}", message=f"workflow validation warning: {issue.code}"
            )
        )
    return DebugPrepareResponse(
        definition=target.definition.model_copy(deep=True),
        definition_hash=prepared.definition_hash,
        base_version=target.definition.version,
        node_key=target.node.key,
        node_type=target.node.type,
        requirements=[
            DebugRequirement.model_validate(
                {
                    **asdict(item),
                    "path": list(item.path),
                    "binding_path": list(item.binding_path) if item.binding_path is not None else None,
                    "uses": [list(use) for use in item.uses],
                }
            )
            for item in target.requirements
        ],
        loop_context=_DebugLoopContext.model_validate(asdict(target.loop_context)) if target.loop_context else None,
        warnings=warnings,
        limits=prepared.limits.model_copy(deep=True),
    )


@dataclass(frozen=True)
class NodeDebugExecution:
    """Detached, prevalidated invocation; contains no DB session or live capability."""

    prepared: PreparedNodeDebug
    state: dict[str, Any]
    run_ctx: RunContext


def _prepare_node_debug_execution(
    prepared: PreparedNodeDebug,
    request: DebugExecuteRequest,
    *,
    secrets_env: Mapping[str, str],
    created_by: str,
) -> tuple[NodeDebugExecution | None, ValidationReport]:
    """Resolve real expressions with real preallocated identities before any run starts."""
    target = prepared.target
    try:
        if (
            request.definition_hash != prepared.definition_hash
            or _debug_definition_hash(request.definition) != prepared.definition_hash
            or _debug_definition_hash(target.definition) != prepared.definition_hash
        ):
            raise ValueError("draft changed")
    except ValueError:
        return None, ValidationReport(issues=[_located_issue("DEBUG_DEFINITION_MISMATCH", ("definition_hash",))])
    state, report = _validate_debug_values(
        target, [(tuple(b.path), b.value) for b in request.bindings], request.context.model_dump(exclude_unset=True)
    )
    if not report.ok:
        return None, report
    system = _initial_system()
    state["sys"] = {**system, **state["sys"]}
    for name, var in target.definition.state.items():
        state.setdefault(f"state__{name}", _state_var_default(var))
    needed = {item.path[1] for item in target.requirements if item.source == "host"}
    secrets_definition = target.definition.model_copy(
        update={"secrets": {name: ref for name, ref in target.definition.secrets.items() if name in needed}}
    )
    try:
        state["secrets"] = _resolved_secrets(secrets_definition, secrets_env)
    except ConfigError:
        return None, ValidationReport(issues=[_located_issue("NODE_POLICY_INVALID", ("definition", "secrets"))])
    node = target.node
    index = next(i for i, candidate in enumerate(target.definition.nodes) if candidate.key == node.key)
    expressions = node.config["inputs_mapping"] if node.type == "subworkflow" else node.inputs
    location = (
        ("definition", "nodes", str(index), "config", "inputs_mapping")
        if node.type == "subworkflow"
        else ("definition", "nodes", str(index), "inputs")
    )
    pool = VarPool(state)
    resolved: dict[str, Any] = {}
    for key, expression in expressions.items():
        try:
            resolved[key] = resolve_value(expression, pool)
        except Exception:  # noqa: BLE001 — malformed actual expression is an admission issue
            report.issues.append(_located_issue("DEBUG_INPUT_INVALID", location))
    if node.type == "http" and report.ok:
        try:
            _normalize_request(resolved, key=node.key)
        except WorkflowValidationError:
            report.issues.append(_located_issue("DEBUG_INPUT_INVALID", location))
    if node.type in {"llm", "react"}:
        try:
            build_chat_messages(node.inputs, pool, key=node.key, label=node.type)
        except (ValueError, WorkflowValidationError):
            report.issues.append(_located_issue("DEBUG_INPUT_INVALID", location))
    if not report.ok:
        return None, report
    # Retained only as pure admission facts. Never feed resolved data back into a resolver.
    state["_debug_resolved_inputs"] = resolved
    ctx = RunContext(
        run_id=system["run_id"],
        workflow_id=target.definition.workflow_id,
        workflow_version=target.definition.version,
        kind=target.definition.kind,
        mode="single_node",
        root_run_id=system["run_id"],
        trace_id=system["trace_id"],
        created_by=created_by,
        input_data=deepcopy(state["input"]),
    )
    return NodeDebugExecution(prepared, state, ctx), report


def _execute_node_debug(execution: NodeDebugExecution, *, deps: NodeDeps, max_nesting_depth: int) -> DebugResult:
    """Combine authoritative business outcome and independently bounded process display."""
    prepared = execution.prepared
    target = prepared.target
    recorder = MemoryRunRecorder(limits=prepared.limits)
    local_deps = NodeDeps(
        chat_model_factory=deps.chat_model_factory,
        tool_resolver=deps.tool_resolver,
        callbacks=deps.callbacks,
        neo4j=deps.neo4j,
        recorder=recorder,
    )
    with _workflow_trace(target.definition.workflow_id, execution.run_ctx) as traced:
        outcome = _execute_single_node(
            target,
            execution.state,
            deps=local_deps,
            selected=prepared.selected,
            run_ctx=traced,
            timeout_seconds=prepared.limits.timeout_seconds,
            max_nesting_depth=max_nesting_depth,
        )
    try:
        process = recorder.snapshot()
    except Exception:  # noqa: BLE001 — display failure does not replace the authoritative terminal
        process = DebugProcessSnapshot(process_incomplete=True, process_reasons=["recorder_error"])
    result = outcome.result
    payload, issues, omitted = _project_debug_payload(
        {
            "outputs": result.output if result.status == "success" else None,
            "diagnostic_outputs": outcome.diagnostic_outputs,
        },
        max_text=10000,
        max_bytes=prepared.limits.result_bytes,
    )
    error, error_issues, _ = _project_debug_payload(result.error_message, max_text=10000, max_bytes=65536)
    display = payload if isinstance(payload, dict) else {}
    return DebugResult(
        **process.model_dump(exclude={"projection_issues"}),
        projection_issues=[*process.projection_issues, *issues, *error_issues],
        run_id=result.run_id,
        workflow_id=result.workflow_id,
        node_key=target.node.key,
        node_type=target.node.type,
        base_version=target.definition.version,
        definition_hash=prepared.definition_hash,
        status=result.status,
        failure_reason=outcome.failure_reason,
        outputs=cast(dict[str, JsonValue], display["outputs"]) if isinstance(display.get("outputs"), dict) else None,
        diagnostic_outputs=cast(dict[str, JsonValue], display["diagnostic_outputs"])
        if isinstance(display.get("diagnostic_outputs"), dict)
        else None,
        error=error if isinstance(error, str) else None,
        duration_ms=result.duration_ms,
        result_omitted=omitted,
    )


class NodeDebugWorkers:
    """Own only live executions; a disconnected waiter cannot cancel their threads."""

    def __init__(self) -> None:
        """Create an empty live-task owner without a result cache."""
        self._active: set[asyncio.Task[DebugResult]] = set()

    def submit(self, action: Callable[[], DebugResult]) -> asyncio.Task[DebugResult]:
        """Start once and retain the task until its synchronous invocation really ends."""
        task = asyncio.create_task(asyncio.to_thread(action))
        self._active.add(task)
        task.add_done_callback(self._finished)
        return task

    def _finished(self, task: asyncio.Task[DebugResult]) -> None:
        self._active.discard(task)
        if not task.cancelled():
            # A vanished HTTP waiter must not leave an unobserved exception.
            task.exception()

    async def wait(self, task: asyncio.Task[DebugResult]) -> DebugResult:
        """Wait without propagating response-task cancellation into execution."""
        return await asyncio.shield(task)
