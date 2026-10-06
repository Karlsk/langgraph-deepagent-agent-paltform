"""Only the explicit normalized Answer may become a wrapper AIMessage."""

import asyncio
from typing import Any

import pytest
from langchain_core.messages import AIMessage, HumanMessage

from app.services.agents import chatflow_graph
from tests.unit.agents.test_chatflow_memory import _chat_boundary  # noqa: F401 — shared fixture

pytestmark = pytest.mark.unit


def test_exactly_one_answer_preserves_text(chat_boundary: dict[str, Any]) -> None:
    """Exactly one answer preserves text."""
    async def run() -> None:
        chat_boundary["output"] = {"answer": " answer \n", "messages": [AIMessage(content="wrong")]}
        graph = chatflow_graph.build_chatflow_graph("chat", None, workflow_version=7)
        result = await graph.ainvoke({"messages": [HumanMessage(content="query")]})
        assert len(result["messages"]) == 2
        assert isinstance(result["messages"][-1], AIMessage)
        assert result["messages"][-1].content == " answer \n"

    asyncio.run(run())


@pytest.mark.parametrize("answer", [None, "", " \n", 3, [{"type": "text", "text": "not plain"}]])
def test_invalid_answer_never_falls_back(chat_boundary: dict[str, Any], answer: Any) -> None:
    """Invalid answer never falls back."""
    async def run() -> None:
        chat_boundary["output"] = {"messages": [AIMessage(content="fallback")], "other": "json"}
        if answer is not None:
            chat_boundary["output"]["answer"] = answer
        graph = chatflow_graph.build_chatflow_graph("chat", None, workflow_version=7)
        with pytest.raises(ValueError, match="answer"):
            await graph.ainvoke({"messages": [HumanMessage(content="query")]})

    asyncio.run(run())


@pytest.mark.parametrize("content", ["", " \n", [{"type": "text", "text": "multimodal"}], ["fragment"]])
def test_invalid_current_query_is_rejected_before_execution(chat_boundary: dict[str, Any], content: Any) -> None:
    """Invalid current query is rejected before execution."""
    async def run() -> None:
        graph = chatflow_graph.build_chatflow_graph("chat", None, workflow_version=7)
        with pytest.raises(ValueError, match="query"):
            await graph.ainvoke(
                {"messages": [HumanMessage(content="old"), AIMessage(content="prior"), HumanMessage(content=content)]}
            )
        assert chat_boundary["calls"] == []

    asyncio.run(run())


def test_missing_human_query_fails(chat_boundary: dict[str, Any]) -> None:
    """Missing human query fails."""
    async def run() -> None:
        graph = chatflow_graph.build_chatflow_graph("chat", None, workflow_version=7)
        with pytest.raises(ValueError, match="query"):
            await graph.ainvoke({"messages": [AIMessage(content="not a user query")]})
        assert chat_boundary["calls"] == []

    asyncio.run(run())


def test_unpinned_wrapper_fails_closed() -> None:
    """Unpinned wrapper fails closed."""
    with pytest.raises(ValueError, match="pin|republish"):
        chatflow_graph.build_chatflow_graph("chat", None)
