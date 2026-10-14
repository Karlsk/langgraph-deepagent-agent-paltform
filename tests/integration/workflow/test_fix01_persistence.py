"""Real PostgreSQL regressions for authoritative version lifecycle (Fix-01-03)."""

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier, Event
from unittest.mock import patch

import pytest
import yaml
from sqlalchemy import event, text
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from app.models.workflow_definition import WorkflowDefinitionAsset, WorkflowVersionAsset
from app.models.workflow_run import WorkflowNodeRunAsset, WorkflowRun
from app.services.agents import workflow_bridge as bridge
from app.workflow import api, dsl, store
from app.workflow.registry import RunResult, WorkflowRegistry
from app.workflow.models import WorkflowNotFoundError
from app.workflow.var_pool import VarPool
from tests.unit.workflow.test_graph_builder import ProbeNode, make_definition
from tests.unit.workflow.test_store import _make_definition

pytestmark = pytest.mark.integration


def test_server_assigns_version_before_render(pg_session: Session, mirror_dir: Path) -> None:
    """Server assigns version before render."""
    definition = _make_definition().model_copy(update={"version": 987})
    store.save_definition(definition, session=pg_session)
    store.save_definition(definition, session=pg_session)
    current = store.load_definition(pg_session, definition.workflow_id)
    snapshots = list(pg_session.exec(select(WorkflowVersionAsset).order_by(WorkflowVersionAsset.version)))
    assert current.version == 2
    assert [row.version for row in snapshots] == [1, 2]
    assert [yaml.safe_load(row.body)["version"] for row in snapshots] == [1, 2]
    assert yaml.safe_load((mirror_dir / "test_wf.yaml").read_text())["version"] == 2
    assert definition.version == 987


def test_commit_failure_preserves_database_registry_and_mirror(pg_session: Session, mirror_dir: Path) -> None:
    """Commit failure preserves database registry and mirror."""
    definition = _make_definition()
    store.save_definition(definition, session=pg_session)
    registry = WorkflowRegistry()
    registry.register_uncompiled(store.load_definition(pg_session, "test_wf"))
    original = (mirror_dir / "test_wf.yaml").read_bytes()
    with patch.object(pg_session, "commit", side_effect=RuntimeError("injected commit failure")):
        with pytest.raises(RuntimeError, match="injected commit"):
            api._save_and_reload(pg_session, definition.model_copy(update={"name": "failed"}))
    assert (mirror_dir / "test_wf.yaml").read_bytes() == original
    assert store.load_definition(pg_session, "test_wf").name == "test workflow"
    assert registry.get_workflow_definition("test_wf").version == 1
    assert len(list(pg_session.exec(select(WorkflowVersionAsset)))) == 1


def test_mirror_failure_does_not_fail_committed_save(pg_session: Session, mirror_dir: Path) -> None:
    """Mirror failure does not fail committed save."""
    with patch.object(store, "_atomic_write", side_effect=OSError("private path")):
        path = store.save_definition(_make_definition(), session=pg_session)
    assert path == mirror_dir / "test_wf.yaml"
    assert store.load_definition(pg_session, "test_wf").version == 1


def test_delete_keeps_history_and_recreate_continues_versions(pg_session: Session, mirror_dir: Path) -> None:
    """Delete keeps history and recreate continues versions."""
    store.save_definition(_make_definition(), session=pg_session)
    assert store.delete_definition_yaml("test_wf", session=pg_session)
    assert len(list(pg_session.exec(select(WorkflowVersionAsset)))) == 1
    store.save_definition(_make_definition(), session=pg_session)
    assert store.load_definition(pg_session, "test_wf").version == 2


def test_concurrent_first_saves_allocate_unique_versions(pg_engine: Engine, mirror_dir: Path) -> None:
    """Concurrent first saves allocate unique versions."""
    barrier = Barrier(2)

    def save() -> None:
        with Session(pg_engine) as session:
            barrier.wait(timeout=5)
            store.save_definition(_make_definition(), session=session)

    with ThreadPoolExecutor(max_workers=2) as executor:
        futures = [executor.submit(save) for _ in range(2)]
        for future in futures:
            future.result(timeout=15)
    with Session(pg_engine) as session:
        assert store.load_definition(session, "test_wf").version == 2
        assert [
            row.version for row in session.exec(select(WorkflowVersionAsset).order_by(WorkflowVersionAsset.version))
        ] == [1, 2]
    assert yaml.safe_load((mirror_dir / "test_wf.yaml").read_text())["version"] == 2


def test_database_children_override_stale_body_and_identity_map(
    pg_session: Session, pg_engine: Engine, mirror_dir: Path
) -> None:
    """Database children override stale body and identity map."""
    store.save_definition(_make_definition(), session=pg_session)
    cached = pg_session.get(WorkflowDefinitionAsset, "test_wf")
    assert cached is not None
    with Session(pg_engine) as writer:
        store.save_definition(_make_definition().model_copy(update={"name": "current"}), session=writer)
        row = writer.get(WorkflowDefinitionAsset, "test_wf")
        row.body = "stale mirror"
        row.content_hash = "stale"
        writer.commit()
    assert store.load_definition(pg_session, "test_wf").name == "current"
    assert store.load_definition(pg_session, "test_wf").version == 2


@pytest.mark.parametrize("newer_save", [False, True])
def test_delayed_publication_cannot_resurrect_deleted_definition(
    pg_engine: Engine, mirror_dir: Path, newer_save: bool
) -> None:
    """Delayed publication cannot resurrect deleted definition."""
    committed, release = Event(), Event()
    registry = WorkflowRegistry()

    def delayed_save() -> None:
        with Session(pg_engine) as session:
            api._save_and_reload(session, _make_definition())
            committed.set()
            assert release.wait(10)
            api._publish_current_definition(session, registry, "test_wf")

    with ThreadPoolExecutor(max_workers=1) as executor:
        old = executor.submit(delayed_save)
        try:
            assert committed.wait(10)
            with Session(pg_engine) as session:
                if newer_save:
                    api._save_and_reload(session, _make_definition().model_copy(update={"name": "newer"}))
                    api._publish_current_definition(session, registry, "test_wf")
                else:
                    assert api._remove_workflow(registry, "test_wf", session=session).existed
        finally:
            release.set()
        old.result(timeout=10)
    if newer_save:
        current = registry.get_workflow_definition("test_wf")
        assert current is not None and current.version == 2 and current.name == "newer"
        assert yaml.safe_load((mirror_dir / "test_wf.yaml").read_text())["version"] == 2
    else:
        assert not registry.has_workflow("test_wf")
        assert not (mirror_dir / "test_wf.yaml").exists()


def test_delete_commit_failure_keeps_current_state(pg_session: Session, mirror_dir: Path) -> None:
    """Delete commit failure keeps current state."""
    store.save_definition(_make_definition(), session=pg_session)
    registry = WorkflowRegistry()
    api._publish_current_definition(pg_session, registry, "test_wf")
    with patch.object(pg_session, "commit", side_effect=RuntimeError("commit failed")):
        with pytest.raises(RuntimeError, match="commit failed"):
            api._remove_workflow(registry, "test_wf", session=pg_session)
    assert store.load_definition(pg_session, "test_wf").version == 1
    assert registry.has_workflow("test_wf")
    assert (mirror_dir / "test_wf.yaml").exists()


def test_delete_mirror_failure_still_clears_current_and_preserves_runs(pg_session: Session, mirror_dir: Path) -> None:
    """Delete mirror failure still clears current and preserves runs."""
    store.save_definition(_make_definition(), session=pg_session)
    pg_session.add(WorkflowRun(workflow_id="test_wf", run_id="retained-run", status="success"))
    pg_session.flush()
    pg_session.add(
        WorkflowNodeRunAsset(run_id="retained-run", node_key="step_one", node_type="probe", status="success")
    )
    pg_session.commit()
    registry = WorkflowRegistry()
    api._publish_current_definition(pg_session, registry, "test_wf")
    with patch.object(Path, "unlink", side_effect=OSError("private path")):
        result = api._remove_workflow(registry, "test_wf", session=pg_session)
    assert result.existed and result.mirror_warning == "WORKFLOW_MIRROR_DELETE_FAILED"
    assert not registry.has_workflow("test_wf")
    assert pg_session.get(WorkflowDefinitionAsset, "test_wf") is None
    assert len(list(pg_session.exec(select(WorkflowRun)))) == 1
    assert len(list(pg_session.exec(select(WorkflowNodeRunAsset)))) == 1
    assert len(list(pg_session.exec(select(WorkflowVersionAsset)))) == 1
    assert (mirror_dir / "test_wf.yaml").exists()


def test_restart_after_commit_before_mirror_or_publication(pg_engine: Engine, mirror_dir: Path) -> None:
    """Restart after commit before mirror or publication."""
    with Session(pg_engine) as session:
        with patch.object(store, "_atomic_write", side_effect=SystemExit("process stopped")):
            with pytest.raises(SystemExit):
                api._save_and_reload(session, _make_definition())
    assert not (mirror_dir / "test_wf.yaml").exists()
    restarted = WorkflowRegistry()
    with Session(pg_engine) as session:
        api._publish_current_definition(session, restarted, "test_wf")
    assert restarted.get_workflow_definition("test_wf").version == 1


@pytest.mark.parametrize("write_kind", ["pending", "flushed", "core"])
def test_caller_writes_survive_session_ownership_rejection(
    pg_session: Session, mirror_dir: Path, write_kind: str
) -> None:
    """Caller writes survive session ownership rejection."""
    row = WorkflowVersionAsset(workflow_id="caller_owned", version=1, body="caller body", body_hash="hash")
    if write_kind == "core":
        pg_session.execute(
            text(
                "INSERT INTO workflow_version (workflow_id, version, body, body_hash) "
                "VALUES ('caller_owned', 1, 'caller body', 'hash')"
            )
        )
    else:
        pg_session.add(row)
        if write_kind == "flushed":
            pg_session.flush()
    original_bind = pg_session.bind
    with pytest.raises(RuntimeError, match="pending writes|write transaction"):
        store.save_definition(_make_definition(), session=pg_session)
    assert pg_session.bind is original_bind
    assert pg_session.in_transaction()
    pg_session.commit()
    assert len(list(pg_session.exec(select(WorkflowVersionAsset)))) == 1
    assert not (mirror_dir / "test_wf.yaml").exists()
    assert pg_session.get(WorkflowDefinitionAsset, "test_wf") is None


def test_clean_read_before_save_and_external_connection_ownership(pg_engine: Engine, mirror_dir: Path) -> None:
    """Clean read before save and external connection ownership."""
    with Session(pg_engine) as session:
        assert session.exec(select(WorkflowVersionAsset)).all() == []
        original_bind = session.bind
        store.save_definition(_make_definition(), session=session)
        assert session.bind is original_bind
    with pg_engine.connect() as connection:
        with Session(connection) as session:
            store.save_definition(_make_definition(), session=session)
            assert session.bind is connection and not connection.closed
        assert connection.execute(text("SELECT 1")).scalar_one() == 1


@pytest.mark.parametrize("fail_commit", [False, True])
def test_pinned_advisory_lock_survives_commit_and_is_released(
    pg_engine: Engine, mirror_dir: Path, fail_commit: bool
) -> None:
    """Pinned advisory lock survives commit and is released."""
    with Session(pg_engine) as session, pg_engine.connect() as observer:
        original_bind = session.bind
        with store._workflow_lock(session, "test_wf"):
            session.execute(text("SELECT 1"))
            session.commit()
            assert (
                observer.execute(text("SELECT count(*) FROM pg_locks WHERE locktype = 'advisory'")).scalar_one() == 1
            )
            observer.rollback()
            if fail_commit:
                with patch.object(session, "commit", side_effect=RuntimeError("commit failed")):
                    with pytest.raises(RuntimeError):
                        store.save_definition(_make_definition(), session=session)
            else:
                store.save_definition(_make_definition(), session=session)
            assert session.bind is not original_bind
        assert session.bind is original_bind
        assert observer.execute(text("SELECT count(*) FROM pg_locks WHERE locktype = 'advisory'")).scalar_one() == 0
    # A later independent owner must make progress after either path.
    with Session(pg_engine) as session:
        store.save_definition(_make_definition(), session=session)


def test_reconstruction_holds_lock_across_parent_and_children(pg_engine: Engine, mirror_dir: Path) -> None:
    """Reconstruction holds lock across parent and children."""
    with Session(pg_engine) as session:
        store.save_definition(_make_definition(), session=session)
    parent_read, release_read, writer_started, writer_done = Event(), Event(), Event(), Event()

    def pause_parent(connection: object, cursor: object, statement: str, *args: object) -> None:
        if statement.startswith("SELECT workflows.") and not parent_read.is_set():
            parent_read.set()
            assert release_read.wait(10)

    def read() -> object:
        with Session(pg_engine) as session:
            return store.load_definition(session, "test_wf")

    def write() -> None:
        writer_started.set()
        with Session(pg_engine) as session:
            replacement = _make_definition().model_copy(deep=True, update={"name": "next"})
            replacement.nodes[0].inputs = {"result": "changed"}
            store.save_definition(replacement, session=session)
        writer_done.set()

    event.listen(pg_engine, "after_cursor_execute", pause_parent)
    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            reader = executor.submit(read)
            try:
                assert parent_read.wait(10)
                writer = executor.submit(write)
                assert writer_started.wait(10)
                assert not writer_done.wait(0.1)
            finally:
                release_read.set()
            before = reader.result(timeout=10)
            writer.result(timeout=10)
    finally:
        event.remove(pg_engine, "after_cursor_execute", pause_parent)
    assert before.version == 1 and before.name == "test workflow"
    assert before.nodes[0].inputs == {"result": "one"}
    with Session(pg_engine) as session:
        after = store.load_definition(session, "test_wf")
    assert after.version == 2 and after.nodes[0].inputs == {"result": "changed"}


def test_delete_clears_registry_before_mirror_io(pg_session: Session, mirror_dir: Path) -> None:
    """Even a slow mirror remover must observe the committed deletion in the cache."""
    store.save_definition(_make_definition(), session=pg_session)
    registry = WorkflowRegistry()
    api._publish_current_definition(pg_session, registry, "test_wf")
    original_remove = store._delete_mirror

    def remove(workflow_id: str) -> bool:
        assert not registry.has_workflow(workflow_id)
        assert pg_session.get(WorkflowDefinitionAsset, workflow_id) is None
        return original_remove(workflow_id)

    with patch.object(store, "_delete_mirror", side_effect=remove):
        result = api._remove_workflow(registry, "test_wf", session=pg_session)
    assert result.existed and result.mirror_deleted


def test_advisory_unlock_failure_invalidates_connection_without_losing_commit(
    pg_engine: Engine, mirror_dir: Path
) -> None:
    """A failed unlock cannot return a still-locked connection to the pool."""

    def fail_unlock(connection: object, cursor: object, statement: str, *args: object) -> None:
        if "pg_advisory_unlock" in statement:
            raise RuntimeError("injected unlock failure")

    with Session(pg_engine) as session:
        original_bind = session.bind
        event.listen(pg_engine, "before_cursor_execute", fail_unlock)
        try:
            store.save_definition(_make_definition(), session=session)
        finally:
            event.remove(pg_engine, "before_cursor_execute", fail_unlock)
        assert session.bind is original_bind
    with pg_engine.connect() as observer:
        assert observer.execute(text("SELECT count(*) FROM pg_locks WHERE locktype = 'advisory'")).scalar_one() == 0
    with Session(pg_engine) as session:
        assert store.load_definition(session, "test_wf").version == 1
        store.save_definition(_make_definition(), session=session)
        assert store.load_definition(session, "test_wf").version == 2


def test_external_transaction_rejection_preserves_callers_connection(pg_engine: Engine, mirror_dir: Path) -> None:
    """A borrowed active transaction remains usable after the operation is rejected."""
    with pg_engine.connect() as connection, connection.begin() as transaction:
        connection.execute(text("SELECT 1"))
        with Session(connection) as session:
            with pytest.raises(RuntimeError, match="external transaction"):
                store.save_definition(_make_definition(), session=session)
            assert transaction.is_active and not connection.closed
            assert connection.execute(text("SELECT 2")).scalar_one() == 2


def test_snapshot_port_shares_allocator_and_normalizes_assigned_version(pg_session: Session, mirror_dir: Path) -> None:
    """Standalone snapshot bodies and subsequent regular saves share one sequence."""
    store.save_definition(_make_definition(), session=pg_session)
    original = list(pg_session.exec(select(WorkflowVersionAsset)))[0].body
    body = yaml.safe_dump(_make_definition().model_copy(update={"version": 987}).model_dump(mode="json"))
    snapshot = store.save_version_snapshot(pg_session, "test_wf", body)
    assert snapshot.version == 2 and yaml.safe_load(snapshot.body)["version"] == 2
    store.save_definition(_make_definition(), session=pg_session)
    assert store.load_definition(pg_session, "test_wf").version == 3
    snapshots = list(pg_session.exec(select(WorkflowVersionAsset).order_by(WorkflowVersionAsset.version)))
    assert snapshots[0].body == original
    assert [yaml.safe_load(row.body)["version"] for row in snapshots] == [1, 2, 3]


def test_host_execution_retains_pinned_child_from_other_worker(pg_engine: Engine, mirror_dir: Path) -> None:
    """Both warm and cold parents use the immutable child snapshot after updates."""
    child = make_definition(
        workflow_id="child",
        outputs=[dsl.FieldDef(key="value", type=dsl.FieldType.str)],
        result_bindings={"a": {"value": {"ref": ["nodes", "a", "outputs", "value"]}}},
    )
    parent = make_definition(
        workflow_id="parent",
        nodes=[
            dsl.Node(
                key="a",
                type="subworkflow",
                config={"workflow_id": "child", "version": 1, "inputs_mapping": {}},
                outputs=child.outputs,
            )
        ],
        outputs=child.outputs,
        result_bindings={"a": {"value": {"ref": ["nodes", "a", "outputs", "value"]}}},
    )
    registry = WorkflowRegistry()
    with Session(pg_engine) as writer:
        store.save_definition(child, session=writer)
        store.save_definition(parent, session=writer)
    with Session(pg_engine) as reader:
        assert bridge._execute_current_workflow(reader, registry, "parent", {}).output == {"value": "from_a"}
    with Session(pg_engine) as writer:
        child.nodes[0].inputs["value"] = "worker two"
        store.save_definition(child, session=writer)
    with Session(pg_engine) as reader:
        assert bridge._execute_current_workflow(reader, registry, "parent", {}).output == {"value": "from_a"}
        assert bridge._execute_current_workflow(reader, WorkflowRegistry(), "parent", {}).output == {"value": "from_a"}
    with Session(pg_engine) as writer:
        with pytest.raises(store._ReferencedWorkflowError):
            store.delete_definition_yaml("child", session=writer)
        # Explicit corruption fixture: P4 correctly prevents this via ordinary
        # deletion. Simulate an out-of-band missing row to retain the stale-cache
        # failure regression, without weakening production deletion protection.
        child_row = writer.get(WorkflowDefinitionAsset, "child")
        assert child_row is not None
        writer.delete(child_row)
        writer.commit()
    with Session(pg_engine) as reader:
        assert bridge._execute_current_workflow(reader, registry, "parent", {}).output == {"value": "from_a"}
        with pytest.raises(WorkflowNotFoundError):
            bridge._execute_current_workflow(reader, registry, "child", {})
    assert not registry.has_workflow("child")


@pytest.mark.parametrize("delete_current", [False, True])
def test_save_new_version_while_old_host_run_is_active(
    pg_engine: Engine, mirror_dir: Path, delete_current: bool
) -> None:
    """A graph in flight holds v1 while new host requests resolve committed v2."""
    definition = make_definition(
        outputs=[dsl.FieldDef(key="value", type=dsl.FieldType.str)],
        result_bindings={"a": {"value": {"ref": ["nodes", "a", "outputs", "value"]}}},
    )
    registry = WorkflowRegistry()
    entered, release = Event(), Event()
    original = ProbeNode.execute

    def blocking_execute(node: ProbeNode, pool: VarPool) -> dict:
        if node._resolved_inputs["value"] == "from_a":
            entered.set()
            assert release.wait(timeout=15)
        return original(node, pool)

    def execute() -> RunResult:
        with Session(pg_engine) as reader:
            return bridge._execute_current_workflow(reader, registry, "wf_test", {})

    with Session(pg_engine) as writer:
        store.save_definition(definition, session=writer)
    with patch.object(ProbeNode, "execute", blocking_execute), ThreadPoolExecutor(max_workers=2) as executor:
        old = executor.submit(execute)
        try:
            assert entered.wait(timeout=5)
            definition.nodes[0].inputs["value"] = "version two"
            with Session(pg_engine) as writer:
                if delete_current:
                    store.delete_definition_yaml("wf_test", session=writer)
                else:
                    store.save_definition(definition, session=writer)
            if delete_current:
                with pytest.raises(WorkflowNotFoundError):
                    executor.submit(execute).result(timeout=5)
                assert not registry.has_workflow("wf_test")
            else:
                new = executor.submit(execute).result(timeout=5)
                assert new.workflow_version == 2
                assert new.output == {"value": "version two"}
        finally:
            release.set()
        previous = old.result(timeout=5)
    assert previous.workflow_version == 1
    assert previous.output == {"value": "from_a"}
