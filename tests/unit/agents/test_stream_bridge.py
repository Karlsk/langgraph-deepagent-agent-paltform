"""Bounded run-event handoff preserves isolation, redaction and detached work."""

import asyncio
import importlib
from typing import Any

import pytest

from app.core.cache import InMemoryCacheService
from app.services.agents import task_buffer as buffer
from app.workflow.ports import RunEvent

pytestmark = [pytest.mark.unit, pytest.mark.anyio]


@pytest.fixture
def anyio_backend() -> str:
    """Run asyncio-owned streaming primitives on their supported backend."""
    return "asyncio"


@pytest.fixture(autouse=True)
def backend(monkeypatch: pytest.MonkeyPatch) -> None:
    """Never use the configured external cache."""
    monkeypatch.setattr(buffer, "cache_service", InMemoryCacheService())


def bridge_class() -> Any:
    """The host bridge is required by the approved contract."""
    assert importlib.util.find_spec("app.services.agents.stream_bridge") is not None
    return importlib.import_module("app.services.agents.stream_bridge").RunEventBridge


async def create(task_id: str, **kwargs: Any) -> Any:
    """Create a confirmed task before its consumer can disconnect."""
    return await bridge_class().create(buffer.StreamTaskInit(task_id, 1, None, "wf", task_id, 1), **kwargs)


async def test_disconnect_before_first_frame_preserves_replay() -> None:
    """Transport lifetime does not own execution or its replay buffer."""
    bridge = await create("a")
    bridge.disconnect()
    await asyncio.to_thread(
        bridge.emit, RunEvent("node_finished", run_id="a", node_key="n", node_type="llm", status="success")
    )
    await bridge.finish({"type": "done", "status": "success"})
    snap = await buffer.read_stream_task("a", 0)
    assert [e["type"] for e in snap.events] == ["task_init", "node_finished", "done"]
    assert snap.replay_state == "complete"


async def test_two_tasks_and_audit_sanitization() -> None:
    """Parallel roots cannot share frames or leak node secrets."""
    a, b = await create("a"), await create("b")
    a.emit(
        RunEvent(
            "node_finished",
            run_id="a",
            node_key="n",
            node_type="llm",
            execution_id="exec",
            outputs={"api_key": "secret-value", "text": "x" * 11000},
            error="token=private-value",
        )
    )
    b.emit(RunEvent("node_started", run_id="b", node_key="n", node_type="http", execution_id="other"))
    await asyncio.gather(
        a.finish({"type": "done", "status": "failed"}), b.finish({"type": "done", "status": "success"})
    )
    one, two = await buffer.read_stream_task("a", 0), await buffer.read_stream_task("b", 0)
    assert one.events[1]["display_kind"] == "llm"
    assert one.events[1]["outputs"]["api_key"] == "***REDACTED***"
    assert "private-value" not in one.events[1]["error"]
    assert len(one.events[1]["outputs"]["text"]) <= 10020
    assert two.events[1]["display_kind"] == "tools"
    assert one.events[1]["execution_id"] == "exec" and two.events[1]["execution_id"] == "other"


async def test_live_queue_overflow_closes_connection_but_replay_finishes() -> None:
    """A slow client cannot backpressure execution or falsely receive done."""
    bridge = await create("a", client_capacity=1)
    bridge.emit(RunEvent("run_started", run_id="a"))
    await bridge.finish({"type": "done", "status": "success"})
    assert [event async for event in bridge.events()] == []
    assert (await buffer.read_stream_task("a", 0)).replay_state == "complete"


@pytest.mark.parametrize("disconnect", [False, True])
async def test_live_only_backpressure_preserves_frames_or_releases_on_disconnect(disconnect: bool) -> None:
    """A slow live-only consumer can drain queued frames or release the producer on disconnect."""
    bridge = bridge_class()("a", client_capacity=1, replay=False, replay_required=False)
    await bridge.publish({"type": "message", "content": "reply"})
    finish = asyncio.create_task(bridge.finish({"type": "done", "status": "success"}))
    try:
        async with asyncio.timeout(1):
            await asyncio.sleep(0)
            assert not finish.done()
            if disconnect:
                bridge.disconnect()
            frames = [frame async for frame in bridge.events()]
            await finish
        assert [frame["type"] for frame in frames] == ([] if disconnect else ["message", "done"])
    finally:
        bridge.disconnect()
        await finish


async def test_live_only_stalled_client_cannot_hold_producer(monkeypatch: pytest.MonkeyPatch) -> None:
    """A connected client that never drains its queue cannot indefinitely block finish."""
    module = importlib.import_module("app.services.agents.stream_bridge")
    monkeypatch.setattr(module, "_LIVE_QUEUE_WAIT_SECONDS", 0.02)
    bridge = bridge_class()("stalled", client_capacity=1, replay=False, replay_required=False)
    await bridge.publish({"type": "message", "content": "reply"})
    await asyncio.wait_for(bridge.finish({"type": "done", "status": "success"}), 1)
    assert [frame async for frame in bridge.events()] == []


async def test_handoff_overflow_is_bounded_and_replay_incomplete() -> None:
    """Fast sync workers cannot fill the event loop callback backlog."""
    bridge = await create("a", handoff_capacity=2)
    # No event-loop turn between emissions: all pressure is at thread handoff.
    for index in range(1000):
        bridge.emit(RunEvent("answer_delta", run_id="a", content=str(index)))
    await bridge.finish({"type": "done", "status": "success"})
    snap = await buffer.read_stream_task("a", 0)
    assert snap.replay_state == "incomplete"
    assert len(snap.events) <= 3


async def test_cache_loss_and_transport_loss_do_not_fail_finish(monkeypatch: pytest.MonkeyPatch) -> None:
    """Lost delivery cannot cancel the run or manufacture a stored done."""
    bridge = await create("a")
    bridge.disconnect()

    async def offline(*args: Any, **kwargs: Any) -> Any:
        raise ConnectionError("offline")

    monkeypatch.setattr(buffer.cache_service, "_stream_transaction", offline)
    bridge.emit(RunEvent("run_finished", run_id="a", status="success"))
    done = {"type": "done", "status": "success"}
    await bridge.finish(done)
    assert done["status"] == "success" and done["replay_incomplete"]


async def test_live_payload_snapshot_and_single_done() -> None:
    """Later caller mutation cannot rewrite already-enqueued payloads."""
    bridge = await create("a")
    frame = {"type": "task_result", "outputs": {"items": ["original"]}}
    await bridge.publish(frame)
    frame["outputs"]["items"].append("mutated")
    await bridge.finish({"type": "done", "status": "success"})
    await bridge.finish({"type": "done", "status": "failed"})
    frames = [event async for event in bridge.events()]
    assert [event["seq"] for event in frames] == [0, 1, 2]
    assert frames[1]["outputs"] == {"items": ["original"]}
    assert frames[-1]["status"] == "success"


async def test_projection_failure_marks_gap_without_raising_into_worker() -> None:
    """A malformed event cannot silently disappear from a supposedly full replay."""
    bridge = await create("a")
    bridge.emit(RunEvent("node_finished", run_id="a", status="not-a-status"))
    await bridge.finish({"type": "done", "status": "success"})
    assert (await buffer.read_stream_task("a", 0)).replay_incomplete


async def test_error_host_frame_is_sanitized_before_live_and_replay() -> None:
    """Host errors cannot bypass the audit redaction policy."""
    bridge = await create("a")
    await bridge.publish({"type": "error", "message": "password=secret-value " + "x" * 11000})
    await bridge.finish({"type": "done", "status": "failed"})
    frames = [event async for event in bridge.events()]
    assert "secret-value" not in frames[1]["message"]
    assert len(frames[1]["message"]) <= 10020
    assert (await buffer.read_stream_task("a", 1)).events[0] == frames[1]


async def test_stalled_loop_gets_only_one_handoff_callback(monkeypatch: pytest.MonkeyPatch) -> None:
    """The loop's callback backlog is bounded as well as the frame queue."""
    bridge = await create("a", handoff_capacity=2)
    loop = asyncio.get_running_loop()
    original = loop.call_soon_threadsafe
    callbacks = []

    def schedule(callback: Any, *args: Any, **kwargs: Any) -> Any:
        callbacks.append(callback)
        return original(callback, *args, **kwargs)

    monkeypatch.setattr(loop, "call_soon_threadsafe", schedule)
    for index in range(10000):
        bridge.emit(RunEvent("answer_delta", content=str(index)))
    assert len(callbacks) == 1
    await bridge.finish({"type": "done", "status": "success"})
    assert (await buffer.read_stream_task("a", 0)).replay_incomplete


async def test_bridge_renews_at_sixty_second_intervals(monkeypatch: pytest.MonkeyPatch) -> None:
    """The bridge renews liveness even when no engine event arrives."""
    sleep_started = asyncio.Event()
    tick = asyncio.Event()
    renewed = asyncio.Event()
    delays = []
    heartbeat = buffer.heartbeat_stream_task

    async def controlled_sleep(delay: float) -> None:
        delays.append(delay)
        sleep_started.set()
        await tick.wait()
        tick.clear()

    async def observe_heartbeat(task_id: str) -> None:
        await heartbeat(task_id)
        renewed.set()

    monkeypatch.setattr(asyncio, "sleep", controlled_sleep)
    monkeypatch.setattr(buffer, "heartbeat_stream_task", observe_heartbeat)
    bridge = await create("a")
    await sleep_started.wait()
    assert delays == [60]
    tick.set()
    await renewed.wait()
    assert (await buffer.read_stream_task("a", 0)).replay_state == "pending"
    await bridge.finish({"type": "done", "status": "success"})


@pytest.mark.parametrize("marker_fails", [False, True])
async def test_uncertain_final_done_closes_live_delivery_without_duplicate(
    monkeypatch: pytest.MonkeyPatch,
    marker_fails: bool,
) -> None:
    """An unacknowledged terminal frame cannot be rewritten or sent as confirmed."""
    bridge = await create("a")
    original = buffer.cache_service._stream_transaction

    async def lose_ack(*args: Any, **kwargs: Any) -> Any:
        if marker_fails and kwargs.get("operation") == "mark":
            raise ConnectionError("marker offline")
        result = await original(*args, **kwargs)
        if kwargs.get("operation") == "finish":
            raise TimeoutError("final transaction committed but unacknowledged")
        return result

    monkeypatch.setattr(buffer.cache_service, "_stream_transaction", lose_ack)
    live = bridge.events()
    assert (await anext(live))["type"] == "task_init"
    done = {"type": "done", "status": "success"}
    await bridge.finish(done)
    await bridge.finish({"type": "done", "status": "failed"})
    assert [frame async for frame in live] == []
    monkeypatch.setattr(buffer.cache_service, "_stream_transaction", original)
    snapshot = await buffer.read_stream_task("a", 0)
    assert snapshot.events[-1] == done
    assert [frame["type"] for frame in snapshot.events] == ["task_init", "done"]
    assert snapshot.replay_state == ("complete" if marker_fails else "incomplete")


@pytest.mark.parametrize("marker_fails", [False, True])
async def test_uncertain_ordinary_frame_is_immutable_and_next_frame_signals_gap(
    monkeypatch: pytest.MonkeyPatch,
    marker_fails: bool,
) -> None:
    """Only freshly allocated frames may report a newly discovered replay fault."""
    bridge = await create("a")
    original = buffer.cache_service._stream_transaction

    async def lose_ack(*args: Any, **kwargs: Any) -> Any:
        if marker_fails and kwargs.get("operation") == "mark":
            raise ConnectionError("marker offline")
        result = await original(*args, **kwargs)
        if kwargs.get("operation") == "append":
            raise TimeoutError("append committed but unacknowledged")
        return result

    monkeypatch.setattr(buffer.cache_service, "_stream_transaction", lose_ack)
    uncertain = {"type": "answer_delta", "content": "first"}
    await bridge.publish(uncertain)
    monkeypatch.setattr(buffer.cache_service, "_stream_transaction", original)
    later = {"type": "answer_delta", "content": "second"}
    await bridge.publish(later)
    await bridge.finish({"type": "done", "status": "success"})
    frames = [frame async for frame in bridge.events()]
    snapshot = await buffer.read_stream_task("a", 0)
    assert frames[1] == snapshot.events[1] == uncertain
    assert frames[2]["seq"] == 2 and frames[2]["replay_incomplete"] is True
    assert frames[3]["type"] == "done" and frames[3]["replay_incomplete"] is True
    assert [frame["seq"] for frame in snapshot.events] == [0, 1]
