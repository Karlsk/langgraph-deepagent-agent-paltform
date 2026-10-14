"""PostgreSQL acceptance for manual mirror sync, auth and same-ID races."""

from __future__ import annotations

from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from io import StringIO
from pathlib import Path
import traceback
from threading import Event, get_ident
from time import monotonic
from typing import Any
from unittest.mock import Mock

import pytest
import structlog
import yaml
from pydantic import ValidationError
from fastapi import FastAPI
from fastapi.testclient import TestClient
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy import event, text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from sqlmodel import Session, select

from app.api.v1.agent_assets_common import get_db_session
from app.api.v1.auth import get_current_user
from app.core.config import settings
from app.models.workflow_definition import WorkflowDefinitionAsset, WorkflowVersionAsset
from app.services.agents import workflow_bridge as bridge
from app.workflow import api, store
from app.workflow.node_types import builtin_node_descriptor
from app.workflow.registry import WorkflowRegistry
from tests.unit.workflow.test_api_auth import _make_user
from tests.unit.workflow.test_store import _make_definition

pytestmark = pytest.mark.integration


def _wait_for_advisory_wait(engine: Engine, holder_pid: int) -> None:
    """Observe a real ungranted advisory lock blocked by the known live holder.

    A worker's earlier Session SELECT may use another pooled connection after
    the store rolls back its clean read transaction. Match pg_locks and the
    blocking PID instead of trusting that stale Session PID or a ready Event.
    """
    deadline = monotonic() + 8
    pause = Event()
    with engine.connect() as observer:
        while monotonic() < deadline:
            waiting = observer.execute(
                text("""
                SELECT waiting.pid
                FROM pg_locks AS waiting
                JOIN pg_locks AS held
                  ON held.locktype = waiting.locktype
                 AND held.database IS NOT DISTINCT FROM waiting.database
                 AND held.classid = waiting.classid
                 AND held.objid = waiting.objid
                 AND held.objsubid = waiting.objsubid
                WHERE waiting.locktype = 'advisory'
                  AND NOT waiting.granted AND held.granted
                  AND held.pid = :holder_pid
                  AND held.pid = ANY(pg_blocking_pids(waiting.pid))
            """),
                {"holder_pid": holder_pid},
            ).first()
            observer.rollback()
            if waiting is not None:
                assert waiting.pid != holder_pid
                return
            pause.wait(0.02)
    pytest.fail("worker never entered PostgreSQL advisory-lock wait before release")


@pytest.fixture()
def sync_client(pg_engine: Engine, mirror_dir: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """Real DB/admin/limiter wiring, with no available registry dependency."""
    app = FastAPI()
    app.state.limiter = api.limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)  # pyright: ignore[reportArgumentType]
    app.include_router(api.router)

    def session_dependency() -> Iterator[Session]:
        with Session(pg_engine) as session:
            yield session

    async def user_dependency() -> object:
        return _make_user(1, "sync_admin")

    app.dependency_overrides[get_db_session] = session_dependency
    app.dependency_overrides[get_current_user] = user_dependency
    api.limiter.reset()
    try:
        with TestClient(app) as client:
            yield client
    finally:
        api.limiter.reset()


def test_same_hash_does_not_replace(pg_session: Session, mirror_dir: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """A canonical PostgreSQL-backed mirror retains bytes, inode and mtime."""
    path = store.save_definition(_make_definition(), session=pg_session)
    before = path.stat()
    write = Mock(side_effect=AssertionError("unchanged mirror replaced"))
    monkeypatch.setattr(store, "_atomic_write", write)
    report = store.sync_workflow_mirrors(pg_session, ["test_wf"])
    assert report.ok and report.items[0].status == "unchanged"
    assert path.stat().st_mtime_ns == before.st_mtime_ns and path.stat().st_ino == before.st_ino
    write.assert_not_called()


@pytest.mark.parametrize("dry_run", [False, True])
def test_api_report_zero_db_writes_registry_calls_and_worker_io(
    sync_client: TestClient,
    pg_session: Session,
    pg_engine: Engine,
    mirror_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    dry_run: bool,
) -> None:
    """All statuses use a worker, preserve snapshots and need no registry."""
    store.save_definition(_make_definition("same"), session=pg_session)
    stale = store.save_definition(_make_definition("stale"), session=pg_session)
    missing = store.save_definition(_make_definition("missing"), session=pg_session)
    stale.write_bytes(b"invalid yaml [")
    missing.unlink()
    (mirror_dir / "orphan.yaml").write_text("orphan")
    statements: list[str] = []
    event.listen(pg_engine, "before_cursor_execute", lambda c, cur, s, p, ctx, many: statements.append(s))
    registry = Mock(side_effect=AssertionError("sync touched registry"))
    monkeypatch.setattr(api, "get_registry", registry)
    worker_ids: list[int] = []
    actual = api.sync_workflow_mirrors

    def observed(session: Session, workflow_ids: list[str] | None, *, dry_run: bool) -> store.WorkflowSyncReport:
        worker_ids.append(get_ident())
        return actual(session, workflow_ids, dry_run=dry_run)

    monkeypatch.setattr(api, "sync_workflow_mirrors", observed)
    response = sync_client.post("/workflows/sync", json={"dry_run": dry_run})
    assert response.status_code == 200
    report = response.json()["data"]
    assert report["ok"] is True
    statuses = (
        ["would_create", "orphan", "unchanged", "would_update"]
        if dry_run
        else ["created", "orphan", "unchanged", "updated"]
    )
    assert [item["status"] for item in report["items"]] == statuses
    assert len(report["summary"]) == 7 and sum(report["summary"].values()) == 4
    assert not any(s.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE")) for s in statements)
    assert len(list(pg_session.exec(select(WorkflowVersionAsset)))) == 3
    registry.assert_not_called()

    async def event_loop_thread() -> int:
        return get_ident()

    assert sync_client.portal is not None
    assert worker_ids[0] != sync_client.portal.call(event_loop_thread)


@pytest.mark.parametrize(
    "body", [{"workflow_ids": []}, {"workflow_ids": ["../bad"]}, {"workflow_ids": ["bad\n"]}, {"path": "/private"}]
)
def test_api_validation(sync_client: TestClient, body: dict[str, object]) -> None:
    """Bad selection and arbitrary paths fail before sync."""
    assert sync_client.post("/workflows/sync", json=body).status_code == 422


def test_api_item_failure_is_200(sync_client: TestClient) -> None:
    """Missing selections are isolated in a successful HTTP batch envelope."""
    response = sync_client.post("/workflows/sync", json={"workflow_ids": ["missing"]})
    assert response.status_code == 200
    assert response.json()["data"]["ok"] is False
    assert response.json()["data"]["items"][0]["error"] == "WORKFLOW_NOT_FOUND"


@pytest.mark.parametrize("selection", [None, ["missing"]])
def test_api_database_outage_is_sanitized_503(
    sync_client: TestClient, pg_engine: Engine, selection: list[str] | None
) -> None:
    """Actual DB adapter failure cannot masquerade as an empty successful report."""

    def unavailable(*args: object) -> None:
        raise OperationalError("SELECT", {}, Exception("private password=unsafe"))

    event.listen(pg_engine, "before_cursor_execute", unavailable)
    try:
        response = sync_client.post("/workflows/sync", json={"workflow_ids": selection})
    finally:
        event.remove(pg_engine, "before_cursor_execute", unavailable)
    assert response.status_code == 503
    assert response.json()["data"] is None
    assert "private" not in response.text and "unsafe" not in response.text


def test_api_real_limiter_429(sync_client: TestClient) -> None:
    """Sync's own limit is enforced by slowapi, independently of detail endpoints."""
    limit = int(settings.RATE_LIMIT_ENDPOINTS["workflows_sync"][0].split()[0])
    for _ in range(limit):
        assert sync_client.post("/workflows/sync", json={}).status_code == 200
    assert sync_client.post("/workflows/sync", json={}).status_code == 429


def test_sync_waiting_for_save_reads_latest_version(pg_session: Session, pg_engine: Engine, mirror_dir: Path) -> None:
    """A blocked sync expires its cached identity map only after obtaining the lock."""
    store.save_definition(_make_definition(), session=pg_session)

    def sync() -> store.WorkflowSyncReport:
        with Session(pg_engine) as reader:
            cached = reader.get(WorkflowDefinitionAsset, "test_wf")
            assert cached is not None and cached.version == 1
            return store.sync_workflow_mirrors(reader, ["test_wf"])

    with ThreadPoolExecutor(max_workers=1) as executor:
        with store._workflow_lock(pg_session, "test_wf"):
            future = executor.submit(sync)
            holder_pid = pg_session.connection().execute(text("SELECT pg_backend_pid()")).scalar_one()
            _wait_for_advisory_wait(pg_engine, holder_pid)
            store.save_definition(_make_definition().model_copy(update={"name": "latest"}), session=pg_session)
            (mirror_dir / "test_wf.yaml").write_text("stale")
        report = future.result(timeout=10)
    assert report.items[0].version == 2 and report.items[0].status == "updated"
    mirror = yaml.safe_load((mirror_dir / "test_wf.yaml").read_text())
    assert mirror["version"] == 2 and mirror["name"] == "latest"


@pytest.mark.parametrize("mirror_delete_fails", [False, True])
def test_sync_waiting_for_delete_never_resurrects(
    pg_session: Session,
    pg_engine: Engine,
    mirror_dir: Path,
    monkeypatch: pytest.MonkeyPatch,
    mirror_delete_fails: bool,
) -> None:
    """After a coordinated delete, queued sync reports absent/orphan and leaves cache empty."""
    store.save_definition(_make_definition(), session=pg_session)
    registry = WorkflowRegistry()
    api._publish_current_definition(pg_session, registry, "test_wf")

    def sync() -> store.WorkflowSyncReport:
        with Session(pg_engine) as reader:
            return store.sync_workflow_mirrors(reader, ["test_wf"])

    with ThreadPoolExecutor(max_workers=1) as executor:
        with store._workflow_lock(pg_session, "test_wf"):
            future = executor.submit(sync)
            holder_pid = pg_session.connection().execute(text("SELECT pg_backend_pid()")).scalar_one()
            _wait_for_advisory_wait(pg_engine, holder_pid)
            if mirror_delete_fails:
                monkeypatch.setattr(store, "_delete_mirror", Mock(side_effect=OSError("injected")))
            assert api._remove_workflow(registry, "test_wf", session=pg_session).existed
        report = future.result(timeout=10)
    assert report.items[0].status == ("orphan" if mirror_delete_fails else "failed")
    assert not registry.has_workflow("test_wf")
    assert pg_session.get(WorkflowDefinitionAsset, "test_wf") is None
    assert (mirror_dir / "test_wf.yaml").exists() == mirror_delete_fails


def test_sync_holds_lock_until_replace_before_delete(
    pg_session: Session, pg_engine: Engine, mirror_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Delete waits for in-flight sync publication, then removes the just-written mirror."""
    path = store.save_definition(_make_definition(), session=pg_session)
    path.write_text("stale")
    writing, release = Event(), Event()
    holder_pids: list[int] = []
    actual_write = store._atomic_write
    registry = WorkflowRegistry()
    api._publish_current_definition(pg_session, registry, "test_wf")

    def capture_holder(
        connection: Any, cursor: Any, statement: str, parameters: Any, context: Any, executemany: bool
    ) -> None:
        if statement.startswith("SELECT pg_advisory_lock(") and not holder_pids:
            holder_pids.append(cursor.connection.get_backend_pid())

    event.listen(pg_engine, "after_cursor_execute", capture_holder)

    def paused_write(target: Path, content: str) -> None:
        writing.set()
        assert release.wait(10)
        actual_write(target, content)

    monkeypatch.setattr(store, "_atomic_write", paused_write)

    def sync() -> store.WorkflowSyncReport:
        with Session(pg_engine) as session:
            return store.sync_workflow_mirrors(session, ["test_wf"])

    def delete() -> None:
        with Session(pg_engine) as session:
            assert api._remove_workflow(registry, "test_wf", session=session).existed

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            synced = executor.submit(sync)
            try:
                assert writing.wait(10)
                deleted = executor.submit(delete)
                assert len(holder_pids) == 1
                _wait_for_advisory_wait(pg_engine, holder_pids[0])
            finally:
                release.set()
            assert synced.result(timeout=10).items[0].status == "updated"
            deleted.result(timeout=10)
    finally:
        event.remove(pg_engine, "after_cursor_execute", capture_holder)
    assert not path.exists()
    assert not registry.has_workflow("test_wf")
    assert pg_session.get(WorkflowDefinitionAsset, "test_wf") is None


def test_validation_envelope_never_echoes_arbitrary_input(sync_client: TestClient) -> None:
    """Invalid request values and unknown fields are kept out of the host error envelope."""
    response = sync_client.post(
        "/workflows/sync", json={"workflow_ids": ["private/token=unsafe"], "path": "/private/server"}
    )
    assert response.status_code == 422
    assert "unsafe" not in response.text and "/private/server" not in response.text
    assert response.json()["code"] == 422
    assert response.json()["data"]["metadata"]["issues"]


@pytest.mark.parametrize(
    ("scope", "field", "bad"),
    [
        ("parent", field, bad)
        for field in ("inputs", "outputs", "features", "config", "secrets", "state", "ui_layout")
        for bad in (({}, False, None, "", 0) if field in {"inputs", "outputs"} else ([], False, None, "", 0))
    ]
    + [
        ("node", field, bad)
        for field in ("inputs", "config", "outputs")
        for bad in (({}, False, None, "", 0) if field == "outputs" else ([], False, None, "", 0))
    ],
)
def test_falsey_corrupt_json_isolated_across_authoritative_paths(
    pg_session: Session, mirror_dir: Path, sync_client: TestClient, scope: str, field: str, bad: Any
) -> None:
    """Wrong-type JSON cannot be normalized into success or rewrite a healthy mirror."""
    broken = _make_definition().model_copy(update={"workflow_id": "broken"})
    healthy = _make_definition().model_copy(update={"workflow_id": "healthy"})
    store.save_definition(broken, session=pg_session)
    store.save_definition(healthy, session=pg_session)
    before = (mirror_dir / "broken.yaml").read_bytes()
    row = pg_session.get(WorkflowDefinitionAsset, "broken")
    assert row is not None
    selected_node = row.nodes[0] if scope == "node" else None
    target = row if selected_node is None else selected_node
    # The relationship has no ordering; reconstructed DSL nodes are sorted by row ID.
    node_index = 0
    if selected_node is not None:
        node_index = next(
            index
            for index, node in enumerate(sorted(row.nodes, key=lambda item: item.id or 0))
            if node.id == selected_node.id
        )
    setattr(target, field, bad)
    pg_session.add(target)
    pg_session.commit()
    with pytest.raises(ValidationError) as exc:
        store.load_definition(pg_session, "broken")
    location = (field,) if scope == "parent" else ("nodes", node_index, field)
    assert location in [error["loc"] for error in exc.value.errors(include_input=False)]
    registry = WorkflowRegistry()
    registry.register_uncompiled(broken)
    sync_client.app.state.workflow_registry = registry
    loaded = bridge._load_current_definitions(pg_session, registry)
    assert [definition.workflow_id for definition in loaded] == ["healthy"]
    assert registry.list_workflows() == ["healthy"]
    response = sync_client.get("/workflows/broken")
    assert response.status_code == 500
    assert response.json()["message"] == "DEFINITION_INVALID"
    assert "Traceback" not in response.text
    assert sync_client.get("/workflows/healthy").status_code == 200
    response = sync_client.post("/workflows/sync", json={"workflow_ids": ["broken", "healthy"]})
    assert response.status_code == 200
    body = response.json()["data"]
    assert body["ok"] is False
    assert [(item["workflow_id"], item["status"], item["error"]) for item in body["items"]] == [
        ("broken", "failed", "DEFINITION_INVALID"),
        ("healthy", "unchanged", None),
    ]
    assert (mirror_dir / "broken.yaml").read_bytes() == before


def test_malformed_json_diagnostics_omit_stored_values(
    pg_session: Session, mirror_dir: Path, sync_client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Location diagnostics must not carry submitted database values into host tracebacks."""
    store.save_definition(_make_definition(), session=pg_session)
    row = pg_session.get(WorkflowDefinitionAsset, "test_wf")
    row.config = ["credential-marker"]
    pg_session.add(row)
    pg_session.commit()
    with pytest.raises(ValidationError) as exc:
        store.load_definition(pg_session, "test_wf")
    assert "credential-marker" not in str(exc.value)
    assert "credential-marker" not in repr(exc.value.errors())
    assert exc.value.errors(include_input=False)[0]["loc"] == ("config",)
    assert "credential-marker" not in "".join(traceback.format_exception(exc.value))
    stream = StringIO()
    logger = structlog.wrap_logger(
        structlog.PrintLogger(file=stream),
        processors=[structlog.processors.format_exc_info, structlog.processors.JSONRenderer()],
    )
    monkeypatch.setattr(bridge, "logger", logger)
    monkeypatch.setattr(store, "logger", logger)
    registry = WorkflowRegistry()
    sync_client.app.state.workflow_registry = registry
    with pytest.raises(ValidationError):
        bridge._refresh_current_definition(pg_session, registry, "test_wf")
    response = sync_client.get("/workflows/test_wf")
    assert response.status_code == 500 and "credential-marker" not in response.text
    response = sync_client.post("/workflows/sync", json={})
    assert response.json()["data"]["items"][0]["error"] == "DEFINITION_INVALID"
    assert "credential-marker" not in response.text
    diagnostic = stream.getvalue()
    assert "workflow_definition_invalid" in diagnostic and "Traceback" in diagnostic
    assert "credential-marker" not in diagnostic


def test_valid_empty_json_shapes_remain_loadable(
    pg_session: Session, mirror_dir: Path, sync_client: TestClient
) -> None:
    """Empty lists/dictionaries retain their meaning at every authoritative entry point."""
    definition = _make_definition()
    definition.kind = "chat"  # Empty flow outputs are valid on chat; task requires a contract.
    definition.inputs = []
    definition.outputs = []
    definition.config = {}
    definition.secrets = {}
    definition.state = {}
    definition.ui_layout = {}
    for node in definition.nodes:
        node.inputs = {}
        node.outputs = []
        node.config = {}
    definition.nodes = [definition.nodes[0]]
    definition.edges = []
    definition.nodes[0].type = "llm"
    definition.nodes[0].is_answer = True
    definition.nodes[0].inputs = {"user_prompt": "offline"}
    definition.nodes[0].outputs = builtin_node_descriptor("llm").default_outputs
    store.save_definition(definition, session=pg_session)
    row = pg_session.get(WorkflowDefinitionAsset, "test_wf")
    row.features = {}
    pg_session.add(row)
    pg_session.commit()
    assert store.load_definition(pg_session, "test_wf") == definition
    registry = WorkflowRegistry()
    sync_client.app.state.workflow_registry = registry
    assert bridge._load_current_definitions(pg_session, registry) == [definition]
    assert sync_client.get("/workflows/test_wf").status_code == 200
    response = sync_client.post("/workflows/sync", json={})
    assert response.json()["data"]["ok"] is True
