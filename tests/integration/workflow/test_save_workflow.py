"""Integration tests for the save pipeline (PUT → three tables + YAML mirror + registry).

Uses the real ``save_definition`` against a tmp user workflow directory with
stubbed auth and a guarded disposable PostgreSQL database. Since the unified container landed, a
saved definition is registered immediately and executes through lazy
compilation on first run — exercised here with a sandboxed python node, the
one node type that runs end-to-end without external services.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy.engine import Engine
from sqlmodel import Session

from app.api.v1.agent_assets_common import get_db_session
from app.workflow.store import load_definition

from app.api.v1.auth import get_current_user
from app.workflow import api as workflow_api
from app.workflow.cli import build_registry
from app.workflow.dsl import load_dsl_from_yaml

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("isolated_user_workflow_dir")]

_SAVE_PAYLOAD: dict[str, Any] = {
    "schema_version": "2",
    "workflow_id": "integ_save",
    "kind": "task",
    "name": "Integration save",
    "entry_point": "classify",
    "inputs": [{"key": "query", "type": "str", "description": "user question"}],
    # 当前 task 结果通过正式 output 绑定 HTTP.response。
    "outputs": [{"key": "response", "type": "json", "description": "HTTP 响应体"}],
    "nodes": [
        {
            "key": "classify",
            "type": "llm",
            "name": "Classify",
            "inputs": {"system_prompt": "Classify.", "user_prompt": "${input.query}"},
            "outputs": [],
        },
        {
            "key": "fetch",
            "type": "http",
            "name": "Fetch",
            "inputs": {"url": "https://example.com", "method": "GET"},
        },
        {
            "key": "result",
            "type": "output",
            "inputs": {"response": {"ref": ["nodes", "fetch", "outputs", "response"]}},
        },
    ],
    "edges": [
        {"source": "classify", "target": "fetch"},
        {"source": "fetch", "target": "result"},
        {"source": "result", "target": "END"},
    ],
}

_UPPER_MAIN = 'def main(query):\n    return {"answer": query.upper()}'


def _python_payload() -> dict[str, Any]:
    """One sandboxed python node: declares the workflow output it produces (zero LLM/network)."""
    return {
        "schema_version": "2",
        "workflow_id": "integ_save",
        "kind": "task",
        "name": "Integration save",
        "entry_point": "transform",
        "inputs": [{"key": "query", "type": "str", "description": "user question"}],
        "outputs": [{"key": "answer", "type": "str", "description": "uppercased input"}],
        "nodes": [
            {
                "key": "transform",
                "type": "python",
                "name": "Transform",
                "config": {"code": _UPPER_MAIN},
                "inputs": {"query": "${input.query}"},
                "outputs": [{"key": "answer", "type": "str"}],
            },
            {
                "key": "result",
                "type": "output",
                "config": {},
                "inputs": {"answer": {"ref": ["nodes", "transform", "outputs", "answer"]}},
            },
        ],
        "edges": [{"source": "transform", "target": "result"}, {"source": "result", "target": "END"}],
    }


@pytest.fixture()
def integ_client(tmp_path: Path, pg_engine: Engine) -> TestClient:
    """FastAPI app with the real save pipeline (user dir = tmp_path) and stubbed auth.

    All management and execution endpoints require login; ``test_api_auth``
    covers authentication, so they are stubbed here rather than tested — this suite
    exercises the persistence pipeline.
    """
    app = FastAPI()
    app.add_middleware(workflow_api.WorkflowExecuteDeprecationMiddleware)
    app.state.limiter = workflow_api.limiter
    app.state.workflow_registry = build_registry(tmp_path)
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(workflow_api.router)
    admin = MagicMock()
    admin.username = "integ_admin"

    async def stub_admin() -> MagicMock:
        return admin

    def override_db() -> Iterator[Session]:
        with Session(pg_engine) as session:
            yield session

    app.dependency_overrides[get_db_session] = override_db
    app.dependency_overrides[get_current_user] = stub_admin
    return TestClient(app)


def _put(client: TestClient, payload: dict[str, Any], tmp_path: Path) -> Any:
    with patch("app.workflow.store.user_workflow_dir", return_value=tmp_path):
        return client.put(f"/workflows/{payload['workflow_id']}", json=payload)


def test_save_pipeline_end_to_end(tmp_path: Path, integ_client: TestClient) -> None:
    """PUT → 200 → YAML mirror is a loadable DSL document → registered in the unified container."""
    response = _put(integ_client, _SAVE_PAYLOAD, tmp_path)
    assert response.status_code == 200
    envelope = response.json()
    assert envelope["code"] == 200
    assert envelope["data"]["workflow_id"] == "integ_save"
    assert envelope["data"]["schema_version"] == "2"

    yaml_path = tmp_path / "integ_save.yaml"
    assert yaml_path.exists()
    on_disk = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    assert on_disk["schema_version"] == "2"
    assert [node["key"] for node in on_disk["nodes"]] == ["classify", "fetch", "result"]

    reloaded = load_dsl_from_yaml(yaml_path)
    assert reloaded.outputs[0].key == "response"

    registry = integ_client.app.state.workflow_registry
    assert registry.has_workflow("integ_save") is True
    assert registry.list_uncompiled() == ["integ_save"]
    assert registry.get_registry_stats()["workflow_count"] == 1


def test_saved_workflow_executes_through_lazy_compilation(tmp_path: Path, integ_client: TestClient) -> None:
    """spec-p2: execute no longer 409s — a saved python node lazily compiles and runs in the sandbox child."""
    assert _put(integ_client, _python_payload(), tmp_path).status_code == 200

    with patch("app.workflow.store.user_workflow_dir", return_value=tmp_path):
        execution = integ_client.post("/workflows/integ_save/execute", json={"query": "hi"})

    assert execution.status_code == 200
    data = execution.json()["data"]
    assert data["outputs"] == {"answer": "HI"}
    assert data["workflow_version"] == 1
    assert data["run_id"]
    assert data["duration_ms"] >= 0
    assert execution.headers["Deprecation"] == 'version="workflow.execute"'
    # Declared-outputs projection (V-23): exactly the workflow output key, no node channel leakage
    assert set(data) == {"outputs", "output_json", "run_id", "workflow_version", "duration_ms"}
    assert json.loads(data["output_json"]) == data["outputs"]


def test_save_pipeline_replace(tmp_path: Path, integ_client: TestClient) -> None:
    """S13: two PUTs with the same id → the mirror reflects the second, one entry only."""
    replacement = {
        **_SAVE_PAYLOAD,
        "entry_point": "solo",
        "outputs": [{"key": "response", "type": "str"}],
        "nodes": [
            {"key": "solo", "type": "llm", "inputs": {"user_prompt": "${input.query}"}},
            {
                "key": "result",
                "type": "output",
                "inputs": {"response": {"ref": ["nodes", "solo", "outputs", "response"]}},
            },
        ],
        "edges": [{"source": "solo", "target": "result"}, {"source": "result", "target": "END"}],
    }
    assert _put(integ_client, _SAVE_PAYLOAD, tmp_path).status_code == 200
    assert _put(integ_client, replacement, tmp_path).status_code == 200

    on_disk = yaml.safe_load((tmp_path / "integ_save.yaml").read_text(encoding="utf-8"))
    assert on_disk["entry_point"] == "solo"
    assert len(on_disk["nodes"]) == 2

    registry = integ_client.app.state.workflow_registry
    assert registry.list_workflows() == ["integ_save"]
    assert registry.get_registry_stats()["workflow_count"] == 1


def test_save_pipeline_disk_failure_warns_after_commit(
    tmp_path: Path, integ_client: TestClient, pg_session: Session
) -> None:
    """Unwritable mirror does not invalidate committed truth or its registry publication."""
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory", encoding="utf-8")
    unwritable = blocker / "nested"
    with patch("app.workflow.store.user_workflow_dir", return_value=unwritable):
        response = integ_client.put("/workflows/integ_save", json=_SAVE_PAYLOAD)
    assert response.status_code == 200
    assert response.json()["data"]["metadata"]["warnings"] == [
        {"code": "WORKFLOW_MIRROR_SYNC_FAILED", "workflow_id": "integ_save", "version": 1}
    ]
    registry = integ_client.app.state.workflow_registry
    assert registry.get_workflow_definition("integ_save").version == 1
    assert load_definition(pg_session, "integ_save").version == 1


def test_save_commit_failure_preserves_published_version(
    tmp_path: Path, integ_client: TestClient, pg_session: Session
) -> None:
    """A real PUT commit failure leaves DB, registry, and existing mirror at v1."""
    assert _put(integ_client, _SAVE_PAYLOAD, tmp_path).status_code == 200
    before = (tmp_path / "integ_save.yaml").read_bytes()
    replacement = {**_SAVE_PAYLOAD, "name": "must not publish"}
    with patch.object(Session, "commit", side_effect=RuntimeError("injected database commit failure")):
        response = _put(integ_client, replacement, tmp_path)
    assert response.status_code == 500
    assert (tmp_path / "integ_save.yaml").read_bytes() == before
    current = load_definition(pg_session, "integ_save")
    assert current.name == "Integration save" and current.version == 1
    published = integ_client.app.state.workflow_registry.get_workflow_definition("integ_save")
    assert published.name == "Integration save" and published.version == 1
