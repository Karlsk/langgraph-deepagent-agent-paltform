"""Real HTTP admission and detached execution for temporary node debug."""

import time
import subprocess
import sys
import socket
from collections.abc import Iterator
from typing import Any
from types import SimpleNamespace

import pytest
from fastapi import FastAPI, HTTPException, Request
from fastapi.testclient import TestClient
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from sqlalchemy import event
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine

from app.api.v1.auth import get_current_user
from app.api.v1 import agent_assets_common
from app.core.config import Settings
from app.core.limiter import limiter
from app.models.user import User
from app.models.provider import Provider, ModelConfig
from app.schemas.workflow_debug import DebugPrepareRequest, DebugResult
from app.services.workflow import node_debug as debug
from app.workflow import api
from app.workflow.nodes import python_node
from app.workflow.ports import NodeDeps
from app.workflow.registry import WorkflowRegistry
from tests.unit.workflow.p6_debug_fixtures import debug_definition
from tests.unit.workflow.test_node_debug_preparation import seed

pytestmark = pytest.mark.unit


@pytest.fixture()
def anyio_backend() -> str:
    """Verify anyio backend."""
    return "asyncio"


URL = "/workflows/debug_sample/nodes/emit/debug"


@pytest.fixture()
def client(monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """Keep HTTP/DSL/SQL/Runnable real, replace only sandbox execution."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    try:
        yield from _client_with_engine(engine, monkeypatch)
    finally:
        engine.dispose()


def _client_with_engine(engine: Any, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """Set up the app while the caller already owns the acquired engine."""
    SQLModel.metadata.create_all(engine)
    with Session(engine) as db:
        seed(db, debug_definition())
    app = FastAPI()
    app.state.calls = []
    app.state.recorders = []
    app.state.sessions = []
    app.state.sql = []
    app.state.checked_out = 0

    def checkout(*_args: Any) -> None:
        app.state.checked_out += 1

    def checkin(*_args: Any) -> None:
        app.state.checked_out -= 1

    event.listen(engine, "checkout", checkout)
    event.listen(engine, "checkin", checkin)
    event.listen(engine, "before_cursor_execute", lambda _c, _cur, sql, _p, _ctx, _many: app.state.sql.append(sql))
    app.state.workflow_registry = WorkflowRegistry(deps=NodeDeps())
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(api.router)

    def session_factory() -> Session:
        session = Session(engine)
        app.state.sessions.append(session)
        return session

    async def factory_dependency() -> Any:
        return session_factory

    async def user() -> User:
        return User(username="debug_admin", email="debug@example.test", hashed_password="")

    def sandbox(_code: str, _state: dict, *, inputs: dict, **_kw: Any) -> dict:
        assert all(not session.in_transaction() for session in app.state.sessions)
        assert app.state.checked_out == 0
        app.state.calls.append(inputs)
        return {"value": inputs["value"]}

    original_recorder = debug.MemoryRunRecorder

    def memory_recorder(**kwargs: Any) -> Any:
        app.state.recorders.append("created")
        return original_recorder(**kwargs)

    monkeypatch.setattr(debug, "MemoryRunRecorder", memory_recorder)
    monkeypatch.setattr(python_node, "run_sandboxed", sandbox)
    app.dependency_overrides[get_current_user] = user
    factory = getattr(api, "get_node_debug_session_factory", None)
    if factory is not None:
        app.dependency_overrides[factory] = factory_dependency
    monkeypatch.setattr(limiter, "enabled", False)
    app.state.test_engine = engine
    with TestClient(app) as http:
        yield http


def draft() -> dict[str, Any]:
    """Verify draft."""
    return DebugPrepareRequest(definition=debug_definition()).model_dump(mode="json")


def prepare(client: TestClient) -> dict[str, Any]:
    """Verify prepare."""
    response = client.post(URL + "/prepare", json=draft())
    assert response.status_code == 200, response.text
    return response.json()["data"]


def execute_body(prepared: dict[str, Any]) -> dict[str, Any]:
    """Verify execute body."""
    return {"definition": prepared["definition"], "definition_hash": prepared["definition_hash"]}


def test_prepare_and_execute_real_runnable_release_transaction(client: TestClient) -> None:
    """Verify prepare and execute real runnable release transaction."""
    prepared = prepare(client)
    assert client.app.state.calls == [] and client.app.state.recorders == []
    assert "default" not in prepared["definition"]["nodes"][0]["outputs"][0]
    assert prepared["limits"] == {
        "timeout_seconds": 600,
        "request_bytes": 2097152,
        "process_nodes": 1000,
        "process_bytes": 2097152,
        "result_bytes": 2097152,
    }
    response = client.post(URL, json=execute_body(prepared))
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["status"] == "success" and data["outputs"] == {"value": "value"}
    assert data["failure_reason"] is None and data["mode"] == "single_node"
    assert data["definition_source"] == "temporary_draft" and data["base_version"] == 1
    assert data["nodes"][0]["status"] == "success" and data["runs"][0]["run_id"] == data["run_id"]
    assert data["diagnostic_outputs"] is None and not data["result_omitted"]
    assert data["process_reasons"] == [] and not data["process_incomplete"]
    assert len(client.app.state.calls) == 1
    assert all(sql.lstrip().upper().startswith("SELECT") for sql in client.app.state.sql)
    assert len(client.app.state.sessions) == 2
    assert all(not session.in_transaction() for session in client.app.state.sessions)


@pytest.mark.parametrize("suffix", ["", "/prepare"])
@pytest.mark.parametrize("status", [401, 403])
def test_auth_rejection_never_assembles_or_executes(client: TestClient, suffix: str, status: int) -> None:
    """Verify auth rejection never assembles or executes."""

    async def unauthorized() -> User:
        raise HTTPException(status, "authentication required")

    client.app.dependency_overrides[get_current_user] = unauthorized
    response = client.post(URL + suffix, json=draft())
    assert response.status_code == status
    assert client.app.state.calls == [] and client.app.state.recorders == [] and client.app.state.sql == []


def test_ordinary_member_can_prepare_and_execute(client: TestClient) -> None:
    """Temporary debug is shared management, without an administrator role."""
    client.app.dependency_overrides[get_current_user] = lambda: User(
        username="team_member", email="member@example.test", hashed_password=""
    )
    prepared = prepare(client)
    response = client.post(URL, json=execute_body(prepared))
    assert response.status_code == 200, response.text
    assert response.json()["data"]["outputs"] == {"value": "value"}


@pytest.mark.parametrize("suffix", ["", "/prepare"])
def test_rate_keys_independent_twenty(client: TestClient, monkeypatch: pytest.MonkeyPatch, suffix: str) -> None:
    """Verify rate keys independent twenty."""
    monkeypatch.setattr(limiter, "enabled", True)
    limiter.reset()
    try:
        for _ in range(20):
            assert client.post(URL + suffix, json={}).status_code == 422
        assert client.post(URL + suffix, json={}).status_code == 429
        other = "/prepare" if not suffix else ""
        assert client.post(URL + other, json={}).status_code == 422
        assert client.app.state.calls == [] and client.app.state.recorders == [] and client.app.state.sql == []
    finally:
        limiter.reset()


@pytest.mark.parametrize("change", ["hash", "id", "version", "unknown", "missing", "policy", "provider", "unpin"])
def test_safe_preexecution_rejections(client: TestClient, change: str) -> None:
    """Verify safe preexecution rejections."""
    body = execute_body(prepare(client))
    node = body["definition"]["nodes"][0]
    if change == "hash":
        body["definition_hash"] = "0" * 64
    elif change == "id":
        body["definition"]["workflow_id"] = "other"
    elif change == "version":
        body["definition"]["version"] = 99
    elif change == "unknown":
        body["secret-arbitrary-key"] = "sk-no-echo"
    elif change == "missing":
        body["definition"]["inputs"] = [{"key": "value", "type": "str"}]
        node["inputs"]["value"] = {"ref": ["input", "value"]}
        body["definition_hash"] = debug._debug_definition_hash(
            DebugPrepareRequest.model_validate({"definition": body["definition"]}).definition
        )
    elif change == "policy":
        node["config"]["code"] = "import os\ndef main(value):\n    return {'value': value}"
    elif change == "provider":
        node.update(type="llm", config={"provider_ref": "sk-no-echo"}, inputs={"user_prompt": "hi"})
    else:
        node.update(type="subworkflow", config={"workflow_id": "child", "inputs_mapping": {}}, inputs={})
    response = client.post(URL, json=body)
    assert response.status_code == 422, response.text
    assert "sk-no-echo" not in response.text and "secret-arbitrary-key" not in response.text
    issues = response.json()["data"]["metadata"]["issues"]
    assert issues and all(set(issue) == {"code", "field", "message"} for issue in issues)
    assert client.app.state.calls == [] and client.app.state.recorders == []
    assert all(not session.in_transaction() for session in client.app.state.sessions)


@pytest.mark.parametrize("suffix", ["", "/prepare"])
def test_not_found_and_unavailable(client: TestClient, monkeypatch: pytest.MonkeyPatch, suffix: str) -> None:
    """Verify not found and unavailable."""
    body = execute_body(prepare(client)) if not suffix else draft()
    response = client.post(URL.replace("/emit/", "/absent/") + suffix, json=body)
    assert response.status_code == 404

    def broken() -> Any:
        raise RuntimeError("sk-private-db-path")

    async def dependency() -> Any:
        return broken

    client.app.dependency_overrides[api.get_node_debug_session_factory] = dependency
    response = client.post(URL + suffix, json=body)
    assert response.status_code == 503 and "sk-private-db-path" not in response.text
    assert client.app.state.calls == [] and client.app.state.recorders == []


@pytest.fixture()
def oversized_request() -> Request:
    """Verify oversized request."""
    chunks = iter([b"x" * 64, b"x" * 65])

    async def receive() -> dict[str, Any]:
        chunk = next(chunks)
        return {"type": "http.request", "body": chunk, "more_body": len(chunk) == 64}

    return Request({"type": "http", "headers": [(b"content-length", b"1")]}, receive)


@pytest.mark.anyio
async def test_body_limit_before_json_decode(oversized_request: Request) -> None:
    """Verify body limit before json decode."""
    reader = getattr(api, "_read_debug_body", None)
    assert reader is not None, "actual-byte reader is missing"
    with pytest.raises(HTTPException) as rejected:
        await reader(oversized_request, max_bytes=128)
    assert rejected.value.status_code == 413


@pytest.mark.parametrize("size", [127, 128, 129])
@pytest.mark.parametrize("headers", [[], [(b"content-length", b"1")]])
@pytest.mark.anyio
async def test_utf8_actual_byte_boundary(size: int, headers: list) -> None:
    """Verify utf8 actual byte boundary."""
    payload = "中".encode() * (size // 3) + b" " * (size % 3)

    async def receive() -> dict[str, Any]:
        return {"type": "http.request", "body": payload, "more_body": False}

    reader = getattr(api, "_read_debug_body", None)
    assert reader is not None
    request = Request({"type": "http", "headers": headers}, receive)
    if size > 128:
        with pytest.raises(HTTPException) as failure:
            await reader(request, max_bytes=128)
        assert failure.value.status_code == 413
    else:
        assert await reader(request, max_bytes=128) == payload


@pytest.mark.parametrize(
    "name", ["TIMEOUT_SECONDS", "REQUEST_BYTES", "PROCESS_NODES", "PROCESS_BYTES", "RESULT_BYTES"]
)
@pytest.mark.parametrize("value", ["0", "-1", "bad"])
def test_positive_deployment_limits(monkeypatch: pytest.MonkeyPatch, name: str, value: str) -> None:
    """Verify positive deployment limits."""
    monkeypatch.setenv("WORKFLOW_NODE_DEBUG_MAX_" + name, value)
    with pytest.raises(ValueError, match="WORKFLOW_NODE_DEBUG_MAX_"):
        Settings()


@pytest.mark.parametrize("mode", ["failed", "timeout", "omitted", "non_json"])
def test_terminal_wire_state(client: TestClient, monkeypatch: pytest.MonkeyPatch, mode: str) -> None:
    """Verify terminal wire state."""
    if mode == "omitted":
        monkeypatch.setattr(api.settings, "WORKFLOW_NODE_DEBUG_MAX_RESULT_BYTES", 100)
    if mode == "timeout":
        monkeypatch.setattr(api.settings, "WORKFLOW_NODE_DEBUG_MAX_TIMEOUT_SECONDS", 1)
    prepared = prepare(client)

    def sandbox(*_args: Any, **_kwargs: Any) -> dict:
        client.app.state.calls.append(mode)
        if mode == "failed":
            raise RuntimeError("execution failed")
        if mode == "timeout":
            time.sleep(1.05)
        return {"value": float("nan") if mode == "non_json" else "中" * 100}

    monkeypatch.setattr(python_node, "run_sandboxed", sandbox)
    response = client.post(URL, json=execute_body(prepared))
    assert response.status_code == 200
    data = response.json()["data"]
    DebugResult.model_validate(data)
    assert len(client.app.state.calls) == 1
    if mode in {"failed", "timeout"}:
        assert data["status"] == "failed" and data["outputs"] is None
        assert data["failure_reason"] == ("TIMEOUT" if mode == "timeout" else "EXECUTION_FAILED")
    else:
        assert data["status"] == "success" and data["outputs"] is None and data["result_omitted"]
        assert data["projection_issues"]


def test_delivery_serializer_failure_is_safe_and_never_reexecutes(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify delivery serializer failure is safe and never reexecutes."""
    body = execute_body(prepare(client))

    def broken(*_args: Any, **_kwargs: Any) -> dict:
        raise RuntimeError("sk-private-serializer")

    monkeypatch.setattr(DebugResult, "model_dump", broken)
    response = client.post(URL, json=body)
    assert response.status_code == 500 and "sk-private-serializer" not in response.text
    assert len(client.app.state.calls) == 1
    assert not client.app.state.node_debug_workers._active


@pytest.mark.parametrize("suffix", ["", "/prepare"])
def test_http_oversize_before_decoding(client: TestClient, monkeypatch: pytest.MonkeyPatch, suffix: str) -> None:
    """Verify http oversize before decoding."""
    monkeypatch.setattr(api.settings, "WORKFLOW_NODE_DEBUG_MAX_REQUEST_BYTES", 128)
    response = client.post(URL + suffix, content=iter([b"x" * 64, b"x" * 65]), headers={"content-length": "1"})
    assert response.status_code == 413
    assert client.app.state.calls == [] and client.app.state.recorders == [] and client.app.state.sql == []


def test_deleted_root_is_rechecked_with_same_hash(client: TestClient) -> None:
    """Verify deleted root is rechecked with same hash."""
    body = execute_body(prepare(client))
    with Session(client.app.state.test_engine) as db:
        row = db.get(debug.WorkflowDefinitionAsset, "debug_sample")
        assert row is not None
        db.delete(row)
        db.commit()
    assert client.post(URL, json=body).status_code == 404
    assert client.app.state.calls == [] and client.app.state.recorders == []


def test_provider_facts_fresh_and_existing_factory_used_once(client: TestClient) -> None:
    """Verify provider facts fresh and existing factory used once."""
    with Session(client.app.state.test_engine) as db:
        provider = Provider(name="offline", type="OPENAI", auth_config={"api_key": "unused"})
        db.add(provider)
        db.flush()
        assert provider.id is not None
        db.add(ModelConfig(provider_id=provider.id, name="chat", model_id="fake"))
        db.commit()
        provider_id = provider.id
    payload = draft()
    payload["definition"]["nodes"][0] = {
        "key": "emit",
        "type": "llm",
        "config": {"provider_ref": "offline/chat"},
        "inputs": {"user_prompt": "hi"},
    }

    def factory(*_a: Any, **_kw: Any) -> Any:
        assert all(not session.in_transaction() for session in client.app.state.sessions)
        client.app.state.calls.append("factory")
        return FakeListChatModel(responses=["answer"])

    client.app.state.workflow_registry._deps.chat_model_factory = factory
    prepared = client.post(URL + "/prepare", json=payload)
    assert prepared.status_code == 200, prepared.text
    body = execute_body(prepared.json()["data"])
    result = client.post(URL, json=body)
    assert result.status_code == 200 and result.json()["data"]["outputs"]["response"] == "answer"
    assert client.app.state.calls == ["factory"]
    with Session(client.app.state.test_engine) as db:
        provider = db.get(Provider, provider_id)
        assert provider is not None
        provider.enabled = False
        db.add(provider)
        db.commit()
    assert client.post(URL, json=body).status_code == 422
    assert client.app.state.calls == ["factory"]


def test_react_literal_tool_sample_is_never_resolved_twice(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Verify react literal tool sample is never resolved twice."""
    monkeypatch.setenv("P6_DEBUG_TEST_KEY", "unused")
    payload = draft()
    payload["definition"]["inputs"] = [{"key": "tools", "type": "list"}]
    payload["definition"]["config"] = {"tool": "ask_human"}
    payload["definition"]["nodes"][0] = {
        "key": "emit",
        "type": "react",
        "config": {"model_name": "fake", "api_key_env": "P6_DEBUG_TEST_KEY"},
        "inputs": {"user_prompt": "hi", "tools": {"ref": ["input", "tools"]}},
    }
    prepared = client.post(URL + "/prepare", json=payload)
    assert prepared.status_code == 200, prepared.text
    body = execute_body(prepared.json()["data"])
    body["bindings"] = [{"path": ["input", "tools"], "value": ["${config.tool}"]}]
    result = client.post(URL, json=body)
    assert result.status_code == 422, result.text
    assert result.json()["data"]["metadata"]["issues"][0]["field"] == "definition/nodes/0/inputs/tools/*"
    assert client.app.state.calls == [] and client.app.state.recorders == []


@pytest.mark.anyio
async def test_dependency_clone_explicitly_excludes_persistence(client: TestClient) -> None:
    """Verify dependency clone explicitly excludes persistence."""
    original = client.app.state.workflow_registry._deps
    sentinels = [object(), object(), object()]
    original.recorder, original.event_sink, original.workflow_runner = sentinels
    request = Request({"type": "http", "app": client.app, "headers": []})
    clone = await api.get_node_debug_deps(request)
    assert clone is not original
    assert clone.recorder is None and clone.event_sink is None and clone.workflow_runner is None
    assert [original.recorder, original.event_sink, original.workflow_runner] == sentinels
    assert clone.chat_model_factory is original.chat_model_factory
    assert clone.tool_resolver is original.tool_resolver


@pytest.mark.anyio
async def test_default_session_di_creates_fresh_owned_handles(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Existing engine is borrowed; every fact request owns a distinct session."""
    monkeypatch.setattr(agent_assets_common, "database_service", SimpleNamespace(engine=client.app.state.test_engine))
    factory = await api.get_node_debug_session_factory()
    with factory() as first, factory() as second:
        assert first is not second
        assert first.get_bind() is second.get_bind() is client.app.state.test_engine
        assert not first.in_transaction() and not second.in_transaction()


@pytest.mark.parametrize("suffix", ["", "/prepare"])
def test_unknown_numeric_dto_key_does_not_leak_in_locator(client: TestClient, suffix: str) -> None:
    """Unknown keys stay hidden even when their spelling resembles an array index."""
    body = draft() if suffix else execute_body(prepare(client))
    body["987654321"] = "private"
    response = client.post(URL + suffix, json=body)
    assert response.status_code == 422
    assert "987654321" not in response.text


@pytest.mark.parametrize("url", ["file:///private/secret", "http://127.0.0.1/internal", "http://", "${config.url}"])
def test_actual_url_policy_rejects_before_any_run(
    client: TestClient, monkeypatch: pytest.MonkeyPatch, url: str
) -> None:
    """Resolved URL policy uses literal data before creating a recorder or HTTP client."""
    monkeypatch.setattr(
        socket, "getaddrinfo", lambda *_a, **_kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80))]
    )
    payload = draft()
    payload["definition"]["features"]["allow_private_networks"] = False
    payload["definition"]["inputs"] = [{"key": "url", "type": "str"}]
    payload["definition"]["nodes"][0] = {
        "key": "emit",
        "type": "http",
        "inputs": {"url": {"ref": ["input", "url"]}},
        "config": {},
    }
    prepared = client.post(URL + "/prepare", json=payload)
    assert prepared.status_code == 200
    body = execute_body(prepared.json()["data"])
    body["bindings"] = [{"path": ["input", "url"], "value": url}]
    response = client.post(URL, json=body)
    assert response.status_code == 422, response.text
    assert response.json()["data"]["metadata"]["issues"][0]["field"] == "definition/nodes/0/inputs/url"
    assert client.app.state.recorders == []


def test_cold_debug_import_does_not_initialize_database() -> None:
    """A standalone debug-service import must not construct an engine or service."""
    code = """
import sys
import sqlalchemy
import sqlmodel
from langchain_openai import ChatOpenAI
from langchain_community.tools import DuckDuckGoSearchResults

def forbidden(*args, **kwargs):
    raise AssertionError('cold debug import initialized a capability')
sqlalchemy.create_engine = forbidden
sqlmodel.create_engine = forbidden
ChatOpenAI.__init__ = forbidden
DuckDuckGoSearchResults.__init__ = forbidden
import app.services.workflow.node_debug
assert 'app.main' not in sys.modules
assert 'app.services.database' not in sys.modules
"""
    result = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=False)  # noqa: S603 — fixed guarded offline interpreter
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.parametrize("suffix", ["", "/prepare"])
def test_fact_exception_releases_actual_connection(client: TestClient, suffix: str) -> None:
    """A failed SELECT closes the owning Session and returns its checked-out connection."""
    body = draft() if suffix else execute_body(prepare(client))

    def broken(*_a: Any, **_kw: Any) -> None:
        raise SQLAlchemyError("sk-private-query")

    event.listen(client.app.state.test_engine, "before_cursor_execute", broken)
    response = client.post(URL + suffix, json=body)
    assert response.status_code == 503 and "sk-private-query" not in response.text
    assert client.app.state.checked_out == 0
    assert all(not session.in_transaction() for session in client.app.state.sessions)
    assert client.app.state.recorders == []


def test_debug_never_uses_inherited_audit_event_or_global_registry(client: TestClient) -> None:
    """Real execution leaves inherited persistence/event ports and global registry untouched."""
    forbidden_calls = []

    class ForbiddenPort:
        def __getattr__(self, name: str) -> Any:
            def forbidden(*_a: Any, **_kw: Any) -> None:
                forbidden_calls.append(name)

            return forbidden

    registry = client.app.state.workflow_registry
    registry._deps.recorder = ForbiddenPort()
    registry._deps.event_sink = ForbiddenPort()
    registry._recorder = registry._deps.recorder
    body = execute_body(prepare(client))
    response = client.post(URL, json=body)
    assert response.status_code == 200 and response.json()["data"]["status"] == "success"
    assert forbidden_calls == []
    assert registry._definitions == {} and registry._compiled == {} and registry._registered_versions == {}


def test_mock_http_retains_formal_policy_skip(client: TestClient) -> None:
    """Explicit mock mode never performs URL/DNS network admission or real HTTP."""
    payload = draft()
    payload["definition"]["nodes"][0] = {
        "key": "emit",
        "type": "http",
        "inputs": {"url": "file:///mock"},
        "config": {"mock_enabled": True, "mock_responses": {"POST file:///mock": '{"ok": true}'}},
    }
    prepared = client.post(URL + "/prepare", json=payload)
    assert prepared.status_code == 200, prepared.text
    response = client.post(URL, json=execute_body(prepared.json()["data"]))
    assert response.status_code == 200 and response.json()["data"]["status"] == "success", response.text
    assert response.json()["data"]["outputs"]["response"] == {"ok": True}
    assert client.app.state.recorders == ["created"]
