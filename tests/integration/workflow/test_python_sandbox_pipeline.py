"""Integration tests for the S18/S22 python-node save pipeline (PUT → real storage).

The unit suites stub the persistence layer, so they cannot observe what actually
lands in storage. These tests drive the real ``save_definition`` — host database
plus a real YAML mirror under ``tmp_path`` — and assert the security property on
the stored artefacts: the ``sandboxed=true`` the server forces survives
PUT → three definition tables + mirror + registry, and illegal code is rejected
before anything is persisted anywhere. The execution half runs for real too:
a saved node lazily compiles on execute and runs in the restricted child
process. Zero network / zero LLM.
"""

from __future__ import annotations

from collections.abc import Generator
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import httpx
import pytest
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlmodel import Session

from app.api.v1.agent_assets_common import get_db_session
from app.workflow import api as workflow_api
from app.workflow.auth import require_workflow_admin
from app.workflow.cli import build_registry
from app.workflow.registry import WorkflowRegistry
from app.workflow.store import load_definition

pytestmark = [pytest.mark.integration, pytest.mark.usefixtures("isolated_user_workflow_dir")]

_UPPER_MAIN = 'def main(query):\n    return {"upper": query.upper()}'


def _python_payload(
    config: dict[str, Any],
    *,
    workflow_id: str = "integ_python",
    output_key: str = "upper",
) -> dict[str, Any]:
    """A one-node DSL definition following the ``def main`` contract (TC-P2-07).

    Inputs arrive as ``main(**resolved)`` keyword arguments — the node-level
    ``inputs`` map in value syntax — and literal return keys must stay within
    the declared outputs (EXP-G8).
    """
    return {
        "schema_version": "2",
        "workflow_id": workflow_id,
        "kind": "task",
        "name": "Sandbox pipeline",
        "entry_point": "transform",
        "inputs": [{"key": "query", "type": "str", "description": "user input"}],
        "outputs": [{"key": output_key, "type": "str", "description": "transformed input"}],
        "nodes": [
            {
                "key": "transform",
                "type": "python",
                "name": "Transform",
                "config": config,
                "inputs": {"query": "${input.query}"},
                "outputs": [{"key": output_key, "type": "str"}],
            }
        ],
        "edges": [{"source": "transform", "target": "END"}],
    }


@pytest.fixture()
def integ_client(tmp_path: Path) -> TestClient:
    """FastAPI app with real YAML persistence (user dir = tmp_path) and a stubbed admin gate.

    PUT is admin-gated (S19) and ``test_api_auth`` covers that gate, so it is
    stubbed here to keep these cards focused on the sandbox pipeline.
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
    return TestClient(app)


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """A session on the same engine the API writes through, for storage readback."""
    session = next(get_db_session())
    try:
        yield session
    finally:
        session.close()


def _save(client: TestClient, payload: dict[str, Any], tmp_path: Path) -> httpx.Response:
    """PUT the payload with the real persistence layer pointed at tmp_path."""
    with patch("app.workflow.store.user_workflow_dir", return_value=tmp_path):
        return client.put(f"/workflows/{payload['workflow_id']}", json=payload)


def _registry(client: TestClient) -> WorkflowRegistry:
    registry: WorkflowRegistry = client.app.state.workflow_registry
    return registry


def test_client_sandboxed_false_is_overwritten_in_storage(
    tmp_path: Path, integ_client: TestClient, db_session: Session
) -> None:
    """S18 condition 3 end to end: the mirror, the three tables and the registry all carry sandboxed=true."""
    response = _save(integ_client, _python_payload({"code": _UPPER_MAIN, "sandboxed": False}), tmp_path)
    assert response.status_code == 200

    on_disk = yaml.safe_load((tmp_path / "integ_python.yaml").read_text(encoding="utf-8"))
    assert on_disk["nodes"][0]["config"]["sandboxed"] is True

    from_db = load_definition(db_session, "integ_python")
    assert from_db.nodes[0].config["sandboxed"] is True

    uncompiled = _registry(integ_client).get_uncompiled("integ_python")
    assert uncompiled is not None
    assert uncompiled.nodes[0].config["sandboxed"] is True


def test_illegal_code_is_rejected_before_persisting(
    tmp_path: Path, integ_client: TestClient, db_session: Session
) -> None:
    """S18 condition 2: AST rejection → 422 naming the rule, with no mirror, no row and no registry entry (H6)."""
    code = 'secret_marker = "hunter2"\nimport os\n\n\ndef main(query):\n    return {"upper": query.upper()}'
    response = _save(integ_client, _python_payload({"code": code}, workflow_id="integ_ast"), tmp_path)
    assert response.status_code == 422

    message = response.json()["message"].lower()
    assert "no-import" in message
    assert "hunter2" not in message
    assert "secret_marker" not in message
    assert not (tmp_path / "integ_ast.yaml").exists()
    assert _registry(integ_client).list_uncompiled() == []
    with pytest.raises(ValueError, match="integ_ast"):
        load_definition(db_session, "integ_ast")


def test_entry_mode_is_rejected_before_persisting(
    tmp_path: Path, integ_client: TestClient, db_session: Session
) -> None:
    """S18 condition 1: entry mode can importlib-load any repository module, so it stays out of HTTP."""
    payload = _python_payload(
        {"code": _UPPER_MAIN, "entry": "app.workflow.store:scan_user_workflow_dir"},
        workflow_id="integ_entry",
    )
    response = _save(integ_client, payload, tmp_path)
    assert response.status_code == 422
    message = response.json()["message"].lower()
    assert "entry" in message
    assert "use 'code'" in message
    assert not (tmp_path / "integ_entry.yaml").exists()
    assert _registry(integ_client).list_uncompiled() == []
    with pytest.raises(ValueError, match="integ_entry"):
        load_definition(db_session, "integ_entry")


def test_saved_node_executes_in_the_restricted_child(tmp_path: Path, integ_client: TestClient) -> None:
    """A builtin the host has but SAFE_BUILTINS lacks proves the code ran in the child, not in-process.

    ``hash`` passes every AST rule yet is absent from the sandbox whitelist, so
    the in-process path would return a value while the sandboxed path raises
    NameError from the worker. Deterministic and fast, unlike a timeout probe.
    """
    response = _save(
        integ_client,
        _python_payload({"code": 'def main(query):\n    return {"h": hash("x")}'}, output_key="h"),
        tmp_path,
    )
    assert response.status_code == 200

    result = _registry(integ_client).execute_workflow("integ_python", {"query": "abc"})
    assert result.status == "failed"
    assert "NameError" in (result.error_message or "")
    assert result.output == {}


def test_saved_node_output_and_log_summary(tmp_path: Path, integ_client: TestClient) -> None:
    """The forced flag reaches execution: real child output plus a summary-only log (H6/S15)."""
    response = _save(integ_client, _python_payload({"code": _UPPER_MAIN}), tmp_path)
    assert response.status_code == 200

    result = _registry(integ_client).execute_workflow("integ_python", {"query": "abc"})
    assert result.status == "success"
    # Declared-outputs projection (V-23): only the workflow's declared key, no node channel leakage
    assert result.output == {"upper": "ABC"}

    assert len(result.execution_logs) == 1
    summary = result.execution_logs[0].input_data
    assert summary == {"mode": "code", "code_chars": len(_UPPER_MAIN), "sandboxed": True}
    assert result.execution_logs[0].output_data == {"output_keys": ["upper"]}
    assert _UPPER_MAIN not in str(summary)
