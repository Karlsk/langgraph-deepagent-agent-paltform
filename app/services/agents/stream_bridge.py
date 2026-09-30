"""Bounded synchronous-engine to asynchronous-host event bridge.

A bounded thread queue holds projected frames. At most one wake callback is
scheduled at a time, so a stalled loop cannot acquire an unbounded callback
backlog. The worker serializes cache writes independently of the SSE consumer.
"""

from __future__ import annotations

import asyncio
from collections import deque
from collections.abc import AsyncIterator
from copy import deepcopy
from threading import Lock
from typing import Any

from app.core.logging import logger
from app.schemas.chat import StreamEvent
from app.services.agents import task_buffer
from app.services.workflow.db_run_recorder import _sanitize
from app.workflow.ports import RunEvent


class RunEventBridge:
    """Per-task event sink; never installed on a shared registry or node."""

    def __init__(self, task_id: str, *, handoff_capacity: int, client_capacity: int) -> None:
        """Construct only after confirmed initialization via ``create``."""
        if handoff_capacity < 1 or client_capacity < 1:
            raise ValueError("stream queue capacities must be positive")
        self.task_id = task_id
        self._loop = asyncio.get_running_loop()
        self._capacity = handoff_capacity
        self._pending: deque[dict[str, Any]] = deque()
        self._lock = Lock()
        self._scheduled = False
        self._overflow = False
        self._accepting = True
        self._wake = asyncio.Event()
        self._idle = asyncio.Event()
        self._idle.set()
        self._client: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=client_capacity)
        self._client_wake = asyncio.Event()
        self._connected = True
        self._finished = False
        self._publish_lock = asyncio.Lock()
        self._worker = asyncio.create_task(self._drain())
        self._heartbeat = asyncio.create_task(self._renew())

    @classmethod
    async def create(
        cls,
        task: task_buffer.StreamTaskInit,
        *,
        handoff_capacity: int = 256,
        client_capacity: int = 256,
    ) -> RunEventBridge:
        """Confirm task_init before any detached execution or live iteration."""
        if handoff_capacity < 1 or client_capacity < 1:
            raise ValueError("stream queue capacities must be positive")
        await task_buffer.begin_stream_task(task)
        bridge = cls(task.task_id, handoff_capacity=handoff_capacity, client_capacity=client_capacity)
        bridge._deliver(task_buffer.initial_stream_event(task))
        return bridge

    def emit(self, event: RunEvent) -> None:
        """Project immediately, enqueue without waiting for I/O, schedule once."""
        try:
            frame = _project(event)
        except Exception:  # noqa: BLE001 — event failure must never fail the engine
            logger.warning("stream_event_projection_failed", task_id=self.task_id)
            frame = None
        with self._lock:
            if not self._accepting:
                return
            if frame is None or len(self._pending) >= self._capacity:
                self._overflow = True
            else:
                self._pending.append(frame)
            if not self._scheduled:
                self._scheduled = True
                self._loop.call_soon_threadsafe(self._signal)

    def _signal(self) -> None:
        self._idle.clear()
        self._wake.set()

    async def _drain(self) -> None:
        while True:
            await self._wake.wait()
            self._wake.clear()
            while True:
                with self._lock:
                    overflow = self._overflow
                    self._overflow = False
                    frame = self._pending.popleft() if self._pending else None
                    if frame is None and not overflow:
                        self._scheduled = False
                        self._idle.set()
                        break
                if overflow:
                    await task_buffer.mark_stream_incomplete(self.task_id)
                if frame is not None:
                    await task_buffer.append_stream_event(self.task_id, frame)
                    self._deliver(frame)

    async def _renew(self) -> None:
        while True:
            await asyncio.sleep(task_buffer.HEARTBEAT_SECONDS)
            await task_buffer.heartbeat_stream_task(self.task_id)

    async def _flush(self) -> None:
        # Signal synchronously too: finish may run before the queued callback.
        with self._lock:
            pending = self._scheduled
        if pending:
            self._signal()
        await self._idle.wait()

    async def publish(self, frame: dict[str, Any]) -> None:
        """Publish a host frame after earlier engine frames; enrich its identity."""
        async with self._publish_lock:
            if self._finished:
                raise RuntimeError("stream bridge already finished")
            await self._flush()
            if frame.get("type") == "error" and "message" in frame:
                frame["message"] = _sanitize(frame["message"], max_len=10_000)
            await task_buffer.append_stream_event(self.task_id, frame)
            self._deliver(frame)

    async def finish(self, done: dict[str, Any], *, complete: bool = True) -> None:
        """Drain accepted events and finalize once, independently of transport."""
        async with self._publish_lock:
            if self._finished:
                return
            with self._lock:
                self._accepting = False
            await self._flush()
            await task_buffer.finish_stream_task(self.task_id, done, complete=complete)
            if task_buffer._stream_finalization_uncertain(self.task_id):
                self.disconnect()
            else:
                self._deliver(done)
            self._finished = True
            self._client_wake.set()
            self._worker.cancel()
            self._heartbeat.cancel()
            await asyncio.gather(self._worker, self._heartbeat, return_exceptions=True)

    def _deliver(self, frame: dict[str, Any]) -> None:
        if not self._connected:
            return
        try:
            self._client.put_nowait(deepcopy(frame))
            self._client_wake.set()
        except asyncio.QueueFull:
            self.disconnect()

    def disconnect(self) -> None:
        """Close only the live transport; cache writes and execution continue."""
        self._connected = False
        while not self._client.empty():
            self._client.get_nowait()
        self._client_wake.set()

    async def events(self) -> AsyncIterator[dict[str, Any]]:
        """Yield live frames until finish or disconnect, without owning the run."""
        try:
            while self._connected:
                while self._connected and not self._client.empty():
                    yield self._client.get_nowait()
                if self._finished or not self._connected:
                    return
                self._client_wake.clear()
                await self._client_wake.wait()
        finally:
            self.disconnect()


def _project(event: RunEvent) -> dict[str, Any]:
    """Allowlist host fields and apply precisely the node audit sanitizer."""
    fields = {
        key: getattr(event, key)
        for key in (
            "type",
            "run_id",
            "root_run_id",
            "workflow_id",
            "workflow_version",
            "parent_run_id",
            "parent_node_key",
            "execution_id",
            "node_key",
            "node_type",
            "iteration_index",
            "status",
            "duration_ms",
            "attempt",
            "sub_run_id",
            "content",
        )
        if getattr(event, key) is not None
    }
    if event.type in {"node_started", "node_finished"}:
        fields["display_kind"] = "llm" if event.node_type == "llm" else "tools"
    if event.outputs is not None:
        fields["outputs"] = _sanitize(event.outputs, max_len=10_000)
    if event.error is not None:
        fields["error"] = _sanitize(event.error, max_len=10_000)
    return StreamEvent.model_validate(fields).model_dump(exclude_none=True)
