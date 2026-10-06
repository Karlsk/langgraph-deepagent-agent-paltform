"""Private workflow-turn exclusion tied to the actual checkpoint writer."""

import asyncio
import hashlib
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from weakref import WeakValueDictionary

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg import AsyncConnection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import AsyncConnectionPool
from tenacity import AsyncRetrying, retry_if_exception_type, wait_random_exponential

# Non-PostgreSQL savers are process-local. Weak values retain neither idle
# sessions nor event loops; active owners/waiters keep the lock alive.
_local_locks: WeakValueDictionary[tuple[int, str], asyncio.Lock] = WeakValueDictionary()


class _TurnBusy(Exception):
    """Retry only lock contention, never a business/checkpoint failure."""


@asynccontextmanager
async def _connection(saver: AsyncPostgresSaver) -> AsyncIterator[AsyncConnection[DictRow]]:
    if isinstance(saver.conn, AsyncConnectionPool):
        async with saver.conn.connection() as connection:
            yield connection
        return
    # A session advisory lock is reentrant on one connection. Never reuse the
    # caller's single connection for two independent turn owners.
    async with await AsyncConnection[DictRow].connect(
        saver.conn.info.dsn,
        password=saver.conn.info.password,
        autocommit=True,
        prepare_threshold=0,
        row_factory=dict_row,
    ) as connection:
        yield connection


@asynccontextmanager
async def workflow_turn(
    saver: BaseCheckpointSaver | None, session_id: str, *, fallback_identity: object
) -> AsyncIterator[BaseCheckpointSaver | None]:
    """Hold exclusion from initial state read through final awaited projection.

    PostgreSQL lock and saver use the SAME leased connection. Connection loss
    releases the server lock but permanently fences this turn's checkpoint
    writer: it can never borrow a replacement connection to overwrite a newer
    turn. Busy waiters release pool slots before exponential backoff.
    """
    if not isinstance(saver, AsyncPostgresSaver):
        key = (id(saver if saver is not None else fallback_identity), session_id)
        lock = _local_locks.setdefault(key, asyncio.Lock())
        async with lock:
            yield saver
        return
    lock_key = int.from_bytes(hashlib.sha256(f"workflow-chat-turn:{session_id}".encode()).digest()[:8], signed=True)
    async for attempt in AsyncRetrying(
        retry=retry_if_exception_type(_TurnBusy), wait=wait_random_exponential(multiplier=0.01, max=0.2), reraise=True
    ):
        with attempt:
            async with _connection(saver) as connection:
                try:
                    cursor = await connection.execute("SELECT pg_try_advisory_lock(%s) AS acquired", (lock_key,))
                    row = await cursor.fetchone()
                except BaseException:
                    # The server may have acquired ownership before delivery of
                    # the result was cancelled/lost. Discard the uncertain lease.
                    await connection.close()
                    raise
                if row is None or not row["acquired"]:
                    raise _TurnBusy
                try:
                    yield AsyncPostgresSaver(connection, serde=saver.serde)
                finally:
                    # Never return a possibly still-locked connection to a pool.
                    try:
                        await connection.execute("SELECT pg_advisory_unlock(%s)", (lock_key,))
                    except BaseException:
                        await connection.close()
                        raise
                return
