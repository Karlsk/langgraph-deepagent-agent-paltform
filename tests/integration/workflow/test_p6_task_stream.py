"""Task SSE uses the guarded PostgreSQL recorder and a detached selected definition."""

import json
import time
from collections.abc import Generator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from app.api.v1.agent_assets_common import get_db_session
from app.api.v1.auth import get_current_user
from app.core.cache import InMemoryCacheService
from app.models.workflow_run import WorkflowRun
from app.services.agents import task_buffer
from app.services.workflow.db_run_recorder import DbRunRecorder
from app.workflow import api, store
from app.workflow.registry import WorkflowRegistry
from tests.unit.workflow.p4_fixtures import caller, leaf

pytestmark = pytest.mark.integration


@pytest.fixture()
def client(pg_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    """Keep the real DB/registry path and replace only external cache and auth."""
    monkeypatch.setattr(task_buffer, "cache_service", InMemoryCacheService())
    with Session(pg_engine) as session:
        store.save_definition(leaf("task_sse"), session=session)
    app = FastAPI()
    app.state.workflow_registry = WorkflowRegistry(recorder=DbRunRecorder(lambda: Session(pg_engine)))
    app.include_router(api.router)

    def database() -> Generator[Session, None, None]:
        with Session(pg_engine) as session:
            yield session

    class User:
        id = 101
        username = "stream_creator"

    app.dependency_overrides[get_db_session] = database
    app.dependency_overrides[get_current_user] = lambda: User()
    with TestClient(app) as test_client:
        yield test_client


def test_stream_events_match_persisted_run_and_replay(client: TestClient, pg_engine: Engine) -> None:
    """One real DB run has matching live, cached and persisted identities."""
    response = client.post("/workflows/task_sse/tasks/stream", json={})
    assert response.status_code == 200
    frames = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    assert [frame["type"] for frame in frames] == [
        "task_init",
        "run_started",
        "node_started",
        "node_finished",
        "node_started",
        "node_finished",
        "run_finished",
        "task_result",
        "done",
    ]
    assert frames[-2]["outputs"] == {"value": "v1"}
    run_id = frames[0]["run_id"]
    with Session(pg_engine) as session:
        runs = session.exec(select(WorkflowRun)).all()
        assert len(runs) == 1
        assert runs[0].run_id == run_id and runs[0].status == "success" and runs[0].output_data == {"value": "v1"}
    replay = client.get("/workflows/task_sse/tasks/updates", params={"task_id": frames[0]["task_id"], "cursor": 0})
    assert replay.status_code == 200
    assert replay.json()["data"]["events"] == frames
    assert replay.json()["data"]["replay_state"] == "complete"


def test_prepared_pinned_closure_survives_competing_put(
    client: TestClient, pg_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A PUT of root and child after selection cannot replace the chosen tree."""
    with Session(pg_engine) as session:
        store.save_definition(leaf("stream_child", value="old child"), session=session)
        store.save_definition(caller("task_sse", child_id="stream_child", pin=1), session=session)
    original = api._execute_stream_worker

    def replace_then_execute(prepared, registry, ctx, bridge):
        with Session(pg_engine) as session:
            store.save_definition(leaf("stream_child", value="new child"), session=session)
            store.save_definition(caller("task_sse", child_id="stream_child", pin=2), session=session)
        return original(prepared, registry, ctx, bridge)

    monkeypatch.setattr(api, "_execute_stream_worker", replace_then_execute)
    response = client.post("/workflows/task_sse/tasks/stream", json={})
    assert response.status_code == 200
    frames = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]
    result = next(frame for frame in frames if frame["type"] == "task_result")
    assert result["outputs"] == {"value": "old child"}
    assert result["workflow_version"] == 2
    with Session(pg_engine) as session:
        rows = session.exec(select(WorkflowRun)).all()
        assert len(rows) == 2
        assert {(row.workflow_id, row.workflow_version) for row in rows} == {("task_sse", 2), ("stream_child", 1)}


def test_disconnect_keeps_detached_run_and_authorized_replay(
    client: TestClient, pg_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The route's pump finishes and persists despite zero live iterations."""
    task_ids: list[str] = []

    async def disconnected(bridge):
        task_ids.append(bridge.task_id)
        bridge.disconnect()
        if False:
            yield ""

    monkeypatch.setattr(api, "_stream_frames", disconnected)
    response = client.post("/workflows/task_sse/tasks/stream", json={})
    assert response.status_code == 200 and response.text == ""
    assert len(task_ids) == 1
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        with Session(pg_engine) as session:
            rows = session.exec(select(WorkflowRun)).all()
            if rows and rows[0].status == "success":
                break
        time.sleep(0.02)
    assert len(rows) == 1 and rows[0].output_data == {"value": "v1"}
    replay = client.get("/workflows/task_sse/tasks/updates", params={"task_id": task_ids[0], "cursor": 0})
    assert replay.status_code == 200
    assert replay.json()["data"]["replay_state"] == "complete"
    assert replay.json()["data"]["events"][-1]["type"] == "done"
