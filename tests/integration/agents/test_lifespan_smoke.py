"""Lifespan smoke: optional warmups never block required DB initialization.

Required default-app and workspace initialization uses an in-memory database.
External cache, memory, Langfuse and MCP IO is faked; workflow definitions
are loaded from DB without compiling published apps. Shutdown joins owners.
"""

import asyncio
import importlib
import sys
from typing import Any
from unittest.mock import AsyncMock

import pytest
from fastapi.testclient import TestClient
from sqlmodel import Session as DBSession
from sqlmodel import col, select

from app.core import mcp_client
from app.core.cache import cache_service
from app.core.config import settings
from app.models.agent_assets import AgentApp, McpServerConfig
from app.services.agents import runtime as runtime_module
from app.services.memory import memory_service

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


def test_required_workflow_db_failure_aborts_startup(db_engine: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Moving optional probes must not weaken authoritative DB loading."""
    main = importlib.import_module("app.main")

    def fail(registry: Any) -> None:
        raise ConnectionError("workflow DB offline")

    monkeypatch.setattr(main, "initialize_host_workflows", fail)
    monkeypatch.setattr(cache_service, "initialize", AsyncMock())
    monkeypatch.setattr(memory_service, "initialize", AsyncMock())
    with pytest.raises(ConnectionError, match="workflow DB offline"), TestClient(main.app):
        pass
