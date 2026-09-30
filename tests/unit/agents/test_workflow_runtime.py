"""Unit tests for the chatflow wrapper graph + WorkflowAppRuntime (Phase 3).

Zero real network / zero real LLM / zero real workflow engine: the registry
is a fake recording every ``execute_workflow`` payload, the wrapper graph uses
``MemorySaver`` for real message accumulation + replay, and ``memory_service``
is stubbed. These tests retain the runtime and checkpoint contracts while the wrapper
projects explicit query/history and uses only normalized output.answer.
"""

import asyncio
from collections.abc import Generator
from contextlib import nullcontext
from datetime import datetime
from typing import Any

import pytest
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langgraph.checkpoint.memory import MemorySaver

from app.models.agent_assets import AgentApp
from app.schemas import Message
from app.services.agents import agent_apps_service, chatflow_graph, runtime
from app.services.agents.chatflow_graph import build_chatflow_graph
from app.services.agents.workflow_bridge import (
    get_workflow_registry,
    reset_workflow_registry,
    set_workflow_registry,
)
from app.workflow.dsl import FeaturesConfig, MemoryConfig, Node, WorkflowDefinition
from app.workflow.registry import RunResult
from app.workflow.ports import RunContext

pytestmark = pytest.mark.unit


# ---------------------------------------------------------------------------
# Fakes & fixtures
# ---------------------------------------------------------------------------


class FakeRegistry:
    """Records each ``execute_workflow`` payload and replays a canned output."""

    def __init__(
        self,
        *,
        output_messages: list[BaseMessage] | None = None,
        output: dict[str, Any] | None = None,
        status: str = "success",
        error_message: str | None = None,
    ) -> None:
        """Bind the canned reply / status this fake replays on every call."""
        self.calls: list[dict[str, Any]] = []
        self.contexts: list[RunContext | None] = []
        self._output_messages = output_messages
        self._output = output
        self._status = status
        self._error_message = error_message
        self.fail_next = False

    def has_workflow(self, workflow_id: str) -> bool:
        return True

    def execute_workflow(
        self, workflow_id: str, input_data: dict[str, Any], *, run_ctx: RunContext | None = None
    ) -> RunResult:
        self.calls.append(input_data)
        self.contexts.append(run_ctx)
        if self._output is not None:
            output = dict(self._output)
        elif self._output_messages is not None:
            output = {"answer": self._output_messages[-1].content}
        else:
            output = {}
        now = datetime.now()
        status = "failed" if self.fail_next else self._status
        self.fail_next = False
        return RunResult(
            workflow_id=workflow_id,
            run_id="run-fixed",
            output=output,
            execution_logs=[],
            started_at=now,
            finished_at=now,
            status=status,  # type: ignore[arg-type]
            error_message="boom" if status == "failed" else self._error_message,
        )


@pytest.fixture(autouse=True)
def reset_bridge(monkeypatch: pytest.MonkeyPatch) -> Generator[None, None, None]:
    """Isolate the module-level registry bridge between tests."""
    reset_workflow_registry()
    monkeypatch.setattr(
        chatflow_graph,
        "execute_pinned_host_workflow",
        lambda workflow_id, version, payload, *, run_ctx=None: get_workflow_registry().execute_workflow(
            workflow_id, payload, run_ctx=run_ctx
        ),
    )
    monkeypatch.setattr(chatflow_graph, "Session", lambda *args: nullcontext(None))
    monkeypatch.setattr(
        chatflow_graph,
        "_load_published_chat_snapshot",
        lambda session, workflow_id, version: (
            WorkflowDefinition(
                workflow_id=workflow_id,
                version=version,
                kind="chat",
                status="published",
                entry_point="reply",
                nodes=[Node(key="reply", type="python", config={})],
                features=FeaturesConfig(memory=MemoryConfig(enabled=True)),
            ),
            "hash",
        ),
    )
    yield
    reset_workflow_registry()


@pytest.fixture(autouse=True)
def mock_memory(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Stub memory_service.add/search so the fire-and-forget write is inert."""
    record: dict[str, Any] = {"add_calls": [], "search_calls": []}

    async def fake_add(user_id: str | None, messages: list[dict], metadata: dict | None = None) -> None:
        record["add_calls"].append((user_id, messages, metadata))

    async def fake_search(user_id: str | None, query: str) -> str:
        record["search_calls"].append((user_id, query))
        return ""

    monkeypatch.setattr(runtime.memory_service, "add", fake_add)
    monkeypatch.setattr(runtime.memory_service, "search", fake_search)
    return record


def _make_app(**overrides: Any) -> AgentApp:
    """Build a published workflow-engine AgentApp row."""
    defaults: dict[str, Any] = {
        "name": "chatflow-demo",
        "system_prompt": "",
        "skill_names": [],
        "subagent_names": [],
        "interrupt_on": {},
        "engine": "workflow",
        "workflow_id": "wf-1",
        "workflow_version": 1,
        "status": "published",
        "version": 1,
    }
    defaults.update(overrides)
    return AgentApp(**defaults)


def _make_runtime(registry: FakeRegistry, *, app: AgentApp | None = None) -> tuple[Any, FakeRegistry]:
    """Wire a fake registry into a WorkflowAppRuntime over a real MemorySaver."""
    set_workflow_registry(registry)  # type: ignore[arg-type]
    saver = MemorySaver()
    cfg = app or _make_app()
    graph = build_chatflow_graph(cfg.workflow_id or "wf-1", saver, workflow_version=cfg.workflow_version)
    rt = runtime.WorkflowAppRuntime(app_cfg=cfg, graph=graph, checkpointer=saver)
    return rt, registry


async def _drain_pending() -> None:
    """Let fire-and-forget background tasks (memory add) complete."""
    for _ in range(5):
        await asyncio.sleep(0)


# ---------------------------------------------------------------------------
# Explicit Answer projection
# ---------------------------------------------------------------------------


def test_reply_uses_explicit_answer_even_with_trailing_ai() -> None:
    """Reply uses explicit answer even with trailing ai."""
    registry = FakeRegistry(output={"answer": "explicit", "messages": [AIMessage(content="wrong")]})
    rt, _ = _make_runtime(registry)
    result = asyncio.run(rt.ainvoke([Message(role="user", content="q")], session_id="explicit", user_id="1"))
    assert result[-1].content == "explicit"


@pytest.mark.parametrize("output", [{"foo": "bar"}, {"messages": [HumanMessage(content="only human")]}])
def test_reply_rejects_json_fallback(output: dict[str, Any]) -> None:
    """Reply rejects json fallback."""
    rt, _ = _make_runtime(FakeRegistry(output=output))
    with pytest.raises(ValueError, match="answer"):
        asyncio.run(rt.ainvoke([Message(role="user", content="q")], session_id="bad", user_id="1"))


def test_reply_rejects_structured_ai_fallback() -> None:
    """Reply rejects structured ai fallback."""
    rt, _ = _make_runtime(
        FakeRegistry(output={"messages": [AIMessage(content=[{"type": "text", "text": "part one"}])]})
    )
    with pytest.raises(ValueError, match="answer"):
        asyncio.run(rt.ainvoke([Message(role="user", content="q")], session_id="bad", user_id="1"))


# ---------------------------------------------------------------------------
# ainvoke — reply projection + stateless replay (D2)
# ---------------------------------------------------------------------------


def test_ainvoke_returns_assistant_reply() -> None:
    """One turn returns the workflow reply as the trailing assistant message."""
    registry = FakeRegistry(output_messages=[HumanMessage(content="q"), AIMessage(content="hi")])
    rt, _ = _make_runtime(registry)

    result = asyncio.run(rt.ainvoke([Message(role="user", content="hi")], session_id="s1", user_id="1"))

    assert result[-1].role == "assistant"
    assert result[-1].content == "hi"
    # The workflow boundary receives only the private chat payload.
    assert registry.calls == [{"query": "hi", "history": []}]


def test_second_turn_replays_prior_ai_message() -> None:
    """Stateless replay: turn 2 re-feeds the accumulated history incl. the AI reply."""
    registry = FakeRegistry(output_messages=[AIMessage(content="hi")])
    rt, _ = _make_runtime(registry)

    asyncio.run(rt.ainvoke([Message(role="user", content="first")], session_id="s2", user_id="1"))
    asyncio.run(rt.ainvoke([Message(role="user", content="second")], session_id="s2", user_id="1"))

    assert len(registry.calls) == 2
    assert registry.calls[1] == {
        "query": "second",
        "history": [{"role": "user", "content": "first"}, {"role": "assistant", "content": "hi"}],
    }


def test_each_chat_turn_passes_fresh_session_context_and_turn_history() -> None:
    """A shared checkpoint session yields distinct audited roots with exact replayed inputs."""
    registry = FakeRegistry(output_messages=[AIMessage(content="hi")])
    set_workflow_registry(registry)  # type: ignore[arg-type]
    graph = build_chatflow_graph("wf-1", MemorySaver(), workflow_version=1)
    config = {"configurable": {"thread_id": "session-a"}, "metadata": {"user_id": 17, "username": "ada"}}

    async def invoke_twice() -> None:
        await graph.ainvoke({"messages": [HumanMessage(content="hello")]}, config=config)
        await graph.ainvoke({"messages": [HumanMessage(content="next")]}, config=config)

    asyncio.run(invoke_twice())

    assert len(registry.contexts) == 2
    first, second = registry.contexts
    assert first is not None and second is not None
    assert first.run_id != second.run_id
    assert [ctx.session_id for ctx in (first, second)] == ["session-a", "session-a"]
    assert all(
        ctx.workflow_id == "wf-1" and ctx.trigger == "chat" and ctx.mode == "release" for ctx in (first, second)
    )
    assert [ctx.created_by for ctx in (first, second)] == ["ada", "ada"]
    assert registry.calls[0] == {"query": "hello", "history": []}
    assert registry.calls[1] == {
        "query": "next",
        "history": [{"role": "user", "content": "hello"}, {"role": "assistant", "content": "hi"}],
    }
    assert all(set(call) == {"query", "history"} for call in registry.calls)


def test_stream_and_failed_turn_get_independent_contexts() -> None:
    """Streaming reaches the same seam, and a failed turn cannot leak its context."""
    registry = FakeRegistry(output_messages=[AIMessage(content="hi")])
    set_workflow_registry(registry)  # type: ignore[arg-type]
    graph = build_chatflow_graph("wf-1", MemorySaver(), workflow_version=1)
    rt = runtime.WorkflowAppRuntime(app_cfg=_make_app(), graph=graph, checkpointer=None)
    config = rt._build_config("session-b", "17", "ada")

    async def invoke_all() -> list[runtime.StreamChunk]:
        await rt._run({"messages": [HumanMessage(content="first")]}, config)
        registry.fail_next = True
        with pytest.raises(RuntimeError, match="boom"):
            await rt._run({"messages": [HumanMessage(content="failed")]}, config)
        chunks = [chunk async for chunk in rt._stream({"messages": [HumanMessage(content="streamed")]}, config)]
        return chunks

    chunks = asyncio.run(invoke_all())
    assert [chunk.content for chunk in chunks] == ["hi"]
    assert len(registry.contexts) == 3
    assert len({ctx.run_id for ctx in registry.contexts if ctx is not None}) == 3
    assert all(
        ctx is not None and ctx.session_id == "session-b" and ctx.created_by == "ada" for ctx in registry.contexts
    )
    assert registry.calls[-1]["query"] == "streamed"
    assert [row["content"] for row in registry.calls[-1]["history"]] == ["first", "hi", "failed"]


def test_ainvoke_failed_run_raises() -> None:
    """A failed RunResult surfaces as an exception (base class logs invoke_failed)."""
    registry = FakeRegistry(output_messages=[AIMessage(content="hi")], status="failed", error_message="boom")
    rt, _ = _make_runtime(registry)

    with pytest.raises(Exception, match="boom"):
        asyncio.run(rt.ainvoke([Message(role="user", content="hi")], session_id="s3", user_id="1"))


# ---------------------------------------------------------------------------
# astream — single coordinator chunk (D4)
# ---------------------------------------------------------------------------


def test_astream_yields_reply_chunk() -> None:
    """Astream yields at least one coordinator chunk carrying the reply text."""
    registry = FakeRegistry(output_messages=[AIMessage(content="hi")])
    rt, _ = _make_runtime(registry)

    async def collect() -> list[Any]:
        chunks: list[Any] = []
        async for chunk in rt.astream([Message(role="user", content="hi")], session_id="s4", user_id="1"):
            chunks.append(chunk)
        return chunks

    chunks = asyncio.run(collect())
    assert chunks, "expected at least one chunk"
    assert all(isinstance(chunk, runtime.StreamChunk) for chunk in chunks)
    assert "hi" in "".join(chunk.content for chunk in chunks)
    assert all(chunk.source == "coordinator" for chunk in chunks if chunk.type == "message")


# ---------------------------------------------------------------------------
# history / clear
# ---------------------------------------------------------------------------


def test_get_chat_history_returns_projected_messages() -> None:
    """History reflects the accumulated thread after a turn."""
    registry = FakeRegistry(output_messages=[AIMessage(content="hi")])
    rt, _ = _make_runtime(registry)

    asyncio.run(rt.ainvoke([Message(role="user", content="hello")], session_id="s5", user_id="1"))
    history = asyncio.run(rt.get_chat_history("s5"))

    roles = [m.role for m in history]
    assert "user" in roles and "assistant" in roles
    assert history[-1].content == "hi"


def test_clear_chat_history_empties_thread() -> None:
    """Clearing drops every checkpoint of the thread."""
    registry = FakeRegistry(output_messages=[AIMessage(content="hi")])
    rt, _ = _make_runtime(registry)

    asyncio.run(rt.ainvoke([Message(role="user", content="hello")], session_id="s6", user_id="1"))
    asyncio.run(rt.clear_chat_history("s6"))

    assert asyncio.run(rt.get_chat_history("s6")) == []


def test_bridge_registry_is_the_fake() -> None:
    """Sanity: the bridge hands the chatflow node the fake registry."""
    registry = FakeRegistry(output_messages=[AIMessage(content="hi")])
    set_workflow_registry(registry)  # type: ignore[arg-type]
    assert get_workflow_registry() is registry


@pytest.mark.parametrize("version", [None, 1])
def test_get_runtime_rejects_legacy_pin_or_deleted_workflow(
    monkeypatch: pytest.MonkeyPatch, version: int | None
) -> None:
    """Unavailable pins are rejected before cache reuse or unrelated model loading."""
    app = _make_app(workflow_version=version)

    async def load_app(*args: Any) -> AgentApp:
        return app

    async def lazy(*args: Any, **kwargs: Any) -> bool:
        return False

    class DeletedSession:
        def get(self, *args: Any, **kwargs: Any) -> None:
            return None

    monkeypatch.setattr(runtime, "_load_agent_app", load_app)
    monkeypatch.setattr(agent_apps_service, "ensure_user_workspace_up_to_date", lazy)
    with pytest.raises(ValueError, match="republish|not found"):
        asyncio.run(runtime.get_runtime(DeletedSession(), 1, user_id=1))


def test_workflow_runtime_cache_includes_version_even_for_same_hash(monkeypatch: pytest.MonkeyPatch) -> None:
    """Re-publishing identical content rebuilds the runtime; unchanged pins reuse it."""
    app = _make_app(id=777, workflow_version=1)
    available = True

    async def load_app(*args: Any) -> AgentApp:
        return app

    async def lazy(*args: Any, **kwargs: Any) -> bool:
        return False

    async def checkpointer() -> None:
        return None

    def snapshot(*args: Any) -> tuple[Any, str]:
        if not available:
            raise ValueError("workflow not found")
        return WorkflowDefinition(
            workflow_id=app.workflow_id, version=app.workflow_version, kind="chat", status="published",
            entry_point="reply", nodes=[Node(key="reply", type="llm", is_answer=True)],
            features=FeaturesConfig(streaming=app.workflow_version == 2),
        ), "same-body-hash"

    monkeypatch.setattr(runtime, "_load_agent_app", load_app)
    monkeypatch.setattr(agent_apps_service, "ensure_user_workspace_up_to_date", lazy)
    monkeypatch.setattr(runtime, "_load_published_chat_snapshot", snapshot)
    monkeypatch.setattr(runtime, "_build_checkpointer", checkpointer)
    runtime._runtime_cache.clear()
    try:
        first = asyncio.run(runtime.get_runtime(None, 777, user_id=1))
        assert asyncio.run(runtime.get_runtime(None, 777, user_id=1)) is first
        old_key = next(iter(runtime._runtime_cache))
        app.workflow_version = 2
        second = asyncio.run(runtime.get_runtime(None, 777, user_id=1))
        assert second is not first
        assert first._workflow_stream_pin == (app.workflow_id, 1, False)
        assert second._workflow_stream_pin == (app.workflow_id, 2, True)
        assert next(iter(runtime._runtime_cache)) != old_key
        available = False
        with pytest.raises(ValueError, match="not found"):
            asyncio.run(runtime.get_runtime(None, 777, user_id=1))
    finally:
        runtime._runtime_cache.clear()
