"""Cache service with optional Redis/Valkey backend.

If VALKEY_HOST is configured, uses Redis client to connect to Valkey for distributed caching.
Otherwise, falls back to a simple in-memory TTL cache.
"""

import asyncio
import hashlib
import time
from typing import (
    TYPE_CHECKING,
    Awaitable,
    Optional,
    cast,
)

from app.core.config import settings
from app.core.logging import logger

# Try to import redis — it's an optional dependency
if TYPE_CHECKING:
    from redis.asyncio import Redis  # pyright: ignore[reportMissingImports]

    REDIS_AVAILABLE = True
else:
    try:
        from redis.asyncio import Redis

        REDIS_AVAILABLE = True
    except ImportError:
        logger.debug("redis_not_available")
        Redis = None
        REDIS_AVAILABLE = False


class InMemoryCacheService:
    """Simple in-memory TTL cache fallback when Valkey is not available."""

    def __init__(self, default_ttl: int = 60):
        """Initialize in-memory cache.

        Args:
            default_ttl: Default time-to-live in seconds for cache entries.
        """
        self._cache: dict[str, tuple[float, str]] = {}
        self._lists: dict[str, list[str]] = {}
        self._hashes: dict[str, dict[str, str]] = {}
        self._key_expiry: dict[str, float] = {}
        self._default_ttl = default_ttl
        self._stream_lock = asyncio.Lock()

    def _is_expired(self, key: str) -> bool:
        expires_at = self._key_expiry.get(key)
        if expires_at is None:
            return False
        if time.monotonic() > expires_at:
            self._cache.pop(key, None)
            self._lists.pop(key, None)
            self._hashes.pop(key, None)
            self._key_expiry.pop(key, None)
            return True
        return False

    async def _stream_transaction(
        self,
        task_key: str,
        events_key: str,
        *,
        operation: str,
        metadata: dict[str, str] | None = None,
        event: str | None = None,
        expected_seq: int | None = None,
        ttl: int = 3600,
    ) -> tuple[dict[str, str], list[str]]:
        """Explicit development stand-in for the strict Valkey transaction."""
        async with self._stream_lock:
            self._is_expired(task_key)
            self._is_expired(events_key)
            current = dict(self._hashes.get(task_key, {}))
            if operation == "read_metadata":
                _validate_stream_transaction(operation, current, 0, None)
                return current, []
            events = list(self._lists.get(events_key, []))
            _validate_stream_transaction(operation, current, len(events), expected_seq)
            if operation == "read":
                return current, events
            if operation == "init":
                self._hashes[task_key] = dict(metadata or {})
                self._lists[events_key] = [event] if event is not None else []
            else:
                self._hashes[task_key].update(metadata or {})
                if event is not None:
                    self._lists[events_key].append(event)
            expires = time.monotonic() + ttl
            self._key_expiry.update({task_key: expires, events_key: expires})
            return current, events

    async def initialize(self) -> None:
        """No-op for in-memory cache."""
        logger.info("cache_initialized", backend="in_memory", ttl=self._default_ttl)

    async def get(self, key: str) -> Optional[str]:
        """Get a value from cache.

        Args:
            key: The cache key.

        Returns:
            The cached value, or None if not found or expired.
        """
        if self._is_expired(key):
            return None
        entry = self._cache.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if time.monotonic() > expires_at:
            del self._cache[key]
            return None
        return value

    async def set(self, key: str, value: str, ttl: Optional[int] = None) -> None:
        """Set a value in cache with TTL.

        Args:
            key: The cache key.
            value: The value to cache.
            ttl: Time-to-live in seconds. Uses default if not specified.
        """
        expires_at = time.monotonic() + (ttl or self._default_ttl)
        self._cache[key] = (expires_at, value)

    async def delete(self, key: str) -> None:
        """Delete a value from cache.

        Args:
            key: The cache key.
        """
        self._cache.pop(key, None)
        self._lists.pop(key, None)
        self._hashes.pop(key, None)
        self._key_expiry.pop(key, None)

    async def rpush(self, key: str, value: str) -> None:
        """Append a value to a list."""
        self._is_expired(key)
        self._lists.setdefault(key, []).append(value)

    async def lrange(self, key: str, start: int, end: int) -> list[str]:
        """Get a range of elements from a list."""
        if self._is_expired(key):
            return []
        lst = self._lists.get(key, [])
        return lst[start : end + 1 if end >= 0 else None]

    async def hset(self, key: str, mapping: dict[str, str]) -> None:
        """Set hash fields."""
        self._is_expired(key)
        h = self._hashes.setdefault(key, {})
        h.update(mapping)

    async def hgetall(self, key: str) -> dict[str, str]:
        """Get all fields and values in a hash."""
        if self._is_expired(key):
            return {}
        return dict(self._hashes.get(key, {}))

    async def expire(self, key: str, ttl: int) -> None:
        """Set a TTL on a key."""
        self._key_expiry[key] = time.monotonic() + ttl

    async def close(self) -> None:
        """Clear the in-memory cache."""
        self._cache.clear()
        self._lists.clear()
        self._hashes.clear()
        self._key_expiry.clear()


class ValkeyCacheService:
    """Redis/Valkey cache backend for distributed caching."""

    def __init__(self, default_ttl: int = 60):
        """Initialize cache service with Redis client.

        Args:
            default_ttl: Default time-to-live in seconds for cache entries.
        """
        self._client: Optional[Redis] = None
        self._default_ttl = default_ttl

    async def _stream_transaction(
        self,
        task_key: str,
        events_key: str,
        *,
        operation: str,
        metadata: dict[str, str] | None = None,
        event: str | None = None,
        expected_seq: int | None = None,
        ttl: int = 3600,
    ) -> tuple[dict[str, str], list[str]]:
        """Strict WATCH/MULTI boundary; no retries or swallowed acknowledgments.

        Guard both keys against expiry, competing producers and prefix loss.
        An EXEC timeout is intentionally propagated even if it committed.
        """
        if self._client is None:
            raise RuntimeError("stream cache is not initialized")
        async with self._client.pipeline(transaction=True) as pipe:
            if operation == "read_metadata":
                pipe.hgetall(task_key)
                (current,) = await pipe.execute()
                _validate_stream_transaction(operation, current, 0, None)
                return current, []
            if operation == "read":
                pipe.hgetall(task_key)
                pipe.lrange(events_key, 0, -1)
                current, events = await pipe.execute()
                _validate_stream_transaction(operation, current, len(events), expected_seq)
                return current, events
            await pipe.watch(task_key, events_key)
            current = await cast(Awaitable[dict[str, str]], pipe.hgetall(task_key))
            event_count = await cast(Awaitable[int], pipe.llen(events_key))
            _validate_stream_transaction(operation, current, event_count, expected_seq)
            pipe.multi()
            if metadata:
                pipe.hset(task_key, mapping=metadata)
            if event is not None:
                pipe.rpush(events_key, event)
            pipe.expire(task_key, ttl)
            pipe.expire(events_key, ttl)
            await pipe.execute()
            return current, []

    def prepare(self) -> None:
        """Build the reconnectable handle without performing network IO."""
        if self._client is None:
            self._client = Redis(
                host=settings.VALKEY_HOST,
                port=settings.VALKEY_PORT,
                db=settings.VALKEY_DB,
                password=settings.VALKEY_PASSWORD or None,
                max_connections=settings.VALKEY_MAX_CONNECTIONS,
                socket_connect_timeout=settings.VALKEY_CONNECT_TIMEOUT,
                socket_timeout=settings.VALKEY_SOCKET_TIMEOUT,
                decode_responses=True,
            )

    async def initialize(self) -> None:
        """Probe the owned client; failed probes leave it able to reconnect."""
        self.prepare()
        client = self._client
        if client is None:
            raise RuntimeError("cache client is unavailable")
        await client.ping()
        logger.info(
            "cache_initialized",
            backend="redis",
            host=settings.VALKEY_HOST,
            port=settings.VALKEY_PORT,
            ttl=self._default_ttl,
        )

    async def get(self, key: str) -> Optional[str]:
        """Get a value from Valkey.

        Args:
            key: The cache key.

        Returns:
            The cached value, or None if not found.
        """
        if not self._client:
            return None
        try:
            return await self._client.get(key)
        except Exception as e:
            logger.warning("cache_get_failed", key=key, error=str(e))
            return None

    async def set(self, key: str, value: str, ttl: Optional[int] = None) -> None:
        """Set a value in Valkey with TTL.

        Args:
            key: The cache key.
            value: The value to cache.
            ttl: Time-to-live in seconds. Uses default if not specified.
        """
        if not self._client:
            return
        try:
            await self._client.set(key, value, ex=(ttl or self._default_ttl))
        except Exception as e:
            logger.warning("cache_set_failed", key=key, error=str(e))

    async def delete(self, key: str) -> None:
        """Delete a value from Valkey.

        Args:
            key: The cache key.
        """
        if not self._client:
            return
        try:
            await self._client.delete(key)
        except Exception as e:
            logger.warning("cache_delete_failed", key=key, error=str(e))

    async def rpush(self, key: str, value: str) -> None:
        """Append a value to a list in Valkey."""
        if not self._client:
            return
        try:
            await self._client.rpush(key, value)
        except Exception as e:
            logger.warning("cache_rpush_failed", key=key, error=str(e))

    async def lrange(self, key: str, start: int, end: int) -> list[str]:
        """Get a range of elements from a list in Valkey."""
        if not self._client:
            return []
        try:
            return await self._client.lrange(key, start, end)
        except Exception as e:
            logger.warning("cache_lrange_failed", key=key, error=str(e))
            return []

    async def hset(self, key: str, mapping: dict[str, str]) -> None:
        """Set hash fields in Valkey."""
        if not self._client:
            return
        try:
            await self._client.hset(key, mapping=mapping)
        except Exception as e:
            logger.warning("cache_hset_failed", key=key, error=str(e))

    async def hgetall(self, key: str) -> dict[str, str]:
        """Get all fields and values in a hash from Valkey."""
        if not self._client:
            return {}
        try:
            return await self._client.hgetall(key)
        except Exception as e:
            logger.warning("cache_hgetall_failed", key=key, error=str(e))
            return {}

    async def expire(self, key: str, ttl: int) -> None:
        """Set a TTL on a key in Valkey."""
        if not self._client:
            return
        try:
            await self._client.expire(key, ttl)
        except Exception as e:
            logger.warning("cache_expire_failed", key=key, error=str(e))

    async def close(self) -> None:
        """Close the Valkey connection."""
        if self._client:
            await self._client.aclose()
            self._client = None
            logger.info("cache_connection_closed")


def _validate_stream_transaction(
    operation: str,
    metadata: dict[str, str],
    event_count: int,
    expected_seq: int | None,
) -> None:
    """Reject expired tasks, duplicate starts, and noncontiguous completion."""
    if operation == "init":
        if metadata or event_count:
            raise RuntimeError("stream task already exists")
        return
    if not metadata:
        raise LookupError("stream task is missing or expired")
    if operation in {"append", "finish"}:
        if metadata.get("replay_state") != "pending" or event_count != expected_seq:
            raise RuntimeError("stream prefix is not confirmed")


def _create_cache_service() -> InMemoryCacheService | ValkeyCacheService:
    """Create the appropriate cache service based on configuration.

    Returns:
        A cache service instance (Redis if configured, otherwise in-memory).
    """
    ttl = settings.CACHE_TTL_SECONDS

    if settings.VALKEY_HOST and REDIS_AVAILABLE:
        return ValkeyCacheService(default_ttl=ttl)

    if settings.VALKEY_HOST and not REDIS_AVAILABLE:
        logger.warning(
            "redis_client_not_installed",
            hint="install with: uv add redis --optional cache",
        )

    return InMemoryCacheService(default_ttl=ttl)


def cache_key(prefix: str, *parts: str) -> str:
    """Build a cache key with a prefix and hashed parts.

    Args:
        prefix: The cache key prefix (e.g., "memory").
        *parts: Additional parts to include in the key.

    Returns:
        A deterministic cache key string.
    """
    raw = ":".join(parts)
    hashed = hashlib.sha256(raw.encode()).hexdigest()[:16]
    return f"{prefix}:{hashed}"


# Global cache service singleton — initialized lazily in lifespan
cache_service = _create_cache_service()
