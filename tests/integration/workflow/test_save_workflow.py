"""Integration tests for the spec-p1 save pipeline (PUT → three tables + YAML mirror).

Uses the real ``save_definition`` against the host database with ``tmp_path``
monkeypatched as the user workflow directory; no mocks for the persistence layer.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded

from app.api.v1.auth import get_current_user
from app.workflow import api as workflow_api
from app.workflow.auth import require_workflow_admin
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
    "outputs": [{"key": "answer", "type": "str", "description": "final answer"}],
    "nodes": [
        {
            "key": "classify",
            "type": "llm",
            "name": "Classify",
            "inputs": {"system_prompt": "Classify.", "user_prompt": "${query}"},
            "outputs": [{"key": "label", "type": "str"}],
        },
        {
            "key": "fetch",
            "type": "http",
            "name": "Fetch",
            "inputs": {"url": "https://example.com", "method": "GET"},
        },
    ],
    "edges": [
        {"source": "classify", "target": "fetch"},
        {"source": "fetch", "target": "END"},
    ],
}


@pytest.fixture()
def integ_client(tmp_path: Path) -> TestClient:
    """FastAPI app with the real save pipeline (user dir = tmp_path) and stubbed auth.

    PUT is admin-gated (S19) and GET is user-gated; ``test_api_auth`` covers both
    gates, so they are stubbed here rather than tested — this suite exercises the
    persistence pipeline.
    """
    app = FastAPI()
    app.state.limiter = workflow_api.limiter
    app.state.workflow_registry = build_registry(tmp_path)
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(workflow_api.router)
    admin = MagicMock()
    admin.username = "integ_admin"

    async def stub_admin() -> MagicMock:
        return admin

    app.dependency_overrides[require_workflow_admin] = stub_admin
    app.dependency_overrides[get_current_user] = stub_admin
    return TestClient(app)


def test_save_pipeline_end_to_end(tmp_path: Path, integ_client: TestClient) -> None:
    """PUT → 200 → the YAML mirror is a loadable DSL document → uncompiled, not compiled."""
    with patch("app.workflow.store.user_workflow_dir", return_value=tmp_path):
        response = integ_client.put("/workflows/integ_save", json=_SAVE_PAYLOAD)
    assert response.status_code == 200
    envelope = response.json()
    assert envelope["code"] == 200
    assert envelope["data"]["workflow_id"] == "integ_save"
    assert envelope["data"]["schema_version"] == "2"

    yaml_path = tmp_path / "integ_save.yaml"
    assert yaml_path.exists()
    on_disk = yaml.safe_load(yaml_path.read_text(encoding="utf-8"))
    assert on_disk["schema_version"] == "2"
    assert [node["key"] for node in on_disk["nodes"]] == ["classify", "fetch"]

    reloaded = load_dsl_from_yaml(yaml_path)
    assert reloaded.outputs[0].key == "answer"

    registry = integ_client.app.state.workflow_registry
    assert registry.list_uncompiled() == ["integ_save"]
    assert not registry.has_workflow("integ_save")


def test_saved_dsl_is_readable_but_not_executable(tmp_path: Path, integ_client: TestClient) -> None:
    """P1 transitional behavior: GET works, execute answers 409 until the spec-p2 compiler lands."""
    with patch("app.workflow.store.user_workflow_dir", return_value=tmp_path):
        integ_client.put("/workflows/integ_save", json=_SAVE_PAYLOAD)
        detail = integ_client.get("/workflows/integ_save")
        listing = integ_client.get("/workflows")
        execution = integ_client.post("/workflows/integ_save/execute", json={"input": {"query": "hi"}})

    assert detail.status_code == 200
    assert detail.json()["data"]["kind"] == "task"
    assert [item["workflow_id"] for item in listing.json()["data"]] == ["integ_save"]
    assert execution.status_code == 409


def test_save_pipeline_replace(tmp_path: Path, integ_client: TestClient) -> None:
    """S13: two PUTs with the same id → the mirror reflects the second, one entry only."""
    replacement = {
        **_SAVE_PAYLOAD,
        "entry_point": "solo",
        "nodes": [{"key": "solo", "type": "llm", "inputs": {"user_prompt": "${query}"}}],
        "edges": [{"source": "solo", "target": "END"}],
    }
    with patch("app.workflow.store.user_workflow_dir", return_value=tmp_path):
        integ_client.put("/workflows/integ_save", json=_SAVE_PAYLOAD)
        integ_client.put("/workflows/integ_save", json=replacement)

    on_disk = yaml.safe_load((tmp_path / "integ_save.yaml").read_text(encoding="utf-8"))
    assert on_disk["entry_point"] == "solo"
    assert len(on_disk["nodes"]) == 1

    registry = integ_client.app.state.workflow_registry
    assert registry.list_uncompiled() == ["integ_save"]
    assert registry.get_registry_stats()["workflow_count"] == 0


def test_save_pipeline_disk_failure_leaves_nothing_registered(tmp_path: Path, integ_client: TestClient) -> None:
    """Unwritable user dir → 500, and the registry keeps no entry (save precedes registration)."""
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory", encoding="utf-8")
    unwritable = blocker / "nested"
    with patch("app.workflow.store.user_workflow_dir", return_value=unwritable):
        response = integ_client.put("/workflows/integ_save", json=_SAVE_PAYLOAD)
    assert response.status_code == 500
    registry = integ_client.app.state.workflow_registry
    assert registry.list_uncompiled() == []
    assert not registry.has_workflow("integ_save")
