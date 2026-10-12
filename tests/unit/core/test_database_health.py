"""Database health checks own their session in a worker thread."""

import asyncio
import threading
from types import SimpleNamespace

import pytest

from app.core.langgraph import pool as checkpoint_pool
from app.services import database as database_module
from app.services.database import DatabaseService

pytestmark = pytest.mark.unit


def test_health_check_leaves_loop_responsive(monkeypatch: pytest.MonkeyPatch) -> None:
    """A slow synchronous DB probe must not stall other requests."""
    entered = threading.Event()
    release = threading.Event()

    class Session:
        def __init__(self, engine):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def exec(self, query):
            entered.set()
            assert release.wait(2)
            return SimpleNamespace(first=lambda: 1)

    monkeypatch.setattr(database_module, "Session", Session)

    async def scenario() -> None:
        service = DatabaseService()
        service.engine = SimpleNamespace(dialect=SimpleNamespace(name="sqlite"))
        health = asyncio.create_task(service.health_check())
        try:
            await asyncio.wait_for(asyncio.to_thread(entered.wait, 1), 1.5)
        finally:
            release.set()
        assert await health is True

    asyncio.run(scenario())


def test_shutdown_lookup_does_not_create_checkpoint_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    """An unused checkpoint backend must remain unused at shutdown."""

    def forbidden(*args, **kwargs):
        raise AssertionError("shutdown opened a new checkpoint pool")

    monkeypatch.setattr(checkpoint_pool, "_shared_connection_pool", None)
    monkeypatch.setattr(checkpoint_pool, "AsyncConnectionPool", forbidden)
    assert asyncio.run(checkpoint_pool.get_shared_connection_pool(initialize=False)) is None
