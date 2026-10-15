"""Unit tests for app.workflow.api (spec-08 TC3, AD-10 / AD-02 v2 host registration).

spec-09 TC1 (H4/G7): the registry is injected via ``app.state.workflow_registry``
by the host composition root; the engine module keeps no module-level cache.
"""

from __future__ import annotations

import re
import time
from collections.abc import Generator
from pathlib import Path
from typing import Any, override
from unittest.mock import patch

import pytest
import yaml
from fastapi import FastAPI
from fastapi.testclient import TestClient
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlmodel import Session as DBSession
from sqlmodel import SQLModel, col, create_engine, select
from sqlalchemy.engine import Engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.pool import StaticPool

from app.api.v1.agent_assets_common import get_db_session
from app.core.logging import get_structlog_processors
from app.models.workflow_run import WorkflowRun
from app.services.workflow.db_run_recorder import DbRunRecorder
from app.models.workflow_definition import WorkflowDefinitionAsset, WorkflowVersionAsset
from app.workflow import api as workflow_api
from app.workflow import dsl
from app.workflow import store as workflow_store
from app.workflow.cli import build_registry
from app.workflow.graph_builder import GraphBuilder
from app.workflow.dsl import load_dsl_from_yaml
from app.workflow.logging_conf import redact_processor
from app.workflow.models import ExecutionLog, WorkflowValidationError
from app.workflow.nodes.base import BaseNode
from app.workflow.nodes.factory import _NODE_REGISTRY, register_node_type
from app.workflow.value_resolver import resolve_value
from app.workflow.var_pool import VarPool
from tests.unit.workflow.test_cli import _ECHO_YAML, _FAIL_YAML, _FailNode
from tests.unit.workflow.test_graph_builder import ProbeNode  # noqa: F401 — registers the probe node type

from tests.unit.workflow.p4_fixtures import bind_result, leaf, mapping_child
from tests.unit.workflow.test_final_fix01 import alias_definition
from tests.unit.workflow.test_validation_refs import _BAD_REFS, _VALUE_SITES, _value_site_definition

from tests.unit.workflow.semantic_plugins import register_semantic_plugins

pytestmark = [pytest.mark.unit, pytest.mark.usefixtures("isolated_user_workflow_dir")]


class _LeakyProbeNode(BaseNode):
    """Probe variant logging its resolved output values verbatim (H6/spec-04 fixtures)."""

    def __init__(
        self,
        key: str,
        config: dict[str, Any],
        inputs: dict[str, Any] | None = None,
        outputs: list[Any] | None = None,
        deps: Any = None,
    ) -> None:
        """Store the inputs to resolve and log at execute time."""
        super().__init__(key, "leaky_probe", config, outputs, deps)
        self._inputs = inputs or {}

    def validate_config(self) -> None:
        return None

    @override
    def execute(self, pool: VarPool) -> dict[str, Any]:
        started = time.perf_counter()
        resolved = {name: resolve_value(value, pool) for name, value in self._inputs.items()}
        self.log_execution(
            ExecutionLog(
                node_name=self.key,
                node_type="leaky_probe",
                input_data={},
                output_data=dict(resolved),
                execution_time_ms=(time.perf_counter() - started) * 1000,
            )
        )
        return resolved


register_node_type("leaky_probe", _LeakyProbeNode)


def _add_mock_auth(app: FastAPI, username: str = "test_user") -> None:
    """Inject a mock user into the FastAPI app for testing (spec-19: endpoints require auth)."""
    from unittest.mock import MagicMock

    from app.api.v1.auth import get_current_user

    mock_user = MagicMock()
    mock_user.id = 1
    mock_user.username = username
    mock_user.email = f"{username}@example.com"

    async def mock_get_current_user() -> MagicMock:
        return mock_user

    app.dependency_overrides[get_current_user] = mock_get_current_user


def _configure_database(app: FastAPI, engine: Engine) -> None:
    """Persist explicit fixture definitions and give each HTTP request its own Session."""
    registry = getattr(app.state, "workflow_registry", None)
    if registry is not None:
        registry._recorder = DbRunRecorder(lambda: DBSession(engine))
        registry._deps.recorder = registry._recorder
        with DBSession(engine) as session:
            for workflow_id in registry.list_workflows():
                if session.get(WorkflowDefinitionAsset, workflow_id) is None:
                    workflow_store.save_definition(registry.get_workflow_definition(workflow_id), session=session)

    def database() -> Generator[DBSession, None, None]:
        with DBSession(engine) as session:
            yield session

    app.dependency_overrides[get_db_session] = database


_SECOND_YAML = """
schema_version: '2'
workflow_id: alpha_workflow
kind: task
name: alpha workflow
description: second workflow for list testing
entry_point: step_one
outputs:
- key: result
  type: str
nodes:
- key: step_one
  type: probe
  inputs:
    result: step one done
  outputs:
  - key: result
    type: str
- key: step_two
  type: probe
  inputs:
    result: step two done
  outputs:
  - key: result
    type: str
- key: result_0
  type: output
  inputs:
    result:
      ref:
      - nodes
      - step_two
      - outputs
      - result
  config: {}
  outputs:
  - key: result
    type: str
edges:
- source: step_one
  target: step_two
- source: step_two
  target: result_0
- source: result_0
  target: END
"""

_DETAIL_YAML = """
schema_version: '2'
workflow_id: detail_test
kind: task
name: detail test
entry_point: step_a
outputs:
- key: result
  type: str
nodes:
- key: step_a
  type: probe
  inputs:
    result: step a done
  outputs:
  - key: result
    type: str
- key: step_b
  type: probe
  inputs:
    result: step b done
  outputs:
  - key: result
    type: str
- key: result_0
  type: output
  inputs:
    result:
      ref:
      - nodes
      - step_b
      - outputs
      - result
  config: {}
  outputs:
  - key: result
    type: str
edges:
- source: step_a
  target: step_b
- source: step_b
  target: result_0
- source: result_0
  target: END
ui_layout:
  nodes:
    step_a:
      x: 10
      y: 20
    step_b:
      x: 200
      y: 20
"""

_REDACT_DEMO_YAML = """
schema_version: '2'
workflow_id: secret_demo
kind: task
name: secret demo
entry_point: leaky
outputs:
- key: result
  type: str
nodes:
- key: leaky
  type: leaky_probe
  inputs:
    api_key: sk-live-leak-999
    result: ok
  outputs:
  - key: api_key
    type: str
  - key: result
    type: str
- key: result_0
  type: output
  inputs:
    result:
      ref:
      - nodes
      - leaky
      - outputs
      - result
  config: {}
  outputs:
  - key: result
    type: str
edges:
- source: leaky
  target: result_0
- source: result_0
  target: END
"""

_LONG_VALUE: str = "x" * 600

_LONG_YAML = f"""
schema_version: "2"
workflow_id: long_demo
kind: task
name: long demo
entry_point: verbose
outputs:
  - key: blob
    type: str
nodes:
  - key: verbose
    type: leaky_probe
    inputs:
      blob: "{_LONG_VALUE}"
    outputs:
      - key: blob
        type: str
  - key: result
    type: output
    config: {{}}
    inputs:
      blob: {{ref: [nodes, verbose, outputs, blob]}}
    outputs:
      - key: blob
        type: str
edges:
  - source: verbose
    target: result
  - source: result
    target: END
"""


@pytest.fixture(autouse=True)
def _reset_rate_limits() -> Generator[None, None, None]:
    """Clear the shared slowapi counters — the module-level limiter outlives a single test."""
    workflow_api.limiter.reset()
    yield


@pytest.fixture()
def client(tmp_path: Path, db_engine: Engine) -> Generator[TestClient, None, None]:
    """Minimal FastAPI app hosting the workflow router with an app.state-injected registry."""
    (tmp_path / "echo_demo.yaml").write_text(_ECHO_YAML, encoding="utf-8")
    (tmp_path / "detail_test.yaml").write_text(_DETAIL_YAML, encoding="utf-8")
    app = FastAPI()
    app.add_middleware(workflow_api.WorkflowExecuteDeprecationMiddleware)
    app.state.limiter = workflow_api.limiter
    app.state.workflow_registry = build_registry(tmp_path)
    app.state.workflow_directory = tmp_path
    with DBSession(db_engine) as session:
        for workflow_id in app.state.workflow_registry.list_workflows():
            workflow_store.save_definition(
                app.state.workflow_registry.get_workflow_definition(workflow_id), session=session
            )
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(workflow_api.router)
    _add_mock_auth(app, username="admin_user")

    def _override_get_db_session() -> Generator[DBSession, None, None]:
        with DBSession(db_engine) as session:
            yield session

    app.dependency_overrides[get_db_session] = _override_get_db_session
    _configure_database(app, db_engine)

    with TestClient(app) as test_client:
        yield test_client


def test_api_execute_success(client: TestClient) -> None:
    """POST execute returns the host unified envelope {code,message,data} with the projected output."""
    response = client.post("/workflows/echo_demo/execute", json={})
    assert response.status_code == 200
    envelope = response.json()
    assert envelope["code"] == 200
    assert envelope["message"] == "success"
    assert envelope["data"]["outputs"] == {"response": "hello"}
    assert len(envelope["data"]["run_id"]) == 32
    assert envelope["data"]["duration_ms"] >= 0.0
    assert envelope["data"]["workflow_version"] == 1


def test_api_unknown_workflow_returns_404(client: TestClient) -> None:
    """Unknown workflow_id: 404 host envelope with a redacted message mentioning the id."""
    response = client.post("/workflows/not_exist/execute", json={})
    assert response.status_code == 404
    envelope = response.json()
    assert envelope["code"] == 404
    assert "not_exist" in envelope["message"]
    assert envelope["data"] is None


def test_api_failure_envelope_redacted(client: TestClient, db_engine: Engine) -> None:
    """H6: node exception embedding a dummy secret never leaks via the envelope."""
    register_node_type("fail_leak", _FailNode)
    app_state = client.app.state
    fail_path = Path(app_state.workflow_directory) / "fail_demo.yaml"
    fail_path.write_text(_FAIL_YAML, encoding="utf-8")
    app_state.workflow_registry = build_registry(app_state.workflow_directory)  # rebuild with new definition
    _configure_database(client.app, db_engine)
    response = client.post("/workflows/fail_demo/execute", json={})
    assert response.status_code == 500
    assert "sk-live-leak-999" not in response.text
    envelope = response.json()
    assert envelope["code"] == 500
    assert envelope["data"] is not None
    assert "execution_logs" in envelope["data"]["metadata"]


def test_api_missing_registry_injection_returns_500(tmp_path: Path, db_engine: Engine) -> None:
    """G7: without host-injected app.state.workflow_registry the endpoint fails loudly (no implicit cache)."""
    (tmp_path / "echo_demo.yaml").write_text(_ECHO_YAML, encoding="utf-8")
    app = FastAPI()
    app.state.limiter = workflow_api.limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(workflow_api.router)
    _add_mock_auth(app)
    _configure_database(app, db_engine)
    with TestClient(app) as test_client:
        response = test_client.post("/workflows/echo_demo/execute", json={})
    assert response.status_code == 500
    assert "workflow_registry" in response.json()["message"]


def test_api_projection_non_list_non_dict_output_wrapped_as_result() -> None:
    """Egress mapping locks the non-dict/non-list branch: data = {"result": output, "metadata": {...}}."""
    metadata = {"workflow_id": "demo", "run_id": "r", "duration_ms": 1.0, "node_count": 1}
    response = workflow_api.ApiResponse(success=True, data="plain string", metadata=metadata)
    content = workflow_api._host_envelope_content(response, 200)
    assert content == {"code": 200, "message": "success", "data": {"result": "plain string", "metadata": metadata}}
    assert workflow_api._project_to_host_envelope(response, 200).status_code == 200


def test_api_projection_list_output_passes_through() -> None:
    """CONTRACT §4.13: list data passes through as ``data`` directly (no result/metadata wrapping)."""
    response = workflow_api.ApiResponse(success=True, data=[{"workflow_id": "a"}, {"workflow_id": "b"}])
    content = workflow_api._host_envelope_content(response, 200)
    assert content == {"code": 200, "message": "success", "data": [{"workflow_id": "a"}, {"workflow_id": "b"}]}


def test_list_workflows_empty(tmp_path: Path, db_engine: Engine) -> None:
    """Empty registry returns data=[], code=200."""
    app = FastAPI()
    app.state.limiter = workflow_api.limiter
    app.state.workflow_registry = build_registry(tmp_path)
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(workflow_api.router)
    _add_mock_auth(app)
    _configure_database(app, db_engine)
    with TestClient(app) as test_client:
        response = test_client.get("/workflows")
    assert response.status_code == 200
    envelope = response.json()
    assert envelope["code"] == 200
    assert envelope["message"] == "success"
    assert envelope["data"] == []


def test_list_workflows_returns_summaries_sorted(tmp_path: Path, db_engine: Engine) -> None:
    """Two registered workflows: returns 2 summaries sorted by workflow_id ascending."""
    (tmp_path / "echo_demo.yaml").write_text(_ECHO_YAML, encoding="utf-8")
    (tmp_path / "alpha_workflow.yaml").write_text(_SECOND_YAML, encoding="utf-8")
    app = FastAPI()
    app.state.limiter = workflow_api.limiter
    app.state.workflow_registry = build_registry(tmp_path)
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(workflow_api.router)
    _add_mock_auth(app)
    _configure_database(app, db_engine)
    with TestClient(app) as test_client:
        response = test_client.get("/workflows")
    assert response.status_code == 200
    data = response.json()["data"]
    assert len(data) == 2
    assert data[0]["workflow_id"] == "alpha_workflow"
    assert data[0]["node_count"] == 3
    assert data[0]["entry_point"] == "step_one"
    assert data[1]["workflow_id"] == "echo_demo"
    assert data[1]["node_count"] == 2
    assert data[1]["entry_point"] == "greet"


def test_list_workflows_reflects_registry_changes(tmp_path: Path, db_engine: Engine) -> None:
    """H4: no module-level cache; consecutive calls reflect registry changes in real time."""
    (tmp_path / "echo_demo.yaml").write_text(_ECHO_YAML, encoding="utf-8")
    app = FastAPI()
    app.state.limiter = workflow_api.limiter
    app.state.workflow_registry = build_registry(tmp_path)
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(workflow_api.router)
    _add_mock_auth(app)
    _configure_database(app, db_engine)
    with TestClient(app) as test_client:
        first = test_client.get("/workflows").json()["data"]
        assert len(first) == 1
        (tmp_path / "alpha_workflow.yaml").write_text(_SECOND_YAML, encoding="utf-8")
        app.state.workflow_registry = build_registry(tmp_path)
        _configure_database(app, db_engine)
        second = test_client.get("/workflows").json()["data"]
        assert len(second) == 2


def test_list_workflows_missing_registry_returns_500(tmp_path: Path, db_engine: Engine) -> None:
    """H4/G7: list endpoint also requires host-injected registry."""
    app = FastAPI()
    app.state.limiter = workflow_api.limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(workflow_api.router)
    _add_mock_auth(app)
    _configure_database(app, db_engine)
    with TestClient(app) as test_client:
        response = test_client.get("/workflows")
    assert response.status_code == 500
    assert "workflow_registry" in response.json()["message"]


def test_get_workflow_json_projection(client: TestClient) -> None:
    """GET /workflows/{id} format=json returns the DSL definition with key fields."""
    response = client.get("/workflows/detail_test")
    assert response.status_code == 200
    envelope = response.json()
    assert envelope["code"] == 200
    assert envelope["message"] == "success"
    data = envelope["data"]
    assert data["schema_version"] == "2"
    assert data["workflow_id"] == "detail_test"
    assert data["entry_point"] == "step_a"
    assert len(data["nodes"]) == 3
    assert "edges" in data


def test_get_workflow_json_ui_layout_preserved(client: TestClient) -> None:
    """D4: ui_layout annotation is a declared field and survives model_dump projection."""
    response = client.get("/workflows/detail_test")
    data = response.json()["data"]
    assert "ui_layout" in data
    assert data["ui_layout"]["nodes"]["step_a"] == {"x": 10, "y": 20}
    assert data["ui_layout"]["nodes"]["step_b"] == {"x": 200, "y": 20}


def test_get_workflow_yaml_roundtrip(client: TestClient) -> None:
    """format=yaml: data.yaml_text round-trips back to the same dict as json projection."""
    json_resp = client.get("/workflows/detail_test?format=json")
    yaml_resp = client.get("/workflows/detail_test?format=yaml")
    assert yaml_resp.status_code == 200
    yaml_text = yaml_resp.json()["data"]["yaml_text"]
    assert isinstance(yaml_text, str)
    roundtripped = yaml.safe_load(yaml_text)
    json_data = {k: v for k, v in json_resp.json()["data"].items() if k != "metadata"}
    assert roundtripped == json_data


def test_get_workflow_unknown_returns_404(client: TestClient) -> None:
    """Unknown workflow_id: 404 envelope with redacted message, data=null."""
    response = client.get("/workflows/nonexistent_workflow")
    assert response.status_code == 404
    envelope = response.json()
    assert envelope["code"] == 404
    assert "nonexistent_workflow" in envelope["message"]
    assert envelope["data"] is None


def test_get_workflow_missing_registry_returns_500(tmp_path: Path, db_engine: Engine) -> None:
    """H4/G7: detail endpoint also requires host-injected registry."""
    app = FastAPI()
    app.state.limiter = workflow_api.limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(workflow_api.router)
    _add_mock_auth(app)
    _configure_database(app, db_engine)
    with TestClient(app) as test_client:
        response = test_client.get("/workflows/any_id")
    assert response.status_code == 500
    assert "workflow_registry" in response.json()["message"]


def test_api_module_uses_only_safe_yaml() -> None:
    """S16: api.py source uses only yaml.safe_dump, no unsafe yaml.dump or yaml.load."""
    import inspect
    import re

    source = inspect.getsource(workflow_api)
    assert "safe_dump" in source
    unsafe_dump = re.findall(r"yaml\.dump\s*\(", source)
    assert not unsafe_dump, "Found unsafe yaml.dump() calls in api.py"
    unsafe_load = re.findall(r"yaml\.load\s*\(", source)
    assert not unsafe_load, "Found unsafe yaml.load() calls in api.py"


def test_host_processor_chain_contains_redact() -> None:
    """AD-02 v2: host composition root registers redact_processor globally."""
    assert redact_processor in get_structlog_processors()


def test_execute_embeds_execution_logs(client: TestClient) -> None:
    """Successful task execution leaves full logs in the run detail."""
    response = client.post("/workflows/echo_demo/execute", json={})
    assert response.status_code == 200
    run_id = response.json()["data"]["run_id"]
    detail = client.get(f"/workflows/echo_demo/runs/{run_id}")
    logs = detail.json()["data"].get("execution_logs")
    assert logs is not None, "execution_logs must be present in success metadata"
    assert len(logs) == 1
    log_entry = logs[0]
    for field in ("node_name", "node_type", "timestamp", "input_data", "output_data", "execution_time_ms", "error"):
        assert field in log_entry, f"execution log missing required field: {field}"
    assert isinstance(log_entry["timestamp"], str)
    assert log_entry["node_name"] == "greet"


def test_execute_logs_redact_secrets(tmp_path: Path, db_engine: Engine) -> None:
    """H6: execution_logs redact secret-looking keys (api_key -> ***REDACTED***)."""
    (tmp_path / "secret_demo.yaml").write_text(_REDACT_DEMO_YAML, encoding="utf-8")
    app = FastAPI()
    app.state.limiter = workflow_api.limiter
    app.state.workflow_registry = build_registry(tmp_path)
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(workflow_api.router)
    _add_mock_auth(app)
    _configure_database(app, db_engine)
    with TestClient(app) as test_client:
        response = test_client.post("/workflows/secret_demo/execute", json={})
        assert response.status_code == 200
        run_id = response.json()["data"]["run_id"]
        logs = test_client.get(f"/workflows/secret_demo/runs/{run_id}").json()["data"]["execution_logs"]
    assert len(logs) == 1
    output_data = logs[0]["output_data"]
    assert output_data["api_key"] == "***REDACTED***"
    assert "sk-live-leak-999" not in str(logs)
    assert output_data["result"] == "ok"


def test_execute_logs_truncate_long_values(tmp_path: Path, db_engine: Engine) -> None:
    """spec-04: string values > 500 chars in execution_logs are truncated (max_len=500)."""
    (tmp_path / "long_demo.yaml").write_text(_LONG_YAML, encoding="utf-8")
    app = FastAPI()
    app.state.limiter = workflow_api.limiter
    app.state.workflow_registry = build_registry(tmp_path)
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(workflow_api.router)
    _add_mock_auth(app)
    _configure_database(app, db_engine)
    with TestClient(app) as test_client:
        response = test_client.post("/workflows/long_demo/execute", json={})
        assert response.status_code == 200
        run_id = response.json()["data"]["run_id"]
        logs = test_client.get(f"/workflows/long_demo/runs/{run_id}").json()["data"]["execution_logs"]
    blob = logs[0]["output_data"]["blob"]
    assert len(blob) < len(_LONG_VALUE)
    assert blob.endswith("...(truncated)")


def test_execute_failure_includes_execution_logs(client: TestClient, db_engine: Engine) -> None:
    """Failed execution envelope includes partial traces in data.metadata (Dify-like)."""
    register_node_type("fail_leak", _FailNode)
    app_state = client.app.state
    fail_path = Path(app_state.workflow_directory) / "fail_demo.yaml"
    fail_path.write_text(_FAIL_YAML, encoding="utf-8")
    app_state.workflow_registry = build_registry(app_state.workflow_directory)
    _configure_database(client.app, db_engine)
    response = client.post("/workflows/fail_demo/execute", json={})
    assert response.status_code == 500
    data = response.json()["data"]
    assert data is not None
    assert "execution_logs" in data["metadata"]
    assert isinstance(data["metadata"]["execution_logs"], list)


def test_execute_persists_run_listable_via_history(client: TestClient) -> None:
    """Successful execution persists a WorkflowRun row retrievable via the list endpoint."""
    response = client.post("/workflows/echo_demo/execute", json={})
    assert response.status_code == 200
    run_id = response.json()["data"]["run_id"]

    list_response = client.get("/workflows/echo_demo/runs")
    assert list_response.status_code == 200
    page = list_response.json()["data"]
    assert page["total"] == 1
    assert page["items"][0]["run_id"] == run_id
    assert page["items"][0]["status"] == "success"


def test_execute_failure_persists_run(client: TestClient, db_engine: Engine) -> None:
    """Failed execution also persists a WorkflowRun row with status=failed."""
    register_node_type("fail_leak", _FailNode)
    app_state = client.app.state
    fail_path = Path(app_state.workflow_directory) / "fail_demo.yaml"
    fail_path.write_text(_FAIL_YAML, encoding="utf-8")
    app_state.workflow_registry = build_registry(app_state.workflow_directory)
    _configure_database(client.app, db_engine)

    response = client.post("/workflows/fail_demo/execute", json={})
    assert response.status_code == 500
    run_id = response.json()["data"]["metadata"]["run_id"]

    list_response = client.get("/workflows/fail_demo/runs")
    assert list_response.status_code == 200
    page = list_response.json()["data"]
    assert page["total"] == 1
    assert page["items"][0]["status"] == "failed"
    assert page["items"][0]["run_id"] == run_id


def test_get_workflow_run_detail(client: TestClient) -> None:
    """GET /workflows/{id}/runs/{run_id} returns full detail with execution_logs."""
    response = client.post("/workflows/echo_demo/execute", json={})
    run_id = response.json()["data"]["run_id"]

    detail_response = client.get(f"/workflows/echo_demo/runs/{run_id}")
    assert detail_response.status_code == 200
    detail = detail_response.json()["data"]
    assert detail["run_id"] == run_id
    assert detail["status"] == "success"
    assert "execution_logs" in detail
    assert "input_data" in detail


def test_get_workflow_run_unknown_returns_404(client: TestClient) -> None:
    """GET /workflows/{id}/runs/{unknown} returns 404."""
    response = client.get("/workflows/echo_demo/runs/nonexistent_run_id")
    assert response.status_code == 404


def test_list_workflow_runs_pagination(client: TestClient) -> None:
    """GET /workflows/{id}/runs supports pagination."""
    for _ in range(3):
        client.post("/workflows/echo_demo/execute", json={})

    page1 = client.get("/workflows/echo_demo/runs?page=1&pageSize=2").json()["data"]
    assert len(page1["items"]) == 2
    assert page1["total"] == 3

    page2 = client.get("/workflows/echo_demo/runs?page=2&pageSize=2").json()["data"]
    assert len(page2["items"]) == 1


def test_serialize_execution_logs_unit() -> None:
    """spec-04 REFACTOR: _serialize_execution_logs produces redacted JSON-ready dicts."""
    from datetime import datetime

    from app.workflow.models import ExecutionLog

    logs = [
        ExecutionLog(
            node_name="n1",
            node_type="echo",
            timestamp=datetime(2026, 1, 1, 12, 0, 0),
            input_data={"token": "abc123"},
            output_data={"result": "ok"},
            execution_time_ms=10.0,
        ),
    ]
    serialized = workflow_api._serialize_execution_logs(logs)
    assert len(serialized) == 1
    assert serialized[0]["node_name"] == "n1"
    assert serialized[0]["input_data"]["token"] == "***REDACTED***"  # noqa: S105 — dict key, not a secret
    assert serialized[0]["timestamp"] == "2026-01-01T12:00:00"


# ---------------------------------------------------------------------------
# spec-p1 TC-P1-05: PUT takes the schema-2 DSL only; spec-p2 saves without
# compiling and lets the first execution compile (lazy)
# ---------------------------------------------------------------------------

_DSL_PAYLOAD: dict[str, Any] = {
    "schema_version": "2",
    "workflow_id": "save_test",
    "kind": "task",
    "name": "Save test",
    "description": "PUT happy path",
    "entry_point": "classify",
    "inputs": [{"key": "query", "type": "str", "description": "user question"}],
    # 终端节点是 fetch(http)，V-23 同名投影要求 outputs 键唯一命中其 outputs 契约
    "outputs": [{"key": "response", "type": "json", "description": "HTTP 响应体"}],
    "nodes": [
        {
            "key": "classify",
            "type": "llm",
            "name": "Classify",
            "inputs": {"system_prompt": "Classify the question.", "user_prompt": "${input.query}"},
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

_LEGACY_PAYLOAD: dict[str, Any] = {
    "workflow_id": "save_test",
    "entry_point": "classify",
    "nodes": [{"name": "classify", "type": "llm", "config": {}}],
    "edges": [{"source": "classify", "target": "END"}],
    "state_schema": {"input": {"type": "str", "description": "user input"}},
}


def _dsl_payload(**overrides: Any) -> dict[str, Any]:
    """Shallow-clone the base DSL payload with top-level overrides."""
    return {**_DSL_PAYLOAD, **overrides}


@pytest.fixture()
def db_engine() -> Generator[Engine, None, None]:
    """In-memory SQLite with the full metadata (zero external services, R7)."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    try:
        yield engine
    finally:
        engine.dispose()


@pytest.fixture()
def save_client(tmp_path: Path, db_engine: Engine) -> Generator[TestClient, None, None]:
    """FastAPI app with an empty registry and a real DB session for PUT tests."""
    app = FastAPI()
    app.state.limiter = workflow_api.limiter
    app.state.workflow_registry = build_registry(tmp_path)
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(workflow_api.router)
    _add_mock_auth(app, username="admin_user")

    def _override_get_db_session() -> Generator[DBSession, None, None]:
        with DBSession(db_engine) as session:
            yield session

    app.dependency_overrides[get_db_session] = _override_get_db_session

    with TestClient(app) as test_client:
        yield test_client


def _put(client: TestClient, workflow_id: str, payload: dict[str, Any]) -> Any:
    """PUT one definition as an authenticated team member."""
    return client.put(f"/workflows/{workflow_id}", json=payload)


def _snapshots(db_engine: Engine, workflow_id: str) -> list[WorkflowVersionAsset]:
    with DBSession(db_engine) as session:
        return list(
            session.exec(
                select(WorkflowVersionAsset)
                .where(col(WorkflowVersionAsset.workflow_id) == workflow_id)
                .order_by(col(WorkflowVersionAsset.version))
            ).all()
        )


def test_save_workflow_happy_path(save_client: TestClient) -> None:
    """A schema-2 DSL body saves into the registry; the first execution compiles it (lazy)."""
    response = _put(save_client, "save_test", _DSL_PAYLOAD)

    assert response.status_code == 200
    envelope = response.json()
    assert envelope["code"] == 200
    assert envelope["message"] == "success"
    data = envelope["data"]
    assert data["schema_version"] == "2"
    assert data["workflow_id"] == "save_test"
    assert data["kind"] == "task"
    assert data["entry_point"] == "classify"
    assert [node["key"] for node in data["nodes"]] == ["classify", "fetch", "result"]

    registry = save_client.app.state.workflow_registry
    assert registry.has_workflow("save_test")
    stored = registry.get_uncompiled("save_test")
    assert isinstance(stored, dsl.WorkflowDefinition)
    assert stored.outputs[0].key == "response"


def test_save_workflow_persists_three_tables_and_snapshot(save_client: TestClient, db_engine: Engine) -> None:
    """TC-P1-06: one PUT writes the three definition tables plus one version snapshot."""
    assert _put(save_client, "save_test", _DSL_PAYLOAD).status_code == 200

    with DBSession(db_engine) as session:
        asset = session.get(WorkflowDefinitionAsset, "save_test")
        assert asset is not None
        assert asset.schema_version == "2"
        assert asset.kind == "task"
        assert asset.status == "draft"
        assert asset.version == 1
        assert [(n.name, n.type) for n in asset.nodes] == [
            ("classify", "llm"),
            ("fetch", "http"),
            ("result", "output"),
        ]
        assert [(e.source, e.target) for e in asset.edges] == [
            ("classify", "fetch"),
            ("fetch", "result"),
            ("result", "END"),
        ]

    versions = [snapshot.version for snapshot in _snapshots(db_engine, "save_test")]
    assert versions == [1]

    mirror = load_dsl_from_yaml(workflow_store.user_workflow_dir() / "save_test.yaml")
    assert mirror.workflow_id == "save_test"


def test_save_workflow_second_put_bumps_version(save_client: TestClient, db_engine: Engine) -> None:
    """TC-P1-06: consecutive PUTs produce version 1 then 2, snapshots are insert-only."""
    assert _put(save_client, "save_test", _DSL_PAYLOAD).status_code == 200
    second = _put(save_client, "save_test", _dsl_payload(name="Save test v2"))

    assert second.status_code == 200
    assert second.json()["data"]["version"] == 2
    assert second.json()["data"]["name"] == "Save test v2"
    assert [snapshot.version for snapshot in _snapshots(db_engine, "save_test")] == [1, 2]
    with DBSession(db_engine) as session:
        asset = session.get(WorkflowDefinitionAsset, "save_test")
        assert asset is not None
        assert asset.version == 2


def test_save_workflow_atomic_replace(save_client: TestClient) -> None:
    """S13: re-PUT with the same id replaces the stored definition, never doubles it."""
    assert _put(save_client, "save_test", _DSL_PAYLOAD).status_code == 200
    replacement = _dsl_payload(
        entry_point="only_llm",
        nodes=[
            {"key": "only_llm", "type": "llm", "inputs": {"user_prompt": "${input.query}"}},
            {
                "key": "result",
                "type": "output",
                "inputs": {"response": {"ref": ["nodes", "only_llm", "outputs", "response"]}},
            },
        ],
        edges=[{"source": "only_llm", "target": "result"}, {"source": "result", "target": "END"}],
        outputs=[{"key": "response", "type": "str"}],
    )
    assert _put(save_client, "save_test", replacement).status_code == 200

    registry = save_client.app.state.workflow_registry
    assert registry.get_registry_stats()["workflow_count"] == 1
    stored = registry.get_uncompiled("save_test")
    assert stored is not None
    assert len(stored.nodes) == 2
    assert stored.entry_point == "only_llm"


def test_save_workflow_supersedes_compiled_definition(save_client: TestClient) -> None:
    """PUT over a same-id eagerly-compiled definition replaces it and drops the compile cache (C6/H7)."""
    registry = save_client.app.state.workflow_registry
    registry.register_workflow(
        dsl.WorkflowDefinition(
            workflow_id="save_test",
            entry_point="greet",
            outputs=[dsl.FieldDef(key="value")],
            nodes=[
                dsl.Node(key="greet", type="probe", inputs={"value": "old"}),
                dsl.Node(
                    key="result",
                    type="output",
                    inputs={"value": {"ref": ["nodes", "greet", "outputs", "value"]}},
                    outputs=[dsl.FieldDef(key="value")],
                ),
            ],
            edges=[dsl.Edge(source="greet", target="result"), dsl.Edge(source="result", target="END")],
        )
    )
    assert registry.has_workflow("save_test")
    assert registry.get_node_by_name("save_test", "greet") is not None  # eagerly compiled

    assert _put(save_client, "save_test", _DSL_PAYLOAD).status_code == 200
    stored = registry.get_workflow_definition("save_test")
    assert stored is not None
    assert stored.entry_point == "classify"
    # the stale compile cache was dropped with the replaced definition
    assert registry.get_node_by_name("save_test", "greet") is None


@pytest.mark.parametrize("schema_version", [None, "1", 1, "2.0"])
def test_save_workflow_rejects_non_dsl_payload(save_client: TestClient, schema_version: Any) -> None:
    """PUT only accepts schema_version "2": anything else is 422 with a recreate hint."""
    payload = dict(_LEGACY_PAYLOAD)
    if schema_version is not None:
        payload["schema_version"] = schema_version

    with patch("app.workflow.api._save_definition_committed") as mock_save:
        response = _put(save_client, "save_test", payload)

    assert response.status_code == 422
    message = response.json()["message"]
    assert "schema_version" in message
    assert "recreate" in message
    mock_save.assert_not_called()
    assert save_client.app.state.workflow_registry.list_uncompiled() == []


def test_save_workflow_rejects_legacy_node_shape(save_client: TestClient) -> None:
    """schema_version 2 with v1 ``name``-keyed nodes → 422 pointing at the missing ``key``."""
    payload = _dsl_payload(
        nodes=[{"name": "classify", "type": "llm", "config": {}}],
        edges=[{"source": "classify", "target": "END"}],
    )
    with patch("app.workflow.api._save_definition_committed") as mock_save:
        response = _put(save_client, "save_test", payload)

    assert response.status_code == 422
    assert "key" in response.json()["message"]
    mock_save.assert_not_called()


def test_save_workflow_missing_entry_point_returns_422(save_client: TestClient) -> None:
    """Payload missing entry_point → 422, no registry or DB side-effect."""
    payload = {k: v for k, v in _DSL_PAYLOAD.items() if k != "entry_point"}
    payload["workflow_id"] = "bad_ep"
    with patch("app.workflow.api._save_definition_committed") as mock_save:
        response = _put(save_client, "bad_ep", payload)

    assert response.status_code == 422
    assert "entry_point" in response.json()["message"]
    registry = save_client.app.state.workflow_registry
    assert registry.list_uncompiled() == []
    mock_save.assert_not_called()


def test_save_workflow_empty_nodes_returns_422(save_client: TestClient) -> None:
    """Empty nodes list → 422, no registry side-effect."""
    with patch("app.workflow.api._save_definition_committed") as mock_save:
        response = _put(save_client, "no_nodes", _dsl_payload(workflow_id="no_nodes", nodes=[]))

    assert response.status_code == 422
    assert "node" in response.json()["message"]
    mock_save.assert_not_called()
    assert save_client.app.state.workflow_registry.list_uncompiled() == []


def test_save_workflow_id_mismatch_returns_422(save_client: TestClient) -> None:
    """body.workflow_id != path id → 422."""
    with patch("app.workflow.api._save_definition_committed") as mock_save:
        response = _put(save_client, "save_test", _dsl_payload(workflow_id="other_id"))

    assert response.status_code == 422
    message = response.json()["message"]
    assert "workflow_id" in message
    assert "other_id" not in message
    mock_save.assert_not_called()
    assert save_client.app.state.workflow_registry.list_uncompiled() == []


def test_save_workflow_fills_defaults_when_new_fields_absent(save_client: TestClient) -> None:
    """A body carrying only the structural minimum gets every DSL default filled in."""
    minimal: dict[str, Any] = {
        "schema_version": "2",
        "workflow_id": "minimal_wf",
        "entry_point": "start",
        "outputs": [{"key": "response", "type": "str"}],
        "nodes": [
            {"key": "start", "type": "llm", "inputs": {"user_prompt": "hi"}},
            {
                "key": "result",
                "type": "output",
                "inputs": {"response": {"ref": ["nodes", "start", "outputs", "response"]}},
            },
        ],
        "edges": [{"source": "start", "target": "result"}, {"source": "result", "target": "END"}],
    }
    response = _put(save_client, "minimal_wf", minimal)

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["kind"] == "task"
    assert data["status"] == "draft"
    assert data["version"] == 1
    assert data["max_cycles"] == 25
    assert data["secrets"] == {}
    assert data["state"] == {}
    assert data["features"]["timeout"] == 600
    assert data["features"]["allow_private_networks"] is True
    assert data["nodes"][0]["is_answer"] is False


def test_save_workflow_reports_validation_issues(save_client: TestClient, db_engine: Engine) -> None:
    """AD-V2-16: an error-severity issue from validate_definition is a hard 422 with the issue list."""
    payload = _dsl_payload(
        workflow_id="no_outputs",
        outputs=[],
        nodes=_DSL_PAYLOAD["nodes"][:2],
        edges=[{"source": "classify", "target": "fetch"}, {"source": "fetch", "target": "END"}],
    )
    response = _put(save_client, "no_outputs", payload)

    assert response.status_code == 422
    envelope = response.json()
    issues = envelope["data"]["metadata"]["issues"]
    assert [issue["code"] for issue in issues] == ["KIND_OUTPUTS_REQUIRED"]
    assert issues[0]["field"] == "outputs"
    assert "KIND_OUTPUTS_REQUIRED" in envelope["message"]
    assert save_client.app.state.workflow_registry.list_uncompiled() == []
    with DBSession(db_engine) as session:
        assert session.get(WorkflowDefinitionAsset, "no_outputs") is None
        assert session.exec(select(WorkflowVersionAsset)).all() == []


def test_save_workflow_rejects_bad_node_key(save_client: TestClient) -> None:
    """NODE_KEY_INVALID surfaces as 422 with the node locator in the issue path."""
    payload = _dsl_payload(
        workflow_id="bad_key",
        entry_point="Classify",
        nodes=[{"key": "Classify", "type": "llm", "inputs": {"user_prompt": "hi"}}],
        edges=[{"source": "Classify", "target": "END"}],
    )
    response = _put(save_client, "bad_key", payload)

    assert response.status_code == 422
    issues = response.json()["data"]["metadata"]["issues"]
    assert "NODE_KEY_INVALID" in [issue["code"] for issue in issues]
    assert save_client.app.state.workflow_registry.list_uncompiled() == []


def test_save_workflow_rejects_unknown_entry_point(save_client: TestClient) -> None:
    """ENTRY_MISSING: entry_point must name a declared node key."""
    response = _put(save_client, "bad_entry", _dsl_payload(workflow_id="bad_entry", entry_point="ghost"))

    assert response.status_code == 422
    issues = response.json()["data"]["metadata"]["issues"]
    assert [issue["code"] for issue in issues] == ["ENTRY_MISSING", "REF_NOT_GUARANTEED"]
    assert save_client.app.state.workflow_registry.list_uncompiled() == []


def test_save_workflow_plaintext_secret_rejected(save_client: TestClient) -> None:
    """A plaintext secret value is refused and never echoed back (H6)."""
    payload = _dsl_payload(workflow_id="secret_wf", secrets={"api_key": {"value": "super-plain-123"}})
    with patch("app.workflow.api._save_definition_committed") as mock_save:
        response = _put(save_client, "secret_wf", payload)

    assert response.status_code == 422
    assert "secrets" in response.json()["message"]
    assert "super-plain-123" not in response.text
    mock_save.assert_not_called()
    assert save_client.app.state.workflow_registry.list_uncompiled() == []


def test_save_workflow_env_secret_ref_accepted(save_client: TestClient) -> None:
    """An env-backed SecretRef is the only accepted secret shape and round-trips."""
    payload = _dsl_payload(workflow_id="secret_wf", secrets={"api_key": {"env": "API_KEY"}})
    response = _put(save_client, "secret_wf", payload)

    assert response.status_code == 200
    assert response.json()["data"]["secrets"] == {"api_key": {"env": "API_KEY", "provider": None}}
    stored = save_client.app.state.workflow_registry.get_uncompiled("secret_wf")
    assert stored is not None
    assert stored.secrets["api_key"].env == "API_KEY"


def test_save_workflow_persist_failure_returns_500(save_client: TestClient) -> None:
    """Persistence failure → 500 and nothing registered (save happens before registration)."""
    with patch("app.workflow.api._save_definition_committed", side_effect=OSError("disk full")):
        response = _put(save_client, "save_test", _DSL_PAYLOAD)

    assert response.status_code == 500
    assert "save_test" in response.json()["message"]
    registry = save_client.app.state.workflow_registry
    assert registry.list_uncompiled() == []
    assert not registry.has_workflow("save_test")


def test_save_workflow_accepts_unknown_node_type(save_client: TestClient) -> None:
    """Spec-01 rejects an uninstalled type, then accepts its legacy open registration."""
    payload = _dsl_payload(
        workflow_id="plugin_wf",
        entry_point="custom",
        nodes=[
            {
                "key": "custom",
                "type": "shell",
                "config": {"command": "ls"},
                "outputs": [{"key": "response", "type": "json"}],
            },
            {
                "key": "result",
                "type": "output",
                "inputs": {"response": {"ref": ["nodes", "custom", "outputs", "response"]}},
            },
        ],
        edges=[{"source": "custom", "target": "result"}, {"source": "result", "target": "END"}],
    )
    response = _put(save_client, "plugin_wf", payload)
    assert response.status_code == 422
    assert response.json()["data"]["metadata"]["issues"][0]["code"] == "NODE_TYPE_UNKNOWN"
    register_semantic_plugins("shell")
    response = _put(save_client, "plugin_wf", payload)
    assert response.status_code == 200
    assert save_client.app.state.workflow_registry.list_uncompiled() == ["plugin_wf"]


def _python_payload(config: dict[str, Any], workflow_id: str = "py_test") -> dict[str, Any]:
    """A minimal single-node DSL definition carrying one ``python`` node."""
    return {
        "schema_version": "2",
        "workflow_id": workflow_id,
        "kind": "task",
        "entry_point": "transform",
        "outputs": [{"key": "upper", "type": "str"}],
        "nodes": [
            {
                "key": "transform",
                "type": "python",
                "config": config,
                "outputs": [{"key": "upper", "type": "str"}],
            },
            {
                "key": "result",
                "type": "output",
                "inputs": {"upper": {"ref": ["nodes", "transform", "outputs", "upper"]}},
            },
        ],
        "edges": [{"source": "transform", "target": "result"}, {"source": "result", "target": "END"}],
    }


def _saved_config(save_client: TestClient, workflow_id: str) -> dict[str, Any]:
    """Read back the stored definition's first node config from the uncompiled set."""
    stored = save_client.app.state.workflow_registry.get_uncompiled(workflow_id)
    assert stored is not None
    return stored.nodes[0].config


def test_save_workflow_python_code_node_accepted(save_client: TestClient) -> None:
    """S18: code-only python with a def main contract is allowed, sandboxed forced true."""
    response = _put(save_client, "py_test", _python_payload({"code": 'def main():\n    return {"upper": "fixed"}'}))

    assert response.status_code == 200
    assert response.json()["data"]["nodes"][0]["config"]["sandboxed"] is True
    assert _saved_config(save_client, "py_test")["sandboxed"] is True


def test_save_workflow_python_entry_node_rejected(save_client: TestClient) -> None:
    """S18 condition 1: entry mode can load arbitrary repo modules, so it cannot be sandboxed.

    The code carries a valid ``def main`` so the S18 rejection comes from the
    ``entry`` mode itself, not from the TC-P2-07 code contract running first.
    """
    with patch("app.workflow.api._save_definition_committed") as mock_save:
        response = _put(
            save_client,
            "entry_test",
            _python_payload(
                {"entry": "app.utils:helper", "code": "def main():\n    return {}"},
                workflow_id="entry_test",
            ),
        )

    assert response.status_code == 422
    assert "entry" in response.json()["message"]
    mock_save.assert_not_called()
    assert save_client.app.state.workflow_registry.list_uncompiled() == []


@pytest.mark.parametrize("config", [{}, {"code": ""}, {"code": "   \n"}])
def test_save_workflow_python_unusable_code_rejected(save_client: TestClient, config: dict[str, Any]) -> None:
    """S18: no usable code is rejected before the AST check, so a blank node can never be registered.

    Reachable in practice: the designer's default python config is an empty code
    string, and the frontend pre-check is not the security boundary.
    """
    with patch("app.workflow.api._save_definition_committed") as mock_save:
        response = _put(save_client, "blank_code", _python_payload(config, workflow_id="blank_code"))

    assert response.status_code == 422
    assert "code" in response.json()["message"]
    mock_save.assert_not_called()
    assert save_client.app.state.workflow_registry.list_uncompiled() == []


def test_save_workflow_python_illegal_code_rejected(save_client: TestClient) -> None:
    """S18 condition 2: AST pre-check rejects, naming the rule but never the code (H6)."""
    payload = _python_payload(
        {"code": 'def main():\n    secret_marker = "hunter2"\n    import os\n    return {}'},
        workflow_id="ast_test",
    )
    with patch("app.workflow.api._save_definition_committed") as mock_save:
        response = _put(save_client, "ast_test", payload)

    assert response.status_code == 422
    message = response.json()["message"]
    assert "nodes/0/config/code" in message
    assert "hunter2" not in message
    assert "secret_marker" not in message
    mock_save.assert_not_called()
    assert save_client.app.state.workflow_registry.list_uncompiled() == []


def test_save_workflow_python_sandboxed_flag_is_forced(save_client: TestClient) -> None:
    """S18 condition 3: sandboxed is a security property, so the client value is overwritten."""
    response = _put(
        save_client,
        "forced_test",
        _python_payload({"code": "def main():\n    return {}", "sandboxed": False}, workflow_id="forced_test"),
    )

    assert response.status_code == 200
    assert response.json()["data"]["nodes"][0]["config"]["sandboxed"] is True
    assert _saved_config(save_client, "forced_test")["sandboxed"] is True


# ---------------------------------------------------------------------------
# spec-20 SSRF guard on the http node url input
# ---------------------------------------------------------------------------


def _http_payload(
    url: Any | None,
    *,
    workflow_id: str = "http_wf",
    allow_private_networks: bool = True,
    config: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """A single-http-node DSL definition; ``url=None`` omits the url input."""
    inputs: dict[str, Any] = {"method": "GET"}
    if url is not None:
        inputs["url"] = url
    return {
        "schema_version": "2",
        "workflow_id": workflow_id,
        "kind": "task",
        "entry_point": "fetch",
        "inputs": [
            {"key": "api_base", "type": "str"},
            {"key": "endpoint", "type": "str"},
        ],
        # 终端节点是 fetch(http)，V-23 同名投影要求 outputs 键唯一命中其 outputs 契约
        "outputs": [{"key": "response", "type": "json"}],
        "features": {"allow_private_networks": allow_private_networks},
        "nodes": [
            {"key": "fetch", "type": "http", "inputs": inputs, "config": config or {}},
            {
                "key": "result",
                "type": "output",
                "inputs": {"response": {"ref": ["nodes", "fetch", "outputs", "response"]}},
            },
        ],
        "edges": [{"source": "fetch", "target": "result"}, {"source": "result", "target": "END"}],
    }


def _fake_validate_http_url(url: str, *, allow_private_networks: bool = True) -> None:
    """Stand-in for the spec-20 guard: refuses private addresses unless allowed."""
    if not allow_private_networks and "169.254" in url:
        raise WorkflowValidationError(f"URL targets a blocked address range: {url}")


def test_save_workflow_http_private_url_rejected_when_strict(save_client: TestClient) -> None:
    """features.allow_private_networks=false + literal private url → 422."""
    payload = _http_payload("http://169.254.169.254/latest/meta-data", allow_private_networks=False)
    with (
        patch("app.workflow.api.validate_http_url", side_effect=_fake_validate_http_url) as mock_validate,
        patch("app.workflow.api._save_definition_committed") as mock_save,
    ):
        response = _put(save_client, "http_wf", payload)

    assert response.status_code == 422
    assert "nodes/0/inputs/url" in response.json()["message"]
    assert "169.254.169.254" not in response.json()["message"]
    mock_validate.assert_called_once_with("http://169.254.169.254/latest/meta-data", allow_private_networks=False)
    mock_save.assert_not_called()


def test_save_workflow_http_private_url_allowed_by_default(save_client: TestClient) -> None:
    """The permissive default (internal targets) lets the same url through."""
    payload = _http_payload("http://169.254.169.254/latest/meta-data")
    with patch("app.workflow.api.validate_http_url", side_effect=_fake_validate_http_url) as mock_validate:
        response = _put(save_client, "http_wf", payload)

    assert response.status_code == 200
    mock_validate.assert_called_once_with("http://169.254.169.254/latest/meta-data", allow_private_networks=True)


def test_save_workflow_http_template_url_skips_registration_check(save_client: TestClient) -> None:
    """An unresolved ``${}`` template has no host to resolve; the runtime check still applies."""
    payload = _http_payload("${input.api_base}/items", allow_private_networks=False)
    with patch("app.workflow.api.validate_http_url") as mock_validate:
        response = _put(save_client, "http_wf", payload)

    assert response.status_code == 200
    mock_validate.assert_not_called()


def test_save_workflow_http_ref_url_skips_registration_check(save_client: TestClient) -> None:
    """A url supplied as a ``{ref: [...]}`` value is not a literal, so nothing is checked."""
    payload = _http_payload({"ref": ["input", "endpoint"]}, allow_private_networks=False)
    with patch("app.workflow.api.validate_http_url") as mock_validate:
        response = _put(save_client, "http_wf", payload)

    assert response.status_code == 200
    mock_validate.assert_not_called()


def test_save_workflow_http_mock_enabled_skips_check(save_client: TestClient) -> None:
    """mock_enabled nodes never send a request, so the SSRF guard is skipped (CONTRACT §4.7)."""
    payload = _http_payload(
        "http://169.254.169.254/latest/meta-data",
        allow_private_networks=False,
        config={"mock_enabled": True, "mock_responses": {"200": '{"ok": true}'}},
    )
    with patch("app.workflow.api.validate_http_url") as mock_validate:
        response = _put(save_client, "http_wf", payload)

    assert response.status_code == 200
    mock_validate.assert_not_called()


def test_save_workflow_http_without_url_skips_check(save_client: TestClient) -> None:
    """URL safety has no literal to check; shared submission admission rejects the missing input."""
    payload = _http_payload(None, allow_private_networks=False)
    with patch("app.workflow.api.validate_http_url") as mock_validate:
        response = _put(save_client, "http_wf", payload)

    assert response.status_code == 422
    assert response.json()["data"]["metadata"]["issues"][0]["code"] == "NODE_INPUT_REQUIRED"
    mock_validate.assert_not_called()


# ---------------------------------------------------------------------------
# subworkflow nodes: config passes through, referential existence stays runtime
# ---------------------------------------------------------------------------


def _subworkflow_payload(config: dict[str, Any], workflow_id: str = "wf_outer") -> dict[str, Any]:
    """A minimal single-node DSL definition carrying one ``subworkflow`` node."""
    return {
        "schema_version": "2",
        "workflow_id": workflow_id,
        "kind": "task",
        "entry_point": "call_inner",
        "outputs": [{"key": "result", "type": "str"}],
        "nodes": [
            {
                "key": "call_inner",
                "type": "subworkflow",
                "config": config,
                "outputs": [{"key": "result", "type": "str"}],
            },
            {
                "key": "result",
                "type": "output",
                "inputs": {"result": {"ref": ["nodes", "call_inner", "outputs", "result"]}},
            },
        ],
        "edges": [{"source": "call_inner", "target": "result"}, {"source": "result", "target": "END"}],
    }


def test_save_workflow_subworkflow_node_accepted(save_client: TestClient) -> None:
    """P4 saves a known child first, then pins and synchronizes its selected contract."""
    child = leaf("wf_inner")
    assert _put(save_client, "wf_inner", child.model_dump(mode="json")).status_code == 200
    payload = _subworkflow_payload({"workflow_id": "wf_inner", "inputs_mapping": {}})
    payload["outputs"] = child.model_dump(mode="json")["outputs"]
    payload["nodes"][1]["inputs"] = {"value": {"ref": ["nodes", "call_inner", "outputs", "value"]}}
    response = _put(save_client, "wf_outer", payload)
    assert response.status_code == 200, response.text
    config = response.json()["data"]["nodes"][0]["config"]
    assert config == {"workflow_id": "wf_inner", "version": 1, "inputs_mapping": {}, "timeout": 600}
    assert save_client.app.state.workflow_registry.list_uncompiled() == ["wf_inner", "wf_outer"]


def test_save_workflow_subworkflow_dangling_reference_rejected(save_client: TestClient) -> None:
    """P4 rejects a missing child at save time without publishing the parent."""
    payload = _subworkflow_payload(
        {"workflow_id": "wf_not_registered_yet", "inputs_mapping": {}}, workflow_id="wf_dangling"
    )
    response = _put(save_client, "wf_dangling", payload)
    assert response.status_code == 422
    assert response.json()["data"]["metadata"]["issues"][0]["code"] == "SUBWORKFLOW_NOT_FOUND"
    assert save_client.app.state.workflow_registry.list_uncompiled() == []


def test_save_workflow_dangling_edge_is_rejected_before_persistence(save_client: TestClient) -> None:
    """Fix-01 rejects dangling endpoints in the shared save-time topology analysis."""
    payload = _dsl_payload(
        workflow_id="dangling",
        kind="chat",
        inputs=[],
        outputs=[],
        entry_point="step_a",
        nodes=[{"key": "step_a", "type": "llm", "is_answer": True, "inputs": {"user_prompt": "hi"}}],
        edges=[{"source": "step_a", "target": "nonexistent"}],
    )
    response = _put(save_client, "dangling", payload)

    assert response.status_code == 422
    issues = response.json()["data"]["metadata"]["issues"]
    assert [(issue["code"], issue["field"]) for issue in issues] == [("GRAPH_TOPOLOGY_INVALID", "edges/0/target")]
    assert save_client.app.state.workflow_registry.list_uncompiled() == []


def test_delete_workflow_happy_path(client: TestClient) -> None:
    """DELETE registered workflow → 200, data=null, registry.has_workflow False (C6/H7 four-table sync)."""
    response = client.delete("/workflows/echo_demo")
    assert response.status_code == 200
    envelope = response.json()
    assert envelope["code"] == 200
    assert envelope["message"] == "success"
    assert envelope["data"]["result"] is None
    registry = client.app.state.workflow_registry
    assert not registry.has_workflow("echo_demo")


def test_delete_workflow_removes_persisted_definition(client: TestClient, db_engine: Engine) -> None:
    """Successful DELETE removes the authoritative parent and its children."""
    response = client.delete("/workflows/echo_demo")
    assert response.status_code == 200
    with DBSession(db_engine) as session:
        assert session.get(WorkflowDefinitionAsset, "echo_demo") is None


def test_delete_workflow_unknown_id_returns_404(client: TestClient) -> None:
    """Unknown workflow_id → 404 + envelope; registry and disk unchanged."""
    response = client.delete("/workflows/nonexistent")
    assert response.status_code == 404
    envelope = response.json()
    assert envelope["code"] == 404
    assert "nonexistent" in envelope["message"]
    assert envelope["data"] is None
    registry = client.app.state.workflow_registry
    assert registry.has_workflow("echo_demo")


def test_delete_workflow_idempotent_second_delete_returns_404(client: TestClient) -> None:
    """Second DELETE on same id → 404 (idempotency boundary)."""
    first = client.delete("/workflows/echo_demo")
    assert first.status_code == 200
    second = client.delete("/workflows/echo_demo")
    assert second.status_code == 404
    envelope = second.json()
    assert envelope["code"] == 404
    assert envelope["data"] is None


def test_delete_workflow_registry_stats_decrement(client: TestClient) -> None:
    """get_registry_stats workflow_count decrements by 1 after DELETE."""
    registry = client.app.state.workflow_registry
    stats_before = registry.get_registry_stats()
    count_before = stats_before["workflow_count"]
    client.delete("/workflows/echo_demo")
    stats_after = registry.get_registry_stats()
    assert stats_after["workflow_count"] == count_before - 1


# ---------------------------------------------------------------------------
# S20: provider_ref save-time validation (S6 build-time first)
# ---------------------------------------------------------------------------


def _payload_with_provider_ref(ref: str | None) -> dict[str, Any]:
    """Clone the base DSL payload and set provider_ref on its llm node config."""
    payload = _dsl_payload()
    config: dict[str, Any] = {"model_name": "gpt-4o-mini"}
    if ref is not None:
        config["provider_ref"] = ref
    payload["nodes"] = [
        {"key": "classify", "type": "llm", "config": config, "inputs": {"user_prompt": "${input.query}"}},
        {"key": "fetch", "type": "http", "inputs": {"url": "https://example.com", "method": "GET"}},
        {
            "key": "result",
            "type": "output",
            "inputs": {"response": {"ref": ["nodes", "fetch", "outputs", "response"]}},
        },
    ]
    return payload


def test_save_workflow_rejects_unresolvable_provider_ref(save_client: TestClient) -> None:
    """A dangling provider_ref is rejected at save time with 422, not at execution (S6/S20)."""

    def fake_validate(_session: DBSession, reference: str) -> None:
        msg = f"model config '{reference}' not found or disabled. available models: acme/gpt-4o"
        raise ValueError(msg)

    with (
        patch("app.workflow.api.validate_reference_in_session", side_effect=fake_validate) as mock_validate,
        patch("app.workflow.api._save_definition_committed") as mock_save,
    ):
        response = save_client.put("/workflows/save_test", json=_payload_with_provider_ref("acme/missing"))

    assert response.status_code == 422
    envelope = response.json()
    assert envelope["code"] == 422
    assert "provider_ref invalid" in envelope["message"]
    assert envelope["data"]["metadata"]["issues"][0]["field"] == "nodes/0/config/provider_ref"
    assert "acme/missing" not in envelope["message"]
    mock_validate.assert_called_once()
    assert isinstance(mock_validate.call_args.args[0], DBSession)
    assert mock_validate.call_args.args[1] == "acme/missing"
    # Neither registration nor persistence happened
    mock_save.assert_not_called()
    assert save_client.get("/workflows/save_test").status_code == 404


def test_save_workflow_accepts_resolvable_provider_ref(save_client: TestClient) -> None:
    """A valid provider_ref passes validation and the definition round-trips it (S20)."""
    with (
        patch("app.workflow.api.validate_reference_in_session", return_value=(object(), object())) as mock_validate,
    ):
        response = save_client.put("/workflows/save_test", json=_payload_with_provider_ref("acme/gpt-4o"))

    assert response.json()["code"] == 200
    mock_validate.assert_called_once()
    assert isinstance(mock_validate.call_args.args[0], DBSession)
    assert mock_validate.call_args.args[1] == "acme/gpt-4o"

    stored = save_client.get("/workflows/save_test").json()["data"]
    llm_node = next(n for n in stored["nodes"] if n["key"] == "classify")
    assert llm_node["config"]["provider_ref"] == "acme/gpt-4o"


def test_save_workflow_without_provider_ref_skips_validation(save_client: TestClient) -> None:
    """No provider_ref -> the facade is never touched, so env-only workflows need no DB (S20)."""
    with (
        patch("app.workflow.api.validate_reference_in_session") as mock_validate,
    ):
        response = save_client.put("/workflows/save_test", json=_payload_with_provider_ref(None))

    assert response.json()["code"] == 200
    mock_validate.assert_not_called()


def test_validate_provider_refs_only_checks_llm_nodes() -> None:
    """The type filter skips non-llm nodes.

    Asserted against the helper directly: ``Node.config`` is a loose dict at this
    layer, so which keys are meaningful for a given type is decided by the node
    contracts of spec-p2, not here.
    """
    definition = dsl.WorkflowDefinition(
        workflow_id="wf_filter",
        entry_point="ask",
        outputs=[dsl.FieldDef(key="answer")],
        nodes=[
            dsl.Node(key="fetch", type="http", config={"provider_ref": "acme/nope"}),
            dsl.Node(key="ask", type="llm", config={"provider_ref": "acme/gpt-4o"}),
        ],
        edges=[dsl.Edge(source="fetch", target="ask"), dsl.Edge(source="ask", target="END")],
    )

    with patch("app.workflow.api.validate_reference") as mock_validate:
        workflow_api._validate_provider_refs(definition)  # noqa: SLF001

    mock_validate.assert_called_once_with("acme/gpt-4o")


def test_api_module_never_touches_the_store_layer() -> None:
    """Layering guard: api.py uses the provider service facade, not llm_store or database_service."""
    source = Path(workflow_api.__file__).read_text(encoding="utf-8")
    assert "provider_service" in source
    assert not re.search(r"^\s*(?:from|import)\s+app\.services\.llm\.llm_store\b", source, re.MULTILINE)
    assert not re.search(r"^\s*(?:from|import)\s+app\.services\.database\b", source, re.MULTILINE)


# ---------------------------------------------------------------------------
# spec-p2: a saved DSL definition is readable, listable and lazily executable
# ---------------------------------------------------------------------------


def test_list_workflows_returns_uncompiled_dsl(save_client: TestClient) -> None:
    """A saved DSL definition shows up in the list with its own metadata."""
    assert _put(save_client, "save_test", _DSL_PAYLOAD).status_code == 200

    data = save_client.get("/workflows").json()["data"]
    assert len(data) == 1
    assert data[0] == {
        "workflow_id": "save_test",
        "node_count": 3,
        "entry_point": "classify",
        "schema_version": "2",
        "kind": "task",
        "name": "Save test",
        "description": "PUT happy path",
        "status": "draft",
        "version": 1,
    }


def test_list_workflows_unified_container(client: TestClient) -> None:
    """v2 unified container: dir-loaded and saved definitions list together, sorted by id."""
    assert _put(client, "save_test", _DSL_PAYLOAD).status_code == 200

    data = client.get("/workflows").json()["data"]
    assert [item["workflow_id"] for item in data] == ["detail_test", "echo_demo", "save_test"]
    assert all(item["schema_version"] == "2" for item in data)
    assert data[2]["name"] == "Save test"


def test_get_workflow_uncompiled_json(save_client: TestClient) -> None:
    """GET detail of a saved DSL definition returns the full DSL projection."""
    assert _put(save_client, "save_test", _DSL_PAYLOAD).status_code == 200

    response = save_client.get("/workflows/save_test")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["schema_version"] == "2"
    assert data["kind"] == "task"
    assert data["status"] == "draft"
    assert data["version"] == 1
    assert [field["key"] for field in data["inputs"]] == ["query"]
    assert [field["key"] for field in data["outputs"]] == ["response"]
    assert [node["key"] for node in data["nodes"]] == ["classify", "fetch", "result"]
    assert data["edges"][1] == {"source": "fetch", "target": "result", "condition": None, "label": None}


def test_get_workflow_uncompiled_yaml_roundtrip(save_client: TestClient) -> None:
    """format=yaml on a DSL definition round-trips to the same dict as the json projection."""
    assert _put(save_client, "save_test", _DSL_PAYLOAD).status_code == 200

    json_data = save_client.get("/workflows/save_test?format=json").json()["data"]
    yaml_response = save_client.get("/workflows/save_test?format=yaml")
    assert yaml_response.status_code == 200
    yaml_text = yaml_response.json()["data"]["yaml_text"]
    # ``metadata`` is folded into dict payloads by the host envelope projection,
    # not part of the definition itself, so it only shows up on the json side.
    assert yaml.safe_load(yaml_text) == {key: value for key, value in json_data.items() if key != "metadata"}


_LAZY_DSL_PAYLOAD: dict[str, Any] = {
    "schema_version": "2",
    "workflow_id": "lazy_test",
    "kind": "task",
    "name": "Lazy compile test",
    "entry_point": "start",
    "outputs": [{"key": "value", "type": "str"}],
    "nodes": [
        {
            "key": "start",
            "type": "probe",
            "inputs": {"value": "lazy hello"},
            "outputs": [{"key": "value", "type": "str"}],
        },
        {
            "key": "result",
            "type": "output",
            "config": {},
            "inputs": {"value": {"ref": ["nodes", "start", "outputs", "value"]}},
            "outputs": [{"key": "value", "type": "str"}],
        },
    ],
    "edges": [{"source": "start", "target": "result"}, {"source": "result", "target": "END"}],
}


def test_execute_saved_dsl_compiles_lazily(save_client: TestClient) -> None:
    """spec-p2: PUT saves without compiling; the first execute compiles and runs it."""
    assert _put(save_client, "lazy_test", _LAZY_DSL_PAYLOAD).status_code == 200
    registry = save_client.app.state.workflow_registry
    assert registry.get_node_by_name("lazy_test", "start") is None  # not compiled yet

    response = save_client.post("/workflows/lazy_test/execute", json={})
    assert response.status_code == 200
    envelope = response.json()
    assert envelope["code"] == 200
    assert envelope["data"]["outputs"]["value"] == "lazy hello"
    assert registry.get_node_by_name("lazy_test", "start") is not None  # compiled by the run


def test_execute_unknown_workflow_still_returns_404(save_client: TestClient) -> None:
    """Unknown ids stay 404; the unified container knows no saved-but-unexecutable state."""
    assert save_client.post("/workflows/never_saved/execute", json={}).status_code == 404


def test_delete_workflow_removes_uncompiled_entry(save_client: TestClient) -> None:
    """DELETE drops an uncompiled DSL definition from the registry (C6/H7 sole deletion entry)."""
    assert _put(save_client, "save_test", _DSL_PAYLOAD).status_code == 200

    response = save_client.delete("/workflows/save_test")

    assert response.status_code == 200
    assert save_client.app.state.workflow_registry.list_uncompiled() == []
    assert save_client.get("/workflows/save_test").status_code == 404


_CATALOG_LOOP_PAYLOAD: dict[str, Any] = {
    "schema_version": "2",
    "workflow_id": "loop_demo",
    "kind": "task",
    "name": "Catalog loop demo",
    "entry_point": "iterate",
    "inputs": [{"key": "items", "type": "list"}],
    "outputs": [{"key": "collected", "type": "list"}],
    "nodes": [
        {
            "key": "iterate",
            "type": "loop",
            "config": {
                "items": {"ref": ["input", "items"]},
                "body": ["each_item"],
                "max_iterations": 5,
            },
        },
        {
            "key": "each_item",
            "type": "probe",
            "inputs": {"value": "${sys.iteration_item}"},
            "outputs": [{"key": "value", "type": "str"}],
        },
        {
            "key": "result",
            "type": "output",
            "inputs": {"collected": {"ref": ["nodes", "iterate", "outputs", "collected"]}},
        },
    ],
    "edges": [{"source": "iterate", "target": "result"}, {"source": "result", "target": "END"}],
}


def _catalog_paths(entries: list[dict[str, Any]]) -> list[list[str]]:
    return [entry["path"] for entry in entries]


def test_get_workflow_catalog_returns_the_variable_catalog(client: TestClient) -> None:
    """TC-P2-13: GET /workflows/{id}/catalog serves the picker data source (spec-p2 §3.6)."""
    response = client.get("/workflows/detail_test/catalog")
    assert response.status_code == 200
    envelope = response.json()
    assert envelope["code"] == 200
    assert envelope["message"] == "success"
    data = envelope["data"]
    # the host envelope folds metadata into dict payloads (spec-08 §6)
    assert set(data) == {"sys", "input", "config", "state", "nodes", "metadata"}
    assert _catalog_paths(data["sys"]) == [["sys", "trace_id"], ["sys", "run_id"], ["sys", "started_at"]]
    assert _catalog_paths(data["nodes"]["step_a"]["outputs"]) == [["nodes", "step_a", "outputs", "result"]]
    assert data["nodes"]["step_a"]["meta"] == [
        {"path": ["nodes", "step_a", "meta", "finished_at"], "type": "str", "description": ""}
    ]
    assert data["nodes"]["step_a"]["scope"] == "global"
    assert data["nodes"]["step_a"]["loop_key"] is None


def test_get_workflow_catalog_unknown_returns_404(client: TestClient) -> None:
    """Unknown workflow_id: 404 envelope with data=null, same shape as the detail route."""
    response = client.get("/workflows/nonexistent_workflow/catalog")
    assert response.status_code == 404
    envelope = response.json()
    assert envelope["code"] == 404
    assert "nonexistent_workflow" in envelope["message"]
    assert envelope["data"] is None


def test_get_workflow_catalog_missing_registry_returns_500(tmp_path: Path, db_engine: Engine) -> None:
    """H4/G7: the catalog route also requires the host-injected registry."""
    app = FastAPI()
    app.state.limiter = workflow_api.limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(workflow_api.router)
    _add_mock_auth(app)
    _configure_database(app, db_engine)
    with TestClient(app) as test_client:
        response = test_client.get("/workflows/any_id/catalog")
    assert response.status_code == 500
    assert "workflow_registry" in response.json()["message"]


def test_get_workflow_catalog_serves_an_uncompiled_draft(save_client: TestClient) -> None:
    """§4.16: PUT saves without compiling, so the catalog comes from the in-memory definition."""
    assert _put(save_client, "save_test", _DSL_PAYLOAD).status_code == 200
    registry = save_client.app.state.workflow_registry
    assert registry.get_node_by_name("save_test", "classify") is None  # still uncompiled

    data = save_client.get("/workflows/save_test/catalog").json()["data"]
    assert _catalog_paths(data["input"]) == [["input", "query"]]
    assert _catalog_paths(data["nodes"]["classify"]["outputs"]) == [
        ["nodes", "classify", "outputs", key] for key in ("response", "model", "tokens")
    ] + [["nodes", "classify", "outputs", "tokens", key] for key in ("in", "out", "total")]
    # http 未声明 outputs → 冻结默认契约；response 是 json 黑盒，不展开子路径（§3.4）
    assert _catalog_paths(data["nodes"]["fetch"]["outputs"]) == [
        ["nodes", "fetch", "outputs", "status_code"],
        ["nodes", "fetch", "outputs", "url"],
        ["nodes", "fetch", "outputs", "response"],
    ]


def test_get_workflow_catalog_marks_loop_body_scope(save_client: TestClient) -> None:
    """Body members are scope=loop_body; outside the body only ``collected`` is pickable."""
    assert _put(save_client, "loop_demo", _CATALOG_LOOP_PAYLOAD).status_code == 200

    data = save_client.get("/workflows/loop_demo/catalog").json()["data"]
    assert data["nodes"]["each_item"]["scope"] == "loop_body"
    assert data["nodes"]["each_item"]["loop_key"] == "iterate"
    assert data["nodes"]["iterate"]["scope"] == "global"
    assert _catalog_paths(data["nodes"]["iterate"]["outputs"]) == [["nodes", "iterate", "outputs", "collected"]]
    assert ["sys", "iteration_index"] in _catalog_paths(data["sys"])
    assert ["sys", "iteration_item"] in _catalog_paths(data["sys"])


def test_registry_publication_failure_does_not_fail_commit(save_client: TestClient, db_engine: Engine) -> None:
    """A failed process-cache publication cannot turn committed storage into a 500."""
    with patch.object(workflow_api, "_publish_current_definition", side_effect=RuntimeError("cache unavailable")):
        response = _put(save_client, "save_test", _DSL_PAYLOAD)
    assert response.status_code == 200
    assert response.json()["data"]["version"] == 1
    with DBSession(db_engine) as session:
        assert workflow_store.load_definition(session, "save_test").version == 1


def test_save_mirror_warning_never_exposes_private_error(save_client: TestClient) -> None:
    """The successful response only discloses the frozen safe warning fields."""
    with patch.object(workflow_store, "_atomic_write", side_effect=OSError("/private/credentials/password=secret")):
        response = _put(save_client, "save_test", _DSL_PAYLOAD)
    assert response.status_code == 200
    assert response.json()["data"]["metadata"]["warnings"] == [
        {"code": "WORKFLOW_MIRROR_SYNC_FAILED", "workflow_id": "save_test", "version": 1}
    ]
    assert "/private/credentials" not in response.text
    assert save_client.app.state.workflow_registry.get_workflow_definition("save_test").version == 1


def test_postcommit_reload_failure_keeps_success_and_attempts_mirror(
    save_client: TestClient, db_engine: Engine, isolated_user_workflow_dir: Path
) -> None:
    """Only commit decides success; a failed reload must never publish a fallback."""
    assert _put(save_client, "save_test", _DSL_PAYLOAD).status_code == 200
    replacement = {**_DSL_PAYLOAD, "name": "committed replacement", "version": 987}
    with (
        patch.object(workflow_store, "load_definition", side_effect=RuntimeError("DB read unavailable")),
        patch.object(workflow_api, "load_definition", side_effect=RuntimeError("DB read unavailable")),
    ):
        response = _put(save_client, "save_test", replacement)
    assert response.status_code == 200
    assert response.json()["data"]["version"] == 2
    assert response.json()["data"]["name"] == "committed replacement"
    assert yaml.safe_load((isolated_user_workflow_dir / "save_test.yaml").read_text())["version"] == 2
    assert save_client.app.state.workflow_registry.get_workflow_definition("save_test").version == 1
    with DBSession(db_engine) as session:
        current = workflow_store.load_definition(session, "save_test")
    assert current.version == 2 and current.name == "committed replacement"


def test_host_reads_and_executes_database_without_registry_entry(client: TestClient, db_engine: Engine) -> None:
    """A committed DB update is visible without a local publication or disk mirror."""
    registry = client.app.state.workflow_registry
    with DBSession(db_engine) as session:
        definition = workflow_store.load_definition(session, "echo_demo")
        definition.name = "fresh DB definition"
        definition.nodes[0].inputs["response"] = "new DB output"
        workflow_store.save_definition(definition, session=session)
    registry.delete_workflow("echo_demo")
    detail = client.get("/workflows/echo_demo")
    assert detail.status_code == 200
    assert detail.json()["data"]["name"] == "fresh DB definition"
    assert detail.json()["data"]["version"] == 2
    assert "echo_demo" in [row["workflow_id"] for row in client.get("/workflows").json()["data"]]
    assert client.get("/workflows/echo_demo/catalog").status_code == 200
    execution = client.post("/workflows/echo_demo/execute", json={})
    assert execution.status_code == 200
    assert execution.json()["data"]["outputs"]["response"] == "new DB output"


def test_host_does_not_serve_deleted_database_definition(client: TestClient, db_engine: Engine) -> None:
    """A stale local graph cannot conceal a deletion committed by another worker."""
    with DBSession(db_engine) as session:
        workflow_store._delete_current_definition(session, "echo_demo")
    for suffix in ("", "/catalog"):
        assert client.get(f"/workflows/echo_demo{suffix}").status_code == 404
    assert client.post("/workflows/echo_demo/execute", json={}).status_code == 404
    assert "echo_demo" not in [row["workflow_id"] for row in client.get("/workflows").json()["data"]]


@pytest.mark.parametrize("suffix", ["", "/echo_demo", "/echo_demo/catalog", "/echo_demo/execute"])
def test_host_database_outage_returns_503_without_cached_fallback(client: TestClient, suffix: str) -> None:
    """DB outage is unavailable even though a successful graph is already cached."""
    with (
        patch.object(DBSession, "exec", side_effect=OperationalError("select", {}, Exception("offline"))),
        patch.object(DBSession, "get", side_effect=OperationalError("select", {}, Exception("offline"))),
    ):
        response = (
            client.post(f"/workflows{suffix}", json={})
            if suffix.endswith("execute")
            else client.get(f"/workflows{suffix}")
        )
    assert response.status_code == 503
    assert response.json()["message"] == "WORKFLOW_DATABASE_UNAVAILABLE"


@pytest.mark.parametrize("suffix", ["", "/catalog", "/execute"])
def test_corrupt_database_definition_never_uses_cached_graph(
    client: TestClient, db_engine: Engine, suffix: str
) -> None:
    """Invalid authoritative content is not replaced by a previously healthy mirror/cache."""
    with DBSession(db_engine) as session:
        row = session.get(WorkflowDefinitionAsset, "echo_demo")
        row.nodes.clear()
        session.commit()
    response = (
        client.post(f"/workflows/echo_demo{suffix}", json={})
        if suffix == "/execute"
        else client.get(f"/workflows/echo_demo{suffix}")
    )
    assert response.status_code == 500
    assert not client.app.state.workflow_registry.has_workflow("echo_demo")


def test_host_repeated_execute_keeps_successful_version_cache(client: TestClient) -> None:
    """Refresh before each host request must reuse unchanged successful builds."""
    client.app.state.workflow_registry.delete_workflow("echo_demo")
    original = GraphBuilder.build_graph
    builds = []

    def build(builder: GraphBuilder, definition: dsl.WorkflowDefinition, **kwargs: Any) -> Any:
        builds.append(definition.version)
        return original(builder, definition, **kwargs)

    with patch.object(GraphBuilder, "build_graph", build):
        for _ in range(2):
            response = client.post("/workflows/echo_demo/execute", json={})
            assert response.status_code == 200
            assert response.json()["data"]["outputs"]["response"] == "hello"
    assert builds == [1]


def test_unknown_plugin_draft_is_editable_and_failed_compile_can_retry(save_client: TestClient) -> None:
    """An uninstalled dependency fails only execution and can recover without a new version."""
    payload = yaml.safe_load(_ECHO_YAML)
    payload["nodes"][0]["type"] = "late_plugin"
    register_node_type("late_plugin", ProbeNode)
    with patch.object(GraphBuilder, "build_graph", side_effect=AssertionError("save/read compiled")):
        assert _put(save_client, "echo_demo", payload).status_code == 200
        assert save_client.get("/workflows/echo_demo").status_code == 200
        assert save_client.get("/workflows/echo_demo/catalog").status_code == 200
        payload["name"] = "editable draft"
        assert _put(save_client, "echo_demo", payload).status_code == 200
    # Emulate an installed plugin being removed after a valid committed draft.
    del _NODE_REGISTRY["late_plugin"]
    assert save_client.post("/workflows/echo_demo/execute", json={}).status_code == 500
    assert save_client.get("/workflows/echo_demo").json()["data"]["name"] == "editable draft"
    register_node_type("late_plugin", ProbeNode)
    response = save_client.post("/workflows/echo_demo/execute", json={})
    assert response.status_code == 200
    assert response.json()["data"]["outputs"]["response"] == "hello"
    assert save_client.get("/workflows/echo_demo").json()["data"]["version"] == 2


_FIX01_CODES = [
    "REF_INVALID",
    "GRAPH_TOPOLOGY_INVALID",
    "GRAPH_JOIN_AMBIGUOUS",
    "LOOP_NESTING_FORBIDDEN",
    "LOOP_BODY_INVALID",
    "LOOP_CONFIG_INVALID",
    "CYCLE_ENTRY_AMBIGUOUS",
    "REF_NOT_GUARANTEED",
]


def _fix01_save_pair(code: str, *, valid: bool) -> dsl.WorkflowDefinition:
    """Each negative has a minimally repaired graph that traverses the real PUT pipeline."""
    register_semantic_plugins("unknown_plugin")
    a = dsl.Node(key="a", type="unknown_plugin", outputs=[dsl.FieldDef(key="response")])
    end = dsl.Node(key="end", type="unknown_plugin", outputs=[dsl.FieldDef(key="done")])
    nodes = [a, end]
    edges = [dsl.Edge(source="a", target="end")]
    entry = "a"
    if code == "REF_INVALID":
        a.inputs = {"value": {"nested": ["$${input..secret-marker}" if valid else "${input..secret-marker}"]}}
    elif code == "GRAPH_TOPOLOGY_INVALID":
        edges[0].target = "end" if valid else "missing"
    elif code == "REF_NOT_GUARANTEED":
        ref = {"ref": ["nodes", "a", "outputs", "response"]}
        if valid:
            edges[0].condition = dsl.ConditionTree(op="truthy", left=ref)
        else:
            a.inputs = {"value": ref}
    elif code == "GRAPH_JOIN_AMBIGUOUS":
        nodes = [a, *(dsl.Node(key=key, type="unknown_plugin") for key in ["left", "right", "cross"]), end]
        pairs = [("a", "left"), ("a", "right"), ("left", "cross"), ("right", "cross"), ("cross", "end")]
        if not valid:
            pairs.append(("left", "end"))
        edges = [dsl.Edge(source=source, target=target) for source, target in pairs]
    elif code == "CYCLE_ENTRY_AMBIGUOUS":
        entry = "seed"
        nodes = [dsl.Node(key="seed", type="unknown_plugin"), a, dsl.Node(key="b", type="unknown_plugin"), end]
        edges = [
            dsl.Edge(source="seed", target="a", condition=dsl.ConditionTree(op="truthy", left=True)),
            dsl.Edge(source="a", target="b"),
            dsl.Edge(source="b", target="a", condition=dsl.ConditionTree(op="truthy", left=True)),
            dsl.Edge(source="b", target="end", condition=dsl.ConditionTree(op="truthy", left=False)),
        ]
        if not valid:
            edges.insert(1, dsl.Edge(source="seed", target="b", condition=dsl.ConditionTree(op="truthy", left=False)))
    else:
        entry = "batch"
        batch = dsl.Node(key="batch", type="loop", config={"items": [1], "body": ["a"], "max_iterations": 2})
        nodes = [batch, a, end]
        edges = [dsl.Edge(source="batch", target="end")]
        if code == "LOOP_BODY_INVALID":
            nodes.append(dsl.Node(key="b", type="unknown_plugin"))
            batch.config["body"].append("b")
            if valid:
                edges.append(dsl.Edge(source="a", target="b"))
        elif code == "LOOP_CONFIG_INVALID":
            if not valid:
                batch.config["while"] = {"op": "truthy", "left": True}
        elif code == "LOOP_NESTING_FORBIDDEN":
            inner = dsl.Node(key="inner", type="loop", config={"items": [1], "body": ["b"]})
            nodes += [inner, dsl.Node(key="b", type="unknown_plugin")]
            if valid:
                edges = [dsl.Edge(source="batch", target="inner"), dsl.Edge(source="inner", target="end")]
            else:
                batch.config["body"] = ["inner"]
    definition = dsl.WorkflowDefinition(
        workflow_id="fix01_save", entry_point=entry, nodes=nodes, edges=edges, outputs=end.outputs
    )
    bind_result(definition, source="end", bindings={"done": {"ref": ["nodes", "end", "outputs", "done"]}})
    return definition


@pytest.mark.parametrize("code", _FIX01_CODES)
def test_fix01_all_new_codes_real_put_422_and_valid_counterpart(
    save_client: TestClient,
    db_engine: Engine,
    code: str,
    isolated_user_workflow_dir: Path,
) -> None:
    """Reject each new error before persistence, then save its repaired counterpart."""
    definition = _fix01_save_pair(code, valid=False)
    expected_path = {
        "REF_INVALID": "nodes/0/inputs/*",
        "GRAPH_TOPOLOGY_INVALID": "edges/0/target",
        "GRAPH_JOIN_AMBIGUOUS": "nodes/0",
        "LOOP_NESTING_FORBIDDEN": "nodes/0/config/body",
        "LOOP_BODY_INVALID": "nodes/0/config/body",
        "LOOP_CONFIG_INVALID": "nodes/0/config",
        "CYCLE_ENTRY_AMBIGUOUS": "nodes/1",
        "REF_NOT_GUARANTEED": "nodes/0/inputs/*",
    }[code]
    response = _put(save_client, definition.workflow_id, definition.model_dump(mode="json", by_alias=True))
    assert response.status_code == 422, response.text
    issues = response.json()["data"]["metadata"]["issues"]
    matching = [issue for issue in issues if issue["code"] == code and issue["field"] == expected_path]
    assert len(matching) == 1
    assert matching[0]["field"] == expected_path
    assert code in matching[0]["message"]
    assert "secret-marker" not in response.text
    assert not save_client.app.state.workflow_registry.has_workflow(definition.workflow_id)
    assert not (isolated_user_workflow_dir / f"{definition.workflow_id}.yaml").exists()
    assert _snapshots(db_engine, definition.workflow_id) == []
    with DBSession(db_engine) as session:
        assert session.get(WorkflowDefinitionAsset, definition.workflow_id) is None
    repaired = _fix01_save_pair(code, valid=True)
    response = _put(save_client, repaired.workflow_id, repaired.model_dump(mode="json", by_alias=True))
    assert response.status_code == 200, response.text
    assert response.json()["data"]["schema_version"] == "2"
    assert response.json()["data"]["version"] == 1
    assert save_client.app.state.workflow_registry.has_workflow(repaired.workflow_id)
    assert len(_snapshots(db_engine, repaired.workflow_id)) == 1


@pytest.mark.parametrize(("site", "path"), _VALUE_SITES)
@pytest.mark.parametrize("bad", _BAD_REFS)
def test_fix01_invalid_ref_positions_real_put(
    save_client: TestClient, site: str, path: tuple[str, ...], bad: Any
) -> None:
    """Locate invalid values structurally without exposing submitted map keys."""
    definition = _value_site_definition(site, bad)
    if site == "mapping":
        assert _put(save_client, "child", mapping_child().model_dump(mode="json")).status_code == 200
    response = _put(save_client, definition.workflow_id, definition.model_dump(mode="json", by_alias=True))
    assert response.status_code == 422, response.text
    issues = response.json()["data"]["metadata"]["issues"]
    safe_field = {
        "input": "nodes/0/inputs/*",
        "body": "nodes/0/inputs/body/*",
        "prompt": "nodes/0/inputs/user_prompt",
        "messages": "nodes/0/inputs/messages/*",
        "left": "edges/0/condition/left",
        "right": "edges/0/condition/right",
        "items": "nodes/0/config/items",
        "while": "nodes/0/config/while/left",
        "exit_when": "nodes/0/config/exit_when/right",
        "mapping": "nodes/0/config/inputs_mapping/*",
    }[site]
    assert [(i["code"], i["field"]) for i in issues] == [("REF_INVALID", safe_field)]
    assert "secret-marker" not in response.text


@pytest.mark.parametrize(
    "write", ["main = 7", "def main(value):\n    return {'result': value}", "if True:\n    main = 7"]
)
def test_fix01_python_entry_rejected_before_save_policy(save_client: TestClient, write: str) -> None:
    """Reject an overwritten callable, while retaining sandbox enforcement for valid code."""
    node = dsl.Node(
        key="a",
        type="python",
        inputs={"value": "x"},
        outputs=[dsl.FieldDef(key="result")],
        config={"code": "def main(value):\n    return {'result': value}\n" + write},
    )
    definition = dsl.WorkflowDefinition(
        workflow_id="python_contract", entry_point="a", nodes=[node], outputs=node.outputs
    )
    bind_result(definition, source="a", bindings={"result": {"ref": ["nodes", "a", "outputs", "result"]}})
    response = _put(save_client, definition.workflow_id, definition.model_dump(mode="json", by_alias=True))
    assert response.status_code == 422
    assert response.json()["data"]["metadata"]["issues"][0]["code"] == "PYTHON_MAIN_MISSING"
    node.config["code"] = "def main(*, value):\n    return {'result': value}"
    response = _put(save_client, definition.workflow_id, definition.model_dump(mode="json", by_alias=True))
    assert response.status_code == 200, response.text
    assert response.json()["data"]["nodes"][0]["config"]["sandboxed"] is True


@pytest.mark.parametrize(("site", "path"), _VALUE_SITES)
@pytest.mark.parametrize("value", [{"ref": "literal", "other": 1}, "$${input..query}", {"ref": ["input", "query"]}])
def test_fix01_valid_ref_positions_real_put(
    save_client: TestClient, site: str, path: tuple[str, ...], value: Any
) -> None:
    """Accept valid references and literal business objects at every value site."""
    definition = _value_site_definition(site, value)
    if site == "mapping":
        assert _put(save_client, "child", mapping_child().model_dump(mode="json")).status_code == 200
    response = _put(save_client, definition.workflow_id, definition.model_dump(mode="json", by_alias=True))
    assert response.status_code == 200, response.text
    assert response.json()["data"]["workflow_id"] == definition.workflow_id


@pytest.mark.parametrize("case", ["self", "future", "sibling", "optional", "cycle"])
def test_output_alias_rejected_before_persistence(save_client: TestClient, db_engine: Engine, case: str) -> None:
    """Real PUT cannot save an alias whose provider is unavailable at evaluation."""
    definition = alias_definition(case)
    response = _put(save_client, definition.workflow_id, definition.model_dump(mode="json", by_alias=True))
    assert response.status_code == 422, response.text
    issues = response.json()["data"]["metadata"]["issues"]
    assert len(issues) == 1 and issues[0]["code"].startswith("REF_")
    with DBSession(db_engine) as session:
        assert session.get(WorkflowDefinitionAsset, definition.workflow_id) is None
    assert not _snapshots(db_engine, definition.workflow_id)


def test_execute_uses_only_recorder_writer(client: TestClient, db_engine: Engine) -> None:
    """Removing the old API writer must leave one complete recorder-owned row."""
    definition = dsl.WorkflowDefinition.model_validate(yaml.safe_load(_ECHO_YAML))
    definition.inputs = [dsl.FieldDef(key="question", type=dsl.FieldType.str)]
    with DBSession(db_engine) as session:
        workflow_store.save_definition(definition, session=session)
    with patch.object(workflow_api, "_persist_workflow_run", create=True, side_effect=AssertionError("old writer")):
        response = client.post("/workflows/echo_demo/execute", json={"question": "actual input"})
    assert response.status_code == 200
    run_id = response.json()["data"]["run_id"]
    assert response.json()["data"]["outputs"] == {"response": "hello"}
    with DBSession(db_engine) as session:
        rows = session.exec(select(WorkflowRun).where(WorkflowRun.run_id == run_id)).all()
        assert len(rows) == 1
        assert rows[0].status == "success" and rows[0].created_by == "admin_user"
        assert rows[0].definition_snapshot and rows[0].trace_id
        assert rows[0].input_data == {"question": "actual input"}
        assert rows[0].parent_run_id is None and rows[0].root_run_id == run_id
        assert rows[0].execution_logs[0]["node_name"] == "greet"


def test_execute_response_uses_selected_node_count(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """A later registry publication cannot change the selected run's audit count."""
    registry = client.app.state.workflow_registry
    later = registry.get_workflow_definition("detail_test")
    assert len(later.nodes) == 3
    monkeypatch.setattr(registry, "get_workflow_definition", lambda workflow_id: later)
    response = client.post("/workflows/echo_demo/execute", json={})
    assert response.status_code == 200
    run_id = response.json()["data"]["run_id"]
    detail = client.get(f"/workflows/echo_demo/runs/{run_id}").json()["data"]
    assert detail["node_count"] == 2


@pytest.mark.parametrize(
    "config,code,field",
    [
        ({"temperature": 9}, "NODE_CONFIG_INVALID", "nodes/0/config/temperature"),
        ({"top_p": 2}, "NODE_PARAMETER_UNSUPPORTED", "nodes/0/config/top_p"),
        ({"extra_params": {"temperature": 0}}, "NODE_PARAMETER_CONFLICT", "nodes/0/config/extra_params/temperature"),
    ],
)
def test_spec01_put_and_preview_share_parameter_diagnostics(
    save_client: TestClient, config: dict[str, Any], code: str, field: str
) -> None:
    """Both real HTTP admission paths expose the same safe code and fixed-field locator."""
    payload = _dsl_payload(
        workflow_id="shared_admission",
        entry_point="step",
        nodes=[{"key": "step", "type": "llm", "inputs": {"user_prompt": "hello"}, "config": config}],
    )
    for response in [
        _put(save_client, "shared_admission", payload),
        save_client.post("/workflows/validate", json={"definition": payload}),
    ]:
        assert response.status_code == 422
        assert any(
            item["code"] == code and item["field"] == field for item in response.json()["data"]["metadata"]["issues"]
        )
    assert "shared_admission" not in save_client.app.state.workflow_registry.list_workflows()
