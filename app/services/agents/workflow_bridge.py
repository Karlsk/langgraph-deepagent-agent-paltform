"""Host-level bridge handing the process WorkflowRegistry to the runtime layer.

``get_runtime`` builds a ``WorkflowAppRuntime`` outside any request/app scope,
so it cannot reach ``app.state.workflow_registry`` directly. The composition
root (``app/main.py``) injects the registry here at startup; the runtime reads
it back. This seam lives in the host layer (``app/services/agents``) on purpose:
the workflow engine (``app/workflow``) must never hold process-global state.
"""

from typing import Any

import structlog
from sqlmodel import Session, select

from app.core.config import settings
from app.core.workflow_tracing import _workflow_trace
from app.models.workflow_definition import WorkflowDefinitionAsset
from app.services.database import database_service
from app.workflow.dsl import WorkflowDefinition
from app.workflow.models import WorkflowNotFoundError
from app.workflow.ports import RunContext
from app.workflow.registry import RunResult, WorkflowRegistry
from app.workflow.store import _rebuild_existing_references, _workflow_lock, load_definition

logger = structlog.get_logger(__name__)

_REGISTRY: WorkflowRegistry | None = None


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
) -> tuple[RunResult, WorkflowDefinition]:
    """Refresh the reachable current definitions, then run outside all DB locks.

    Each ID has its own consistency boundary; this is not a global snapshot.
    Retain the actual selected tree for the entire invocation so concurrent
    publication cannot redirect its root or an intermediate into unvisited cache.
    The existing registry owns nested version/rule semantics. The host only
    ensures stale process entries cannot hide committed updates or deletions.
    """
    pending = [workflow_id]
    selected: dict[str, WorkflowDefinition | None] = {}
    while pending:
        current_id = pending.pop()
        if current_id in selected:
            continue
        definition = _refresh_current_definition(session, registry, current_id)
        selected[current_id] = definition
        if definition is None:
            if current_id == workflow_id:
                raise WorkflowNotFoundError(f"workflow not found: {workflow_id}")
            continue
        for node in definition.nodes:
            child_id = node.config.get("workflow_id")
            if node.type == "subworkflow" and isinstance(child_id, str) and child_id.strip():
                pending.append(child_id.strip())
    with registry._selected_definitions(selected):
        definition = selected[workflow_id]
        if definition is None:
            raise WorkflowNotFoundError(f"workflow not found: {workflow_id}")
        with _workflow_trace(workflow_id, run_ctx) as traced_ctx:
            return registry.execute_workflow(workflow_id, payload, run_ctx=traced_ctx), definition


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
