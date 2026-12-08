"""Lifespan smoke: optional warmups never block required DB initialization.

Required default-app and workspace initialization uses an in-memory database.
External cache, memory, Langfuse and MCP IO is faked; workflow definitions
are loaded from DB without compiling published apps. Shutdown joins owners.
"""

import asyncio
import importlib
import json
import sys
from typing import Any
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from langchain_core.messages import AIMessage
from langchain_core.tools import tool
from sqlmodel import Session as DBSession
from sqlmodel import col, select

from app.core import mcp_client
from app.core.cache import ValkeyCacheService, cache_service
from app.core.config import settings
from app.models.agent_assets import AgentApp, McpServerConfig
from app.services.agents import runtime as runtime_module
from app.services.agents import task_buffer
from app.services.memory import memory_service
from tests.conftest import unwrap

from .conftest import FakeMcpState

pytestmark = pytest.mark.integration

API = settings.API_V1_STR


def test_lifespan_warmup_degrades_without_external_services(
    db_engine: Any, scripted_model: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Startup completes with every external service faked or unavailable."""
    monkeypatch.setattr(cache_service, "initialize", AsyncMock(return_value=None))
    monkeypatch.setattr(cache_service, "close", AsyncMock(return_value=None))
    monkeypatch.setattr(memory_service, "initialize", AsyncMock(return_value=None))

    async def instant_sleep(seconds: float) -> None:
        """Skip tenacity backoff waits so the failing server degrades fast."""

    monkeypatch.setattr(mcp_client, "_retry_sleep", instant_sleep)

    async def no_checkpointer() -> None:
        return None

    monkeypatch.setattr(runtime_module, "_build_checkpointer", no_checkpointer)

    # A failing MCP server is already persisted: the pre-warm must degrade
    # instead of blocking startup.
    broken = McpServerConfig(name="broken-server", transport="http", url="https://broken.example.com", content_hash="")
    broken.content_hash = "broken-hash"
    with DBSession(db_engine) as db_session:
        db_session.add(broken)
        db_session.commit()
    FakeMcpState.fail_servers = {"broken-server"}

    # Import (or reuse) the real application; the module-level langfuse init
    # already observed LANGFUSE_TRACING_ENABLED=False from settings isolation.
    main_module = importlib.import_module("app.main")
    assert main_module.app is not None

    with TestClient(main_module.app) as test_client:
        health = test_client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "healthy"

    # The warm-up bootstrapped the default AgentApp into the in-memory DB.
    with DBSession(db_engine) as db_session:
        default_app = db_session.exec(select(AgentApp).where(col(AgentApp.name) == "default")).first()
    assert default_app is not None
    assert default_app.status == "published"


def test_import_app_main_smoke() -> None:
    """The application module imports cleanly (no side-effect failures).

    Phase 1 G1 retirement assertions: the chatbot routes and the chat-session
    auth routes must no longer be registered (clients get 404).
    """
    if "app.main" in sys.modules:
        main_module = sys.modules["app.main"]
    else:
        main_module = importlib.import_module("app.main")
    assert main_module.app is not None
    routes = {getattr(route, "path", None) for route in main_module.app.routes}
    assert f"{API}/apps/published" in routes
    # Retired routes (Phase 1 G1 single-layer auth):
    assert f"{API}/chatbot/chat" not in routes
    assert f"{API}/chatbot/chat/stream" not in routes
    assert f"{API}/chatbot/messages" not in routes
    assert f"{API}/auth/session" not in routes
    assert f"{API}/auth/sessions" not in routes


def test_lifespan_shutdown_closes_shared_checkpoint_pool(db_engine: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Shutdown closes the shared checkpoint connection pool (old lifespan contract)."""
    monkeypatch.setattr(cache_service, "initialize", AsyncMock(return_value=None))
    monkeypatch.setattr(cache_service, "close", AsyncMock(return_value=None))
    monkeypatch.setattr(memory_service, "initialize", AsyncMock(return_value=None))

    main_module = importlib.import_module("app.main")
    monkeypatch.setattr(main_module, "ensure_all_agent_workspaces", AsyncMock(return_value=None))
    monkeypatch.setattr(main_module, "shutdown_mcp_clients", AsyncMock(return_value=None))

    pool_mock = AsyncMock()
    monkeypatch.setattr(main_module, "get_shared_connection_pool", AsyncMock(return_value=pool_mock))

    with TestClient(main_module.app):
        pass  # startup + shutdown run the real lifespan

    pool_mock.close.assert_awaited_once()


def test_lifespan_shutdown_survives_missing_pool(db_engine: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Shutdown degrades cleanly when no shared pool was ever created."""
    monkeypatch.setattr(cache_service, "initialize", AsyncMock(return_value=None))
    monkeypatch.setattr(cache_service, "close", AsyncMock(return_value=None))
    monkeypatch.setattr(memory_service, "initialize", AsyncMock(return_value=None))

    main_module = importlib.import_module("app.main")
    monkeypatch.setattr(main_module, "ensure_all_agent_workspaces", AsyncMock(return_value=None))
    monkeypatch.setattr(main_module, "shutdown_mcp_clients", AsyncMock(return_value=None))
    monkeypatch.setattr(main_module, "get_shared_connection_pool", AsyncMock(return_value=None))

    with TestClient(main_module.app) as test_client:
        assert test_client.get("/health").status_code == 200


def test_warm_agent_apps_removed_and_workspaces_bootstrapped(db_engine: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """§6.1.5: ``_warm_agent_apps`` is gone; lifespan bootstraps workspaces instead."""
    main_module = importlib.import_module("app.main")
    assert not hasattr(main_module, "_warm_agent_apps")

    monkeypatch.setattr(cache_service, "initialize", AsyncMock(return_value=None))
    monkeypatch.setattr(cache_service, "close", AsyncMock(return_value=None))
    monkeypatch.setattr(memory_service, "initialize", AsyncMock(return_value=None))

    bootstrap_spy = AsyncMock(return_value=None)
    monkeypatch.setattr(main_module, "ensure_all_agent_workspaces", bootstrap_spy)
    monkeypatch.setattr(main_module, "shutdown_mcp_clients", AsyncMock(return_value=None))

    with TestClient(main_module.app):
        pass  # startup + shutdown run the real lifespan

    bootstrap_spy.assert_awaited_once()


def test_startup_does_not_wait_for_optional_services(db_engine: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Even infinitely waiting warmups allow lifespan entry and clean shutdown."""

    async def scenario() -> None:
        main = importlib.import_module("app.main")
        entered = asyncio.Event()
        cancelled = asyncio.Event()

        async def hanging() -> None:
            entered.set()
            try:
                await asyncio.Event().wait()
            finally:
                cancelled.set()

        monkeypatch.setattr(cache_service, "initialize", hanging)
        monkeypatch.setattr(cache_service, "close", AsyncMock())
        monkeypatch.setattr(memory_service, "initialize", hanging)
        monkeypatch.setattr(main, "warmup_langfuse", hanging, raising=False)
        monkeypatch.setattr(main, "warmup_mcp_tools", hanging, raising=False)
        monkeypatch.setattr(main, "shutdown_mcp_clients", AsyncMock())
        monkeypatch.setattr(main, "get_shared_connection_pool", AsyncMock(return_value=None))
        context = main.lifespan(main.app)
        try:
            await asyncio.wait_for(context.__aenter__(), 0.5)
            await asyncio.wait_for(entered.wait(), 1)
            assert not cancelled.is_set()
        finally:
            await context.__aexit__(None, None, None)
        assert cancelled.is_set()
        assert all(task.done() for task in main.app.state.warmups.tasks)

    asyncio.run(scenario())


def test_live_never_queries_database(db_engine: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Liveness succeeds independently of database health."""
    main = importlib.import_module("app.main")
    monkeypatch.setattr(cache_service, "initialize", AsyncMock())
    monkeypatch.setattr(memory_service, "initialize", AsyncMock())
    monkeypatch.setattr(
        main.database_service, "health_check", AsyncMock(side_effect=AssertionError("unexpected DB probe"))
    )
    with TestClient(main.app) as client:
        response = client.get("/live")
        assert response.status_code == 200
        assert response.json()["status"] == "alive"


def test_workflow_db_failure_isolated_from_agent_startup(
    db_engine: Any, user_headers: dict[str, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Workflow DB failure leaves ordinary Agent routes healthy."""
    main = importlib.import_module("app.main")

    def fail(registry: Any, stop_requested: Any) -> None:
        raise ConnectionError("workflow DB offline")

    monkeypatch.setattr(main, "initialize_host_workflows", fail)
    monkeypatch.setattr(cache_service, "initialize", AsyncMock())
    monkeypatch.setattr(memory_service, "initialize", AsyncMock())
    with TestClient(main.app) as client:
        assert client.get("/live").status_code == 200
        assert client.get("/health").status_code == 200
        assert client.get(f"{API}/apps/published", headers=user_headers).status_code == 200
        assert client.get(f"{API}/workflows", headers=user_headers).status_code == 503
        response = client.post(
            f"{API}/apps",
            headers=user_headers,
            json={
                "name": "workflow-unavailable",
                "system_prompt": "Test",
                "engine": "workflow",
                "workflow_id": "test",
            },
        )
        assert response.status_code == 503


def _send_agent_turn(client: TestClient, headers: dict[str, str], message: str) -> list[dict[str, Any]]:
    response = client.post(
        f"{API}/chat/stream",
        headers=headers,
        json={
            "messages": [{"role": "user", "content": message}],
        },
    )
    assert response.status_code == 200, response.text
    assert response.headers["content-type"].startswith("text/event-stream")
    frames = [
        json.loads(line.removeprefix("data: ")) for line in response.text.splitlines() if line.startswith("data: ")
    ]
    assert all("task_id" not in frame for frame in frames)
    assert [frame["type"] for frame in frames].count("done") == 1
    assert frames[-1]["type"] == "done"
    assert frames[-1]["status"] == "success"
    return frames


def test_agent_approval_survives_workflow_and_valkey_outage(
    db_engine: Any,
    user_headers: dict[str, str],
    scripted_model: Any,
    memory_checkpointer: Any,
    fake_mcp: dict[str, list[Any]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Approval resumes the ordinary Agent and executes its tool once without either service."""
    main = importlib.import_module("app.main")
    tool_calls: list[str] = []

    @tool
    async def search_inventory() -> str:
        """Look up inventory for the test."""
        tool_calls.append("search_inventory")
        return "item found"

    def fail_workflow(registry: Any, stop_requested: Any) -> None:
        raise ConnectionError("workflow DB offline")

    monkeypatch.setattr(main, "initialize_host_workflows", fail_workflow)
    monkeypatch.setattr(task_buffer, "cache_service", ValkeyCacheService())
    monkeypatch.setattr(cache_service, "initialize", AsyncMock(side_effect=ConnectionError("Valkey offline")))
    monkeypatch.setattr(memory_service, "initialize", AsyncMock())
    fake_mcp["inventory"] = [search_inventory]
    tool_name = "inventory__search_inventory"
    scripted_model.responses = [
        AIMessage(content="", tool_calls=[{"name": tool_name, "args": {}, "id": "test", "type": "tool_call"}]),
        AIMessage(content="approved-final"),
    ]
    with TestClient(main.app) as client:
        server = client.post(
            f"{API}/mcp-servers",
            headers=user_headers,
            json={
                "name": "inventory",
                "transport": "http",
                "url": "https://mcp.example.com/sse",
            },
        )
        assert server.status_code == 201, server.text
        created = client.post(
            f"{API}/apps",
            headers=user_headers,
            json={
                "name": "isolation-agent",
                "system_prompt": "Use the inventory tool after approval.",
                "allowed_tools": [tool_name],
                "interrupt_on": {tool_name: True},
            },
        )
        app_id = unwrap(created, expected_code=201)["id"]
        published = client.post(f"{API}/apps/{app_id}/publish", headers=user_headers)
        assert published.status_code == 200, published.text
        session = client.post(
            f"{API}/sessions",
            headers=user_headers,
            json={
                "agent_app_id": app_id,
                "name": "Isolation chat",
            },
        )
        headers = {**user_headers, "X-Session-Id": unwrap(session, expected_code=201)["session_id"]}
        paused = _send_agent_turn(client, headers, "Find the item")
        interrupts = [frame["action_requests"] for frame in paused if frame["type"] == "interrupt"]
        assert len(interrupts) == 1 and interrupts[0][0]["tool"] == tool_name
        assert paused[-1]["interrupted"] is True
        assert scripted_model.n == 1 and not tool_calls

        resumed = _send_agent_turn(client, headers, '{"decisions": [{"type": "approve"}]}')
        assert resumed[-1]["interrupted"] is False
        assert "".join(frame["content"] for frame in resumed if frame["type"] == "message") == "approved-final"
        assert scripted_model.n == 2 and tool_calls == ["search_inventory"]
