"""Actual ASGI snippet routing, auth, limiter, stream and envelope contracts."""

import json
import threading
from datetime import timedelta
from collections.abc import Iterator
from typing import Any

import httpx
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from slowapi.errors import RateLimitExceeded
from sqlmodel import Session, SQLModel, create_engine
from sqlalchemy.exc import OperationalError

from app.api.error_handlers import (
    http_exception_handler,
    rate_limit_exceeded_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)
from app.api.v1 import auth
from app.core.config import Settings
from app.core.limiter import limiter
from app.models.user import User
from app.utils.auth import create_access_token
from app.workflow import api
from tests.unit.workflow.snippet_fixtures import ordinary_definition

pytestmark = pytest.mark.unit
URL = "/api/v1/workflows/source/snippet"


@pytest.fixture()
def anyio_backend() -> str:
    """Anyio backend."""
    return "asyncio"


@pytest.fixture()
def client(tmp_path: Any, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """Client."""
    engine = create_engine(f"sqlite:///{tmp_path / 'api.sqlite'}", connect_args={"check_same_thread": False})
    SQLModel.metadata.create_all(engine)
    app = FastAPI()
    app.state.test_engine = engine
    app.state.limiter = limiter
    app.add_exception_handler(RateLimitExceeded, rate_limit_exceeded_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, unhandled_exception_handler)
    app.include_router(api.router, prefix="/api/v1")

    @app.middleware("http")
    async def observe_loop_thread(request: Any, call_next: Any) -> Any:
        app.state.loop_thread = threading.get_ident()
        return await call_next(request)

    def session() -> Iterator[Session]:
        with Session(engine) as db:
            yield db

    async def get_user(user_id: int) -> User:
        return User(username="admin" if user_id == 1 else "reader", email="offline@example.test", hashed_password="")

    monkeypatch.setattr(auth.settings, "JWT_SECRET_KEY", "snippet-unit-test-key-only-32-bytes")
    monkeypatch.setattr(auth.db_service, "get_user", get_user)
    monkeypatch.setattr(api.settings, "WORKFLOW_ADMIN_USERNAMES", ["admin"])
    monkeypatch.setattr(limiter, "enabled", False)
    app.dependency_overrides[api.get_db_session] = session
    with TestClient(app) as http:
        http.headers["Authorization"] = "Bearer " + create_access_token("1").access_token
        yield http
    engine.dispose()


def body() -> dict[str, Any]:
    """Body."""
    return {"definition": ordinary_definition(), "node_keys": ["copy"]}


def test_actual_auth_and_success_schema(client: TestClient) -> None:
    """Actual auth and success schema."""
    response = client.post(URL, json=body())
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert response.json()["code"] == 200 and response.json()["message"] == "success"
    assert data["expanded_node_keys"] == ["copy"]
    assert "default" not in data["snippet"]["nodes"][0]["outputs"][0]
    assert data["snippet"]["nodes"][0]["outputs"][1]["default"] is None
    prepared = client.post(URL + "/prepare", json={"definition": ordinary_definition(), "snippet": data["snippet"]})
    assert prepared.status_code == 200, prepared.text
    assert prepared.json()["data"]["ready_to_apply"] is False
    assert prepared.json()["data"]["prepared"] is None
    assert prepared.json()["data"]["blocking_issues"][0]["code"] == "SNIPPET_BINDING_MISSING"
    client.headers.pop("Authorization")
    assert client.post(URL, json=body()).status_code == 401
    client.headers["Authorization"] = "Bearer " + create_access_token("2").access_token
    denied = client.post(URL + "/prepare", json={})
    assert denied.status_code == 403
    assert denied.json() == {"code": 403, "message": "workflow write requires admin", "data": None}


def test_limiter_is_independent_for_both_routes(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Limiter is independent for both routes."""
    monkeypatch.setattr(limiter, "enabled", True)
    limiter.reset()
    for _ in range(20):
        assert client.post(URL, json={}).status_code == 422
    limited = client.post(URL, json={})
    assert limited.status_code == 429
    assert limited.json() == {"code": 429, "message": "Rate limit exceeded", "data": None}
    assert client.post(URL + "/prepare", json={}).status_code == 422
    limiter.reset()


@pytest.mark.parametrize(
    "raw",
    [
        b'{"definition":{},"definition":{},"node_keys":["copy"]}',
        b'{"x":NaN}',
        b'{"x":Infinity}',
        b'{"x":-Infinity}',
        b'{"x":1e999}',
        b'{"\\ud800":0}',
        b"\xff",
        b'{"x":"\\ud800"}',
        b"[]",
        b"{",
    ],
)
def test_invalid_json_is_not_normalized_away(client: TestClient, raw: bytes) -> None:
    """Invalid json is not normalized away."""
    response = client.post(URL, content=raw)
    assert response.status_code == 422, response.text
    assert "DSL_SHAPE_INVALID" in response.text


@pytest.mark.parametrize("suffix", ["", "/prepare"])
def test_identity_mismatch_and_bad_schema_are_located(client: TestClient, suffix: str) -> None:
    """Identity mismatch and bad schema are located."""
    payload = body()
    if suffix:
        copied = client.post(URL, json=payload).json()["data"]["snippet"]
        payload = {"definition": payload["definition"], "snippet": copied}
    payload["definition"]["workflow_id"] = "different"
    response = client.post(URL + suffix, json=payload)
    assert response.status_code == 422 and "SNIPPET_DEFINITION_MISMATCH" in response.text
    payload["definition"]["workflow_id"] = "source"
    payload["unexpected_secret"] = "privatevalue"  # noqa: S105 — synthetic rejection sentinel
    response = client.post(URL + suffix, json=payload)
    assert response.status_code == 422 and "privatevalue" not in response.text


def test_request_depth_and_response_envelope_limits(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Request depth and response envelope limits."""
    monkeypatch.setattr(api.settings, "WORKFLOW_SNIPPET_MAX_JSON_DEPTH", 2)
    assert client.post(URL, json=body()).status_code == 413
    monkeypatch.setattr(api.settings, "WORKFLOW_SNIPPET_MAX_JSON_DEPTH", 64)
    response = client.post(URL, json=body())
    content = response.json()
    content["data"]["limits"]["response_bytes"] = 1111
    length = len(json.dumps(content, ensure_ascii=False, separators=(",", ":")).encode())
    monkeypatch.setattr(api.settings, "WORKFLOW_SNIPPET_MAX_RESPONSE_BYTES", length)
    assert len(client.post(URL, json=body()).content) == length
    monkeypatch.setattr(api.settings, "WORKFLOW_SNIPPET_MAX_RESPONSE_BYTES", length - 1)
    rejected = client.post(URL, json=body())
    assert rejected.status_code == 413 and "SNIPPET_LIMIT_EXCEEDED" in rejected.text
    assert "private" not in rejected.text


@pytest.mark.anyio
async def test_actual_stream_bytes_and_whole_envelope_limits(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Actual stream bytes and whole envelope limits."""
    payload = body()
    payload["definition"]["name"] = "汉字"
    raw = json.dumps(payload, ensure_ascii=False).encode()
    for maximum, status in [(len(raw) - 1, 413), (len(raw), 200), (len(raw) + 1, 200)]:
        monkeypatch.setattr(api.settings, "WORKFLOW_SNIPPET_MAX_REQUEST_BYTES", maximum)
        for header in [{}, {"content-length": "1"}, {"content-length": "999999999"}]:

            async def stream() -> Any:
                yield raw[:60]
                yield raw[60:]

            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=client.app), base_url="http://offline"
            ) as http:
                response = await http.post(
                    URL, content=stream(), headers={"authorization": client.headers["Authorization"], **header}
                )
                assert response.status_code == status, response.text


def test_service_runs_in_worker_and_unknown_failure_is_safe(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Service runs in worker and unknown failure is safe."""
    original = api.export_workflow_snippet
    observed: list[int] = []

    def worker(*a: Any, **kw: Any) -> Any:
        observed.append(threading.get_ident())
        return original(*a, **kw)

    monkeypatch.setattr(api, "export_workflow_snippet", worker)
    assert client.post(URL, json=body()).status_code == 200
    assert len(observed) == 1 and observed[0] != client.app.state.loop_thread

    def failure(*a: Any, **kw: Any) -> Any:
        raise RuntimeError("privatevalue")

    monkeypatch.setattr(api, "export_workflow_snippet", failure)
    response = client.post(URL, json=body())
    assert response.status_code == 500 and "privatevalue" not in response.text


@pytest.mark.parametrize(
    "name", ["REQUEST_BYTES", "RESPONSE_BYTES", "NODES", "GRAPH_NODES", "GRAPH_EDGES", "JSON_DEPTH"]
)
@pytest.mark.parametrize("value", ["0", "-1"])
def test_nonpositive_settings_reject_startup(monkeypatch: pytest.MonkeyPatch, name: str, value: str) -> None:
    """Nonpositive settings reject startup."""
    monkeypatch.setenv("WORKFLOW_SNIPPET_MAX_" + name, value)
    with pytest.raises(ValueError, match="must be a positive integer"):
        Settings()


def test_fixed_fallback_is_independently_bounded_and_preserves_fault_status(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Fixed fallback is independently bounded and preserves fault status."""
    monkeypatch.setattr(api.settings, "WORKFLOW_SNIPPET_MAX_RESPONSE_BYTES", 1)
    rejected = client.post(URL, json=body())
    assert rejected.status_code == 413 and len(rejected.content) < 256
    expected = rejected.content
    payload = body()
    payload["definition"]["nodes"][1]["config"] = {str(i): "privatevalue" for i in range(500)}
    payload["definition"]["nodes"][1]["type"] = "llm"
    assert client.post(URL, json=payload).content == expected

    def fail(*a: Any, **kw: Any) -> Any:
        raise RuntimeError("privatevalue")

    monkeypatch.setattr(api, "export_workflow_snippet", fail)
    fault = client.post(URL, json=body())
    assert fault.status_code == 500 and len(fault.content) < 256


@pytest.mark.parametrize(
    "header", [None, "", "Basic wrong", "Bearer", "Bearer invalid", "Bearer invalid.signature.token", "expired"]
)
def test_real_bearer_auth_failure_and_legacy_behavior(client: TestClient, header: str | None) -> None:
    """Real bearer auth failure and legacy behavior."""
    if header is None:
        client.headers.pop("Authorization", None)
    else:
        client.headers["Authorization"] = (
            header
            if header != "expired"
            else "Bearer " + create_access_token("1", expires_delta=timedelta(seconds=-10)).access_token
        )
    response = client.post(URL, json=body())
    assert response.status_code == (422 if header == "Bearer invalid" else 401)
    assert response.headers["www-authenticate"] == "Bearer"
    assert response.json()["code"] == response.status_code and response.json()["data"] is None
    if header == "Bearer invalid":
        assert response.json()["message"] == "Invalid token format"
    if header is None:
        assert client.get("/api/v1/workflows").status_code == 403


def test_concrete_ref_policy_and_binding_error_locations(client: TestClient) -> None:
    """Concrete ref policy and binding error locations."""
    payload = body()
    payload["definition"]["nodes"][1]["inputs"]["data"] = {"ref": ["input", "missing"]}
    rejected = client.post(URL, json=payload)
    assert rejected.status_code == 422
    issue = rejected.json()["data"]["metadata"]["issues"][0]
    assert issue["code"] == "REF_NOT_FOUND" and issue["field"] == "nodes/1/inputs/*"
    payload = body()
    payload["definition"]["nodes"][1].update(
        type="llm", config={"temperature": 99}, inputs={"user_prompt": "x"}, outputs=[]
    )
    issue = client.post(URL, json=payload).json()["data"]["metadata"]["issues"][0]
    assert issue["field"] == "definition/nodes/1/config/temperature"
    copied = client.post(URL, json=body()).json()["data"]["snippet"]
    request = {
        "definition": ordinary_definition(),
        "snippet": copied,
        "bindings": [{"source": ["sys", "run_id"], "target": ["sys", "run_id"]}],
    }
    issue = client.post(URL + "/prepare", json=request).json()["data"]["metadata"]["issues"][0]
    assert issue["code"] == "SNIPPET_BINDING_INVALID" and issue["field"] == "bindings/0/source"


def test_graph_capacity_precedes_request_model_and_fact_work(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Graph capacity precedes request model and fact work."""
    monkeypatch.setattr(api.settings, "WORKFLOW_SNIPPET_MAX_GRAPH_NODES", 1)

    def expensive(*a: Any, **kw: Any) -> Any:
        raise AssertionError("oversized model reached")

    monkeypatch.setattr(api.SnippetExportRequest, "model_validate", expensive)
    response = client.post(URL, json=body())
    assert response.status_code == 413 and "SNIPPET_LIMIT_EXCEEDED" in response.text


@pytest.mark.parametrize("keys", [[], ["END"], ["copy", "copy"], ["absent"]])
def test_selection_errors_keep_the_specific_code(client: TestClient, keys: list[str]) -> None:
    """Selection errors keep the specific code."""
    payload = body()
    payload["node_keys"] = keys
    response = client.post(URL, json=payload)
    assert response.status_code == 422 and "SNIPPET_SELECTION_INVALID" in response.text


def test_prepare_format_errors_and_necessary_fact_503(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Prepare format errors and necessary fact 503."""
    copied = client.post(URL, json=body()).json()["data"]["snippet"]
    copied["snippet_version"] = True
    response = client.post(URL + "/prepare", json={"definition": ordinary_definition(), "snippet": copied})
    assert response.status_code == 422 and "SNIPPET_FORMAT_UNSUPPORTED" in response.text
    payload = body()
    payload["definition"]["nodes"][1].update(type="llm", config={"provider_ref": "p/m"}, inputs={"user_prompt": "x"})

    def unavailable(*a: Any, **kw: Any) -> Any:
        raise OperationalError("SELECT", {}, Exception("privatevalue"))

    monkeypatch.setattr(client.app.state.test_engine, "connect", unavailable)
    monkeypatch.setattr(api.settings, "WORKFLOW_SNIPPET_MAX_RESPONSE_BYTES", 1)
    response = client.post(URL, json=payload)
    assert response.status_code == 503 and len(response.content) < 256
    assert "privatevalue" not in response.text


@pytest.mark.anyio
async def test_stream_overflow_stops_before_reading_the_remainder(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Stream overflow stops before reading the remainder."""
    monkeypatch.setattr(api.settings, "WORKFLOW_SNIPPET_MAX_REQUEST_BYTES", 1)

    async def chunks() -> Any:
        yield b"{}"
        raise AssertionError("remainder consumed after overflow")

    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=client.app), base_url="http://offline") as http:
        response = await http.post(URL, content=chunks(), headers={"authorization": client.headers["Authorization"]})
        assert response.status_code == 413
