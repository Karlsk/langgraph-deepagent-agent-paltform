"""Long-term memory service using mem0 and pgvector with optional cache layer."""

import asyncio
from typing import Any

from mem0 import AsyncMemory
from psycopg.conninfo import make_conninfo
from psycopg_pool import ConnectionPool

from app.core.cache import (
    cache_key,
    cache_service,
)
from app.core.config import settings
from app.core.logging import logger


class _MemoryPool(ConnectionPool):
    """One owned pool shared by mem0's main and telemetry vector stores."""

    def __deepcopy__(self, memo: dict[int, Any]) -> "_MemoryPool":
        # mem0 deep-copies vector config for its telemetry collection.
        # A connection pool is a resource, not configuration to duplicate.
        return self


class MemoryService:
    """Service for managing long-term memory using mem0 and pgvector."""

    def __init__(self) -> None:
        """Initialize the memory service."""
        self._memory: AsyncMemory | None = None
        self._initialization: asyncio.Task[AsyncMemory] | None = None
        self._pool: _MemoryPool | None = None
        self._closed = False

    def prepare(self) -> None:
        """Begin a new application lifecycle without opening a connection."""
        self._closed = False

    async def _get_memory(self) -> AsyncMemory:
        if self._closed:
            raise RuntimeError("memory service is closed")
        if self._memory is not None:
            return self._memory
        task = self._initialization
        if task is None or task.done():
            task = asyncio.create_task(self._initialize_memory(), name="memory-initialize")
            self._initialization = task
            # A timed-out waiter does not own the constructor; consume late errors.
            task.add_done_callback(self._consume_initialization)
        async with asyncio.timeout(settings.STARTUP_WARMUP_TIMEOUT):
            return await asyncio.shield(task)

    @staticmethod
    def _consume_initialization(task: asyncio.Task[AsyncMemory]) -> None:
        if not task.cancelled():
            task.exception()

    def _build_memory(self) -> tuple[AsyncMemory, _MemoryPool]:
        """Run mem0's synchronous constructor outside the event loop."""
        pool = _MemoryPool(
            conninfo=make_conninfo(
                dbname=settings.POSTGRES_DB,
                user=settings.POSTGRES_USER,
                password=settings.POSTGRES_PASSWORD,
                host=settings.POSTGRES_HOST,
                port=settings.POSTGRES_PORT,
                connect_timeout=settings.POSTGRES_CONNECT_TIMEOUT,
                options=f"-c statement_timeout={max(1, int(settings.MEMORY_QUERY_TIMEOUT * 1000))}",
            ),
            min_size=0,
            max_size=5,
            timeout=settings.MEMORY_POOL_TIMEOUT,
            reconnect_timeout=settings.MEMORY_POOL_TIMEOUT,
            open=True,
        )
        config_dict = {
            "vector_store": {
                "provider": "pgvector",
                "config": {
                    "collection_name": settings.LONG_TERM_MEMORY_COLLECTION_NAME,
                    "dbname": settings.POSTGRES_DB,
                    "user": settings.POSTGRES_USER,
                    "password": settings.POSTGRES_PASSWORD,
                    "host": settings.POSTGRES_HOST,
                    "port": settings.POSTGRES_PORT,
                    "connection_pool": pool,
                },
            },
            "llm": {
                "provider": "openai",
                "config": {"model": settings.LONG_TERM_MEMORY_MODEL},
            },
            "embedder": {
                "provider": "openai",
                "config": {
                    "model": settings.LONG_TERM_MEMORY_EMBEDDER_MODEL,
                    # Empty strings normalize to None so mem0 falls back
                    # to OPENAI_BASE_URL / OPENAI_API_KEY.
                    "openai_base_url": settings.LONG_TERM_MEMORY_EMBEDDER_BASE_URL or None,
                    "api_key": settings.LONG_TERM_MEMORY_EMBEDDER_API_KEY or None,
                    "embedding_dims": settings.LONG_TERM_MEMORY_EMBEDDER_DIMS,
                },
            },
        }
        try:
            memory = asyncio.run(AsyncMemory.from_config(config_dict=config_dict))
            return memory, pool
        except BaseException:
            pool.close()
            raise

    async def _initialize_memory(self) -> AsyncMemory:
        memory, pool = await asyncio.to_thread(self._build_memory)
        if self._closed:
            await asyncio.to_thread(self._close_resources, memory, pool)
            raise RuntimeError("memory service closed during initialization")
        self._memory, self._pool = memory, pool
        return memory

    @staticmethod
    def _close_resources(memory: AsyncMemory, pool: _MemoryPool | None) -> None:
        try:
            db = getattr(memory, "db", None)
            connection = getattr(db, "connection", None)
            if connection is not None:
                connection.close()
        finally:
            if pool is not None:
                pool.close()

    async def close(self) -> None:
        """Join the bounded constructor and prevent publication of late results."""
        self._closed = True
        if self._initialization is not None:
            if not self._initialization.done():
                await asyncio.gather(self._initialization, return_exceptions=True)
            self._initialization = None
        memory, pool = self._memory, self._pool
        self._memory, self._pool = None, None
        if memory is not None:
            await asyncio.to_thread(self._close_resources, memory, pool)

    async def initialize(self) -> None:
        """Pre-warm the mem0 AsyncMemory instance and its pgvector connection pool.

        Call once at startup so the first search() or add() doesn't pay the
        ~130ms from_config + pgvector.list_cols() cold-init cost.
        """
        await self._get_memory()
        logger.info("memory_service_initialized")

    async def search(self, user_id: str | None, query: str) -> str:
        """Search relevant memories for a user.

        Checks cache first; on miss, queries mem0 and caches the result.

        Returns formatted memory string, or empty string on failure or when
        no user_id is supplied (anonymous sessions skip long-term memory
        rather than pooling under a shared partition).
        """
        if user_id is None:
            return ""
        try:
            # Check cache first
            key = cache_key("memory", str(user_id), query)
            cached = await cache_service.get(key)
            if cached is not None:
                logger.debug("memory_search_cache_hit", user_id=user_id)
                return cached

            memory = await self._get_memory()
            results = await memory.search(user_id=str(user_id), query=query)
            result = "\n".join([f"* {r['memory']}" for r in results["results"]])

            # Cache successful results
            if result:
                await cache_service.set(key, result)

            return result
        except Exception as e:
            logger.error("failed_to_get_relevant_memory", error=str(e), user_id=user_id, query=query)
            return ""

    async def add(self, user_id: str | None, messages: list[dict], metadata: dict | None = None) -> None:
        """Add messages to long-term memory for a user.

        No-op when ``user_id`` is ``None`` (see ``search`` for rationale).
        """
        if user_id is None:
            return
        try:
            memory = await self._get_memory()
            await memory.add(messages, user_id=str(user_id), metadata=metadata)
            logger.info("long_term_memory_updated_successfully", user_id=user_id)
        except Exception as e:
            logger.exception("failed_to_update_long_term_memory", user_id=user_id, error=str(e))


memory_service = MemoryService()
