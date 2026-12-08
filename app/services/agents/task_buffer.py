"""Legacy chat buffering and strict, confirmed workflow SSE replay.

Ordinary deepagents helpers remain best effort. Workflow streams exclusively use
strict cache transactions and a producer-local sticky fault bit; readers derive
completeness solely from shared storage, never from process-local state.
"""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass, field
from typing import Any, Literal, Optional

from app.core.cache import cache_service
from app.core.logging import logger

_EVENTS_PREFIX = "chat:events:"
_TASK_PREFIX = "chat:task:"
_DEFAULT_TTL = 300  # 5 minutes


def _events_key(task_id: str) -> str:
    return f"{_EVENTS_PREFIX}{task_id}"


def _task_key(task_id: str) -> str:
    return f"{_TASK_PREFIX}{task_id}"


async def create_task(task_id: str, session_id: str) -> bool:
    """Initialise a task entry in Redis.

    Returns ``False`` when the backend is unreachable so the caller can
    degrade gracefully (e.g. reject ``stream_async`` with 503).
    """
    try:
        await cache_service.hset(
            _task_key(task_id),
            {
                "status": "running",
                "session_id": session_id,
                "message_count": "0",
                "interrupted": "false",
                "created_at": str(time.time()),
            },
        )
        return True
    except Exception:  # noqa: BLE001
        logger.exception("task_buffer_create_failed", task_id=task_id)
        return False


async def push_event(task_id: str, event: dict[str, Any]) -> None:
    """Append one serialised event to the task's event list."""
    try:
        await cache_service.rpush(_events_key(task_id), json.dumps(event))
    except Exception:  # noqa: BLE001
        logger.exception("task_buffer_push_event_failed", task_id=task_id)


async def get_events(task_id: str, cursor: int) -> tuple[list[dict[str, Any]], int]:
    """Read events from *cursor* onward.

    Returns ``(events, next_cursor)`` where ``next_cursor`` is the index the
    caller should pass on the next poll.
    """
    try:
        raw = await cache_service.lrange(_events_key(task_id), cursor, -1)
    except Exception:  # noqa: BLE001
        logger.exception("task_buffer_get_events_failed", task_id=task_id)
        return [], cursor

    events: list[dict[str, Any]] = []
    for item in raw:
        try:
            events.append(json.loads(item))
        except (TypeError, ValueError):
            continue
    return events, cursor + len(raw)


async def set_task_status(
    task_id: str,
    *,
    status: Optional[str] = None,
    message_count: Optional[int] = None,
    interrupted: Optional[bool] = None,
) -> None:
    """Update one or more fields on the task metadata hash."""
    mapping: dict[str, str] = {}
    if status is not None:
        mapping["status"] = status
    if message_count is not None:
        mapping["message_count"] = str(message_count)
    if interrupted is not None:
        mapping["interrupted"] = str(interrupted).lower()
    if not mapping:
        return
    try:
        await cache_service.hset(_task_key(task_id), mapping)
    except Exception:  # noqa: BLE001
        logger.exception("task_buffer_set_status_failed", task_id=task_id)


async def get_task_status(task_id: str) -> Optional[dict[str, Any]]:
    """Read the full task metadata hash.  Returns ``None`` if the task doesn't exist."""
    try:
        raw = await cache_service.hgetall(_task_key(task_id))
    except Exception:  # noqa: BLE001
        logger.exception("task_buffer_get_status_failed", task_id=task_id)
        return None
    if not raw:
        return None
    return {
        "status": raw.get("status", "running"),
        "session_id": raw.get("session_id", ""),
        "message_count": int(raw.get("message_count", "0")),
        "interrupted": raw.get("interrupted", "false") == "true",
        "created_at": float(raw.get("created_at", "0")),
    }


async def finalize_task(task_id: str, ttl: int = _DEFAULT_TTL) -> None:
    """Set a TTL on both keys so they auto-expire after *ttl* seconds."""
    try:
        await cache_service.expire(_events_key(task_id), ttl)
        await cache_service.expire(_task_key(task_id), ttl)
    except Exception:  # noqa: BLE001
        logger.exception("task_buffer_finalize_failed", task_id=task_id)


_RUNNING_TTL = 3600
HEARTBEAT_SECONDS = 60
_HEARTBEAT_STALE_SECONDS = 120


@dataclass(frozen=True)
class StreamTaskInit:
    """Host-owned identity and authorization metadata for a single execution."""

    task_id: str
    owner_id: int
    session_id: str | None
    workflow_id: str | None
    run_id: str | None
    workflow_version: int | None


@dataclass(frozen=True)
class StreamTaskSnapshot:
    """Shared replay evidence; pending is never a completion claim."""

    events: list[dict[str, Any]]
    status: str
    next_cursor: int
    replay_state: Literal["pending", "complete", "incomplete"]
    replay_incomplete: bool
    run_id: str | None


@dataclass
class _StreamProducer:
    transaction_timeout: float | None = None
    next_seq: int = 1
    incomplete: bool = False
    finished: bool = False
    final_ack_uncertain: bool = False
    expires: float = field(default_factory=lambda: time.monotonic() + _RUNNING_TTL)
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


_producers: dict[str, _StreamProducer] = {}


def initial_stream_event(task: StreamTaskInit) -> dict[str, Any]:
    """Build exactly the confirmed first frame, also used by the live bridge."""
    frame: dict[str, Any] = {"type": "task_init", "task_id": task.task_id, "seq": 0}
    if task.run_id is not None:
        frame["run_id"] = task.run_id
    if task.workflow_version is not None:
        frame["workflow_version"] = task.workflow_version
    return frame


async def begin_stream_task(task: StreamTaskInit, *, transaction_timeout: float | None = None) -> None:
    """Confirm metadata, first frame and safety TTL before execution starts."""
    now = time.monotonic()
    for key in list(_producers):
        if _producers[key].expires < now:
            del _producers[key]
    metadata = {
        "owner_id": str(task.owner_id),
        "session_id": task.session_id or "",
        "workflow_id": task.workflow_id or "",
        "run_id": task.run_id or "",
        "workflow_version": str(task.workflow_version or ""),
        "status": "running",
        "created_at": str(time.time()),
        "heartbeat": str(time.time()),
        "replay_state": "pending",
    }
    async with asyncio.timeout(transaction_timeout):
        await cache_service._stream_transaction(
            _task_key(task.task_id),
            _events_key(task.task_id),
            operation="init",
            metadata=metadata,
            event=json.dumps(initial_stream_event(task)),
            ttl=_RUNNING_TTL,
        )
    _producers[task.task_id] = _StreamProducer(transaction_timeout=transaction_timeout)


async def _mark_incomplete(task_id: str, *, finished: bool = False, status: str = "running") -> None:
    """Try to publish the fault; a failed marker leaves shared pending intact."""
    try:
        async with asyncio.timeout(_producers[task_id].transaction_timeout):
            await cache_service._stream_transaction(
                _task_key(task_id),
                _events_key(task_id),
                operation="mark",
                metadata={"replay_state": "incomplete", "status": status},
                ttl=_DEFAULT_TTL if finished else _RUNNING_TTL,
            )
    except Exception:  # noqa: BLE001 — a cache fault must not fail the business run
        logger.exception("stream_replay_marker_failed", task_id=task_id)


async def mark_stream_incomplete(task_id: str) -> None:
    """Make a lost handoff sticky before any later cached event is attempted."""
    producer = _producers[task_id]
    async with producer.lock:
        if not producer.incomplete:
            producer.incomplete = True
            await _mark_incomplete(task_id)


def _allocate(task_id: str, producer: _StreamProducer, event: dict[str, Any]) -> None:
    event.update(task_id=task_id, seq=producer.next_seq)
    producer.next_seq += 1
    if producer.incomplete:
        event["replay_incomplete"] = True


async def append_stream_event(task_id: str, event: dict[str, Any]) -> bool:
    """Allocate identity before append and enrich the caller's live frame.

    False includes an ambiguous acknowledgment. No subsequent event writes are
    attempted; serialized cached payloads cannot drift with caller mutation.
    """
    producer = _producers[task_id]
    async with producer.lock:
        if producer.finished:
            raise RuntimeError("stream task already finished")
        _allocate(task_id, producer, event)
        if producer.incomplete:
            return False
        try:
            async with asyncio.timeout(producer.transaction_timeout):
                await cache_service._stream_transaction(
                    _task_key(task_id),
                    _events_key(task_id),
                    operation="append",
                    event=json.dumps(event),
                    expected_seq=event["seq"],
                    ttl=_RUNNING_TTL,
                )
            return True
        except Exception:  # noqa: BLE001 — uncertain writes are never retried
            producer.incomplete = True
            # The submitted frame may already exist. Its entire payload stays
            # frozen; only later identities can carry the newly known fault.
            logger.exception("stream_replay_append_failed", task_id=task_id)
            await _mark_incomplete(task_id)
            return False


async def finish_stream_task(task_id: str, done: dict[str, Any], *, complete: bool) -> None:
    """Atomically append the sole done and its completion proof when possible."""
    producer = _producers[task_id]
    async with producer.lock:
        if producer.finished:
            return
        producer.finished = True
        producer.expires = time.monotonic() + _DEFAULT_TTL
        producer.incomplete |= not complete
        _allocate(task_id, producer, done)
        done["replay_incomplete"] = producer.incomplete
        status = "done" if done.get("status") == "success" else "error"
        if not producer.incomplete:
            try:
                async with asyncio.timeout(producer.transaction_timeout):
                    await cache_service._stream_transaction(
                        _task_key(task_id),
                        _events_key(task_id),
                        operation="finish",
                        event=json.dumps(done),
                        expected_seq=done["seq"],
                        ttl=_DEFAULT_TTL,
                        metadata={"status": status, "replay_state": "complete", "done_seq": str(done["seq"])},
                    )
                return
            except Exception:  # noqa: BLE001 — preserve delivery uncertainty
                producer.incomplete = True
                producer.final_ack_uncertain = True
                # Never rewrite or deliver an unconfirmed terminal frame. The
                # bridge closes live delivery; shared proof governs recovery.
                logger.exception("stream_replay_finish_failed", task_id=task_id)
        await _mark_incomplete(task_id, finished=True, status=status)


def _stream_finalization_uncertain(task_id: str) -> bool:
    """Tell the host to suppress a terminal frame whose acknowledgment was lost."""
    return _producers[task_id].final_ack_uncertain


async def heartbeat_stream_task(task_id: str) -> None:
    """Renew both safety TTLs and shared liveness every sixty seconds."""
    producer = _producers[task_id]
    async with producer.lock:
        if producer.finished:
            return
        producer.expires = time.monotonic() + _RUNNING_TTL
        if producer.incomplete and producer.transaction_timeout is not None:
            return
        try:
            async with asyncio.timeout(producer.transaction_timeout):
                await cache_service._stream_transaction(
                    _task_key(task_id),
                    _events_key(task_id),
                    operation="heartbeat",
                    metadata={"heartbeat": str(time.time())},
                    ttl=_RUNNING_TTL,
                )
        except Exception:  # noqa: BLE001 — renewal failure cannot cancel execution
            producer.incomplete = True
            logger.exception("stream_replay_heartbeat_failed", task_id=task_id)
            await _mark_incomplete(task_id)


async def get_stream_task_metadata(task_id: str) -> StreamTaskInit:
    """Strict authorization lookup; unavailable and unknown are distinct errors."""
    metadata, _ = await cache_service._stream_transaction(
        _task_key(task_id),
        _events_key(task_id),
        operation="read_metadata",
    )
    return StreamTaskInit(
        task_id,
        int(metadata["owner_id"]),
        metadata.get("session_id") or None,
        metadata.get("workflow_id") or None,
        metadata.get("run_id") or None,
        int(metadata["workflow_version"]) if metadata.get("workflow_version") else None,
    )


async def read_stream_task(task_id: str, cursor: int) -> StreamTaskSnapshot:
    """Read a consistent snapshot and verify the entire prefix before complete."""
    if cursor < 0:
        raise ValueError("cursor must be nonnegative")
    metadata, raw = await cache_service._stream_transaction(
        _task_key(task_id),
        _events_key(task_id),
        operation="read",
    )
    events: list[dict[str, Any]] = []
    valid = bool(raw)
    for index, item in enumerate(raw):
        try:
            event = json.loads(item)
            if not isinstance(event, dict) or event.get("seq") != index or event.get("task_id") != task_id:
                valid = False
            if isinstance(event, dict):
                events.append(event)
        except (TypeError, ValueError):
            valid = False
    state: Literal["pending", "complete", "incomplete"] = "pending"
    stored_state = metadata.get("replay_state")
    if stored_state == "complete":
        proof = (
            valid
            and events[0].get("type") == "task_init"
            and events[-1].get("type") == "done"
            and str(events[-1]["seq"]) == metadata.get("done_seq")
            and not any(event.get("replay_incomplete") for event in events)
        )
        state = "complete" if proof else "incomplete"
    elif (
        stored_state != "pending"
        or not valid
        or time.time() - float(metadata.get("heartbeat", "0")) > _HEARTBEAT_STALE_SECONDS
    ):
        state = "incomplete"
    return StreamTaskSnapshot(
        events=events[cursor:],
        status=metadata.get("status", "running"),
        next_cursor=max(cursor, len(raw)),
        replay_state=state,
        replay_incomplete=state == "incomplete",
        run_id=metadata.get("run_id") or None,
    )
