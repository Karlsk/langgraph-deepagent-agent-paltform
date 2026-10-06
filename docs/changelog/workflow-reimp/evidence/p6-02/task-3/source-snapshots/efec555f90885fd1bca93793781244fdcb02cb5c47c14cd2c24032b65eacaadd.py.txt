"""Explicitly seed pre-P5 chat definitions for existing runtime audit regressions."""

from sqlmodel import Session

from app.workflow import store
from app.workflow.dsl import WorkflowDefinition


def seed_legacy_chat_definition(session: Session, definition: WorkflowDefinition) -> None:
    """Seed a consistent current definition and new snapshot without the save gate.

    Pre-P5 chat execution still consumes declared input.messages. Such old
    definitions are intentionally not save-valid (KIND_INPUTS_FORBIDDEN). These
    tests cover existing audit/tracing behavior, not permission to save them.
    Keep current rows, body/hash and a fresh immutable snapshot consistent;
    never edit an existing historical version to create this fixture.
    """
    assert definition.kind == "chat"
    assert all(node.config.get("version") == 1 for node in definition.nodes if node.type == "subworkflow")
    with store._workflow_lock(session, definition.workflow_id):
        store._lock_dependency_writes(session)
        stored = definition.model_copy(
            deep=True, update={"version": store._next_version(session, definition.workflow_id)}
        )
        store._upsert_dsl_definition(session, stored, store._render_dsl_body(stored))
        session.commit()
