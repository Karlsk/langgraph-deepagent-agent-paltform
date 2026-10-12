"""Configuring tracing must not perform a blocking credentials probe."""

import asyncio
import threading
from types import SimpleNamespace

import pytest

from app.core import observability
from app.core.config import settings

pytestmark = pytest.mark.unit


def test_langfuse_configuration_never_checks_auth(monkeypatch: pytest.MonkeyPatch) -> None:
    """Import-time client setup is independent of Langfuse availability."""

    def forbidden():
        raise AssertionError("startup performed a network probe")

    monkeypatch.setattr(settings, "LANGFUSE_TRACING_ENABLED", True)
    monkeypatch.setattr(observability, "Langfuse", lambda **kwargs: SimpleNamespace(auth_check=forbidden))
    observability.langfuse_init()


def test_langfuse_auth_probe_is_off_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    """The sync SDK probe must run outside the request loop."""
    thread = threading.get_ident()

    def auth():
        assert threading.get_ident() != thread
        return True

    monkeypatch.setattr(settings, "LANGFUSE_TRACING_ENABLED", True)
    monkeypatch.setattr(observability, "Langfuse", lambda **kwargs: SimpleNamespace(auth_check=auth))
    asyncio.run(observability.warmup_langfuse())


def test_shutdown_joins_probe_after_warmup_waiter_is_cancelled(monkeypatch: pytest.MonkeyPatch) -> None:
    """A timed-out background waiter must not orphan its HTTP thread."""
    entered = threading.Event()
    release = threading.Event()
    finished = threading.Event()

    def auth():
        entered.set()
        assert release.wait(2)
        finished.set()
        return True

    monkeypatch.setattr(settings, "LANGFUSE_TRACING_ENABLED", True)
    monkeypatch.setattr(observability, "Langfuse", lambda **kwargs: SimpleNamespace(auth_check=auth))

    async def scenario() -> None:
        waiter = asyncio.create_task(observability.warmup_langfuse())
        await asyncio.to_thread(entered.wait, 1)
        waiter.cancel()
        await asyncio.gather(waiter, return_exceptions=True)
        try:
            close = asyncio.create_task(observability.shutdown_langfuse_warmup())
            await asyncio.sleep(0)
            assert not close.done()
        finally:
            release.set()
        await close
        assert finished.is_set()

    asyncio.run(scenario())
