"""Pinned chat memory is a private projection, never a transcript mutation."""

from contextlib import nullcontext
from datetime import datetime
import asyncio
from typing import Any

import pytest
from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langgraph.checkpoint.memory import MemorySaver

from app.services.agents import chatflow_graph
from app.workflow.dsl import FeaturesConfig, MemoryConfig, Node, WorkflowDefinition
from app.workflow.registry import RunResult
from app.workflow.graph_builder import build_initial_state
from tests.unit.workflow.nodes.test_llm_node import FakeLLM, make_fake_deps, make_node

pytestmark = pytest.mark.unit


@pytest.fixture(name="chat_boundary")
def _chat_boundary(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Replace external DB/execution IO, retaining the real wrapper and checkpoints."""
    boundary: dict[str, Any] = {"calls": [], "loads": [], "memory": MemoryConfig(enabled=True)}

    def load(session: Any, workflow_id: str, version: int) -> tuple[WorkflowDefinition, str]:
        boundary["loads"].append((workflow_id, version))
        return WorkflowDefinition(
            workflow_id=workflow_id,
            entry_point="reply",
            version=version,
            kind="chat",
            status="published",
            features=FeaturesConfig(memory=boundary["memory"]),
            nodes=[Node(key="reply", type="python", config={})],
            edges=[],
        ), "hash"

    def execute(workflow_id: str, version: int, payload: dict[str, Any], **kwargs: Any) -> RunResult:
        boundary["calls"].append((workflow_id, version, payload, kwargs["run_ctx"]))
        return RunResult(
            workflow_id=workflow_id,
            run_id="run",
            output=boundary.get("output", {"answer": " reply \n"}),
            execution_logs=[],
            started_at=datetime.now(),
            finished_at=datetime.now(),
            status=boundary.get("status", "success"),
            error_message="failure",
        )

    monkeypatch.setattr(chatflow_graph, "Session", lambda *args: nullcontext(None), raising=False)
    monkeypatch.setattr(chatflow_graph, "_load_published_chat_snapshot", load, raising=False)
    monkeypatch.setattr(chatflow_graph, "execute_pinned_host_workflow", execute, raising=False)
    return boundary


@pytest.mark.parametrize(
    ("memory", "expected"),
    [
        (None, []),
        (MemoryConfig(enabled=False), []),
        (MemoryConfig(enabled=True, strategy="window", window=6), ["2", "3", "4", "5", "6", "7"]),
        (MemoryConfig(enabled=True, strategy="full"), ["0", "1", "2", "3", "4", "5", "6", "7"]),
    ],
)
def test_memory_projects_prior_messages_without_altering_transcript(
    chat_boundary: dict[str, Any], memory: MemoryConfig | None, expected: list[str]
) -> None:
    """Memory projects prior messages without altering transcript."""
    async def run() -> None:
        chat_boundary["memory"] = memory
        graph = chatflow_graph.build_chatflow_graph("chat", MemorySaver(), workflow_version=7)
        prior = [HumanMessage(content=str(i)) if i % 2 == 0 else AIMessage(content=str(i)) for i in range(8)]
        messages = [
            SystemMessage(content="system"),
            *prior,
            ToolMessage(content="tool", tool_call_id="t"),
            HumanMessage(content=" query \n"),
        ]
        config = {"configurable": {"thread_id": "s"}}
        result = await graph.ainvoke({"messages": messages}, config)
        workflow_id, version, payload, context = chat_boundary["calls"][0]
        assert (workflow_id, version) == ("chat", 7)
        assert chat_boundary["loads"] == [("chat", 7)]
        assert set(payload) == {"query", "history"}
        assert payload["query"] == " query \n"
        assert [row["content"] for row in payload["history"]] == expected
        assert all(
            row["role"] == ("user" if int(row["content"]) % 2 == 0 else "assistant") for row in payload["history"]
        )
        assert context.session_id == "s"
        assert [m.content for m in result["messages"]] == [m.content for m in messages] + [" reply \n"]
        saved = await graph.aget_state(config)
        assert len(saved.values["messages"]) == len(messages) + 1

    asyncio.run(run())


def test_disabled_memory_still_retains_prior_turns(chat_boundary: dict[str, Any]) -> None:
    """Disabled memory still retains prior turns."""
    async def run() -> None:
        chat_boundary["memory"] = MemoryConfig(enabled=False)
        graph = chatflow_graph.build_chatflow_graph("chat", MemorySaver(), workflow_version=7)
        config = {"configurable": {"thread_id": "s"}}
        await graph.ainvoke({"messages": [HumanMessage(content="first")]}, config)
        result = await graph.ainvoke({"messages": [HumanMessage(content="second")]}, config)
        assert chat_boundary["calls"][1][2] == {"query": "second", "history": []}
        assert [m.content for m in result["messages"]] == ["first", " reply \n", "second", " reply \n"]

    asyncio.run(run())


@pytest.mark.parametrize("explicit", [False, True])
def test_prompt_only_receives_history_when_explicitly_referenced(explicit: bool) -> None:
    """The private history channel must never be prepended to default model messages."""
    fake = FakeLLM()
    prompt = "${sys.history_text}\n${input.query}" if explicit else {"ref": ["input", "query"]}
    node = make_node(inputs={"user_prompt": prompt}, deps=make_fake_deps(fake))
    definition = WorkflowDefinition(
        workflow_id="chat", kind="chat", entry_point="llm1", nodes=[Node(key="llm1", type="llm", config={})]
    )
    state = build_initial_state(
        definition, {"query": "current", "history": [{"role": "user", "content": "prior"}]}, secrets_env={}
    )
    node.build_runnable().invoke(state)
    assert [message.content for message in fake.calls[0]] == (
        ["", 'user: "prior"\ncurrent'] if explicit else ["", "current"]
    )
