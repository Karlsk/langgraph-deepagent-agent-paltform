"""Serialized output text is exposed next to the projected dict at every task outlet."""

import json
from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine

from app.core.cache import InMemoryCacheService
from app.services.agents import task_buffer
from app.workflow import api
from tests.unit.workflow import test_api as api_fixtures

pytestmark = [pytest.mark.unit, pytest.mark.usefixtures("isolated_user_workflow_dir")]


@pytest.fixture(name="db_engine")
def output_json_db_engine() -> Generator[Engine, None, None]:
    """Reuse the isolated unit DB engine."""
    yield from api_fixtures.db_engine.__wrapped__()


@pytest.fixture(name="client")
def output_json_client(
    tmp_path, db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> Generator[TestClient, None, None]:
    """Serve the real router over an in-memory task buffer so SSE frames can be asserted."""
    monkeypatch.setattr(task_buffer, "cache_service", InMemoryCacheService())
    yield from api_fixtures.client.__wrapped__(tmp_path, db_engine)


def _frames(response) -> list[dict]:
    return [
        json.loads(line.removeprefix("data: ")) for line in response.text.splitlines() if line.startswith("data: ")
    ]


@pytest.mark.parametrize("route", ["tasks", "execute"])
def test_sync_envelope_adds_output_json(client: TestClient, route: str) -> None:
    """Both task entry points keep the dict and add its serialized twin."""
    data = client.post(f"/workflows/echo_demo/{route}", json={}).json()["data"]
    assert data["outputs"] == {"response": "hello"}
    assert json.loads(data["output_json"]) == data["outputs"]


def test_stream_task_result_and_replay_carry_output_json(client: TestClient) -> None:
    """The buffered frame keeps the key, so a reconnecting client sees the same text."""
    frames = _frames(client.post("/workflows/echo_demo/tasks/stream", json={}))
    live = next(frame for frame in frames if frame["type"] == "task_result")
    assert json.loads(live["output_json"]) == live["outputs"] == {"response": "hello"}
    replay = client.get("/workflows/echo_demo/tasks/updates", params={"task_id": frames[0]["task_id"], "cursor": 0})
    replayed = next(event for event in replay.json()["data"]["events"] if event["type"] == "task_result")
    assert replayed["output_json"] == live["output_json"]


def test_run_detail_adds_output_json(client: TestClient) -> None:
    """The persisted run row is re-serialized on read, not stored as text."""
    run_id = client.post("/workflows/echo_demo/tasks", json={}).json()["data"]["run_id"]
    detail = client.get(f"/workflows/echo_demo/runs/{run_id}").json()["data"]
    assert detail["output_data"] == {"response": "hello"}
    assert json.loads(detail["output_json"]) == detail["output_data"]


def test_dumps_outputs_keeps_non_ascii_and_degrades_unserializable() -> None:
    """Display-facing text stays readable and a stray value cannot fail a finished run."""
    text = api._dumps_outputs({"回答": "你好", "payload": object()})
    assert "你好" in text
    decoded = json.loads(text)
    assert decoded["回答"] == "你好"
    assert decoded["payload"].startswith("<object object at ")
