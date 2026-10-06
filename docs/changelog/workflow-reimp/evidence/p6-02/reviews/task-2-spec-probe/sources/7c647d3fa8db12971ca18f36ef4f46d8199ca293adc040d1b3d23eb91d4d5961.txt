"""Persistent pinned versions remain authoritative with cold process registries."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from typing import Any
from unittest.mock import Mock

import pytest
import yaml
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from app.models.workflow_definition import WorkflowDefinitionAsset, WorkflowReferenceAsset, WorkflowVersionAsset
from app.models.workflow_run import WorkflowRun
from app.services.agents import workflow_bridge as bridge
from app.services.workflow.db_run_recorder import DbRunRecorder
from app.workflow import store
from app.workflow.dsl import FieldDef, FieldType, WorkflowDefinition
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
    assert not pg_session.in_transaction()
    assert "workflow_lock_id" not in pg_session.info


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


@pytest.mark.parametrize("write_kind", ["pending", "flushed", "core"])
def test_host_selection_rejects_caller_writes_without_discarding_them(
    pg_session: Session, mirror_dir: Path, write_kind: str
) -> None:
    """Host read cleanup must never roll back caller-owned writes."""
    store.save_definition(leaf(), session=pg_session)
    row = WorkflowVersionAsset(workflow_id="caller_owned", version=1, body="owned", body_hash="hash")
    if write_kind == "core":
        pg_session.execute(
            text(
                "INSERT INTO workflow_version (workflow_id, version, body, body_hash) "
                "VALUES ('caller_owned', 1, 'owned', 'hash')"
            )
        )
    else:
        pg_session.add(row)
        if write_kind == "flushed":
            pg_session.flush()
    original_bind = pg_session.bind
    with pytest.raises(RuntimeError, match="pending writes|write transaction"):
        bridge._execute_current_workflow(pg_session, WorkflowRegistry(), "child", {})
    assert pg_session.bind is original_bind
    assert pg_session.in_transaction()
    pg_session.commit()
    assert (
        pg_session.exec(select(WorkflowVersionAsset).where(WorkflowVersionAsset.workflow_id == "caller_owned"))
        .one()
        .body
        == "owned"
    )


def test_host_selection_rejects_explicit_transaction_without_ending_it(pg_engine: Engine, mirror_dir: Path) -> None:
    """An explicit Session transaction remains active after host selection refusal."""
    with Session(pg_engine) as session, session.begin() as transaction:
        assert session.exec(text("SELECT 1")).scalar_one() == 1
        with pytest.raises(RuntimeError, match="explicit transaction"):
            bridge._execute_current_workflow(session, WorkflowRegistry(), "child", {})
        assert transaction.is_active
        assert session.exec(text("SELECT 2")).scalar_one() == 2


def test_host_selection_preserves_external_connection_transaction(pg_engine: Engine, mirror_dir: Path) -> None:
    """A borrowed connection's transaction cannot be ended by the host read scope."""
    with pg_engine.connect() as connection, connection.begin() as transaction:
        connection.execute(text("SELECT 1"))
        with Session(connection) as session:
            with pytest.raises(RuntimeError, match="external transaction"):
                bridge._execute_current_workflow(session, WorkflowRegistry(), "child", {})
            assert transaction.is_active and not connection.closed
            assert connection.execute(text("SELECT 2")).scalar_one() == 2


def test_host_selection_closes_its_clean_read_before_business(pg_session: Session, mirror_dir: Path) -> None:
    """A harmless caller read and host snapshot reads leave no transaction after invocation."""
    store.save_definition(leaf(), session=pg_session)
    store.save_definition(caller(), session=pg_session)
    assert pg_session.exec(select(WorkflowVersionAsset)).all()
    assert pg_session.in_transaction()
    original_bind = pg_session.bind
    result = bridge._execute_current_workflow(pg_session, WorkflowRegistry(), "parent", {})
    assert result.status == "success", result.error_message
    assert result.output == {"value": "v1"}
    assert pg_session.bind is original_bind
    assert not pg_session.in_transaction()
    assert "workflow_lock_id" not in pg_session.info


@pytest.mark.parametrize("first_operation", ["put", "publish"])
def test_put_and_publish_serialize_under_shared_lock(
    pg_engine: Engine,
    pg_session: Session,
    mirror_dir: Path,
    first_operation: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The second operation cannot allocate or commit until the first releases its ID lock."""
    store.save_definition(leaf(), session=pg_session)
    entered, release, attempted = Event(), Event(), Event()
    original = store._upsert_dsl_definition

    def held_upsert(
        session: Session, definition: WorkflowDefinition, body: str, **kwargs: Any
    ) -> WorkflowDefinitionAsset:
        if definition.version == 2:
            entered.set()
            assert release.wait(5), "test did not release first write"
        return original(session, definition, body, **kwargs)

    monkeypatch.setattr(store, "_upsert_dsl_definition", held_upsert)

    def operate(operation: str, *, second: bool = False) -> None:
        with Session(pg_engine) as session:
            if second:
                attempted.set()
            if operation == "put":
                store.save_definition(leaf(value="new draft"), session=session)
            else:
                store._publish_definition_committed(session, "child", "release")

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(operate, first_operation)
        assert entered.wait(5)
        second = executor.submit(operate, "publish" if first_operation == "put" else "put", second=True)
        try:
            assert attempted.wait(5)
            assert not second.done()
        finally:
            release.set()
        first.result(timeout=10)
        second.result(timeout=10)
    expected_statuses = (
        ["draft", "draft", "published"] if first_operation == "put" else ["draft", "published", "draft"]
    )
    assert [
        store._load_version_definition(pg_session, "child", version).status for version in (1, 2, 3)
    ] == expected_statuses
    current = store.load_definition(pg_session, "child")
    assert current.version == 3 and current.status == expected_statuses[-1]
    assert (mirror_dir / "child.yaml").read_text() == store._render_dsl_body(current)


def test_publish_commit_failure_preserves_draft_snapshot_and_references(
    pg_session: Session, mirror_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Even a late commit failure rolls back three tables, history and projection together."""
    store.save_definition(leaf(), session=pg_session)
    before = (mirror_dir / "child.yaml").read_bytes()
    with monkeypatch.context() as patcher:
        patcher.setattr(pg_session, "commit", Mock(side_effect=RuntimeError("commit failure")))
        with pytest.raises(RuntimeError, match="commit failure"):
            store._publish_definition_committed(pg_session, "child", None)
    assert pg_session.exec(select(WorkflowVersionAsset)).one().version == 1
    current = pg_session.get(WorkflowDefinitionAsset, "child")
    assert current is not None and current.status == "draft" and current.version == 1
    assert (mirror_dir / "child.yaml").read_bytes() == before
    assert "workflow_lock_id" not in pg_session.info


def test_repeated_postgres_publish_returns_exact_timestamp_without_commit(
    pg_session: Session, mirror_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """PostgreSQL timestamp and version are reused and repeat has no persistence path."""
    store.save_definition(leaf(), session=pg_session)
    first = store._publish_definition_committed(pg_session, "child", "first")
    with monkeypatch.context() as patcher:
        patcher.setattr(pg_session, "commit", Mock(side_effect=AssertionError("must not commit")))
        patcher.setattr(store, "_atomic_write", Mock(side_effect=AssertionError("must not mirror")))
        second = store._publish_definition_committed(pg_session, "child", "ignored")
    assert second.no_change and second.version == first.version
    assert second.published_at == first.published_at


def test_failed_parent_publish_restores_existing_pinned_reference_rows(
    pg_session: Session, mirror_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A late failure restores the original reference rows, current definition and all snapshots."""
    store.save_definition(leaf(), session=pg_session)
    published_child = store._publish_definition_committed(pg_session, "child", "child release")
    store.save_definition(caller(pin=published_child.version), session=pg_session)
    before_current = store.load_definition(pg_session, "parent")
    before_references = [row.model_dump() for row in pg_session.exec(select(WorkflowReferenceAsset)).all()]
    before_snapshots = [
        row.model_dump()
        for row in pg_session.exec(select(WorkflowVersionAsset).order_by(WorkflowVersionAsset.id)).all()
    ]
    before_mirror = (mirror_dir / "parent.yaml").read_bytes()
    assert len(before_references) == 1
    assert before_references[0]["referenced_id"] == "child"
    assert before_references[0]["referenced_version"] == published_child.version
    assert before_current.status == "draft" and before_current.version == 1
    reached_commit = []

    def fail_after_reference_rebuild() -> None:
        pending_current = store._load_definition(pg_session, "parent")
        pending_reference = pg_session.exec(select(WorkflowReferenceAsset)).one()
        assert pending_current.status == "published" and pending_current.version == 2
        assert pending_reference.id != before_references[0]["id"]
        assert store._load_version_definition(pg_session, "parent", 2) == pending_current
        reached_commit.append(True)
        raise RuntimeError("late parent publication failure")

    with monkeypatch.context() as patcher:
        patcher.setattr(pg_session, "commit", fail_after_reference_rebuild)
        with pytest.raises(RuntimeError, match="late parent publication failure"):
            store._publish_definition_committed(pg_session, "parent", "must roll back")
    assert reached_commit == [True]
    assert store.load_definition(pg_session, "parent") == before_current
    assert [row.model_dump() for row in pg_session.exec(select(WorkflowReferenceAsset)).all()] == before_references
    assert [
        row.model_dump()
        for row in pg_session.exec(select(WorkflowVersionAsset).order_by(WorkflowVersionAsset.id)).all()
    ] == before_snapshots
    assert (mirror_dir / "parent.yaml").read_bytes() == before_mirror


def test_old_run_snapshot_replays_after_put_and_publish(
    pg_engine: Engine, pg_session: Session, mirror_dir: Path
) -> None:
    """Replay the audited root snapshot on a cold registry after current behavior changes."""
    store.save_definition(leaf(value="original"), session=pg_session)
    registry = WorkflowRegistry(recorder=DbRunRecorder(lambda: Session(pg_engine)))
    old = bridge._execute_current_workflow(pg_session, registry, "child", {})
    old_row = pg_session.exec(select(WorkflowRun).where(WorkflowRun.run_id == old.run_id)).one()
    snapshot = old_row.definition_snapshot
    assert snapshot is not None
    store.save_definition(leaf(value="replacement"), session=pg_session)
    published = store._publish_definition_committed(pg_session, "child", None)
    current = bridge._execute_current_workflow(pg_session, registry, "child", {})
    historical = WorkflowDefinition.model_validate(yaml.safe_load(snapshot))
    selected = bridge._load_pinned_versions(pg_session, historical)
    cold = WorkflowRegistry(recorder=DbRunRecorder(lambda: Session(pg_engine)))
    with cold._selected_versions(selected, root=(historical.workflow_id, historical.version)):
        replay = cold.execute_workflow(historical.workflow_id, old_row.input_data)
    assert old.status == current.status == replay.status == "success"
    assert old.output == replay.output == {"value": "original"}
    assert current.output == {"value": "replacement"}
    pg_session.expire_all()
    rows = pg_session.exec(select(WorkflowRun).order_by(WorkflowRun.id)).all()
    assert [row.workflow_version for row in rows] == [1, published.version, 1]
    assert all(row.status == "success" for row in rows)
    assert rows[0].definition_snapshot == snapshot == rows[2].definition_snapshot
