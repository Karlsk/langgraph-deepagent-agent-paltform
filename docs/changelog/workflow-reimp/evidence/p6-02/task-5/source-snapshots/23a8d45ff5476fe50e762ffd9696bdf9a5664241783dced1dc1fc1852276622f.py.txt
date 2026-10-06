"""Execution lifetime survives transport cancellation until the real thread ends."""

import asyncio
import threading
import json
from typing import Any

import pytest

from fastapi.testclient import TestClient
from app.services.workflow import node_debug as debug
from app.workflow.nodes import python_node
from tests.unit.workflow.test_api_node_debug import client as client, prepare, execute_body, URL

pytestmark = pytest.mark.unit


@pytest.fixture()
def anyio_backend() -> str:
    """Verify anyio backend."""
    return "asyncio"


@pytest.mark.parametrize("failed", [False, True])
@pytest.mark.anyio
async def test_waiter_cancellation_keeps_real_worker_tracked(failed: bool) -> None:
    """Verify waiter cancellation keeps real worker tracked."""
    worker_type = getattr(debug, "NodeDebugWorkers", None)
    assert worker_type is not None, "independent execution lifecycle is missing"
    workers = worker_type()
    started, finish = threading.Event(), threading.Event()
    calls = []

    def action() -> Any:
        calls.append("started")
        started.set()
        assert finish.wait(5)
        if failed:
            raise RuntimeError("private failure")
        return "complete"

    task = workers.submit(action)
    waiter = asyncio.create_task(workers.wait(task))
    try:
        assert await asyncio.to_thread(started.wait, 5)
        waiter.cancel()
        with pytest.raises(asyncio.CancelledError):
            await waiter
        assert not task.done() and len(workers._active) == 1
        finish.set()
        if failed:
            with pytest.raises(RuntimeError):
                await workers.wait(task)
        else:
            assert await workers.wait(task) == "complete"
        await asyncio.sleep(0)
        assert calls == ["started"] and not workers._active
    finally:
        finish.set()
        await asyncio.gather(task, return_exceptions=True)


@pytest.mark.anyio
@pytest.mark.parametrize("failed", [False, True])
@pytest.mark.parametrize("cancel_request", [False, True])
async def test_asgi_disconnect_completes_once_and_releases(
    client: TestClient,  # noqa: F811 — pytest fixture imported from the HTTP harness
    monkeypatch: pytest.MonkeyPatch,
    failed: bool,
    cancel_request: bool,
) -> None:
    """Verify asgi disconnect completes once and releases."""
    body = json.dumps(execute_body(prepare(client))).encode()
    started, finish = threading.Event(), threading.Event()
    disconnected = asyncio.Event()
    calls: list[str] = []
    transport: list[str] = []

    def sandbox(*_a: Any, **_kw: Any) -> dict:
        calls.append("start")
        client.app.state.calls.append("sandbox")
        started.set()
        assert finish.wait(5)
        calls.append("finish")
        if failed:
            raise RuntimeError("business failure after disconnect")
        return {"value": "done"}

    monkeypatch.setattr(python_node, "run_sandboxed", sandbox)
    incoming: asyncio.Queue[dict] = asyncio.Queue()
    incoming.put_nowait({"type": "http.request", "body": body[:30], "more_body": True})
    incoming.put_nowait({"type": "http.request", "body": body[30:], "more_body": False})

    async def receive() -> dict:
        message = await incoming.get()
        transport.append(message["type"])
        return message

    async def send(message: dict) -> None:
        transport.append(message["type"])
        if disconnected.is_set():
            raise OSError("client connection closed")

    scope = {
        "type": "http",
        "asgi": {"version": "3.0", "spec_version": "2.4"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": URL,
        "raw_path": URL.encode(),
        "query_string": b"",
        "headers": [(b"content-type", b"application/json")],
        "client": ("127.0.0.1", 123),
        "server": ("test", 80),
    }
    request_task = asyncio.create_task(client.app(scope, receive, send))
    try:
        assert await asyncio.to_thread(started.wait, 5)
        workers = client.app.state.node_debug_workers
        assert len(workers._active) == 1 and calls == ["start"]
        incoming.put_nowait({"type": "http.disconnect"})
        disconnected.set()
        if cancel_request:
            request_task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await request_task
        assert len(workers._active) == 1 and calls == ["start"]
        finish.set()
        active = list(workers._active)
        await asyncio.gather(*active)
        await asyncio.sleep(0)
        if not cancel_request:
            with pytest.raises(OSError):
                await request_task
            assert "http.response.start" in transport
        assert calls == ["start", "finish"] and not workers._active
        assert transport[:2] == ["http.request", "http.request"]
    finally:
        finish.set()
        await asyncio.gather(request_task, return_exceptions=True)
