"""Memory cold initialization is singleflight and leaves the loop responsive."""

import asyncio
import threading
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from mem0.memory import main as mem0_main

from app.services import memory as memory_module
from app.services.memory import MemoryService

pytestmark = pytest.mark.unit


def test_synchronous_factory_does_not_block_loop_and_is_shared(monkeypatch: pytest.MonkeyPatch) -> None:
    """A blocking pgvector constructor runs off-loop exactly once."""
    entered = threading.Event()
    release = threading.Event()
    count = 0
    instance = object()

    async def factory(**kwargs):
        nonlocal count
        count += 1
        entered.set()
        assert release.wait(2)
        return instance

    monkeypatch.setattr(memory_module.AsyncMemory, "from_config", factory)

    async def scenario() -> None:
        service = MemoryService()
        first = asyncio.create_task(service._get_memory())
        second = asyncio.create_task(service._get_memory())
        try:
            await asyncio.wait_for(asyncio.to_thread(entered.wait, 1), 1.5)
            assert not release.is_set()
        finally:
            release.set()
        assert await first is instance
        assert await second is instance
        assert count == 1
        await service.close()

    asyncio.run(scenario())


def test_failed_initialization_can_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed constructor is not published or permanently cached."""
    instance = object()
    monkeypatch.setattr(
        memory_module.AsyncMemory, "from_config", AsyncMock(side_effect=[RuntimeError("offline"), instance])
    )

    async def scenario() -> None:
        service = MemoryService()
        with pytest.raises(RuntimeError, match="offline"):
            await service._get_memory()
        assert service._memory is None
        assert await service._get_memory() is instance
        await service.close()

    asyncio.run(scenario())


def test_cancelled_waiter_keeps_initialization_for_other_request(monkeypatch: pytest.MonkeyPatch) -> None:
    """A cancelled prewarm must not cause two pools on the first request."""
    entered = threading.Event()
    release = threading.Event()
    instance = object()
    count = 0

    async def factory(**kwargs):
        nonlocal count
        count += 1
        entered.set()
        assert release.wait(2)
        return instance

    monkeypatch.setattr(memory_module.AsyncMemory, "from_config", factory)

    async def scenario() -> None:
        service = MemoryService()
        warmup = asyncio.create_task(service.initialize())
        await asyncio.to_thread(entered.wait, 1)
        warmup.cancel()
        await asyncio.gather(warmup, return_exceptions=True)
        request = asyncio.create_task(service._get_memory())
        release.set()
        assert await request is instance
        assert count == 1
        await service.close()

    asyncio.run(scenario())


def test_close_during_initialization_discards_late_result(monkeypatch: pytest.MonkeyPatch) -> None:
    """Shutdown cannot publish an instance returned by a late thread."""
    entered = threading.Event()
    release = threading.Event()
    instance = object()

    async def factory(**kwargs):
        entered.set()
        assert release.wait(2)
        return instance

    monkeypatch.setattr(memory_module.AsyncMemory, "from_config", factory)

    async def scenario() -> None:
        service = MemoryService()
        waiter = asyncio.create_task(service._get_memory())
        await asyncio.to_thread(entered.wait, 1)
        closer = asyncio.create_task(service.close())
        await asyncio.sleep(0)
        release.set()
        with pytest.raises(RuntimeError, match="closed"):
            await waiter
        await closer
        assert service._memory is None
        assert service._pool is None
        assert service._initialization is None

    asyncio.run(scenario())


def test_real_mem0_constructor_reuses_pool_for_telemetry(monkeypatch: pytest.MonkeyPatch) -> None:
    """mem0's config copy must not duplicate a live psycopg pool."""
    stores = []
    closed = []

    def vector_store(provider, config):
        store = SimpleNamespace(collection_name=config.collection_name, connection_pool=config.connection_pool)
        stores.append(store)
        return store

    monkeypatch.setattr(mem0_main.VectorStoreFactory, "create", vector_store)
    monkeypatch.setattr(mem0_main.EmbedderFactory, "create", lambda *args: object())
    monkeypatch.setattr(mem0_main.LlmFactory, "create", lambda *args: object())
    monkeypatch.setattr(
        mem0_main,
        "SQLiteManager",
        lambda *args: SimpleNamespace(connection=SimpleNamespace(close=lambda: closed.append(True))),
    )
    monkeypatch.setattr(mem0_main, "capture_event", lambda *args: None)

    async def scenario() -> None:
        service = MemoryService()
        memory = await service._get_memory()
        assert len(stores) == 2
        assert stores[0].connection_pool is stores[1].connection_pool
        assert stores[0].collection_name != "mem0migrations"
        assert stores[1].collection_name == "mem0migrations"
        pool = memory.vector_store.connection_pool
        await service.close()
        assert pool.closed
        assert closed == [True]

    asyncio.run(scenario())
