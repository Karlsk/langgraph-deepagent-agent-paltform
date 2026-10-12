"""Background warmups never gate startup and own their cancellation."""

import asyncio

import pytest

from app.core.startup import WarmupTasks

pytestmark = pytest.mark.unit


def test_warmups_run_independently_and_shutdown_cancels_pending() -> None:
    """A stuck service cannot prevent another service from warming."""

    async def scenario() -> None:
        stuck_started = asyncio.Event()
        healthy = asyncio.Event()
        stopped = asyncio.Event()

        async def stuck() -> None:
            stuck_started.set()
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()

        async def fast() -> None:
            healthy.set()

        warmups = WarmupTasks()
        warmups.start("stuck", stuck, 10)
        warmups.start("healthy", fast, 10)
        await asyncio.wait_for(healthy.wait(), 1)
        assert stuck_started.is_set()
        await warmups.close()
        assert stopped.is_set()
        assert all(task.done() for task in warmups.tasks)

    asyncio.run(scenario())


def test_warmup_timeout_does_not_fail_other_tasks() -> None:
    """Timeout is degradation, not a sibling-task cancellation."""

    async def scenario() -> None:
        stopped = asyncio.Event()

        async def stuck() -> None:
            try:
                await asyncio.Event().wait()
            finally:
                stopped.set()

        warmups = WarmupTasks()
        warmups.start("stuck", stuck, 0.01)
        await asyncio.wait_for(stopped.wait(), 1)
        await warmups.close()
        assert all(task.done() for task in warmups.tasks)

    asyncio.run(scenario())
