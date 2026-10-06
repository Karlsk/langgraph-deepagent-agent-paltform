"""Local fallback exclusion follows saver identity and releases cancelled waiters."""

import asyncio
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest
from langgraph.checkpoint.memory import MemorySaver
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver

from app.services.agents import turn_guard
from app.services.agents.turn_guard import workflow_turn

pytestmark = [pytest.mark.unit, pytest.mark.anyio]


@pytest.fixture
def anyio_backend() -> str:
    """The runtime uses asyncio tasks."""
    return "asyncio"


async def test_memory_same_thread_waits_other_thread_runs_and_cancelled_waiter_releases() -> None:
    """A cancelled waiter cannot hold the lock or block an unrelated session."""
    saver = MemorySaver()
    entered = asyncio.Event()

    async def same_thread() -> None:
        async with workflow_turn(saver, "same", fallback_identity=saver):
            entered.set()

    async with workflow_turn(saver, "same", fallback_identity=saver):
        waiter = asyncio.create_task(same_thread())
        async with workflow_turn(saver, "other", fallback_identity=saver):
            await asyncio.sleep(0)
            assert not entered.is_set()
        waiter.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiter
    await asyncio.wait_for(same_thread(), 1)
    assert entered.is_set()


@pytest.mark.parametrize("stage", ["execute", "fetchone"])
@pytest.mark.parametrize("failure", [asyncio.CancelledError, RuntimeError])
async def test_cancelled_ambiguous_lock_acquisition_discards_connection(monkeypatch, stage, failure) -> None:
    """Cancellation after server acquisition must never return a locked pool slot."""
    connection = AsyncMock()
    if stage == "execute":
        connection.execute.side_effect = failure
    else:
        connection.execute.return_value.fetchone.side_effect = failure
    released = []

    @asynccontextmanager
    async def leased_connection(saver):
        try:
            yield connection
        finally:
            released.append(connection.close.await_count)

    monkeypatch.setattr(turn_guard, "_connection", leased_connection)
    saver = AsyncPostgresSaver(connection)
    with pytest.raises(failure):
        async with workflow_turn(saver, "cancel-acquisition", fallback_identity=saver):
            pytest.fail("uncertain acquisition must not enter business execution")
    assert released == [1], "close uncertain owner before returning its pool lease"
