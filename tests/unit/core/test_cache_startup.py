"""Valkey warmup is bounded and retains a reconnectable, owned client."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from app.core import cache as cache_module
from app.core.cache import ValkeyCacheService

pytestmark = pytest.mark.unit


def test_failed_ping_can_recover_without_leaking_client(monkeypatch: pytest.MonkeyPatch) -> None:
    """An unavailable server must recover on the same handle and close cleanly."""
    client = AsyncMock()
    client.ping.side_effect = [ConnectionError("offline"), True]
    options = {}

    def redis(**kwargs):
        options.update(kwargs)
        return client

    monkeypatch.setattr(cache_module, "Redis", redis)

    async def scenario() -> None:
        cache = ValkeyCacheService()
        with pytest.raises(ConnectionError):
            await cache.initialize()
        await cache.initialize()
        assert cache._client is client
        assert options["socket_connect_timeout"] == 2
        assert options["socket_timeout"] == 2
        await cache.close()
        assert cache._client is None
        client.aclose.assert_awaited_once()

    asyncio.run(scenario())
