"""Chat host frames must separate process, business outcome and delivery."""

import asyncio
import json
from contextlib import nullcontext
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langgraph.checkpoint.memory import MemorySaver

from app.core.cache import InMemoryCacheService
from app.core.config import settings
from app.models.agent_assets import AgentApp
from app.models.session import Session
from app.schemas.chat import Message
from app.services.agents import chat_service, chatflow_graph, runtime, task_buffer
from app.workflow.dsl import FeaturesConfig, FieldDef, Node, WorkflowDefinition
from app.workflow.nodes import llm_node
from app.workflow.ports import NodeDeps
from app.workflow.registry import WorkflowRegistry

pytestmark = [pytest.mark.unit, pytest.mark.anyio]


@pytest.fixture
def anyio_backend() -> str:
    """The bridge owns asyncio tasks."""
    return "asyncio"


@pytest.fixture(name="host")
def host(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Real registry, wrapper, runtime and cache; only external I/O is replaced."""

    class ForbiddenClient:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            raise AssertionError("external model construction forbidden")

    monkeypatch.setattr(llm_node, "ChatOpenAI", ForbiddenClient)
    monkeypatch.setattr(llm_node, "ChatAnthropic", ForbiddenClient)
    definition = WorkflowDefinition(
        workflow_id="chat",
        version=7,
        kind="chat",
        status="published",
        entry_point="reply",
        features=FeaturesConfig(streaming=True),
        nodes=[
            Node(
                key="reply",
                type="llm",
                is_answer=True,
                inputs={"system_prompt": "Reply", "user_prompt": {"ref": ["input", "query"]}},
                config={"provider_ref": "test/fake", "max_retries": 0},
            )
        ],
    )
    model = FakeListChatModel(responses=[" answer \n"])
    registry = WorkflowRegistry(deps=NodeDeps(chat_model_factory=lambda *args: model))
    registry.register_workflow(definition)
    executions = []

    def execute(workflow_id: str, version: int, payload: dict, **kwargs: Any) -> Any:
        result = registry.execute_workflow(workflow_id, payload, version=version, **kwargs)
        executions.append(result)
        return result

    monkeypatch.setattr(chatflow_graph, "Session", lambda *args: nullcontext(None))
    monkeypatch.setattr(chatflow_graph, "_load_published_chat_snapshot", lambda *args: (definition, "hash"))
    monkeypatch.setattr(chatflow_graph, "execute_pinned_host_workflow", execute)
    app = AgentApp(id=1, name="chat", engine="workflow", status="published", workflow_id="chat", workflow_version=7)
    saver = MemorySaver()
    graph = chatflow_graph.build_chatflow_graph("chat", saver, workflow_version=7)
    rt = runtime.WorkflowAppRuntime(app_cfg=app, graph=graph, checkpointer=saver, workflow_streaming=True)
    monkeypatch.setattr(rt, "_fire_memory_add", lambda *args: None)
    monkeypatch.setattr(rt, "_fire_context_record", lambda *args, **kwargs: None)
    monkeypatch.setattr(runtime, "get_runtime", AsyncMock(return_value=rt))
    monkeypatch.setattr(chat_service.session_naming, "maybe_name_session", AsyncMock())
    monkeypatch.setattr(task_buffer, "cache_service", InMemoryCacheService())
    monkeypatch.setattr(settings, "CHAT_TRACE_ENABLED", False)
    monkeypatch.setattr(chat_service, "DBSession", lambda *args: nullcontext(None))
    return SimpleNamespace(
        rt=rt,
        app=app,
        definition=definition,
        executions=executions,
        registry=registry,
        model=model,
        db=SimpleNamespace(get=lambda *args: app),
        target=Session(id="chat-sse", user_id=1, agent_app_id=1, name="named"),
        messages=[Message(role="user", content="query")],
    )


async def collect(host: Any) -> list[dict]:
    """Consume the public compatibility entry through the actual shared pump."""
    return [
        json.loads(frame.removeprefix("data: "))
        async for frame in chat_service.chat_stream(host.db, host.target, host.messages, user_id=1, username="owner")
        if frame.startswith("data:")
    ]


async def test_process_and_answer_are_separate_and_final_is_exact(host: Any) -> None:
    """Losing the scoped sink or forwarding wrapper messages breaks this turn."""
    frames = await collect(host)
    kinds = [frame["type"] for frame in frames]
    assert "node_finished" in kinds
    assert "message" not in kinds
    assert [f["content"] for f in frames if f["type"] == "answer_final"] == [" answer \n"]
    assert "".join(f["content"] for f in frames if f["type"] == "answer_delta") == " answer \n"
    assert next(f for f in frames if f["type"] == "node_finished")["display_kind"] == "llm"
    assert frames[-1]["workflow_status"] == frames[-1]["status"] == "success"
    assert len(host.executions) == 1
    assert frames[0]["run_id"] == host.executions[0].run_id
    assert [f["seq"] for f in frames] == list(range(len(frames)))


async def test_outer_await_failure_preserves_inner_success_without_final(
    host: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An error after wrapper yield must revoke unconfirmed Answer, not audit."""
    original = host.rt._get_state

    async def get_state(config: Any) -> Any:
        if host.executions:
            raise RuntimeError("private failure credential")
        return await original(config)

    monkeypatch.setattr(host.rt, "_get_state", get_state)
    frames = await collect(host)
    assert host.executions[0].status == "success"
    assert next(f for f in frames if f["type"] == "run_finished")["status"] == "success"
    assert not any(f["type"] == "answer_final" for f in frames)
    assert [f["type"] for f in frames][-3:] == ["answer_reset", "error", "done"]
    assert frames[-1]["status"] == "failed" and frames[-1]["workflow_status"] == "success"
    assert "private failure" not in json.dumps(frames)


async def test_start_before_first_iteration_and_async_replay_parity(host: Any) -> None:
    """Response construction must start exactly one turn before any consumer."""
    start = getattr(chat_service, "start_chat_stream", None)
    assert callable(start), "chat startup must be awaited before constructing StreamingResponse"
    bridge = await start(host.db, host.target, host.messages, user_id=1, username="owner")
    bridge.disconnect()
    await asyncio.gather(*chat_service._detached_tasks)
    snap = await chat_service.get_task_updates(bridge.task_id, 0, host.target.id)
    assert snap.replay_state == "complete"
    assert [f.content for f in snap.events if f.type == "answer_final"] == [" answer \n"]
    assert len(host.executions) == 1
    task_id = await chat_service.start_background_stream(
        host.db, host.target, host.messages, user_id=1, username="owner"
    )
    await asyncio.gather(*chat_service._detached_tasks)
    other = await chat_service.get_task_updates(task_id, 0, host.target.id)
    assert [f.type for f in other.events] == [f.type for f in snap.events]
    assert len(host.executions) == 2


async def test_unknown_process_chunk_cannot_become_message() -> None:
    """An unknown engine event is never user-facing assistant text."""
    event = chat_service._process_chunk(
        SimpleNamespace(type="node_unknown", content="process", source="workflow"),
        message_count=0,
        compressed=False,
        interrupted=False,
    )
    assert event is None


async def test_immutable_selected_pin_survives_app_republish(host: Any) -> None:
    """Mutating the cached ORM app cannot upgrade this runtime's active closure."""
    host.app.workflow_version = 999
    host.app.workflow_id = "new-workflow"
    frames = await collect(host)
    assert frames[0]["workflow_version"] == 7
    assert host.executions[0].workflow_id == "chat"
    assert any(f["type"] == "answer_final" for f in frames)


async def test_streaming_disabled_keeps_legacy_message(host: Any) -> None:
    """A disabled published capability retains one legacy reply and no process."""
    host.rt._workflow_stream_pin = ("chat", 7, False)
    frames = await collect(host)
    assert [f["type"] for f in frames] == ["task_init", "message", "done"]
    assert frames[1]["content"] == " answer \n"


async def test_cache_init_failure_cannot_start_workflow(host: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Unconfirmed task_init must fail before graph execution."""
    monkeypatch.setattr(
        task_buffer.cache_service, "_stream_transaction", AsyncMock(side_effect=ConnectionError("offline"))
    )
    with pytest.raises(chat_service.ChatStreamUnavailableError):
        await chat_service.start_chat_stream(host.db, host.target, host.messages, user_id=1, username="owner")
    assert host.executions == []


async def test_overlapping_turn_contexts_and_replay_ownership(host: Any) -> None:
    """Shared runtime requests keep independent sinks and root identities."""
    second = host.target.model_copy(update={"id": "second-session"})
    bridges = await asyncio.gather(
        *[
            chat_service.start_chat_stream(host.db, target, host.messages, user_id=1, username="owner")
            for target in (host.target, second)
        ]
    )
    for bridge in bridges:
        bridge.disconnect()
    await asyncio.gather(*chat_service._detached_tasks)
    snapshots = [await task_buffer.read_stream_task(bridge.task_id, 0) for bridge in bridges]
    assert len({snap.run_id for snap in snapshots}) == 2
    for snap in snapshots:
        assert {frame["run_id"] for frame in snap.events if frame.get("run_id")} == {snap.run_id}
        assert snap.replay_state == "complete"
    assert chatflow_graph._CHAT_STREAM_TURN.get() is None
    with pytest.raises(LookupError):
        await chat_service.get_task_updates(bridges[0].task_id, 0, second.id)


@pytest.mark.parametrize("fail_error", [False, True])
async def test_answer_projection_failure_retains_known_business_status(
    host: Any, monkeypatch: pytest.MonkeyPatch, fail_error: bool
) -> None:
    """The failure fallback must retain success even if final publication raises."""
    original = chat_service.RunEventBridge.publish

    async def publish(self: Any, frame: dict) -> None:
        if frame["type"] == "answer_final" or fail_error and frame["type"] == "error":
            raise RuntimeError("projection unavailable")
        await original(self, frame)

    monkeypatch.setattr(chat_service.RunEventBridge, "publish", publish)
    frames = await collect(host)
    assert frames[-1]["status"] == "failed"
    assert frames[-1]["workflow_status"] == "success"
    assert any(frame["type"] == "error" for frame in frames) is not fail_error
    assert not any(frame["type"] == "answer_final" for frame in frames)


async def test_awaited_checkpoint_failure_never_emits_final(host: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A real wrapper saver failure after the inner run differs from run failure."""
    original = host.rt._checkpointer.aput

    async def fail_final(config: Any, checkpoint: Any, metadata: Any, new_versions: Any) -> Any:
        if host.executions:
            raise RuntimeError("private checkpoint failure")
        return await original(config, checkpoint, metadata, new_versions)

    monkeypatch.setattr(host.rt._checkpointer, "aput", fail_final)
    frames = await collect(host)
    assert host.executions[0].status == "success"
    assert frames[-1]["status"] == "failed" and frames[-1]["workflow_status"] == "success"
    assert not any(f["type"] == "answer_final" for f in frames)
    assert [f["type"] for f in frames][-3:] == ["answer_reset", "error", "done"]


async def test_configured_shared_cache_cannot_silently_use_memory(host: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Configured shared replay must not accept a process-local fallback."""
    monkeypatch.setattr(settings, "VALKEY_HOST", "configured-cache")
    with pytest.raises(RuntimeError, match="unavailable"):
        await chat_service.start_chat_stream(host.db, host.target, host.messages, user_id=1, username="owner")
    assert not host.executions


async def test_explicit_answer_outlet_is_tools_process_and_final_only(host: Any) -> None:
    """A postprocessed field Answer cannot be represented as invented tokens."""
    host.definition.outputs = [FieldDef(key="answer")]
    host.definition.nodes = [
        Node(
            key="reply",
            type="python",
            outputs=[FieldDef(key="answer")],
            config={"sandboxed": False, "code": "def main():\n    return {'answer': 'postprocessed'}"},
        )
    ]
    host.registry.register_workflow(host.definition)
    frames = await collect(host)
    assert next(frame for frame in frames if frame["type"] == "node_finished")["display_kind"] == "tools"
    assert not any(frame["type"] in {"message", "answer_delta"} for frame in frames)
    assert [frame["content"] for frame in frames if frame["type"] == "answer_final"] == ["postprocessed"]


async def test_failed_answer_validation_reports_failed_business_and_delivery(host: Any) -> None:
    """A business failure may never become a successful host Answer."""
    host.model.responses = [" "]
    frames = await collect(host)
    assert host.executions[0].status == "failed"
    assert frames[-1]["status"] == frames[-1]["workflow_status"] == "failed"
    assert not any(frame["type"] == "answer_final" for frame in frames)


async def test_cache_fault_during_turn_preserves_business_and_marks_gap(
    host: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Loss of replay persistence is not an instruction to fail or rerun the graph."""
    original = task_buffer.cache_service._stream_transaction

    async def transaction(*args: Any, **kwargs: Any) -> Any:
        if kwargs.get("operation") == "append":
            raise ConnectionError("offline replay")
        return await original(*args, **kwargs)

    monkeypatch.setattr(task_buffer.cache_service, "_stream_transaction", transaction)
    frames = await collect(host)
    assert len(host.executions) == 1 and host.executions[0].status == "success"
    assert frames[-1]["status"] == "success" and frames[-1]["replay_incomplete"] is True
    snapshot = await chat_service.get_task_updates(frames[0]["task_id"], 0, host.target.id)
    assert snapshot.replay_state == "incomplete"


async def test_same_task_serialized_live_and_replay_dictionaries_are_identical(host: Any) -> None:
    """Every serialized field, not just type/seq, must agree for one task."""
    live = await collect(host)
    replay = await chat_service.get_task_updates(live[0]["task_id"], 0, host.target.id)
    assert [event.model_dump(exclude_none=True) for event in replay.events] == live
    assert replay.replay_state == "complete"


async def test_nonstreaming_turns_share_exclusion_with_detached_stream(
    host: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A JSON turn cannot overwrite an overlapping detached streaming turn."""
    started = asyncio.Event()
    release = asyncio.Event()
    original = host.rt._stream

    async def held_stream(graph_input: Any, config: Any):
        started.set()
        await release.wait()
        async for chunk in original(graph_input, config):
            yield chunk

    monkeypatch.setattr(host.rt, "_stream", held_stream)
    bridge = await chat_service.start_chat_stream(host.db, host.target, host.messages, user_id=1, username="owner")
    bridge.disconnect()
    await started.wait()
    pending = asyncio.create_task(host.rt.ainvoke([Message(role="user", content="second")], session_id=host.target.id))
    await asyncio.sleep(0)
    assert not pending.done()
    release.set()
    await asyncio.gather(*chat_service._detached_tasks)
    response = await pending
    assert [message.content for message in response] == ["query", " answer \n", "second", " answer \n"]
