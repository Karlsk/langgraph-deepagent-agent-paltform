"""Lifespan-owned, independently bounded optional-service warmups."""

import asyncio
import time
from collections.abc import Awaitable, Callable

from app.core.logging import logger


class WarmupTasks:
    """Keep strong references and stop warmups before closing their resources."""

    def __init__(self) -> None:
        """Create a lifespan-local task owner."""
        self.tasks: list[asyncio.Task[None]] = []

    def start(self, component: str, operation: Callable[[], Awaitable[None]], timeout: float) -> None:
        """Schedule without awaiting a service or cancelling sibling services."""
        self.tasks.append(asyncio.create_task(self._run(component, operation, timeout), name=f"warmup-{component}"))

    async def _run(self, component: str, operation: Callable[[], Awaitable[None]], timeout: float) -> None:
        started = time.monotonic()
        outcome = "success"
        try:
            async with asyncio.timeout(timeout):
                await operation()
        except TimeoutError:
            outcome = "timeout"
            logger.warning("service_warmup_timeout", component=component, timeout_seconds=timeout)
        except asyncio.CancelledError:
            outcome = "cancelled"
            raise
        except Exception:  # noqa: BLE001 — optional service failure must remain isolated
            outcome = "degraded"
            logger.exception("service_warmup_failed", component=component)
        finally:
            logger.info(
                "service_warmup_finished",
                component=component,
                outcome=outcome,
                duration_ms=round((time.monotonic() - started) * 1000),
            )

    async def close(self) -> None:
        """Cancel and join owned waiters; service owners clean up shielded workers."""
        for task in self.tasks:
            task.cancel()
        await asyncio.gather(*self.tasks, return_exceptions=True)
