"""Persistent pinned versions remain authoritative with cold process registries."""

from pathlib import Path

import pytest
from sqlmodel import Session, select

from app.models.workflow_definition import WorkflowVersionAsset
from app.services.agents import workflow_bridge as bridge
from app.workflow import store
from app.workflow.dsl import FieldDef, FieldType
from app.workflow.models import WorkflowNotFoundError
from app.workflow.registry import WorkflowRegistry
from tests.unit.workflow.p4_fixtures import caller, leaf

pytestmark = pytest.mark.integration


def test_cold_host_runs_old_pin_after_child_publication(pg_session: Session, mirror_dir: Path) -> None:
    """Cold host runs old pin after child publication."""
    store.save_definition(leaf(value="old"), session=pg_session)
    store.save_definition(caller(), session=pg_session)
    store.save_definition(leaf(value="new"), session=pg_session)
    result = bridge._execute_current_workflow(pg_session, WorkflowRegistry(), "parent", {})
    assert result.status == "success", result.error_message
    assert result.output == {"value": "old"}


def test_corrupt_snapshot_never_falls_back_to_warm_registry(pg_session: Session, mirror_dir: Path) -> None:
    """Corrupt snapshot never falls back to warm registry."""
    store.save_definition(leaf(value="old"), session=pg_session)
    store.save_definition(caller(), session=pg_session)
    registry = WorkflowRegistry()
    assert bridge._execute_current_workflow(pg_session, registry, "parent", {}).status == "success"
    snapshot = pg_session.exec(select(WorkflowVersionAsset).where(WorkflowVersionAsset.workflow_id == "child")).one()
    snapshot.body_hash = "corrupt"
    pg_session.add(snapshot)
    pg_session.commit()
    with pytest.raises(ValueError, match="hash mismatch"):
        bridge._execute_current_workflow(pg_session, registry, "parent", {})


def test_historical_root_runs_deleted_child_snapshot(pg_session: Session, mirror_dir: Path) -> None:
    """Historical root runs deleted child snapshot."""
    store.save_definition(leaf(value="old"), session=pg_session)
    store.save_definition(caller(), session=pg_session)
    old_parent = store._load_version_definition(pg_session, "parent", 1)
    store.save_definition(leaf("parent", value="replacement parent"), session=pg_session)
    store.delete_definition_yaml("child", session=pg_session)
    registry = WorkflowRegistry()
    with pytest.raises(WorkflowNotFoundError):
        bridge._execute_current_workflow(pg_session, registry, "child", {})
    selected = bridge._load_pinned_versions(pg_session, old_parent)
    with registry._selected_versions(selected, root=("parent", 1)):
        assert registry.execute_workflow("parent", {}).output == {"value": "old"}
    store.save_definition(leaf(value="reborn"), session=pg_session)
    selected = bridge._load_pinned_versions(pg_session, old_parent)
    with registry._selected_versions(selected, root=("parent", 1)):
        assert registry.execute_workflow("parent", {}).output == {"value": "old"}
    assert bridge._execute_current_workflow(pg_session, registry, "child", {}).output == {"value": "reborn"}


def test_historical_stale_outputs_pass_same_contract_at_save_and_run(pg_session: Session, mirror_dir: Path) -> None:
    """A coherent historical snapshot stays unchanged while its selected child supplies outputs."""
    store.save_definition(leaf("grandchild", value="historical"), session=pg_session)
    middle = caller("child", child_id="grandchild")
    middle.nodes[0].outputs = [FieldDef(key="value", type=FieldType.int)]
    # Explicit legacy fixture: create a NEW coherent snapshot and current rows,
    # never mutate immutable history to bypass today's output normalization.
    with store._workflow_lock(pg_session, "child"):
        store._lock_dependency_writes(pg_session)
        store._upsert_dsl_definition(pg_session, middle, store._render_dsl_body(middle))
        pg_session.commit()
    before = store._load_version_definition(pg_session, "child", 1)
    store.save_definition(caller(), session=pg_session)
    result = bridge._execute_current_workflow(pg_session, WorkflowRegistry(), "parent", {})
    assert result.status == "success", result.error_message
    assert result.output == {"value": "historical"}
    assert store._load_version_definition(pg_session, "child", 1) == before
