"""Pinned chat session wrapper with explicit memory and normalized Answer."""

import uuid
from contextlib import nullcontext
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Annotated, Any, TypedDict

from fastapi.concurrency import run_in_threadpool
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.runnables.config import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph, add_messages
from langgraph.graph.state import CompiledStateGraph

from sqlmodel import Session

from app.core.logging import logger

from app.services.agents.workflow_bridge import _load_published_chat_snapshot, execute_pinned_host_workflow
from app.services.database import database_service
from app.workflow._events import use_run_event_sink
from app.workflow.ports import EventSink, RunContext
from app.workflow.registry import RunResult


@dataclass
class _ChatStreamTurn:
    """Private per-turn handoff; never part of serializable graph config/state."""

    run_id: str
    sink: EventSink | None = None
    result: RunResult | None = None


_CHAT_STREAM_TURN: ContextVar[_ChatStreamTurn | None] = ContextVar("chat_stream_turn", default=None)


class ChatflowState(TypedDict):
    """Wrapper-graph state: a single additively reduced ``messages`` channel."""

    messages: Annotated[list[BaseMessage], add_messages]


def _execute_chat_turn(workflow_id: str, version: int, messages: list[BaseMessage], run_ctx: RunContext) -> RunResult:
    """Project session history under the exact published root used by execution.

    Both snapshot reads and synchronous execution stay in the worker. Only the
    immutable version captured by the wrapper is read, never the mutable App.
    """
    current_index = next((i for i in range(len(messages) - 1, -1, -1) if isinstance(messages[i], HumanMessage)), None)
    if current_index is None:
        raise ValueError("chat query requires a HumanMessage")
    query = messages[current_index].content
    if not isinstance(query, str) or not query.strip():
        raise ValueError("chat query must be non-empty plain text")

    with Session(database_service.engine) as session:
        definition, _ = _load_published_chat_snapshot(session, workflow_id, version)
    memory = definition.features.memory
    history: list[dict[str, str]] = []
    if memory is not None and memory.enabled:
        for message in messages[:current_index]:
            if not isinstance(message, (HumanMessage, AIMessage)):
                continue
            if not isinstance(message.content, str):
                raise ValueError("chat history must contain plain text")
            history.append(
                {"role": "user" if isinstance(message, HumanMessage) else "assistant", "content": message.content}
            )
        if memory.strategy == "window":
            if memory.window is None or memory.window <= 0:
                raise ValueError("chat memory window must be positive")
            history = history[-memory.window :]
    turn = _CHAT_STREAM_TURN.get()
    with use_run_event_sink(turn.sink) if turn is not None and turn.sink is not None else nullcontext():
        result = execute_pinned_host_workflow(
            workflow_id, version, {"query": query, "history": history}, run_ctx=run_ctx
        )
    if turn is not None:
        turn.result = result
    return result


def build_chatflow_graph(
    workflow_id: str, checkpointer: BaseCheckpointSaver | None, *, workflow_version: int | None = None
) -> CompiledStateGraph:
    """Compile a conversation wrapper bound to an immutable published chat pin.

    Checkpoints retain the full transcript; the workflow receives only the
    current query and explicitly configured prior history. Its normalized
    output.answer is the sole source of the single outgoing AIMessage.
    """
    if workflow_version is None:
        raise ValueError("workflow AgentApp has no version pin; republish the AgentApp")
    version = workflow_version

    async def chatflow(state: ChatflowState, config: RunnableConfig) -> dict[str, Any]:
        configurable = config.get("configurable") or {}
        metadata = config.get("metadata") or {}
        session_id = configurable.get("thread_id")
        username = metadata.get("username")
        user_id = metadata.get("user_id")
        turn = _CHAT_STREAM_TURN.get()
        run_ctx = RunContext(
            run_id=turn.run_id if turn is not None else uuid.uuid4().hex,
            workflow_id=workflow_id,
            session_id=str(session_id) if session_id is not None else None,
            trigger="chat",
            mode="release",
            created_by=str(username or user_id) if username or user_id is not None else None,
        )
        result = await run_in_threadpool(
            _execute_chat_turn,
            workflow_id,
            version,
            list(state["messages"]),
            run_ctx,
        )
        if result.status == "failed":
            logger.warning(
                "chatflow_workflow_failed",
                workflow_id=workflow_id,
                run_id=result.run_id,
                error_message=result.error_message,
            )
            raise RuntimeError(f"workflow '{workflow_id}' execution failed: {result.error_message}")
        reply = result.output.get("answer")
        if not isinstance(reply, str) or not reply.strip():
            raise ValueError("chat workflow answer must be non-empty plain text")
        logger.debug("chatflow_turn_completed", workflow_id=workflow_id, run_id=result.run_id)
        return {"messages": [AIMessage(content=reply)]}

    builder = StateGraph(ChatflowState)
    builder.add_node("chatflow", chatflow)
    builder.add_edge(START, "chatflow")
    builder.add_edge("chatflow", END)
    return builder.compile(checkpointer=checkpointer)
