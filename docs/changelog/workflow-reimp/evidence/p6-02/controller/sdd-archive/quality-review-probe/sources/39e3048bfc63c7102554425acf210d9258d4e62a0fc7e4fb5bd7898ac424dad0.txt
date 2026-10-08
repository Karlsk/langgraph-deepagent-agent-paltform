"""Replay must fail closed across cache outages and ambiguous acknowledgments."""

import json
from pathlib import Path
from typing import Any

import pytest

from app.core.cache import InMemoryCacheService, ValkeyCacheService
from app.services.agents import task_buffer as buffer

pytestmark = [pytest.mark.unit, pytest.mark.anyio]


@pytest.fixture
def anyio_backend() -> str:
    """Run asyncio-owned streaming primitives on their supported backend."""
    return "asyncio"


@pytest.fixture
def backend(monkeypatch: pytest.MonkeyPatch) -> InMemoryCacheService:
    """Use an explicit single-process backend without network access."""
    cache = InMemoryCacheService()
    monkeypatch.setattr(buffer, "cache_service", cache)
    return cache


def task(task_id: str = "task") -> Any:
    """Build the frozen initialization value."""
    return buffer.StreamTaskInit(task_id, 7, None, "wf", "run", 2)


async def test_uninitialized_valkey_is_explicit_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    """A no-op cache must never authorize execution."""
    monkeypatch.setattr(buffer, "cache_service", ValkeyCacheService())
    with pytest.raises(RuntimeError):
        await buffer.begin_stream_task(task())


async def test_init_prefix_finish_and_cursor(backend: InMemoryCacheService) -> None:
    """Only a stored done plus a contiguous prefix proves complete."""
    await buffer.begin_stream_task(task())
    first = await buffer.read_stream_task("task", 0)
    assert first.events == [{"type": "task_init", "task_id": "task", "seq": 0, "run_id": "run", "workflow_version": 2}]
    assert first.replay_state == "pending"
    event = {"type": "answer_delta", "content": "hi"}
    assert await buffer.append_stream_event("task", event)
    assert event["seq"] == 1
    done = {"type": "done", "status": "success"}
    await buffer.finish_stream_task("task", done, complete=True)
    result = await buffer.read_stream_task("task", 1)
    assert [event["seq"] for event in result.events] == [1, 2]
    assert result.next_cursor == 3
    assert result.replay_state == "complete"
    assert not result.replay_incomplete
    assert result.events[-1] == done


async def test_ack_loss_stops_later_writes_even_after_recovery(
    backend: InMemoryCacheService, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A committed append whose ack was lost is deduplicable, never complete."""
    await buffer.begin_stream_task(task())
    original = backend._stream_transaction

    async def lost_ack(*args: Any, **kwargs: Any) -> Any:
        result = await original(*args, **kwargs)
        if kwargs.get("operation") == "append":
            raise TimeoutError("ack lost")
        return result

    monkeypatch.setattr(backend, "_stream_transaction", lost_ack)
    event = {"type": "answer_delta", "content": "one"}
    assert not await buffer.append_stream_event("task", event)
    monkeypatch.setattr(backend, "_stream_transaction", original)
    later = {"type": "answer_delta", "content": "two"}
    assert not await buffer.append_stream_event("task", later)
    done = {"type": "done", "status": "success"}
    await buffer.finish_stream_task("task", done, complete=True)
    snap = await buffer.read_stream_task("task", 0)
    assert [entry["seq"] for entry in snap.events] == [0, 1]
    assert event["seq"] == 1 and later["seq"] == 2 and done["seq"] == 3
    assert done["replay_incomplete"] is True
    assert snap.replay_state == "incomplete"


async def test_append_and_marker_failure_is_pending_to_another_reader(
    backend: InMemoryCacheService, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Recovery cannot turn the old contiguous prefix into a completion proof."""
    await buffer.begin_stream_task(task())
    original = backend._stream_transaction

    async def unavailable(*args: Any, **kwargs: Any) -> Any:
        raise ConnectionError("offline")

    monkeypatch.setattr(backend, "_stream_transaction", unavailable)
    assert not await buffer.append_stream_event("task", {"type": "message", "content": "lost"})
    await buffer.finish_stream_task("task", {"type": "done", "status": "success"}, complete=True)
    monkeypatch.setattr(backend, "_stream_transaction", original)
    # Read uses shared data, never a producer's in-process sticky state.
    snap = await buffer.read_stream_task("task", 0)
    assert snap.replay_state == "pending"
    assert [event["seq"] for event in snap.events] == [0]


async def test_middle_gap_cannot_claim_complete(backend: InMemoryCacheService) -> None:
    """Corrupt/missing frames cannot be hidden by a completion marker."""
    await buffer.begin_stream_task(task())
    await buffer.append_stream_event("task", {"type": "message", "content": "one"})
    await buffer.finish_stream_task("task", {"type": "done", "status": "success"}, complete=True)
    backend._lists["chat:events:task"].pop(1)
    snap = await buffer.read_stream_task("task", 0)
    assert snap.replay_state == "incomplete" and snap.replay_incomplete


async def test_ttl_heartbeat_and_finish_expiry(backend: InMemoryCacheService, monkeypatch: pytest.MonkeyPatch) -> None:
    """Running keys expire safely; heartbeat renews; done retains five minutes."""
    now = [100.0]
    monkeypatch.setattr("app.core.cache.time.monotonic", lambda: now[0])
    monkeypatch.setattr("app.services.agents.task_buffer.time.time", lambda: now[0])
    await buffer.begin_stream_task(task())
    now[0] = 161
    await buffer.heartbeat_stream_task("task")
    now[0] = 3701
    assert await backend.hgetall("chat:task:task")
    await buffer.finish_stream_task("task", {"type": "done", "status": "success"}, complete=True)
    now[0] = 4002
    with pytest.raises(LookupError):
        await buffer.read_stream_task("task", 0)


async def test_stale_pending_and_missing_done_are_incomplete(
    backend: InMemoryCacheService, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A dead producer and a forged complete marker never establish replay."""
    monkeypatch.setattr("app.services.agents.task_buffer.time.time", lambda: 100.0)
    await buffer.begin_stream_task(task())
    monkeypatch.setattr("app.services.agents.task_buffer.time.time", lambda: 221.0)
    assert (await buffer.read_stream_task("task", 0)).replay_incomplete
    await backend.hset("chat:task:task", {"replay_state": "complete"})
    assert (await buffer.read_stream_task("task", 0)).replay_state == "incomplete"


async def test_legacy_buffer_stays_compatible(backend: InMemoryCacheService) -> None:
    """Existing deepagents frames and status keep their original shape."""
    assert await buffer.create_task("old", "session")
    await buffer.push_event("old", {"type": "message", "content": "hello"})
    events, cursor = await buffer.get_events("old", 0)
    assert json.dumps(events) == '[{"type": "message", "content": "hello"}]'
    assert cursor == 1
    status = await buffer.get_task_status("old")
    assert status is not None and status["status"] == "running"


class OfflinePipeline:
    """Offline Valkey command transport preserving MULTI/EXEC commit semantics."""

    def __init__(self, client: "OfflineValkey") -> None:
        """Track a single optimistic transaction."""
        self.client = client
        self.watching = False
        self.queued: list[tuple[str, tuple[Any, ...]]] = []

    async def __aenter__(self) -> "OfflinePipeline":
        """Open the transport context."""
        return self

    async def __aexit__(self, *args: Any) -> None:
        """Leave no resources behind."""
        pass

    async def watch(self, *keys: str) -> None:
        self.watching = True

    def multi(self) -> None:
        self.watching = False

    def hgetall(self, key: str) -> Any:
        if self.watching:
            return self.client.store.hgetall(key)
        self.queued.append(("hgetall", (key,)))
        return self

    def lrange(self, key: str, start: int, end: int) -> Any:
        if self.watching:
            return self.client.store.lrange(key, start, end)
        self.queued.append(("lrange", (key, start, end)))
        return self

    async def llen(self, key: str) -> int:
        return len(await self.client.store.lrange(key, 0, -1))

    def hset(self, key: str, *, mapping: dict[str, str]) -> None:
        self.queued.append(("hset", (key, mapping)))

    def rpush(self, key: str, value: str) -> None:
        self.queued.append(("rpush", (key, value)))

    def expire(self, key: str, ttl: int) -> None:
        self.queued.append(("expire", (key, ttl)))

    async def execute(self) -> list[Any]:
        if self.client.offline:
            raise ConnectionError("offline")
        results = []
        for method, args in self.queued:
            results.append(await getattr(self.client.store, method)(*args))
        if self.client.lose_ack:
            self.client.lose_ack = False
            self.client.offline = True
            raise TimeoutError("EXEC committed, acknowledgment lost")
        return results


class OfflineValkey:
    """Replace only network I/O, leaving the real strict adapter in the path."""

    def __init__(self) -> None:
        """Start with an available command transport."""
        self.store = InMemoryCacheService()
        self.offline = False
        self.lose_ack = False

    def pipeline(self, *, transaction: bool) -> OfflinePipeline:
        assert transaction
        return OfflinePipeline(self)


async def test_valkey_failed_initial_exec_never_authorizes_execution(monkeypatch: pytest.MonkeyPatch) -> None:
    """An EXEC error must propagate through the actual Valkey adapter."""
    cache = ValkeyCacheService()
    client = OfflineValkey()
    cache._client = client  # type: ignore[assignment]
    monkeypatch.setattr(buffer, "cache_service", cache)
    client.offline = True
    with pytest.raises(ConnectionError):
        await buffer.begin_stream_task(task("failed-init"))
    assert await client.store.hgetall("chat:task:failed-init") == {}


async def test_valkey_ack_loss_and_failed_marker_recover_as_pending(monkeypatch: pytest.MonkeyPatch) -> None:
    """Actual Valkey adapter cannot swallow a committed-but-unconfirmed append."""
    cache = ValkeyCacheService()
    client = OfflineValkey()
    cache._client = client  # type: ignore[assignment]
    monkeypatch.setattr(buffer, "cache_service", cache)
    await buffer.begin_stream_task(task("valkey"))
    client.lose_ack = True
    event = {"type": "message", "content": "first"}
    assert not await buffer.append_stream_event("valkey", event)
    assert event["seq"] == 1
    client.offline = False
    assert not await buffer.append_stream_event("valkey", {"type": "message", "content": "later"})
    # No producer state is used by this strict shared-data reader.
    snap = await buffer.read_stream_task("valkey", 0)
    assert snap.replay_state == "pending"
    assert [item["seq"] for item in snap.events] == [0, 1]
    assert snap.next_cursor == 2
    await buffer.finish_stream_task("valkey", {"type": "done", "status": "success"}, complete=True)
    assert (await buffer.read_stream_task("valkey", 0)).replay_state == "incomplete"


async def test_strict_metadata_and_payload_snapshots(backend: InMemoryCacheService) -> None:
    """Authorization is shared and strict; callers cannot mutate cached frames."""
    await buffer.begin_stream_task(task())
    assert await buffer.get_stream_task_metadata("task") == task()
    event = {"type": "task_result", "outputs": {"value": ["original"]}}
    await buffer.append_stream_event("task", event)
    event["outputs"]["value"].append("mutated")
    assert (await buffer.read_stream_task("task", 1)).events[0]["outputs"] == {"value": ["original"]}
    with pytest.raises(LookupError):
        await buffer.get_stream_task_metadata("unknown")


async def test_initial_safety_ttl_and_failed_finish_proof(
    backend: InMemoryCacheService, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An orphan init expires after one hour and finish cannot resurrect it."""
    now = [100.0]
    monkeypatch.setattr("app.core.cache.time.monotonic", lambda: now[0])
    await buffer.begin_stream_task(task())
    now[0] = 3699
    assert await backend.hgetall("chat:task:task")
    now[0] = 3701
    done = {"type": "done", "status": "success"}
    await buffer.finish_stream_task("task", done, complete=True)
    assert done["replay_incomplete"] is False  # Frozen before the failed final write; never delivered live.
    assert await backend.lrange("chat:events:task", 0, -1) == []


async def test_ambiguous_initial_transaction_expires_without_authorizing_run(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unconfirmed init may exist in Valkey, but cannot authorize a pump."""
    cache = ValkeyCacheService()
    client = OfflineValkey()
    cache._client = client  # type: ignore[assignment]
    monkeypatch.setattr(buffer, "cache_service", cache)
    now = [100.0]
    monkeypatch.setattr("app.core.cache.time.monotonic", lambda: now[0])
    client.lose_ack = True
    with pytest.raises(TimeoutError):
        await buffer.begin_stream_task(task("orphan"))
    assert len(await client.store.lrange("chat:events:orphan", 0, -1)) == 1
    now[0] = 3701
    assert await client.store.hgetall("chat:task:orphan") == {}
    assert await client.store.lrange("chat:events:orphan", 0, -1) == []


@pytest.mark.parametrize("operation", ["append", "finish"])
@pytest.mark.parametrize("marker_fails", [False, True])
async def test_committed_unacknowledged_frame_has_identical_live_and_replay_payload(
    backend: InMemoryCacheService,
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
    marker_fails: bool,
) -> None:
    """An ambiguous acknowledgment cannot change content under a frozen identity."""
    await buffer.begin_stream_task(task())
    original = backend._stream_transaction

    async def lose_ack(*args: Any, **kwargs: Any) -> Any:
        if marker_fails and kwargs.get("operation") == "mark":
            raise ConnectionError("marker unavailable")
        result = await original(*args, **kwargs)
        if kwargs.get("operation") == operation:
            raise TimeoutError("committed before acknowledgment was lost")
        return result

    monkeypatch.setattr(backend, "_stream_transaction", lose_ack)
    frame = (
        {"type": "answer_delta", "content": "one"} if operation == "append" else {"type": "done", "status": "success"}
    )
    if operation == "append":
        assert not await buffer.append_stream_event("task", frame)
    else:
        await buffer.finish_stream_task("task", frame, complete=True)
    monkeypatch.setattr(backend, "_stream_transaction", original)
    # This reader observes shared storage only, as a different process would.
    snapshot = await buffer.read_stream_task("task", 0)
    expected_state = "incomplete" if not marker_fails else ("pending" if operation == "append" else "complete")
    assert snapshot.replay_state == expected_state
    assert snapshot.events[-1] == frame


@pytest.mark.parametrize("adapter", ["memory", "valkey"])
async def test_authorization_reads_metadata_without_fetching_event_payload(adapter, monkeypatch):
    """Large replay prefixes must not be fetched just to authorize an owner."""
    client = OfflineValkey()
    cache = ValkeyCacheService() if adapter == "valkey" else client.store
    if adapter == "valkey":
        cache._client = client
    monkeypatch.setattr(buffer, "cache_service", cache)
    await buffer.begin_stream_task(task("metadata"))
    await buffer.append_stream_event("metadata", {"type": "message", "content": "x" * 10000})
    await buffer.finish_stream_task("metadata", {"type": "done", "status": "success"}, complete=True)

    class ForbiddenPayload(list):
        def __iter__(self):
            raise AssertionError("authorization copied full event prefix")

        def __getitem__(self, index):
            raise AssertionError("authorization fetched full event prefix")

    original = client.store._lists["chat:events:metadata"]
    client.store._lists["chat:events:metadata"] = ForbiddenPayload(original)
    try:
        metadata = await buffer.get_stream_task_metadata("metadata")
        assert metadata.owner_id == 7 and metadata.workflow_id == "wf"
    finally:
        client.store._lists["chat:events:metadata"] = original
    # Authorization must not weaken the independent whole-prefix completion proof.
    original.pop(1)
    assert (await buffer.read_stream_task("metadata", 2)).replay_state == "incomplete"
    await client.store.delete("chat:task:metadata")
    with pytest.raises(LookupError):
        await buffer.get_stream_task_metadata("metadata")
    if adapter == "valkey":
        client.offline = True
        with pytest.raises(ConnectionError):
            await buffer.get_stream_task_metadata("metadata")
        cache._client = None
        with pytest.raises(RuntimeError):
            await buffer.get_stream_task_metadata("metadata")


async def test_frontend_initial_frame_fixture_matches_serialized_backend(backend: InMemoryCacheService) -> None:
    """Frontend restore consumes the actual live/cache first-frame shape, including absent fields."""
    value = buffer.StreamTaskInit("task-1", 5, None, "rich", "root", 7)
    await buffer.begin_stream_task(value)
    snapshot = await buffer.read_stream_task(value.task_id, 0)
    fixture = Path(__file__).resolve().parents[3] / "agent-web/tests/fixtures/workflow-task-init.json"
    serialized = json.loads(json.dumps(buffer.initial_stream_event(value)))
    assert json.loads(fixture.read_text()) == serialized == snapshot.events[0]
    assert "workflow_id" not in serialized
