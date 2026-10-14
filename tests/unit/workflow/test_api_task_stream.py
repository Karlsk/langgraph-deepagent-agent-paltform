"""Task SSE HTTP contract with an offline replay backend."""

import json
from collections.abc import Generator
from datetime import datetime
from unittest.mock import MagicMock

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlmodel import Session as DBSession
from sqlmodel import select

from app.api.v1.auth import get_current_user
from app.core.cache import InMemoryCacheService
from app.core.config import Environment, settings
from app.models.workflow_run import WorkflowRun
from app.services.agents import task_buffer
from app.workflow import api
from app.workflow.models import RunResult
from app.workflow.ports import RunContext
from app.workflow.store import delete_definition_yaml, save_definition
from tests.unit.workflow import test_api as api_fixtures

pytestmark = [pytest.mark.unit, pytest.mark.usefixtures("isolated_user_workflow_dir")]


@pytest.fixture()
def anyio_backend() -> str:
    """Exercise the asyncio task pump on its supported event loop."""
    return "asyncio"


@pytest.fixture(name="db_engine")
def task_db_engine() -> Generator[Engine, None, None]:
    """Reuse the isolated unit DB engine."""
    yield from api_fixtures.db_engine.__wrapped__()


@pytest.fixture(name="client")
def task_client(tmp_path, db_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    """Serve the real router with an explicit in-memory task buffer."""
    monkeypatch.setattr(task_buffer, "cache_service", InMemoryCacheService())
    yield from api_fixtures.client.__wrapped__(tmp_path, db_engine)


def _frames(response) -> list[dict]:
    return [
        json.loads(line.removeprefix("data: ")) for line in response.text.splitlines() if line.startswith("data: ")
    ]


def test_stream_result_matches_task_json_and_can_replay(client: TestClient) -> None:
    """Success delivers one full result and the same frames via replay."""
    ordinary = client.post("/workflows/echo_demo/tasks", json={})
    streamed = client.post("/workflows/echo_demo/tasks/stream", json={})
    assert streamed.status_code == 200
    assert streamed.headers["content-type"].startswith("text/event-stream")
    assert streamed.headers["X-Accel-Buffering"] == "no"
    frames = _frames(streamed)
    assert frames[0]["type"] == "task_init"
    assert [frame["type"] for frame in frames].count("task_result") == 1
    assert [frame["type"] for frame in frames].count("done") == 1
    result = next(frame for frame in frames if frame["type"] == "task_result")
    assert result["outputs"] == ordinary.json()["data"]["outputs"] == {"response": "hello"}
    assert result["run_id"] == frames[0]["run_id"]
    replay = client.get("/workflows/echo_demo/tasks/updates", params={"task_id": frames[0]["task_id"], "cursor": 0})
    assert replay.status_code == 200
    assert set(replay.json()["data"]) == {
        "events",
        "status",
        "next_cursor",
        "replay_state",
        "replay_incomplete",
        "run_id",
    }
    assert replay.json()["data"]["events"] == frames
    assert replay.json()["data"]["replay_state"] == "complete"


@pytest.mark.parametrize("condition", ["unknown", "kind", "input", "cache"])
def test_prestream_failure_has_no_run(
    client: TestClient, db_engine: Engine, monkeypatch: pytest.MonkeyPatch, condition: str
) -> None:
    """Every preflight/cache rejection occurs before an audit run exists."""
    workflow_id = "missing" if condition == "unknown" else "echo_demo"
    if condition == "kind":
        definition = client.app.state.workflow_registry.get_workflow_definition(workflow_id)
        definition.kind = "chat"
        definition.nodes = [node for node in definition.nodes if node.type != "output"]
        definition.edges = []
        definition.outputs[0].key = "answer"
        definition.nodes[0].outputs[0].key = "answer"
        definition.nodes[0].inputs = {"answer": "hello"}
        with DBSession(db_engine) as session:
            # kind is immutable once stored: drop the current row and rebuild under the same id.
            delete_definition_yaml(definition.workflow_id, session=session)
            save_definition(definition, session=session)
    if condition == "cache":

        async def unavailable(*args, **kwargs):
            raise ConnectionError("offline")

        monkeypatch.setattr(task_buffer.cache_service, "_stream_transaction", unavailable)
    payload = ["invalid"] if condition == "input" else {}
    response = client.post(f"/workflows/{workflow_id}/tasks/stream", json=payload)
    assert response.status_code == {"unknown": 404, "kind": 409, "input": 422, "cache": 503}[condition]
    assert response.json()["code"] == response.status_code
    with DBSession(db_engine) as session:
        assert session.exec(select(WorkflowRun)).all() == []


def test_updates_reject_negative_cursor_unknown_and_wrong_workflow(client: TestClient) -> None:
    """A cursor or workflow ID cannot bypass replay lookup boundaries."""
    streamed = client.post("/workflows/echo_demo/tasks/stream", json={})
    task_id = _frames(streamed)[0]["task_id"]
    base = "/workflows/echo_demo/tasks/updates"
    assert client.get(base, params={"task_id": task_id, "cursor": -1}).status_code == 422
    assert client.get(base, params={"task_id": "missing", "cursor": 0}).status_code == 404
    assert (
        client.get("/workflows/detail_test/tasks/updates", params={"task_id": task_id, "cursor": 0}).status_code == 404
    )


def test_stream_requires_authentication(client: TestClient, db_engine: Engine) -> None:
    """Both task SSE endpoints enforce host authentication."""
    client.app.dependency_overrides.pop(get_current_user)
    assert client.post("/workflows/echo_demo/tasks/stream", json={}).status_code in (401, 403)
    assert client.get("/workflows/echo_demo/tasks/updates", params={"task_id": "x", "cursor": 0}).status_code in (
        401,
        403,
    )
    with DBSession(db_engine) as session:
        assert session.exec(select(WorkflowRun)).all() == []


def test_forbidden_stream_has_no_run(client: TestClient, db_engine: Engine) -> None:
    """A host auth rejection finishes before task selection or audit."""

    def forbidden() -> None:
        raise HTTPException(status_code=403, detail="forbidden")

    client.app.dependency_overrides[get_current_user] = forbidden
    assert client.post("/workflows/echo_demo/tasks/stream", json={}).status_code == 403
    with DBSession(db_engine) as session:
        assert session.exec(select(WorkflowRun)).all() == []


def test_deployed_stream_requires_shared_buffer(
    client: TestClient, db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An in-memory development stand-in cannot admit deployed SSE work."""
    monkeypatch.setattr(settings, "ENVIRONMENT", Environment.PRODUCTION)
    response = client.post("/workflows/echo_demo/tasks/stream", json={})
    assert response.status_code == 503
    with DBSession(db_engine) as session:
        assert session.exec(select(WorkflowRun)).all() == []


def test_replay_is_creator_only(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Task IDs and usernames confer no permission to another user."""
    task_id = _frames(client.post("/workflows/echo_demo/tasks/stream", json={}))[0]["task_id"]
    url = "/workflows/echo_demo/tasks/updates"
    other = MagicMock(id=999, username="other_user")
    client.app.dependency_overrides[get_current_user] = lambda: other
    assert client.get(url, params={"task_id": task_id, "cursor": 0}).status_code == 404
    admin = MagicMock(id=999, username="stream_admin")
    client.app.dependency_overrides[get_current_user] = lambda: admin
    assert client.get(url, params={"task_id": task_id, "cursor": 0}).status_code == 404


def test_updates_unavailable_is_503(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Strict replay read failures surface as service unavailability."""
    task_id = _frames(client.post("/workflows/echo_demo/tasks/stream", json={}))[0]["task_id"]

    async def unavailable(*args, **kwargs):
        raise ConnectionError("offline")

    monkeypatch.setattr(task_buffer.cache_service, "_stream_transaction", unavailable)
    response = client.get("/workflows/echo_demo/tasks/updates", params={"task_id": task_id, "cursor": 0})
    assert response.status_code == 503


def test_selected_snapshot_survives_put_before_worker_execution(
    client: TestClient, db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A committed replacement after prepare cannot change this one run."""
    original = api._execute_stream_worker

    def replace_then_execute(prepared, registry, ctx, bridge):
        new = prepared.definition.model_copy(deep=True)
        new.nodes[0].inputs = {"response": "new version"}
        with DBSession(db_engine) as session:
            save_definition(new, session=session)
        return original(prepared, registry, ctx, bridge)

    monkeypatch.setattr(api, "_execute_stream_worker", replace_then_execute)
    frames = _frames(client.post("/workflows/echo_demo/tasks/stream", json={}))
    result = next(frame for frame in frames if frame["type"] == "task_result")
    assert result["outputs"] == {"response": "hello"}
    assert result["workflow_version"] == 1
    with DBSession(db_engine) as session:
        runs = session.exec(select(WorkflowRun)).all()
        assert len(runs) == 1 and runs[0].workflow_version == 1


def test_rate_limits_are_independent(client: TestClient) -> None:
    """Exhausting the stream route leaves the updates limiter untouched."""
    api.limiter.reset()
    for _ in range(20):
        assert client.post("/workflows/missing/tasks/stream", json={}).status_code == 404
    assert client.post("/workflows/missing/tasks/stream", json={}).status_code == 429
    assert client.get("/workflows/missing/tasks/updates", params={"task_id": "missing"}).status_code == 404


def test_task_result_keeps_complete_business_output(client: TestClient, db_engine: Engine) -> None:
    """The task result never inherits the node audit's 10,000-character cap."""
    definition = client.app.state.workflow_registry.get_workflow_definition("echo_demo")
    definition.nodes[0].inputs = {"response": "z" * 12_000}
    with DBSession(db_engine) as session:
        save_definition(definition, session=session)
    ordinary = client.post("/workflows/echo_demo/tasks", json={})
    frames = _frames(client.post("/workflows/echo_demo/tasks/stream", json={}))
    result = next(frame for frame in frames if frame["type"] == "task_result")
    node = next(frame for frame in frames if frame["type"] == "node_finished")
    assert result["outputs"] == ordinary.json()["data"]["outputs"] == {"response": "z" * 12_000}
    assert len(node["outputs"]["response"]) < 12_000


def test_failed_run_has_error_and_no_task_result(client: TestClient, db_engine: Engine) -> None:
    """Business failure cannot produce a success payload."""
    definition = client.app.state.workflow_registry.get_workflow_definition("echo_demo")
    definition.nodes[0].type = "python"
    definition.nodes[0].inputs = {}
    definition.nodes[0].config = {"code": "def main():\n    raise RuntimeError('failure')", "sandboxed": False}
    with DBSession(db_engine) as session:
        save_definition(definition, session=session)
    frames = _frames(client.post("/workflows/echo_demo/tasks/stream", json={}))
    assert not any(frame["type"] == "task_result" for frame in frames)
    assert frames[-2]["type"] == "error"
    assert frames[-1]["type"] == "done" and frames[-1]["status"] == "failed"


@pytest.mark.anyio
@pytest.mark.parametrize("business_status", ["success", "failed", None])
async def test_delivery_failure_preserves_known_business_status(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, business_status: str | None
) -> None:
    """A failed host publication changes delivery status, not a known run result."""
    definition = client.app.state.workflow_registry.get_workflow_definition("echo_demo")
    prepared = api.PreparedWorkflowRun(definition, {(definition.workflow_id, definition.version): definition}, {})
    context = RunContext(run_id="known_run", workflow_id="echo_demo")
    executions = 0

    async def worker(*args, **kwargs):
        nonlocal executions
        executions += 1
        if business_status is None:
            raise RuntimeError("failed before result")
        instant = datetime.now()
        return RunResult(
            workflow_id="echo_demo",
            run_id="known_run",
            output={"response": "hello"},
            execution_logs=[],
            started_at=instant,
            finished_at=instant,
            status=business_status,
        )

    class Delivery:
        def __init__(self) -> None:
            self.frames: list[dict] = []
            self.done: list[dict] = []
            self.first = business_status is not None

        async def publish(self, frame: dict) -> None:
            if self.first:
                self.first = False
                raise RuntimeError("host delivery failed")
            self.frames.append(frame)

        async def finish(self, frame: dict) -> None:
            self.done.append(frame)

    delivery = Delivery()
    monkeypatch.setattr(api, "run_in_threadpool", worker)
    await api._pump_task_stream(prepared, client.app.state.workflow_registry, context, delivery)
    assert executions == 1
    assert [frame["type"] for frame in delivery.frames] == ["error"]
    assert len(delivery.done) == 1 and delivery.done[0]["status"] == "failed"
    if business_status is None:
        assert "workflow_status" not in delivery.done[0]
    else:
        assert delivery.done[0]["workflow_status"] == business_status
