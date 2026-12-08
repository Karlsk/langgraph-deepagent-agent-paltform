"""Atomic pinning, reference protection and cross-ID coordination on PostgreSQL."""

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from time import monotonic
from typing import Any

import pytest
import yaml
from psycopg import OperationalError as ClientOperationalError
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import delete, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from sqlmodel import Session, select

from app.api.v1.auth import get_current_user
from app.api.v1.agent_assets_common import get_db_session
from app.core.config import settings
from app.core.limiter import limiter
from app.models.workflow_definition import (
    WorkflowDefinitionAsset,
    WorkflowEdgeAsset,
    WorkflowNodeAsset,
    WorkflowReferenceAsset,
    WorkflowVersionAsset,
)
from app.services.agents import workflow_bridge
from app.workflow import api, store
from app.workflow.registry import WorkflowRegistry
from app.workflow.validation import Severity
from tests.unit.workflow.p4_fixtures import caller, historical_output_consumer, leaf

pytestmark = pytest.mark.integration


def _observe_dependency_wait(monkeypatch: pytest.MonkeyPatch, workflow_id: str) -> tuple[Event, list[int]]:
    """Observe the second connection immediately before its dependency lock request."""
    entered, pids = Event(), []
    original = store._lock_dependency_writes

    def observe(session: Session) -> None:
        if session.info.get("workflow_lock_id") == workflow_id:
            pids.append(session.connection().execute(text("SELECT pg_backend_pid()")).scalar_one())
            entered.set()
        original(session)

    monkeypatch.setattr(store, "_lock_dependency_writes", observe)
    return entered, pids


def _assert_dependency_blocked(engine: Engine, pid: int) -> None:
    """A server-visible pending advisory request proves actual cross-connection blocking."""
    deadline = monotonic() + 5
    pause = Event()
    with engine.connect() as connection:
        while monotonic() < deadline:
            blocked = connection.execute(
                text(
                    "SELECT EXISTS (SELECT 1 FROM pg_locks WHERE pid=:pid AND locktype='advisory' "
                    "AND classid=1347243059 AND objid=4 AND NOT granted)"
                ),
                {"pid": pid},
            ).scalar_one()
            if blocked:
                return
            pause.wait(0.01)
    pytest.fail("competing connection did not wait on the dependency transaction lock")


@pytest.fixture()
def client(pg_engine: Engine, mirror_dir: Path) -> Iterator[TestClient]:
    """Client."""
    app = FastAPI()
    app.state.workflow_registry = WorkflowRegistry()
    app.state.limiter = limiter
    app.include_router(api.router)

    def database() -> Iterator[Session]:
        with Session(pg_engine) as session:
            yield session

    app.dependency_overrides[get_db_session] = database
    app.dependency_overrides[get_current_user] = lambda: object()
    previous = limiter.enabled
    limiter.enabled = False
    try:
        with TestClient(app) as http:
            yield http
    finally:
        limiter.enabled = previous


def test_api_pins_all_representations_and_protects_delete(
    client: TestClient, pg_session: Session, mirror_dir: Path
) -> None:
    """Api pins all representations and protects delete."""
    child = leaf()
    assert client.put("/workflows/child", json=child.model_dump(mode="json")).status_code == 200
    assert client.put("/workflows/child", json=child.model_dump(mode="json")).status_code == 200
    parent = caller(pin=None)
    parent.nodes[0].outputs = []
    response = client.put("/workflows/parent", json=parent.model_dump(mode="json"))
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["data"]["nodes"][0]["config"]["version"] == 2
    assert data["data"]["nodes"][0]["outputs"] == child.model_dump(mode="json")["outputs"]
    assert data["data"]["metadata"]["warnings"] == [
        {
            "code": "SUBWORKFLOW_VERSION_PINNED",
            "workflow_id": "parent",
            "node_key": "call_child",
            "referenced_id": "child",
            "version": 2,
            "field": "nodes/0/config/version",
        }
    ]
    node = pg_session.exec(
        select(WorkflowNodeAsset).where(
            WorkflowNodeAsset.workflow_id == "parent", WorkflowNodeAsset.name == "call_child"
        )
    ).one()
    snapshot = pg_session.exec(select(WorkflowVersionAsset).where(WorkflowVersionAsset.workflow_id == "parent")).one()
    reference = pg_session.exec(select(WorkflowReferenceAsset)).one()
    assert node.config["version"] == reference.referenced_version == 2
    assert yaml.safe_load(snapshot.body)["nodes"][0]["config"]["version"] == 2
    assert yaml.safe_load((mirror_dir / "parent.yaml").read_text())["nodes"][0]["config"]["version"] == 2
    denied = client.delete("/workflows/child")
    assert denied.status_code == 409
    assert denied.json()["data"]["metadata"]["referenced_by"] == [{"workflow_id": "parent", "node_key": "call_child"}]
    assert (mirror_dir / "child.yaml").exists()
    assert client.delete("/workflows/parent").status_code == 200
    assert client.delete("/workflows/child").status_code == 200


def test_warnings_coexist_and_bad_config_has_zero_persistence(
    client: TestClient, pg_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Warnings coexist and bad config has zero persistence."""
    assert client.put("/workflows/child", json=leaf().model_dump(mode="json")).status_code == 200

    def fail_write(*args: Any) -> None:
        raise OSError("secret sentinel")

    monkeypatch.setattr(store, "_atomic_write", fail_write)
    response = client.put("/workflows/parent", json=caller(pin=None).model_dump(mode="json"))
    assert response.status_code == 200
    assert [warning["code"] for warning in response.json()["data"]["metadata"]["warnings"]] == [
        "SUBWORKFLOW_VERSION_PINNED",
        "WORKFLOW_MIRROR_SYNC_FAILED",
    ]
    assert "secret sentinel" not in response.text
    before = [row.body for row in pg_session.exec(select(WorkflowVersionAsset)).all()]
    invalid = caller(pin=None)
    invalid.nodes[0].config["inherit_input"] = "secret sentinel"
    response = client.put("/workflows/parent", json=invalid.model_dump(mode="json"))
    assert response.status_code == 422
    assert response.json()["data"]["metadata"]["issues"][0]["code"] == "SUBWORKFLOW_CONFIG_INVALID"
    assert "warnings" not in response.json()["data"]["metadata"]
    assert "secret sentinel" not in response.text
    pg_session.expire_all()
    assert [row.body for row in pg_session.exec(select(WorkflowVersionAsset)).all()] == before
    assert len(pg_session.exec(select(WorkflowReferenceAsset)).all()) == 1


@pytest.mark.parametrize("child_id", ["../child", "inner child", "a" * 65])
def test_invalid_child_id_save_reports_config_error_without_writes(
    client: TestClient, pg_session: Session, mirror_dir: Path, child_id: str
) -> None:
    """Persisted parents share the config rule and retain safe diagnostics."""
    assert client.put("/workflows/child", json=leaf().model_dump(mode="json")).status_code == 200
    response = client.put("/workflows/parent", json=caller(child_id=child_id).model_dump(mode="json"))
    assert response.status_code == 422
    assert [issue["code"] for issue in response.json()["data"]["metadata"]["issues"]] == [
        "SUBWORKFLOW_CONFIG_INVALID",
        "NODE_CONFIG_INVALID",
    ]
    assert child_id not in response.text
    pg_session.expire_all()
    assert [row.workflow_id for row in pg_session.exec(select(WorkflowVersionAsset)).all()] == ["child"]
    assert pg_session.exec(select(WorkflowReferenceAsset)).all() == []
    assert not (mirror_dir / "parent.yaml").exists()


def test_reference_failure_rolls_back_all_writes_and_mirror(
    pg_session: Session, mirror_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Reference failure rolls back all writes and mirror."""
    store.save_definition(leaf(), session=pg_session)
    store.save_definition(caller(), session=pg_session)
    before = (mirror_dir / "parent.yaml").read_bytes()
    original = store.rebuild_references

    def fail_after_flush(session: Session, workflow_id: str) -> None:
        original(session, workflow_id)
        raise RuntimeError("projection failure")

    monkeypatch.setattr(store, "rebuild_references", fail_after_flush)
    with pytest.raises(RuntimeError, match="projection failure"):
        store.save_definition(leaf("parent"), session=pg_session)
    assert store.load_definition(pg_session, "parent").nodes[0].type == "subworkflow"
    assert len(pg_session.exec(select(WorkflowVersionAsset)).all()) == 2
    assert len(pg_session.exec(select(WorkflowReferenceAsset)).all()) == 1
    assert (mirror_dir / "parent.yaml").read_bytes() == before


def test_host_depth_configuration_applies_to_save(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Host depth configuration applies to save."""
    assert client.put("/workflows/child", json=leaf().model_dump(mode="json")).status_code == 200
    monkeypatch.setattr(settings, "WORKFLOW_SUBWORKFLOW_MAX_DEPTH", 1)
    response = client.put("/workflows/parent", json=caller().model_dump(mode="json"))
    assert response.status_code == 422
    assert response.json()["data"]["metadata"]["issues"][0]["code"] == "NEST_DEPTH"


@pytest.mark.parametrize("save_first", [True, False])
def test_parent_save_and_child_delete_serialize(
    pg_engine: Engine, mirror_dir: Path, monkeypatch: pytest.MonkeyPatch, save_first: bool
) -> None:
    """Parent save and child delete serialize."""
    with Session(pg_engine) as session:
        store.save_definition(leaf(), session=session)
    reached, release = Event(), Event()
    competing, pids = _observe_dependency_wait(monkeypatch, "child" if save_first else "parent")
    if save_first:
        original = store._load_validation_context

        def paused_context(*args: Any, **kwargs: Any) -> Any:
            result = original(*args, **kwargs)
            reached.set()
            assert release.wait(10)
            return result

        monkeypatch.setattr(store, "_load_validation_context", paused_context)
    else:
        original_delete = store.assert_deletable

        def paused_delete(*args: Any, **kwargs: Any) -> Any:
            result = original_delete(*args, **kwargs)
            reached.set()
            assert release.wait(10)
            return result

        monkeypatch.setattr(store, "assert_deletable", paused_delete)

    def save() -> str:
        with Session(pg_engine) as session:
            try:
                store.save_definition(caller(pin=None), session=session)
            except store._SaveValidationRejected:
                return "422"
        return "saved"

    def remove() -> str:
        with Session(pg_engine) as session:
            try:
                store.delete_definition_yaml("child", session=session)
            except store._ReferencedWorkflowError:
                return "409"
        return "deleted"

    def second() -> str:
        return remove() if save_first else save()

    with ThreadPoolExecutor(max_workers=2) as pool:
        first = pool.submit(save if save_first else remove)
        try:
            assert reached.wait(5)
            other = pool.submit(second)
            assert competing.wait(5)
            _assert_dependency_blocked(pg_engine, pids[0])
            assert not other.done()
        finally:
            release.set()
        assert first.result(timeout=15) == ("saved" if save_first else "deleted")
        assert other.result(timeout=15) == ("409" if save_first else "422")
    with Session(pg_engine) as session:
        assert (session.get(WorkflowDefinitionAsset, "parent") is not None) is save_first
        assert (session.get(WorkflowDefinitionAsset, "child") is not None) is save_first
        assert len(session.exec(select(WorkflowReferenceAsset)).all()) == int(save_first)


@pytest.mark.parametrize("automatic", [True, False])
def test_cross_saves_follow_actual_pin_chains(
    pg_engine: Engine, mirror_dir: Path, monkeypatch: pytest.MonkeyPatch, automatic: bool
) -> None:
    """Cross saves follow actual pin chains."""
    with Session(pg_engine) as session:
        store.save_definition(leaf("A"), session=session)
        store.save_definition(leaf("B"), session=session)
    reached, release = Event(), Event()
    competing, pids = _observe_dependency_wait(monkeypatch, "B")
    original = store._load_validation_context

    def paused(session: Session, definition: Any, **kwargs: Any) -> Any:
        result = original(session, definition, **kwargs)
        if definition.workflow_id == "A":
            reached.set()
            assert release.wait(10)
        return result

    monkeypatch.setattr(store, "_load_validation_context", paused)

    def save(parent: str, child: str) -> str:
        with Session(pg_engine) as session:
            try:
                store.save_definition(caller(parent, child_id=child, pin=None if automatic else 1), session=session)
            except store._SaveValidationRejected as exc:
                assert [i.code for i in exc.report.by_severity(Severity.error)] == ["NEST_CYCLE"]
                return "rejected"
        return "saved"

    with ThreadPoolExecutor(max_workers=2) as pool:
        a = pool.submit(save, "A", "B")
        try:
            assert reached.wait(5)
            b = pool.submit(save, "B", "A")
            assert competing.wait(5)
            _assert_dependency_blocked(pg_engine, pids[0])
        finally:
            release.set()
        assert a.result(timeout=15) == "saved"
        assert b.result(timeout=15) == ("rejected" if automatic else "saved")
    with Session(pg_engine) as session:
        assert len(session.exec(select(WorkflowVersionAsset)).all()) == (3 if automatic else 4)
        assert len(session.exec(select(WorkflowReferenceAsset)).all()) == (1 if automatic else 2)


def test_startup_rebuilds_existing_parents_idempotently_and_isolates_bad_parent(
    pg_engine: Engine, mirror_dir: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    """Startup rebuilds existing parents idempotently and isolates bad parent."""
    with Session(pg_engine) as session:
        store.save_definition(leaf(), session=session)
        store.save_definition(caller(), session=session)
        store.save_definition(caller("bad"), session=session)
        session.exec(delete(WorkflowReferenceAsset))
        bad = session.exec(
            select(WorkflowNodeAsset).where(
                WorkflowNodeAsset.workflow_id == "bad", WorkflowNodeAsset.name == "call_child"
            )
        ).one()
        bad.config = {"workflow_id": "child", "version": None, "inputs_mapping": {}, "password": "never-print-secret"}
        session.commit()
        snapshots = [row.body for row in session.exec(select(WorkflowVersionAsset)).all()]
    monkeypatch.setattr(workflow_bridge.database_service, "engine", pg_engine)
    for _ in range(2):
        workflow_bridge.initialize_host_workflows(WorkflowRegistry())
        with Session(pg_engine) as session:
            assert [
                (row.workflow_id, row.referenced_id, row.referenced_version)
                for row in session.exec(select(WorkflowReferenceAsset)).all()
            ] == [("parent", "child", 1)]
            assert [row.body for row in session.exec(select(WorkflowVersionAsset)).all()] == snapshots
            with pytest.raises(ValueError):
                store.assert_deletable(session, "child")
    assert "never-print-secret" not in caplog.text


@pytest.mark.parametrize("dependency_lock", [False, True])
def test_workflow_startup_sql_bounds_advisory_lock_wait(
    pg_engine: Engine, mirror_dir: Path, monkeypatch: pytest.MonkeyPatch, dependency_lock: bool
) -> None:
    """A concurrent writer cannot indefinitely hold the startup database worker."""
    with Session(pg_engine) as session:
        store.save_definition(leaf(), session=session)
    monkeypatch.setattr(workflow_bridge.database_service, "engine", pg_engine)
    monkeypatch.setattr(settings, "STARTUP_WARMUP_TIMEOUT", 0.1)
    registry = WorkflowRegistry()
    stop = Event()

    with ThreadPoolExecutor(max_workers=1) as pool, Session(pg_engine) as held:
        with store._workflow_lock(held, "other" if dependency_lock else "child"):
            if dependency_lock:
                store._lock_dependency_writes(held)
            worker = pool.submit(workflow_bridge.initialize_host_workflows, registry, stop.is_set)
            with pytest.raises(OperationalError) as failure:
                worker.result(timeout=3)
            assert getattr(failure.value.orig, "sqlstate", None) == "57014"
    assert registry.list_workflows() == []

    monkeypatch.setattr(settings, "STARTUP_WARMUP_TIMEOUT", 2.0)
    workflow_bridge.initialize_host_workflows(registry, stop.is_set)
    assert registry.list_workflows() == ["child"]


def test_workflow_startup_closes_connection_without_a_database_response(
    pg_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An established connection is discarded if it cannot deliver a query response."""
    monkeypatch.setattr(settings, "STARTUP_WARMUP_TIMEOUT", 0.05)
    monkeypatch.setattr(settings, "POSTGRES_CONNECT_TIMEOUT", 0.1)
    args, kwargs = pg_engine.dialect.create_connect_args(pg_engine.url)
    with workflow_bridge._WorkflowStartupConnection.connect(*args, **kwargs) as connection:
        started = monotonic()
        with pytest.raises(ClientOperationalError, match="workflow startup database response timed out"):
            connection.execute("SELECT pg_sleep(3)")
        assert monotonic() - started < 2
        assert connection.closed


@pytest.mark.parametrize("operation", ["snapshot", "startup"])
def test_auxiliary_writers_share_dependency_coordination(
    pg_engine: Engine, mirror_dir: Path, monkeypatch: pytest.MonkeyPatch, operation: str
) -> None:
    """Snapshot insertion and startup repair wait for an in-flight parent save."""
    with Session(pg_engine) as session:
        store.save_definition(leaf(), session=session)
    reached, release = Event(), Event()
    competing, pids = _observe_dependency_wait(monkeypatch, "child")
    original = store._load_validation_context

    def paused(session: Session, definition: Any, **kwargs: Any) -> Any:
        result = original(session, definition, **kwargs)
        if definition.workflow_id == "parent":
            reached.set()
            assert release.wait(10)
        return result

    monkeypatch.setattr(store, "_load_validation_context", paused)

    def save_parent() -> None:
        with Session(pg_engine) as session:
            store.save_definition(caller(pin=None), session=session)

    def auxiliary() -> None:
        with Session(pg_engine) as session:
            if operation == "snapshot":
                store.save_version_snapshot(session, "child", store._render_dsl_body(leaf()))
            else:
                store._rebuild_existing_references(session)

    with ThreadPoolExecutor(max_workers=2) as pool:
        parent = pool.submit(save_parent)
        try:
            assert reached.wait(5)
            writer = pool.submit(auxiliary)
            assert competing.wait(5)
            _assert_dependency_blocked(pg_engine, pids[0])
        finally:
            release.set()
        parent.result(timeout=15)
        writer.result(timeout=15)
    with Session(pg_engine) as session:
        stored = store.load_definition(session, "parent")
        assert stored.nodes[0].config["version"] == 1
        assert len(session.exec(select(WorkflowReferenceAsset)).all()) == 1
        assert len(session.exec(select(WorkflowVersionAsset)).all()) == (3 if operation == "snapshot" else 2)


@pytest.mark.parametrize("damage", ["absent", "hash", "identity", "unpinned_chain"])
def test_bad_dependency_facts_return_422_without_any_parent_writes(
    client: TestClient, pg_session: Session, mirror_dir: Path, damage: str
) -> None:
    """Missing/corrupt facts become safe located validation outcomes, not a 500 or pin fallback."""
    assert client.put("/workflows/child", json=leaf().model_dump(mode="json")).status_code == 200
    snapshot = pg_session.exec(select(WorkflowVersionAsset)).one()
    if damage == "absent":
        pg_session.delete(snapshot)
    elif damage == "hash":
        snapshot.body_hash = "0" * 64
    else:
        corrupt = leaf("wrong-id") if damage == "identity" else caller("child", child_id="missing", pin=None)
        snapshot.body = store._render_dsl_body(corrupt)
        snapshot.body_hash = store._sha256(snapshot.body)
    pg_session.commit()
    before = len(pg_session.exec(select(WorkflowVersionAsset)).all())
    response = client.put("/workflows/parent", json=caller(pin=None).model_dump(mode="json"))
    assert response.status_code == 422
    metadata = response.json()["data"]["metadata"]
    expected = "SUBWORKFLOW_CONFIG_INVALID" if damage == "unpinned_chain" else "SUBWORKFLOW_NOT_FOUND"
    assert metadata["issues"][0]["code"] == expected
    assert "warnings" not in metadata
    pg_session.expire_all()
    assert len(pg_session.exec(select(WorkflowVersionAsset)).all()) == before
    assert pg_session.get(WorkflowDefinitionAsset, "parent") is None
    assert pg_session.exec(select(WorkflowReferenceAsset)).all() == []
    assert not (mirror_dir / "parent.yaml").exists()


def test_stale_historical_outputs_reject_new_parent_without_any_writes(
    client: TestClient, pg_session: Session, mirror_dir: Path
) -> None:
    """Adopting a legacy snapshot must validate the actual selected output types."""
    store.save_definition(leaf("grandchild"), session=pg_session)
    child = historical_output_consumer()
    # Seed pre-P4 data once, consistently in current rows and a fresh snapshot.
    # This bypass is test-only: normal save already rejects this stale contract.
    with store._workflow_lock(pg_session, "child"):
        store._lock_dependency_writes(pg_session)
        store._upsert_dsl_definition(pg_session, child, store._render_dsl_body(child))
        pg_session.commit()
    tables = (
        WorkflowDefinitionAsset,
        WorkflowNodeAsset,
        WorkflowEdgeAsset,
        WorkflowVersionAsset,
        WorkflowReferenceAsset,
    )
    before = [[row.model_dump() for row in pg_session.exec(select(table)).all()] for table in tables]
    mirrors = {path.name: path.read_bytes() for path in mirror_dir.iterdir()}
    parent = caller(pin=None)
    parent.outputs = [field.model_copy(deep=True) for field in child.outputs]
    response = client.put("/workflows/parent", json=parent.model_dump(mode="json"))
    assert response.status_code == 422
    metadata = response.json()["data"]["metadata"]
    assert [issue["code"] for issue in metadata["issues"]] == [
        "OUTPUT_BINDING_INVALID",
        "REF_NOT_FOUND",
        "REF_TYPE_INCOMPATIBLE",
    ]
    assert metadata["issues"][0]["field"] == "outputs/0"
    assert (
        next(issue for issue in metadata["issues"] if issue["code"] == "REF_TYPE_INCOMPATIBLE")["field"]
        == "nodes/0/config"
    )
    assert "warnings" not in metadata
    pg_session.expire_all()
    after = [[row.model_dump() for row in pg_session.exec(select(table)).all()] for table in tables]
    assert after == before
    assert {path.name: path.read_bytes() for path in mirror_dir.iterdir()} == mirrors
