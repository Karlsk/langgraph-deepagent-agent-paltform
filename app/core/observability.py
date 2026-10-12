"""Observability module for the application."""

import asyncio

from langfuse import Langfuse
from langfuse.langchain import CallbackHandler

from app.core.config import settings
from app.core.logging import logger
from app.core.workflow_tracing import WorkflowCallbackHandler, _mask_workflow_observation


def langfuse_init() -> None:
    """Initialize Langfuse."""
    if not settings.LANGFUSE_TRACING_ENABLED:
        logger.debug("langfuse_tracing_disabled")
        return

    Langfuse(
        timeout=settings.LANGFUSE_AUTH_TIMEOUT,
        tracing_enabled=settings.LANGFUSE_TRACING_ENABLED,
        public_key=settings.LANGFUSE_PUBLIC_KEY,
        secret_key=settings.LANGFUSE_SECRET_KEY,
        host=settings.LANGFUSE_HOST,
        environment=settings.ENVIRONMENT.value,
        debug=settings.DEBUG,
        mask=_mask_workflow_observation,
    )


_auth_checks: set[asyncio.Task[bool]] = set()


async def warmup_langfuse() -> None:
    """Probe credentials off-loop with an SDK-level network timeout."""
    if not settings.LANGFUSE_TRACING_ENABLED:
        return
    client = Langfuse(
        public_key=settings.LANGFUSE_PUBLIC_KEY,
        secret_key=settings.LANGFUSE_SECRET_KEY,
        host=settings.LANGFUSE_HOST,
        tracing_enabled=settings.LANGFUSE_TRACING_ENABLED,
        timeout=settings.LANGFUSE_AUTH_TIMEOUT,
        environment=settings.ENVIRONMENT.value,
        mask=_mask_workflow_observation,
    )
    task = asyncio.create_task(asyncio.to_thread(client.auth_check), name="langfuse-auth-check")
    _auth_checks.add(task)

    def finished(probe: asyncio.Task[bool]) -> None:
        _auth_checks.discard(probe)
        if not probe.cancelled():
            probe.exception()

    task.add_done_callback(finished)
    if not await asyncio.shield(task):
        raise RuntimeError("langfuse authentication failed")


async def shutdown_langfuse_warmup() -> None:
    """Join SDK-timeout-bounded threads after their lifespan waiters stop."""
    await asyncio.gather(*list(_auth_checks), return_exceptions=True)


def get_langfuse_callback_handler() -> CallbackHandler:
    """Create a Langfuse CallbackHandler for tracking LLM interactions.

    Returns:
        CallbackHandler: Configured Langfuse callback handler.
    """
    # Configure resources before a callback can implicitly create an unmasked client.
    Langfuse(
        timeout=settings.LANGFUSE_AUTH_TIMEOUT,
        tracing_enabled=settings.LANGFUSE_TRACING_ENABLED,
        public_key=settings.LANGFUSE_PUBLIC_KEY,
        secret_key=settings.LANGFUSE_SECRET_KEY,
        host=settings.LANGFUSE_HOST,
        environment=settings.ENVIRONMENT.value,
        mask=_mask_workflow_observation,
    )
    return WorkflowCallbackHandler(public_key=settings.LANGFUSE_PUBLIC_KEY)


langfuse_callback_handler = get_langfuse_callback_handler()
