"""Authoritative three-table persistence with best-effort YAML mirrors.

Database commits precede mirror writes; offline saves explicitly write only disk.

The YAML disk layer uses atomic write (tmp + os.replace) with filename
whitelist validation (path traversal prevention) and yaml.safe_dump (S16).
"""

from __future__ import annotations

import hashlib
import os
import re
import stat
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any, Literal, cast

import structlog
import yaml
from pydantic import BaseModel, ValidationError
from pydantic_core import InitErrorDetails
from sqlalchemy import delete, func, text
from sqlalchemy.engine import Connection
from sqlalchemy.exc import DBAPIError, InterfaceError, OperationalError, TimeoutError
from sqlalchemy.orm import SessionTransactionOrigin
from sqlmodel import Session, col, select

from app.models.workflow_definition import (
    WorkflowDefinitionAsset,
    WorkflowEdgeAsset,
    WorkflowNodeAsset,
    WorkflowReferenceAsset,
    WorkflowVersionAsset,
)
from app.workflow import dsl
from app.workflow.models import WorkflowNotFoundError
from app.workflow.snippet_models import _snippet_wire
from app.workflow.rules import MAX_DEPTH, SubWorkflowNodeConfig
from app.workflow.validation import (
    Phase,
    Severity,
    ValidationContext,
    ValidationIssue,
    ValidationReport,
    WorkflowMeta,
    _prepare_definition,
    _validate_prepared_definition,
    _subworkflow_config,
    validate_definition,
)

logger = structlog.get_logger(__name__)

_WORKFLOW_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _validate_workflow_id(workflow_id: str) -> None:
    """Validate workflow_id against whitelist (path traversal guard)."""
    if not _WORKFLOW_ID_RE.fullmatch(workflow_id):
        msg = f"invalid workflow_id: {workflow_id!r} (must match {_WORKFLOW_ID_RE.pattern})"
        raise ValueError(msg)


def user_workflow_dir() -> Path:
    """Return the user workflow directory: app/workflow/config/user/."""
    return Path(__file__).parent / "config" / "user"


# ---------------------------------------------------------------------------
# Low-level utilities
# ---------------------------------------------------------------------------


def _sha256(content: str) -> str:
    """Return the sha256 hex digest of a UTF-8 encoded string."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _atomic_write(path: Path, content: str) -> None:
    """Atomically write text content to ``path`` via temp file + os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except OSError:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


@dataclass(frozen=True)
class _SaveResult:
    path: Path
    definition: dsl.WorkflowDefinition
    mirror_warning: str | None = None
    pin_warnings: tuple[dict[str, Any], ...] = ()


@dataclass(frozen=True)
class _PublishResult:
    definition: dsl.WorkflowDefinition
    version: int
    published_at: datetime
    no_change: bool
    warning: str | None = None


class _SaveValidationRejected(ValueError):
    """Host transaction outcome containing only structured safe diagnostics."""

    def __init__(self, report: ValidationReport) -> None:
        super().__init__("workflow save validation rejected")
        self.report = report


class _ReferencedWorkflowError(ValueError):
    """Host deletion outcome; not a new engine exception."""

    def __init__(self, referenced_by: list[WorkflowReferenceImpact]) -> None:
        super().__init__("workflow is referenced")
        self.referenced_by = referenced_by


@dataclass(frozen=True)
class _DeleteResult:
    existed: bool
    mirror_deleted: bool
    mirror_warning: str | None = None


@contextmanager
def _workflow_lock(session: Session, workflow_id: str) -> Iterator[None]:
    """Coordinate one ID, pinning the PG connection across commits and publication.

    Own the transaction boundary, but never discard caller writes. Pending ORM
    changes, explicit transactions, and PG transactions with an assigned xid
    (including flushed/Core writes) are rejected untouched. Clean implicit read
    transactions may be ended. External connections are borrowed, never closed;
    externally owned transactions are rejected. Nested calls for this same ID
    reuse the outer scope. SQLite is a unit-fixture path, without process locks.
    """
    _validate_workflow_id(workflow_id)
    active = session.info.get("workflow_lock_id")
    if active is not None:
        if active != workflow_id:
            raise RuntimeError("cannot nest workflow locks for different IDs")
        yield
        return
    if session.new or session.dirty or session.deleted:
        raise RuntimeError("workflow operation requires a session without pending writes")
    bind = session.get_bind()
    if bind.dialect.name == "sqlite":
        session.info["workflow_lock_id"] = workflow_id
        try:
            session.expire_all()
            yield
        finally:
            session.info.pop("workflow_lock_id", None)
        return
    if bind.dialect.name != "postgresql":
        raise RuntimeError("workflow coordination requires PostgreSQL")
    if isinstance(bind, Connection) and bind.in_transaction():
        raise RuntimeError("workflow operation cannot own an external transaction")
    transaction = session.get_transaction()
    if transaction is not None:
        if transaction.origin != SessionTransactionOrigin.AUTOBEGIN:
            raise RuntimeError("workflow operation cannot own an explicit transaction")
        assigned = session.connection().execute(text("SELECT pg_current_xact_id_if_assigned()")).scalar_one()
        if assigned is not None:
            raise RuntimeError("workflow operation cannot discard an active write transaction")
        session.rollback()
    original_bind = session.bind
    connection = bind if isinstance(bind, Connection) else bind.connect()
    key = int.from_bytes(hashlib.sha256(workflow_id.encode("utf-8")).digest()[:8], "big", signed=True)
    acquired = False
    try:
        connection.execute(text("SELECT pg_advisory_lock(:key)"), {"key": key})
        acquired = True
        connection.commit()
        session.bind = connection
        session.info["workflow_lock_id"] = workflow_id
        session.expire_all()
        yield
    finally:
        session.info.pop("workflow_lock_id", None)
        try:
            # End reload transactions before unlocking, including failed commits.
            session.rollback()
            if acquired:
                connection.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": key})
                connection.commit()
        except Exception:
            # Never return a pooled connection still holding a session lock.
            connection.invalidate()
            logger.exception("workflow_lock_cleanup_failed", workflow_id=workflow_id)
        finally:
            session.bind = original_bind
            if not isinstance(bind, Connection):
                connection.close()


def _lock_dependency_writes(session: Session) -> None:
    """Serialize dependency facts after the caller's ID lock, until commit/rollback.

    This two-integer PG namespace is separate from the bigint per-ID locks.
    Never acquire another ID lock while holding this transaction lock. SQLite
    supports only deterministic unit fixtures, not cross-process coordination.
    """
    if session.get_bind().dialect.name == "postgresql":
        session.execute(text("SELECT pg_advisory_xact_lock(1347243059, 4)"))


def _delete_definition_committed(workflow_id: str, *, session: Session) -> _DeleteResult:
    """Commit current-row deletion before best-effort mirror removal; keep history."""
    with _workflow_lock(session, workflow_id):
        existed = _delete_current_definition(session, workflow_id)
        return _remove_definition_mirror(workflow_id, existed=existed)


def _delete_current_definition(session: Session, workflow_id: str) -> bool:
    """Delete only DB truth; host holds _workflow_lock through cache/mirror removal."""
    try:
        _lock_dependency_writes(session)
        asset = session.get(WorkflowDefinitionAsset, workflow_id)
        existed = asset is not None
        if asset is not None:
            impacts = assert_deletable(session, workflow_id)
            if impacts:
                raise _ReferencedWorkflowError(impacts)
            session.delete(asset)
        session.commit()
    except Exception:
        session.rollback()
        raise
    return existed


def _remove_definition_mirror(workflow_id: str, *, existed: bool) -> _DeleteResult:
    """Finish a committed deletion with safe mirror metadata, under the same lock."""
    try:
        deleted = _delete_mirror(workflow_id)
    except OSError:
        logger.exception("workflow_mirror_delete_failed", workflow_id=workflow_id)
        return _DeleteResult(existed, False, "WORKFLOW_MIRROR_DELETE_FAILED")
    return _DeleteResult(existed, deleted)


def _delete_mirror(workflow_id: str) -> bool:
    path = user_workflow_dir() / f"{workflow_id}.yaml"
    try:
        path.unlink()
    except FileNotFoundError:
        return False
    return True


def delete_definition_yaml(workflow_id: str, *, session: Session | None = None) -> bool:
    """Delete DB first when supplied; return whether the mirror was removed."""
    _validate_workflow_id(workflow_id)
    if session is None:
        return _delete_mirror(workflow_id)
    return _delete_definition_committed(workflow_id, session=session).mirror_deleted


# ---------------------------------------------------------------------------
# DSL (schema 2) store: three-table truth + version snapshots
# ---------------------------------------------------------------------------


def _render_dsl_body(definition: dsl.WorkflowDefinition) -> str:
    """Render the YAML body of a schema-2 DSL definition."""
    return yaml.safe_dump(_snippet_wire(definition), allow_unicode=True, sort_keys=True)


def _dsl_parent_values(definition: dsl.WorkflowDefinition, *, body: str, content_hash: str) -> dict[str, Any]:
    """Column values shared by the insert and update paths of the parent row."""
    return {
        "schema_version": definition.schema_version,
        "kind": definition.kind,
        "name": definition.name,
        "description": definition.description,
        "status": definition.status,
        "entry_point": definition.entry_point,
        "inputs": [_snippet_wire(f) for f in definition.inputs],
        "outputs": [_snippet_wire(f) for f in definition.outputs],
        "features": definition.features.model_dump(mode="json"),
        "config": definition.config,
        "secrets": {k: s.model_dump(mode="json") for k, s in definition.secrets.items()},
        "state": {k: v.model_dump(mode="json") for k, v in definition.state.items()},
        "ui_layout": definition.ui_layout,
        "max_cycles": definition.max_cycles,
        "body": body,
        "content_hash": content_hash,
    }


def save_definition(definition: dsl.WorkflowDefinition, *, session: Session | None = None) -> Path:
    """Commit versioned DB truth, then best-effort mirror; offline writes fail loudly."""
    _validate_workflow_id(definition.workflow_id)
    if session is not None:
        return _save_definition_committed(definition, session=session).path
    target = user_workflow_dir() / f"{definition.workflow_id}.yaml"
    _atomic_write(target, _render_dsl_body(definition))
    return target


def _next_version(session: Session, workflow_id: str) -> int:
    current = session.exec(
        select(func.max(WorkflowVersionAsset.version)).where(WorkflowVersionAsset.workflow_id == workflow_id)
    ).one()
    return (current or 0) + 1


def _kind_immutability_issue(stored_kind: str | None, definition: dsl.WorkflowDefinition) -> ValidationIssue | None:
    """Locate a kind flip against the stored row; a deleted row may be rebuilt either way.

    ``kind`` decides the whole document contract (inputs vs. session query, the
    answer outlet, memory, subworkflow eligibility), so an in-place flip would
    silently re-interpret every pinned version and every bound AgentApp.
    """
    if stored_kind is None or stored_kind == definition.kind:
        return None
    return ValidationIssue(
        code="KIND_IMMUTABLE",
        path=("kind",),
        message=(
            f"kind 保存后不可变更（已存 {stored_kind}，提交 {definition.kind}）；"
            "如需改变类型请删除该工作流后以同 ID 重建"
        ),
    )


def _preview_definition(
    session: Session, definition: dsl.WorkflowDefinition, *, max_nesting_depth: int
) -> tuple[dsl.WorkflowDefinition, ValidationReport]:
    """Validate and pin an isolated candidate using current DB facts, without writes."""
    prepared, report, _ctx = _preview_definition_with_context(session, definition, max_nesting_depth=max_nesting_depth)
    return prepared, report


def _preview_definition_with_context(
    session: Session, definition: dsl.WorkflowDefinition, *, max_nesting_depth: int
) -> tuple[dsl.WorkflowDefinition, ValidationReport, ValidationContext]:
    """Expose the same request-owned facts for editor projections without another DB read."""
    _validate_workflow_id(definition.workflow_id)
    with session.no_autoflush:
        ctx = _load_validation_context(session, definition, max_nesting_depth=max_nesting_depth)
        prepared, preparation_issues = _prepare_definition(definition, ctx)
        report = _validate_prepared_definition(prepared, ctx, preparation_issues)
        stored = session.get(WorkflowDefinitionAsset, definition.workflow_id)
        kind_issue = _kind_immutability_issue(stored.kind if stored is not None else None, definition)
        if kind_issue is not None:
            report.issues.insert(0, kind_issue)
    return prepared, report, ctx


def _pin_warnings(definition: dsl.WorkflowDefinition, report: ValidationReport) -> tuple[dict[str, Any], ...]:
    """Project selected child pins for both preview and committed save responses."""
    return tuple(
        {
            "code": issue.code,
            "workflow_id": definition.workflow_id,
            "node_key": definition.nodes[int(issue.path[1])].key,
            "referenced_id": definition.nodes[int(issue.path[1])].config["workflow_id"],
            "version": definition.nodes[int(issue.path[1])].config["version"],
            "field": "/".join(issue.path),
        }
        for issue in report.by_severity(Severity.warning)
        if issue.code == "SUBWORKFLOW_VERSION_PINNED" and issue.path is not None
    )


def _save_definition_committed(
    definition: dsl.WorkflowDefinition, *, session: Session, max_nesting_depth: int = MAX_DEPTH
) -> _SaveResult:
    """Host adapter: one save, with committed version and safe mirror metadata."""
    with _workflow_lock(session, definition.workflow_id):
        try:
            _lock_dependency_writes(session)
            prepared, report = _preview_definition(session, definition, max_nesting_depth=max_nesting_depth)
            if not report.ok:
                raise _SaveValidationRejected(report)
            stored = prepared.model_copy(
                deep=True, update={"version": _next_version(session, definition.workflow_id), "status": "draft"}
            )
            # Match JSON column normalization before declaring this the committed result.
            stored = dsl.WorkflowDefinition.model_validate(_snippet_wire(stored))
            body = _render_dsl_body(stored)
            asset = _upsert_dsl_definition(session, stored, body)
            session.flush()
            session.expire(asset, ["nodes", "edges"])
            rebuild_references(session, stored.workflow_id)
            session.commit()
        except Exception:
            session.rollback()
            raise
        target = user_workflow_dir() / f"{definition.workflow_id}.yaml"
        warning = None
        try:
            _atomic_write(target, body)
        except OSError:
            logger.exception("workflow_mirror_sync_failed", workflow_id=definition.workflow_id, version=stored.version)
            warning = "WORKFLOW_MIRROR_SYNC_FAILED"
        logger.info("workflow_dsl_saved", workflow_id=definition.workflow_id, version=stored.version)
        pin_warnings = _pin_warnings(stored, report)
        return _SaveResult(target, stored, warning, pin_warnings)


def _publish_definition_committed(session: Session, workflow_id: str, comment: str | None) -> _PublishResult:
    """Validate and publish current truth with one commit under the shared ID lock."""
    with _workflow_lock(session, workflow_id):
        try:
            _lock_dependency_writes(session)
            if session.get(WorkflowDefinitionAsset, workflow_id) is None:
                raise WorkflowNotFoundError(workflow_id)
            current = _load_definition(session, workflow_id)
            if current.status == "published":
                selected = _load_version_definition(session, workflow_id, current.version)
                if selected != current:
                    raise ValueError("published definition does not match its immutable snapshot")
                snapshot = session.exec(
                    select(WorkflowVersionAsset).where(
                        WorkflowVersionAsset.workflow_id == workflow_id,
                        WorkflowVersionAsset.version == current.version,
                    )
                ).one()
                return _PublishResult(current, current.version, snapshot.created_at, True)
            ctx = _load_validation_context(session, current, max_nesting_depth=MAX_DEPTH)
            ctx.phase = Phase.publish
            report = validate_definition(current, ctx)
            if not report.ok:
                raise _SaveValidationRejected(report)
            prepared, _ = _prepare_definition(current, ctx)
            stored = prepared.model_copy(
                deep=True, update={"version": _next_version(session, workflow_id), "status": "published"}
            )
            stored = dsl.WorkflowDefinition.model_validate(_snippet_wire(stored))
            body = _render_dsl_body(stored)
            asset = _upsert_dsl_definition(session, stored, body, comment=comment)
            session.flush()
            session.expire(asset, ["nodes", "edges"])
            rebuild_references(session, workflow_id)
            snapshot = session.exec(
                select(WorkflowVersionAsset).where(
                    WorkflowVersionAsset.workflow_id == workflow_id, WorkflowVersionAsset.version == stored.version
                )
            ).one()
            # Read the database-normalized timestamp before the only write commit.
            session.refresh(snapshot)
            published_at = snapshot.created_at
            session.commit()
        except Exception:
            session.rollback()
            raise
        warning = None
        try:
            _atomic_write(user_workflow_dir() / f"{workflow_id}.yaml", body)
        except OSError:
            logger.exception("workflow_mirror_sync_failed", workflow_id=workflow_id, version=stored.version)
            warning = "WORKFLOW_MIRROR_SYNC_FAILED"
        logger.info("workflow_published", workflow_id=workflow_id, version=stored.version)
        return _PublishResult(stored, stored.version, published_at, False, warning)


def _upsert_dsl_definition(
    session: Session, definition: dsl.WorkflowDefinition, body: str, *, comment: str | None = None
) -> WorkflowDefinitionAsset:
    """Upsert a DSL definition into the three tables + insert a snapshot row."""
    content_hash = _sha256(body)

    existing = session.get(WorkflowDefinitionAsset, definition.workflow_id)
    is_new = existing is None
    if is_new:
        existing = WorkflowDefinitionAsset(
            workflow_id=definition.workflow_id,
            **_dsl_parent_values(definition, body=body, content_hash=content_hash),
        )
        session.add(existing)
    else:
        for column, value in _dsl_parent_values(definition, body=body, content_hash=content_hash).items():
            setattr(existing, column, value)
    existing.version = definition.version
    session.flush()

    for old_row in list(existing.nodes):
        session.delete(old_row)
    for old_row in list(existing.edges):
        session.delete(old_row)
    session.flush()

    for node in definition.nodes:
        session.add(
            WorkflowNodeAsset(
                workflow_id=definition.workflow_id,
                name=node.key,
                label=node.name,
                type=node.type,
                config=node.config,
                inputs=node.inputs,
                outputs=[cast(dict[str, Any], _snippet_wire(f)) for f in node.outputs],
                is_answer=node.is_answer,
            )
        )
    for edge in definition.edges:
        session.add(
            WorkflowEdgeAsset(
                workflow_id=definition.workflow_id,
                source=edge.source,
                target=edge.target,
                condition=(edge.condition.model_dump(mode="json") if edge.condition is not None else None),
                label=edge.label,
            )
        )

    session.add(
        WorkflowVersionAsset(
            workflow_id=definition.workflow_id,
            version=existing.version,
            body_hash=content_hash,
            body=body,
            comment=comment,
        )
    )

    return existing


def load_definition(session: Session, workflow_id: str) -> dsl.WorkflowDefinition:
    """Assemble a DSL definition from the three definition tables (fail fast).

    Args:
        session: SQLModel DB session.
        workflow_id: Workflow ID to load.

    Returns:
        The reconstructed schema-2 WorkflowDefinition.

    Raises:
        ValueError: If the workflow is unknown or its rows are corrupted
            (pydantic ValidationError is a ValueError subclass).
    """
    with _workflow_lock(session, workflow_id):
        session.expire_all()
        return _load_definition(session, workflow_id)


def _load_definition(session: Session, workflow_id: str) -> dsl.WorkflowDefinition:
    """Reconstruct under the caller's same-ID coordination scope."""
    asset = session.get(WorkflowDefinitionAsset, workflow_id)
    if asset is None:
        msg = f"workflow definition not found: {workflow_id!r}"
        raise ValueError(msg)

    data = {
        "schema_version": asset.schema_version,
        "workflow_id": asset.workflow_id,
        "kind": asset.kind,
        "name": asset.name,
        "description": asset.description,
        "status": asset.status,
        "entry_point": asset.entry_point,
        "version": asset.version,
        "inputs": asset.inputs,
        "outputs": asset.outputs,
        "features": asset.features,
        "config": asset.config,
        "secrets": asset.secrets,
        "state": asset.state,
        "max_cycles": asset.max_cycles,
        "ui_layout": asset.ui_layout,
        "nodes": [
            {
                "key": n.name,
                "type": n.type,
                "name": n.label or "",
                "inputs": n.inputs,
                "config": n.config,
                "outputs": n.outputs,
                "is_answer": bool(n.is_answer),
            }
            for n in sorted(asset.nodes, key=lambda n: n.id or 0)
        ],
        "edges": [
            {
                "source": e.source,
                "target": e.target,
                "condition": e.condition,
                "label": e.label,
            }
            for e in sorted(asset.edges, key=lambda e: e.id or 0)
        ],
    }
    try:
        return dsl.WorkflowDefinition.model_validate(data)
    except ValidationError as exc:
        # DB corruption diagnostics retain locators, never stored values or
        # validator messages that might embed configuration/secrets.
        errors: list[InitErrorDetails] = [
            {
                "type": "value_error",
                "loc": error["loc"],
                "input": None,
                "ctx": {"error": ValueError("invalid stored definition field")},
            }
            for error in exc.errors(include_input=False, include_context=False)
        ]
        raise ValidationError.from_exception_data("Stored workflow definition", errors, hide_input=True) from None


class WorkflowReferenceImpact(BaseModel):
    """Current parent node that reaches a workflow targeted for deletion."""

    workflow_id: str
    node_key: str


def _pinned_reference(node: dsl.Node) -> tuple[str, int]:
    """Read a stored node's explicit pin without exposing its config in errors."""
    try:
        cfg = SubWorkflowNodeConfig.model_validate(node.config)
    except ValidationError:
        raise ValueError("invalid stored subworkflow configuration") from None
    if cfg.version is None:
        raise ValueError("stored subworkflow version must be pinned")
    return cfg.workflow_id, cfg.version


class _VersionSnapshotNotFound(ValueError):
    """The exact immutable identity has no committed row."""


class _VersionSnapshotInvalid(ValueError):
    """A stored immutable row cannot be trusted; messages contain no body values."""


def _load_version_definition(session: Session, workflow_id: str, version: int) -> dsl.WorkflowDefinition:
    """Read and verify one immutable snapshot; never fall back to current rows."""
    snapshot = session.exec(
        select(WorkflowVersionAsset).where(
            WorkflowVersionAsset.workflow_id == workflow_id, WorkflowVersionAsset.version == version
        )
    ).one_or_none()
    if snapshot is None:
        raise _VersionSnapshotNotFound("workflow version snapshot not found")
    if not isinstance(snapshot.body, str) or _sha256(snapshot.body) != snapshot.body_hash:
        raise _VersionSnapshotInvalid("workflow version snapshot hash mismatch")
    try:
        data = yaml.safe_load(snapshot.body)
        if not isinstance(data, dict) or data.get("status") not in {"draft", "published"}:
            raise ValueError("invalid workflow version snapshot status")
        if data.get("workflow_id") != workflow_id or type(data.get("version")) is not int or data.get("version") != version:
            raise ValueError("workflow version snapshot identity mismatch")
        definition = dsl.WorkflowDefinition.model_validate(data)
    except (ValidationError, yaml.YAMLError, TypeError, ValueError):
        raise _VersionSnapshotInvalid("invalid workflow version snapshot") from None
    if definition.workflow_id != workflow_id or definition.version != version:
        raise _VersionSnapshotInvalid("workflow version snapshot identity mismatch")
    return definition


def _load_validation_context(
    session: Session, definition: dsl.WorkflowDefinition, *, max_nesting_depth: int
) -> ValidationContext:
    """Load selected immutable facts inside the dependency write transaction.

    Broken snapshots are omitted so the pure validator reports a located 422;
    connectivity errors propagate. Historical edges never get automatic pins.
    """
    ctx = ValidationContext(max_nesting_depth=max_nesting_depth)
    pending = [(node, True) for node in definition.nodes if node.type == "subworkflow"]
    visited: set[tuple[str, int]] = set()
    while pending:
        node, direct = pending.pop()
        config = _subworkflow_config(node)
        if config is None:
            continue
        workflow_id = config.workflow_id
        if workflow_id not in ctx.known_workflows:
            asset = session.get(WorkflowDefinitionAsset, workflow_id)
            if asset is None:
                continue
            latest = _next_version(session, workflow_id) - 1
            ctx.known_workflows[workflow_id] = WorkflowMeta(
                workflow_id=workflow_id,
                kind=asset.kind,
                status=asset.status,
                versions=[latest] if latest else [],
            )
        version = config.version
        if version is None and direct:
            version = max(ctx.known_workflows[workflow_id].versions, default=None)
        if version is None or (workflow_id, version) in visited:
            continue
        visited.add((workflow_id, version))
        try:
            child = _load_version_definition(session, workflow_id, version)
        except ValueError:
            continue
        ctx.workflow_versions.setdefault(workflow_id, {})[version] = child
        pending.extend((node, False) for node in child.nodes if node.type == "subworkflow")
    return ctx


def _rebuild_existing_references(
    session: Session, *, max_nesting_depth: int = MAX_DEPTH, stop_requested: Callable[[], bool] | None = None
) -> None:
    """Startup repair of valid current projections, without rewriting any history.

    Each parent is coordinated and committed independently; malformed parents
    stay isolated and deletion continues to verify authoritative facts.
    """
    workflow_ids = session.exec(select(WorkflowDefinitionAsset.workflow_id)).all()
    for workflow_id in sorted(workflow_ids):
        if stop_requested is not None and stop_requested():
            return
        with _workflow_lock(session, workflow_id):
            if stop_requested is not None and stop_requested():
                return
            try:
                _lock_dependency_writes(session)
                if stop_requested is not None and stop_requested():
                    session.rollback()
                    return
                if session.get(WorkflowDefinitionAsset, workflow_id) is None:
                    session.rollback()
                    continue
                definition = _load_definition(session, workflow_id)
                # No normalization here: an existing unpinned node must be fixed
                # by a normal PUT, never silently re-bound during startup.
                for node in definition.nodes:
                    if node.type == "subworkflow":
                        _pinned_reference(node)
                ctx = _load_validation_context(session, definition, max_nesting_depth=max_nesting_depth)
                if not validate_definition(definition, ctx).ok:
                    raise ValueError("invalid current workflow dependency facts")
                rebuild_references(session, workflow_id)
                if stop_requested is not None and stop_requested():
                    session.rollback()
                    return
                session.commit()
            except ValueError:
                session.rollback()
                # Pydantic/DSL exceptions may embed stored values; do not log them.
                logger.warning("workflow_reference_rebuild_rejected", workflow_id=workflow_id)
            except Exception:
                session.rollback()
                raise


def rebuild_references(session: Session, workflow_id: str) -> None:
    """Replace one current parent's direct reference projection without committing."""
    definition = _load_definition(session, workflow_id)
    references = [(node.key, _pinned_reference(node)) for node in definition.nodes if node.type == "subworkflow"]
    session.exec(delete(WorkflowReferenceAsset).where(col(WorkflowReferenceAsset.workflow_id) == workflow_id))
    for node_key, (referenced_id, version) in references:
        session.add(
            WorkflowReferenceAsset(
                workflow_id=workflow_id,
                referenced_id=referenced_id,
                referenced_version=version,
                node_key=node_key,
            )
        )
    session.flush()


def assert_deletable(session: Session, workflow_id: str) -> list[WorkflowReferenceImpact]:
    """Find current first-hop nodes reaching a target through pinned snapshots."""
    impacts: set[tuple[str, str]] = set()
    verified: dict[tuple[str, int], dsl.WorkflowDefinition] = {}

    def reaches_target(child_id: str, version: int, path: frozenset[str]) -> bool:
        if child_id in path:
            raise ValueError("stored subworkflow dependency cycle")
        if session.get(WorkflowDefinitionAsset, child_id) is None:
            raise ValueError("stored subworkflow target does not exist")
        key = (child_id, version)
        if key not in verified:
            verified[key] = _load_version_definition(session, child_id, version)
        found = child_id == workflow_id
        for node in verified[key].nodes:
            if node.type != "subworkflow":
                continue
            referenced_id, version = _pinned_reference(node)
            found = reaches_target(referenced_id, version, path | {child_id}) or found
        return found

    roots = session.exec(
        select(WorkflowDefinitionAsset.workflow_id).order_by(WorkflowDefinitionAsset.workflow_id)
    ).all()
    for root_id in roots:
        if root_id == workflow_id:
            continue
        root = _load_definition(session, root_id)
        for node in root.nodes:
            if node.type != "subworkflow":
                continue
            referenced_id, version = _pinned_reference(node)
            if reaches_target(referenced_id, version, frozenset({root_id})):
                impacts.add((root_id, node.key))
    return [WorkflowReferenceImpact(workflow_id=parent, node_key=node) for parent, node in sorted(impacts)]


def save_version_snapshot(
    session: Session,
    workflow_id: str,
    body: str,
    *,
    created_by: str | None = None,
    comment: str | None = None,
) -> WorkflowVersionAsset:
    """Insert an immutable version snapshot (max(version)+1), no UPDATE path.

    Also redundantly updates the parent row's version so listings stay cheap.

    Args:
        session: SQLModel DB session.
        workflow_id: Workflow the snapshot belongs to.
        body: Rendered YAML body to snapshot.
        created_by: Optional author identifier.
        comment: Optional change comment.

    Returns:
        The inserted WorkflowVersionAsset row.

    Raises:
        ValueError: If the parent workflow row does not exist.
    """
    with _workflow_lock(session, workflow_id):
        try:
            _lock_dependency_writes(session)
            asset = session.get(WorkflowDefinitionAsset, workflow_id)
            if asset is None:
                raise ValueError(f"workflow definition not found: {workflow_id!r}")
            parsed = dsl.WorkflowDefinition.model_validate(yaml.safe_load(body))
            if parsed.workflow_id != workflow_id:
                raise ValueError("snapshot workflow_id does not match")
            ctx = _load_validation_context(session, parsed, max_nesting_depth=MAX_DEPTH)
            report = validate_definition(parsed, ctx)
            if not report.ok:
                raise _SaveValidationRejected(report)
            parsed, _ = _prepare_definition(parsed, ctx)
            version = _next_version(session, workflow_id)
            rendered = _render_dsl_body(parsed.model_copy(deep=True, update={"version": version}))
            snapshot = WorkflowVersionAsset(
                workflow_id=workflow_id,
                version=version,
                body_hash=_sha256(rendered),
                body=rendered,
                created_by=created_by,
                comment=comment,
            )
            session.add(snapshot)
            asset.version = version
            session.commit()
            session.refresh(snapshot)
            # Returned row remains usable after the coordination scope ends its read transaction.
            session.expunge(snapshot)
        except Exception:
            session.rollback()
            raise
        logger.info("workflow_version_snapshot_saved", workflow_id=workflow_id, version=version)
        return snapshot


class WorkflowSyncItem(BaseModel):
    """One authoritative mirror comparison, with safe stable error codes only."""

    workflow_id: str
    version: int | None
    status: Literal["unchanged", "created", "updated", "would_create", "would_update", "orphan", "failed"]
    db_hash: str | None
    disk_hash: str | None
    error: str | None


class WorkflowSyncReport(BaseModel):
    """Sorted batch results including every status counter, even when zero."""

    dry_run: bool
    ok: bool
    summary: dict[str, int]
    items: list[WorkflowSyncItem]


def _mirror_bytes(path: Path) -> bytes:
    """Read a regular managed file without following symlinks or blocking on FIFOs."""
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise OSError("mirror is not a regular file")
        return handle.read()


def _sync_workflow_mirror(session: Session, workflow_id: str, *, dry_run: bool) -> WorkflowSyncItem:
    """Hold the save/delete lock across fresh reconstruction, comparison and replace."""
    item = WorkflowSyncItem(
        workflow_id=workflow_id, version=None, status="failed", db_hash=None, disk_hash=None, error="SYNC_FAILED"
    )
    try:
        with _workflow_lock(session, workflow_id):
            asset = session.get(WorkflowDefinitionAsset, workflow_id)
            body = None
            if asset is not None:
                item.version = asset.version
                try:
                    body = _render_dsl_body(load_definition(session, workflow_id))
                except (ValueError, TypeError):
                    item.error = "DEFINITION_INVALID"
                    logger.exception("workflow_mirror_sync_failed", workflow_id=workflow_id, code=item.error)
                    return item
                item.db_hash = _sha256(body)
            path = user_workflow_dir() / f"{workflow_id}.yaml"
            exists = True
            try:
                item.disk_hash = hashlib.sha256(_mirror_bytes(path)).hexdigest()
            except FileNotFoundError:
                exists = False
            except OSError:
                if asset is not None:
                    item.error = "MIRROR_READ_FAILED"
                    logger.exception("workflow_mirror_sync_failed", workflow_id=workflow_id, code=item.error)
                    return item
                # Orphans, including unreadable files and links, are only reported.
            if asset is None:
                item.status = "orphan" if exists else "failed"
                item.error = None if exists else "WORKFLOW_NOT_FOUND"
                return item
            if item.disk_hash == item.db_hash:
                item.status = "unchanged"
            elif dry_run:
                item.status = "would_update" if exists else "would_create"
            else:
                try:
                    if body is None:
                        raise ValueError("definition body missing")
                    _atomic_write(path, body)
                except OSError:
                    item.error = "MIRROR_WRITE_FAILED"
                    logger.exception("workflow_mirror_sync_failed", workflow_id=workflow_id, code=item.error)
                    return item
                item.status = "updated" if exists else "created"
            item.error = None
    except (OperationalError, InterfaceError, TimeoutError):
        # Connectivity/availability failure invalidates the whole batch, even if
        # an earlier item succeeded. The host translates this to HTTP 503.
        raise
    except DBAPIError as exc:
        if exc.connection_invalidated:
            raise
        logger.exception("workflow_mirror_sync_failed", workflow_id=workflow_id, code=item.error)
    except Exception:
        logger.exception("workflow_mirror_sync_failed", workflow_id=workflow_id, code=item.error)
    return item


def sync_workflow_mirrors(
    session: Session, workflow_ids: list[str] | None = None, *, dry_run: bool = False
) -> WorkflowSyncReport:
    """Reconcile DB truth to managed mirrors, never importing or allocating versions."""
    if workflow_ids is not None:
        if not workflow_ids:
            raise ValueError("workflow_ids must not be empty")
        for workflow_id in workflow_ids:
            _validate_workflow_id(workflow_id)
    if session.new or session.dirty or session.deleted:
        raise RuntimeError("workflow operation requires a session without pending writes")
    if workflow_ids is None:
        with session.no_autoflush:
            db_ids = set(session.exec(select(WorkflowDefinitionAsset.workflow_id)).all())
        directory = user_workflow_dir()
        disk_ids = (
            {
                path.stem
                for path in directory.iterdir()
                if path.suffix == ".yaml"
                and _WORKFLOW_ID_RE.fullmatch(path.stem)
                and (path.is_symlink() or path.is_file())
            }
            if directory.is_dir()
            else set()
        )
        workflow_ids = sorted(db_ids | disk_ids)
        for workflow_id in workflow_ids:
            _validate_workflow_id(workflow_id)
    summary: dict[str, int] = dict.fromkeys(
        ("unchanged", "created", "updated", "would_create", "would_update", "orphan", "failed"), 0
    )
    items = [_sync_workflow_mirror(session, workflow_id, dry_run=dry_run) for workflow_id in sorted(set(workflow_ids))]
    for item in items:
        summary[item.status] += 1
    return WorkflowSyncReport(dry_run=dry_run, ok=summary["failed"] == 0, summary=summary, items=items)


# ---------------------------------------------------------------------------
# Disk ↔ DB sync
# ---------------------------------------------------------------------------


def scan_user_workflow_dir() -> list[str]:
    """Return workflow_ids found as YAML files in the user workflow directory."""
    d = user_workflow_dir()
    if not d.is_dir():
        return []
    return sorted(p.stem for p in d.iterdir() if p.is_file() and p.suffix == ".yaml" and _WORKFLOW_ID_RE.match(p.stem))


def refresh_disk_from_db(session: Session, workflow_id: str | None = None) -> int:
    """Sync DB → disk: rewrite YAML files whose content_hash mismatches.

    Args:
        session: SQLModel DB session.
        workflow_id: If provided, sync only this workflow; otherwise sync all.

    Returns:
        Number of files rewritten.
    """
    if workflow_id is not None:
        assets = []
        asset = session.get(WorkflowDefinitionAsset, workflow_id)
        if asset is not None:
            assets.append(asset)
    else:
        assets = list(session.exec(select(WorkflowDefinitionAsset)).all())

    rewritten = 0
    for asset in assets:
        if asset.body is None:
            continue
        target = user_workflow_dir() / f"{asset.workflow_id}.yaml"
        if target.exists():
            disk_hash = _sha256(target.read_text("utf-8"))
            if disk_hash == asset.content_hash:
                continue
        _atomic_write(target, asset.body)
        rewritten += 1

    if rewritten:
        logger.info("workflow_disk_synced_from_db", count=rewritten)
    return rewritten


def backfill_workflows_from_disk(session: Session) -> int:
    """Import orphan YAML files from disk into DB (one-shot startup bootstrap).

    Only imports files whose workflow_id does not already exist in DB; a file
    already known to the DB is never re-imported, so repeated startups are
    idempotent (no version bump on unchanged content). Only schema-2 DSL
    files are importable — an orphan without ``schema_version: "2"`` cannot
    be represented in the DSL store and is skipped with a warning.

    Args:
        session: SQLModel DB session.

    Returns:
        Number of workflows imported.
    """
    disk_ids = set(scan_user_workflow_dir())
    if not disk_ids:
        return 0

    # sqlmodel's column select returns scalar ids, not row tuples
    db_ids = set(session.exec(select(WorkflowDefinitionAsset.workflow_id)).all())
    orphans = disk_ids - db_ids

    imported = 0
    for wf_id in sorted(orphans):
        path = user_workflow_dir() / f"{wf_id}.yaml"
        try:
            with path.open(encoding="utf-8") as f:
                data = yaml.safe_load(f)
            if not isinstance(data, dict):
                logger.warning("workflow_backfill_skipped_non_mapping", workflow_id=wf_id)
                continue
            if data.get("schema_version") != "2":
                logger.warning("workflow_backfill_skipped_not_dsl", workflow_id=wf_id)
                continue
            save_definition(dsl.WorkflowDefinition.model_validate(data), session=session)
            imported += 1
        except Exception:  # noqa: BLE001
            logger.warning("workflow_backfill_skipped", workflow_id=wf_id, exc_info=True)

    if imported:
        logger.info("workflow_backfill_completed", imported=imported)
    return imported


def apply_workspace_sync(session: Session) -> dict[str, int]:
    """Bidirectional reconciliation: DB→disk + disk→DB.

    Returns:
        Dict with ``db_to_disk`` and ``disk_to_db`` counts.
    """
    db_to_disk = refresh_disk_from_db(session)
    disk_to_db = backfill_workflows_from_disk(session)
    return {"db_to_disk": db_to_disk, "disk_to_db": disk_to_db}
