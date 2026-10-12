"""Host-level bridge handing the process WorkflowRegistry to the runtime layer.

``get_runtime`` builds a ``WorkflowAppRuntime`` outside any request/app scope,
so it cannot reach ``app.state.workflow_registry`` directly. The composition
root (``app/main.py``) injects the registry here at startup; the runtime reads
it back. This seam lives in the host layer (``app/services/agents``) on purpose:
the workflow engine (``app/workflow``) must never hold process-global state.
"""

import hashlib
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

import structlog
from sqlmodel import Session, col, select

from app.core.config import settings
from app.core.workflow_tracing import _workflow_trace
from app.models.workflow_definition import WorkflowDefinitionAsset, WorkflowVersionAsset
from app.services.database import database_service
from app.workflow.dsl import WorkflowDefinition
from app.workflow.models import WorkflowNotFoundError
from app.workflow.ports import RunContext
from app.workflow.registry import RunResult, WorkflowRegistry
from app.workflow.store import (
    _load_version_definition,
    _pinned_reference,
    _rebuild_existing_references,
    _workflow_lock,
    load_definition,
)
from app.workflow.validation import (
    Phase,
    ValidationContext,
    ValidationIssue,
    ValidationReport,
    WorkflowMeta,
    validate_definition,
)

logger = structlog.get_logger(__name__)

_REGISTRY: WorkflowRegistry | None = None


@dataclass(frozen=True)
class PreparedWorkflowRun:
    """Detached committed root, pinned closure, and validated task inputs."""

    definition: WorkflowDefinition
    selected: dict[tuple[str, int], WorkflowDefinition]
    payload: dict[str, Any]


def set_workflow_registry(registry: WorkflowRegistry) -> None:
    """Install the process-wide workflow registry (called once at startup)."""
    global _REGISTRY  # noqa: PLW0603 — module-level bridge seam
    _REGISTRY = registry


def get_workflow_registry() -> WorkflowRegistry:
    """Return the injected registry.

    Raises:
        RuntimeError: When the registry was never injected (startup wiring
            missing) — fail loudly rather than serve a chatflow app with no
            engine behind it.
    """
    if _REGISTRY is None:
        raise RuntimeError("workflow registry not initialized; call set_workflow_registry at startup")
    return _REGISTRY


def reset_workflow_registry() -> None:
    """Drop the injected registry (test isolation / shutdown hook)."""
    global _REGISTRY  # noqa: PLW0603 — module-level bridge seam
    _REGISTRY = None


def _refresh_current_definition(
    session: Session, registry: WorkflowRegistry, workflow_id: str
) -> WorkflowDefinition | None:
    """Read and publish one committed definition under the shared same-ID lock."""
    with _workflow_lock(session, workflow_id):
        if session.get(WorkflowDefinitionAsset, workflow_id) is None:
            registry.delete_workflow(workflow_id)
            return None
        try:
            definition = load_definition(session, workflow_id)
        except ValueError:
            registry.delete_workflow(workflow_id)
            logger.exception("workflow_definition_invalid", workflow_id=workflow_id)
            raise
        registry.register_uncompiled(definition)
        return definition


def _load_current_definitions(session: Session, registry: WorkflowRegistry) -> list[WorkflowDefinition]:
    """Enumerate DB truth only, isolate malformed rows, and propagate DB outages."""
    workflow_ids = sorted(session.exec(select(WorkflowDefinitionAsset.workflow_id)).all())
    definitions = []
    for workflow_id in sorted(set(workflow_ids) | set(registry.list_workflows())):
        try:
            definition = _refresh_current_definition(session, registry, workflow_id)
        except ValueError:
            continue  # Already identified in diagnostics; never hide it with cached/YAML data.
        if definition is not None:
            definitions.append(definition)
    return definitions


def _execute_current_workflow_details(
    session: Session,
    registry: WorkflowRegistry,
    workflow_id: str,
    payload: dict[str, Any],
    *,
    run_ctx: RunContext | None = None,
    preflight: Callable[[WorkflowDefinition], dict[str, Any]] | None = None,
) -> tuple[RunResult, WorkflowDefinition]:
    """Select the current root plus its immutable closure before entering node workers."""
    prepared = _prepare_current_workflow(session, registry, workflow_id, preflight or (lambda _definition: payload))
    return _execute_prepared_workflow(
        prepared,
        registry,
        run_ctx or RunContext(run_id=uuid.uuid4().hex, workflow_id=workflow_id),
    ), prepared.definition


def _prepare_current_workflow(
    session: Session,
    registry: WorkflowRegistry,
    workflow_id: str,
    preflight: Callable[[WorkflowDefinition], dict[str, Any]],
) -> PreparedWorkflowRun:
    """Select and validate one current committed version under the same-ID lock."""
    with _workflow_lock(session, workflow_id):
        definition = _refresh_current_definition(session, registry, workflow_id)
        if definition is None:
            raise WorkflowNotFoundError(f"workflow not found: {workflow_id}")
        selected_payload = preflight(definition)
        selected = _load_pinned_versions(session, definition)
    return PreparedWorkflowRun(definition.model_copy(deep=True), selected, selected_payload)


def _execute_prepared_workflow(
    prepared: PreparedWorkflowRun, registry: WorkflowRegistry, run_ctx: RunContext
) -> RunResult:
    """Run exactly the selected immutable tree without retaining a DB session."""
    workflow_id = prepared.definition.workflow_id
    with registry._selected_versions(prepared.selected, root=(workflow_id, prepared.definition.version)):
        with _workflow_trace(workflow_id, run_ctx) as traced_ctx:
            return registry.execute_workflow(workflow_id, prepared.payload, run_ctx=traced_ctx)


def _load_pinned_versions(session: Session, root: WorkflowDefinition) -> dict[tuple[str, int], WorkflowDefinition]:
    """Materialize detached snapshot facts; historical descendants need no current row."""
    selected = {(root.workflow_id, root.version): root.model_copy(deep=True)}
    pending = [root]
    while pending:
        definition = pending.pop()
        for node in definition.nodes:
            if node.type != "subworkflow":
                continue
            key = _pinned_reference(node)
            if key in selected:
                continue
            child = _load_version_definition(session, *key)
            selected[key] = child
            pending.append(child)
    return selected


def _execute_current_workflow(
    session: Session,
    registry: WorkflowRegistry,
    workflow_id: str,
    payload: dict[str, Any],
    *,
    run_ctx: RunContext | None = None,
) -> RunResult:
    """Execute the selected tree, retaining the frozen registry result shape."""
    return _execute_current_workflow_details(session, registry, workflow_id, payload, run_ctx=run_ctx)[0]


def execute_host_workflow(
    workflow_id: str,
    payload: dict[str, Any],
    *,
    run_ctx: RunContext | None = None,
) -> RunResult:
    """Worker entry for AgentApp execution; owns a fresh synchronous DB session."""
    registry = get_workflow_registry()
    with Session(database_service.engine) as session:
        return _execute_current_workflow(session, registry, workflow_id, payload, run_ctx=run_ctx)


def initialize_host_workflows(registry: WorkflowRegistry) -> None:
    """Worker entry for definition-only startup; DB failure aborts availability."""
    with Session(database_service.engine) as session:
        _rebuild_existing_references(session, max_nesting_depth=settings.WORKFLOW_SUBWORKFLOW_MAX_DEPTH)
        definitions = _load_current_definitions(session, registry)
    logger.info("workflow_definitions_loaded", count=len(definitions))


def assert_bindable_chat_workflow(session: Session, workflow_id: str) -> None:
    """Gate an AgentApp binding on the same facts publication later re-checks.

    Binding a task workflow, a draft, or a dangling id is rejected here so the
    mistake surfaces on the create/rebind request instead of on publish.

    Raises:
        ValueError: Naming the missing or unbindable target (API: 422).
    """
    asset = session.get(WorkflowDefinitionAsset, workflow_id, populate_existing=True)
    if asset is None:
        raise ValueError(f"referenced workflow '{workflow_id}' does not exist")
    if asset.kind != "chat":
        raise ValueError(
            f"workflow '{workflow_id}' is kind='{asset.kind}'; engine='workflow' apps bind chat workflows only"
        )
    if asset.status != "published":
        raise ValueError(f"workflow '{workflow_id}' is not published; publish it before binding it to an app")


def _load_published_chat_snapshot(
    session: Session, workflow_id: str, version: int | None = None
) -> tuple[WorkflowDefinition, str]:
    """Verify the requested pin, or select the latest immutable published chat snapshot."""
    if session.get(WorkflowDefinitionAsset, workflow_id, populate_existing=True) is None:
        raise ValueError(f"workflow not found: {workflow_id}")
    statement = select(WorkflowVersionAsset).where(WorkflowVersionAsset.workflow_id == workflow_id)
    if version is not None:
        statement = statement.where(WorkflowVersionAsset.version == version)
    snapshots = session.exec(statement.order_by(col(WorkflowVersionAsset.version).desc())).all()
    for snapshot in snapshots:
        # Check every encountered body, including drafts; corruption must never
        # silently choose an older apparently usable snapshot.
        definition = _load_version_definition(session, workflow_id, snapshot.version)
        if definition.status == "published" and definition.kind == "chat":
            return definition, snapshot.body_hash
    raise ValueError("published chat workflow snapshot not found; republish the workflow and AgentApp")


def _validate_published_chat_snapshot(session: Session, definition: WorkflowDefinition) -> ValidationReport:
    """Apply the publish gate to this historical root and only its exact pinned closure."""
    selected = {(definition.workflow_id, definition.version): definition}
    pending: list[tuple[WorkflowDefinition, tuple[str, ...] | None]] = [(definition, None)]
    pin_issues: list[ValidationIssue] = []
    while pending:
        parent, root_path = pending.pop()
        for index, node in enumerate(parent.nodes):
            if node.type != "subworkflow":
                continue
            path = root_path or ("nodes", str(index))
            try:
                key = _pinned_reference(node)
            except ValueError:
                pin_issues.append(
                    ValidationIssue(
                        code="SUBWORKFLOW_CONFIG_INVALID",
                        path=(*path, "config", "version"),
                        phase=Phase.publish,
                        message=f"历史依赖（{'/'.join(path)}）：缺少有效的显式版本 pin",
                    )
                )
                continue
            if key in selected:
                continue
            try:
                child = _load_version_definition(session, *key)
            except ValueError:
                # Leave this exact version unavailable. The validator locates
                # the missing dependency at its root call site.
                continue
            selected[key] = child
            pending.append((child, path))
    descendants = [child for key, child in selected.items() if key != (definition.workflow_id, definition.version)]
    ctx = ValidationContext(phase=Phase.publish, max_nesting_depth=settings.WORKFLOW_SUBWORKFLOW_MAX_DEPTH)
    for child in descendants:
        ctx.workflow_versions.setdefault(child.workflow_id, {})[child.version] = child
        meta = ctx.known_workflows.get(child.workflow_id)
        if meta is None:
            meta = WorkflowMeta(workflow_id=child.workflow_id, kind=child.kind, status=child.status)
            ctx.known_workflows[child.workflow_id] = meta
        meta.versions.append(child.version)
        if child.kind == "chat":
            ctx.chat_workflow_ids.add(child.workflow_id)
    report = validate_definition(definition, ctx)
    report.issues.extend(pin_issues)
    return report


def _workflow_pin_fingerprint(workflow_id: str, version: int, body_hash: str) -> str:
    """Identify the immutable pin even when two versions contain identical content."""
    return hashlib.sha256(f"{workflow_id}:{version}:{body_hash}".encode("utf-8")).hexdigest()


def execute_pinned_host_workflow(
    workflow_id: str,
    version: int,
    payload: dict[str, Any],
    *,
    run_ctx: RunContext | None = None,
) -> RunResult:
    """Execute an App's published root and immutable closure from a fresh read scope."""
    registry = get_workflow_registry()
    with Session(database_service.engine) as session:
        with _workflow_lock(session, workflow_id):
            definition, _ = _load_published_chat_snapshot(session, workflow_id, version)
            selected = _load_pinned_versions(session, definition)
    with registry._selected_versions(selected, root=(workflow_id, version)):
        with _workflow_trace(workflow_id, run_ctx) as traced_ctx:
            return registry.execute_workflow(workflow_id, payload, run_ctx=traced_ctx)
