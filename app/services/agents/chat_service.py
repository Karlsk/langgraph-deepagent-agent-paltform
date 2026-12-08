"""Chat service for the G4 interaction layer (spec-g4-chat §10.1).

Function-style service (same-package sibling of ``sessions_service``) owning
the five chat responsibilities: the non-streaming auto-approve loop with
RunTracer persistence and the naming hook (§4.4/§7.2/§8), the SSE stream
generator with typed frames and heartbeat comments (§4.1), the L2 row
history projection with pending-interrupt pull-along (§5.3/§6.1), the
disaster rebuild orchestration (§6.2) and the chat trace query (§7.3).
Dependency direction is one-way:
``api -> chat_service -> (runtime / context_store-via-sessions_service /
session_naming / run_tracer)``.
"""

from __future__ import annotations

import asyncio
import json
import time
from collections.abc import AsyncGenerator
from typing import Any, Optional, cast
from uuid import uuid4

from fastapi.concurrency import run_in_threadpool
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from sqlmodel import Session as DBSession
from sqlmodel import col, select

from app.core.cache import InMemoryCacheService, ValkeyCacheService
from app.core.config import settings
from app.core.logging import logger
from app.models.agent_assets import AgentApp
from app.models.session import Session
from app.models.subagent_trace import SubAgentTrace
from app.schemas.chat import (
    ActionRequest,
    ChatResponse,
    ChatTraceItem,
    HistoryItem,
    InterruptPayload,
    Message,
    MessagesResponse,
    RebuildResult,
    StreamEvent,
    TaskStatusResponse,
    TaskUpdatesResponse,
)
from app.services.agents import runtime, session_naming, sessions_service
from app.services.agents import task_buffer
from app.services.agents.chatflow_graph import _CHAT_STREAM_TURN, _ChatStreamTurn
from app.services.agents.run_tracer import RunTracer
from app.services.agents.stream_bridge import RunEventBridge
from app.services.database import database_service

# SSE heartbeat interval (spec-g4-chat §4.1): comment frames keep proxies
# from dropping an idle connection during minute-long tool executions.
_HEARTBEAT_SECONDS = 15.0

# Strong references to detached pump tasks so they aren't GC'd when the
# SSE generator exits.  Each task removes itself in its ``finally`` block.
_detached_tasks: set[asyncio.Task] = set()


class ChatServiceError(ValueError):
    """Base class for chat business errors the API layer maps to HTTP codes."""


class ChatStreamUnavailableError(RuntimeError):
    """Strict task initialization was not confirmed (HTTP 503)."""


class NothingToRebuildError(ChatServiceError):
    """L2 has no readable rows to rebuild from (API maps to 422)."""


class InterruptPendingError(ChatServiceError):
    """Thread paused on an interrupt; resolve it before rebuilding (API: 409)."""


def _last_user_content(messages: list[Message]) -> str:
    """Content of the last user turn (trace ``prompt`` field)."""
    for message in reversed(messages):
        if message.role == "user":
            return message.content
    return ""


def _app_name(target: Session, app_row: Optional[AgentApp]) -> str:
    """AgentApp name for the trace row; degenerates safely for orphan rows."""
    if app_row is not None:
        return app_row.name
    return f"app-{target.agent_app_id}"


def _persist_chat_trace(
    db: DBSession,
    *,
    session_id: str,
    name: str,
    model_name: str,
    status: str,
    prompt: str,
    turns: int,
    duration_seconds: float,
    final_message: str,
    events: list[dict[str, Any]],
    error: Optional[str],
    created_by: Optional[str],
) -> None:
    """Persist one chat-round trace row behind ``CHAT_TRACE_ENABLED`` (§7.2).

    Never raises: a broken trace write must not mask the chat outcome.
    """
    if not settings.CHAT_TRACE_ENABLED:
        return
    try:
        row = SubAgentTrace(
            name=name,
            status=status,
            prompt=prompt,
            model=model_name,
            turns=turns,
            duration_seconds=duration_seconds,
            final_message=final_message,
            events=events,
            error=error,
            created_by=created_by,
            source="chat",
            session_id=session_id,
        )
        db.add(row)
        db.commit()
        logger.info(
            "chat_trace_persisted",
            session_id=session_id,
            status=status,
            trace_id=row.id,
            event_count=len(events),
        )
    except Exception:  # noqa: BLE001 — trace persistence must never mask the outcome
        logger.exception("chat_trace_persist_failed", session_id=session_id, status=status)
        try:
            db.rollback()
        except Exception:  # noqa: BLE001, S110 — best-effort rollback
            pass


def _finish_round_trace(
    db: DBSession,
    *,
    tracer: RunTracer,
    session_id: str,
    name: str,
    model_name: str,
    status: str,
    prompt: str,
    duration_seconds: float,
    final_message: str,
    error: Optional[str],
    created_by: Optional[str],
) -> None:
    """Close the tracer's event stream and persist the round trace row."""
    turns = tracer.llm_call_count
    events = tracer.finish(
        "success" if status == "success" else "error",
        [],
        turns=turns,
        duration_seconds=duration_seconds,
        error=error,
    )
    _persist_chat_trace(
        db,
        session_id=session_id,
        name=name,
        model_name=model_name,
        status=status,
        prompt=prompt,
        turns=turns,
        duration_seconds=duration_seconds,
        final_message=final_message,
        events=events,
        error=error,
        created_by=created_by,
    )


# ---------------------------------------------------------------------------
# D1: chat() non-streaming with auto-approve (§4.4)
# ---------------------------------------------------------------------------


def _new_assistant(reply: list[Message], pre_history: list[Message]) -> list[Message]:
    """Project THIS turn's new assistant replies from the full thread reply.

    ``ainvoke`` returns the whole projected thread (prior turns included,
    §4.5); the prefix aligned with the turn-start history is dropped so the
    frontend never double-renders earlier turns. A mid-turn compression
    rewrites the projection (history collapses into a summary message) so the
    prefix no longer matches — degrade to the trailing assistant reply,
    which after compression is exactly the turn's final answer.

    Args:
        reply: Full projected thread returned by ``ainvoke``.
        pre_history: Projected thread history captured before the invoke.

    Returns:
        The assistant Messages produced during this turn.
    """
    if reply[: len(pre_history)] == pre_history:
        return [m for m in reply[len(pre_history) :] if m.role == "assistant"]
    return [m for m in reply if m.role == "assistant"][-1:]


async def chat(
    db: DBSession,
    target: Session,
    messages: list[Message],
    *,
    user_id: int,
    username: Optional[str],
) -> ChatResponse:
    """Run one non-streaming turn with interrupt auto-approval (§4.4).

    Every interrupt is resumed with all-approve decisions until the turn
    completes or ``CHAT_AUTO_APPROVE_MAX_ROUNDS`` is hit — in the limit case
    the response carries the interrupt projection and the thread stays
    paused. Each round mounts a shared RunTracer (§7.2) and lands a trace
    row; the naming hook fires before execution (§8).
    """
    if target.agent_app_id is None:
        raise ChatServiceError("session has no bound agent app")
    rt = await runtime.get_runtime(db, target.agent_app_id, user_id=user_id)
    app_row = db.get(AgentApp, target.agent_app_id) if target.agent_app_id is not None else None
    model_ref = app_row.model if app_row is not None else None
    await session_naming.maybe_name_session(db, target.id, target.name, messages, model_name=model_ref)

    model_name = rt._model_label()  # noqa: SLF001 — same package: resolved upstream model id
    app_name = _app_name(target, app_row)
    tracer = RunTracer(model_name=model_name)
    started = time.perf_counter()
    prompt = _last_user_content(messages)

    accumulated: list[Message] = []
    interrupt: Optional[InterruptPayload] = None
    try:
        pre_history = await rt.get_chat_history(target.id)
        reply = await rt.ainvoke(
            messages,
            session_id=target.id,
            user_id=str(user_id),
            username=username,
            extra_callbacks=[tracer],
        )
        pending = await rt.get_pending_interrupt(target.id)
        if pending is None:
            accumulated.extend(_new_assistant(reply, pre_history))
        rounds = 0
        while pending is not None:
            rounds += 1
            if rounds > settings.CHAT_AUTO_APPROVE_MAX_ROUNDS:
                interrupt = InterruptPayload(**pending)
                logger.warning(
                    "chat_auto_approve_limit_exceeded",
                    session_id=target.id,
                    rounds=rounds,
                )
                break
            decisions = [{"type": "approve"} for _ in pending.get("action_requests", [])]
            resume = Message(role="user", content=json.dumps({"decisions": decisions}))
            pre_history = await rt.get_chat_history(target.id)
            reply = await rt.ainvoke(
                [resume],
                session_id=target.id,
                user_id=str(user_id),
                username=username,
                extra_callbacks=[tracer],
            )
            pending = await rt.get_pending_interrupt(target.id)
            if pending is None:
                accumulated.extend(_new_assistant(reply, pre_history))
    except Exception as exc:
        error = f"{type(exc).__name__}: {exc}"
        _finish_round_trace(
            db,
            tracer=tracer,
            session_id=target.id,
            name=app_name,
            model_name=model_name,
            status="error",
            prompt=prompt,
            duration_seconds=time.perf_counter() - started,
            final_message="",
            error=error,
            created_by=username,
        )
        raise

    final_message = accumulated[-1].content if accumulated else ""
    _finish_round_trace(
        db,
        tracer=tracer,
        session_id=target.id,
        name=app_name,
        model_name=model_name,
        status="success",
        prompt=prompt,
        duration_seconds=time.perf_counter() - started,
        final_message=final_message,
        error=None,
        created_by=username,
    )
    return ChatResponse(messages=accumulated, interrupt=interrupt)


# ---------------------------------------------------------------------------
# D2: chat_stream() SSE generator (§4.1)
# ---------------------------------------------------------------------------


def _sse_frame(event: StreamEvent) -> str:
    """Serialise one StreamEvent into an SSE data frame."""
    return f"data: {json.dumps(event.model_dump(exclude_none=True))}\n\n"


def _parse_interrupt_projection(content: str) -> Optional[dict[str, Any]]:
    """Parse the interrupt chunk payload back into the §4.2 projection."""
    try:
        parsed = json.loads(content)
    except (TypeError, ValueError):
        return None
    if isinstance(parsed, dict) and isinstance(parsed.get("action_requests"), list) and parsed["action_requests"]:
        return parsed
    return None


def _process_chunk(chunk: Any, *, message_count: int, compressed: bool, interrupted: bool) -> Optional[StreamEvent]:
    """Convert one runtime chunk into a ``StreamEvent`` (shared by SSE + buffered paths)."""
    if chunk.type == "tool_call":
        return StreamEvent(type="tool_call", name=chunk.name, content=chunk.content, source=chunk.source)
    if chunk.type == "summary":
        return StreamEvent(type="summary", summary_text=chunk.content)
    if chunk.type == "interrupt":
        projection = _parse_interrupt_projection(chunk.content)
        if projection is not None:
            return StreamEvent(
                type="interrupt",
                action_requests=[ActionRequest(**action) for action in projection["action_requests"]],
            )
        return StreamEvent(type="error", message="unprojectable interrupt payload")
    if chunk.type == "message":
        return StreamEvent(type="message", content=chunk.content, source=chunk.source)
    return None


async def _open_chat_stream(task: task_buffer.StreamTaskInit, *, require_replay: bool) -> RunEventBridge:
    """Keep an ordinary live connection useful when its optional replay is unavailable."""
    cache = task_buffer.cache_service
    available = (
        isinstance(cache, ValkeyCacheService)
        and cache._client is not None
        or isinstance(cache, InMemoryCacheService)
        and settings.ENVIRONMENT.value in {"development", "test"}
        and not settings.VALKEY_HOST
    )
    if available:
        try:
            if require_replay:
                return await RunEventBridge.create(task)
            return await RunEventBridge.create(task, replay_timeout=settings.VALKEY_SOCKET_TIMEOUT)
        except Exception as exc:  # noqa: BLE001 — replay is optional only for ordinary live SSE
            if require_replay:
                raise ChatStreamUnavailableError("chat stream unavailable") from exc
            logger.exception("agent_live_replay_initialization_failed", task_id=task.task_id)
    if require_replay:
        raise ChatStreamUnavailableError("chat stream unavailable")
    return RunEventBridge.live_only(task.task_id)


async def start_chat_stream(
    db: DBSession,
    target: Session,
    messages: list[Message],
    *,
    user_id: int,
    username: Optional[str],
    require_replay: bool = False,
) -> RunEventBridge:
    """Preflight and launch the sole producer before response iteration."""
    if target.agent_app_id is None:
        raise ChatServiceError("session has no bound agent app")
    rt = await runtime.get_runtime(db, target.agent_app_id, user_id=user_id)
    pin = rt._workflow_stream_pin if isinstance(rt, runtime.WorkflowAppRuntime) else None
    if pin is not None and not _last_user_content(messages).strip():
        raise ChatServiceError("chat query must be non-empty plain text")
    app_row = await run_in_threadpool(db.get, AgentApp, target.agent_app_id)
    model_ref = app_row.model if app_row is not None else None
    await session_naming.maybe_name_session(db, target.id, target.name, messages, model_name=model_ref)
    # Capture scalars before request teardown; the pump never reads request ORM rows.
    session_id, app_name = target.id, _app_name(target, app_row)
    run_id = uuid4().hex if pin is not None else None
    task = task_buffer.StreamTaskInit(
        task_id=uuid4().hex,
        owner_id=user_id,
        session_id=session_id,
        workflow_id=pin[0] if pin else None,
        run_id=run_id,
        workflow_version=pin[1] if pin else None,
    )
    bridge = await _open_chat_stream(task, require_replay=require_replay or isinstance(rt, runtime.WorkflowAppRuntime))
    turn = _ChatStreamTurn(run_id, bridge if pin and pin[2] else None) if run_id else None
    pump = asyncio.create_task(
        _pump_chat_stream(
            rt,
            bridge,
            messages,
            session_id=session_id,
            user_id=user_id,
            username=username,
            app_name=app_name,
            turn=turn,
            enhanced=bool(pin and pin[2]),
        )
    )
    _detached_tasks.add(pump)
    pump.add_done_callback(_detached_tasks.discard)
    return bridge


async def _pump_chat_stream(
    rt: runtime.AgentAppRuntime,
    bridge: RunEventBridge,
    messages: list[Message],
    *,
    session_id: str,
    user_id: int,
    username: str | None,
    app_name: str,
    turn: _ChatStreamTurn | None,
    enhanced: bool,
) -> None:
    """Shared process projector; authoritative Answer waits for outer completion."""
    model_name = rt._model_label()
    tracer = RunTracer(model_name=model_name)
    started = time.perf_counter()
    message_count, compressed, interrupted = 0, False, False
    message_parts: list[str] = []
    stream_error: str | None = None
    token = _CHAT_STREAM_TURN.set(turn)
    try:
        async for chunk in rt.astream(
            messages,
            session_id=session_id,
            user_id=str(user_id),
            username=username,
            extra_callbacks=[tracer],
        ):
            event = _process_chunk(chunk, message_count=message_count, compressed=compressed, interrupted=interrupted)
            if event is None:
                continue
            if chunk.type == "message":
                message_count += 1
                message_parts.append(chunk.content)
                if enhanced:
                    continue
            elif chunk.type == "summary":
                compressed = True
            elif chunk.type == "interrupt":
                interrupted = True
            await bridge.publish(event.model_dump(exclude_none=True))
            if interrupted:
                break
        if enhanced:
            if turn is None or turn.result is None or turn.result.status != "success":
                raise ChatServiceError("workflow answer unavailable")
            answer = turn.result.output.get("answer")
            if not isinstance(answer, str) or not answer.strip():
                raise ChatServiceError("workflow answer unavailable")
            await bridge.publish({"type": "answer_final", "content": answer, "run_id": turn.result.run_id})
    except Exception as exc:  # noqa: BLE001 — detached execution has no HTTP exception channel
        stream_error = f"{type(exc).__name__}: {exc}"
        logger.exception("chat_stream_pump_failed", session_id=session_id)
        try:
            if enhanced:
                await bridge.publish({"type": "answer_reset", "run_id": turn.run_id if turn else None})
            await bridge.publish({"type": "error", "message": "chat execution failed"})
        except Exception:  # noqa: BLE001 — final delivery cannot escape a detached task
            logger.exception("chat_stream_error_delivery_failed", session_id=session_id)
    finally:
        _CHAT_STREAM_TURN.reset(token)
        done: dict[str, Any] = {
            "type": "done",
            "status": "failed" if stream_error else "success",
            "message_count": message_count,
            "compressed": compressed,
            "interrupted": interrupted,
        }
        if turn is not None and turn.result is not None:
            done["workflow_status"] = turn.result.status
        if settings.CHAT_TRACE_ENABLED:

            def persist() -> None:
                with DBSession(database_service.engine) as own_db:
                    _finish_round_trace(
                        own_db,
                        tracer=tracer,
                        session_id=session_id,
                        name=app_name,
                        model_name=model_name,
                        status="error" if stream_error else "success",
                        prompt=_last_user_content(messages),
                        duration_seconds=time.perf_counter() - started,
                        final_message="".join(message_parts),
                        error=stream_error,
                        created_by=username,
                    )

            try:
                await run_in_threadpool(persist)
            except Exception:  # noqa: BLE001 — trace storage never masks delivery
                logger.exception("chat_stream_trace_persist_failed", session_id=session_id)
        try:
            await bridge.finish(done)
        except Exception:  # noqa: BLE001 — final delivery cannot escape a detached task
            logger.exception("chat_stream_finalization_failed", session_id=session_id)


async def stream_frames(bridge: RunEventBridge) -> AsyncGenerator[str, None]:
    """Transport with heartbeats; closing it never owns the business task."""
    iterator = cast(AsyncGenerator[dict[str, Any], None], bridge.events())
    pending: asyncio.Future | None = None
    try:
        while True:
            pending = asyncio.ensure_future(anext(iterator))
            while not pending.done():
                try:
                    await asyncio.wait_for(asyncio.shield(pending), _HEARTBEAT_SECONDS)
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
            try:
                frame = pending.result()
            except StopAsyncIteration:
                return
            yield f"data: {json.dumps(frame)}\n\n"
    except StopAsyncIteration:
        return
    finally:
        bridge.disconnect()
        if pending is not None and not pending.done():
            pending.cancel()
            await asyncio.gather(pending, return_exceptions=True)
        await iterator.aclose()


async def chat_stream(
    db: DBSession,
    target: Session,
    messages: list[Message],
    *,
    user_id: int,
    username: Optional[str],
) -> AsyncGenerator[str, None]:
    """Compatibility generator; HTTP routes await start_chat_stream directly."""
    bridge = await start_chat_stream(db, target, messages, user_id=user_id, username=username)
    async for frame in stream_frames(bridge):
        yield frame


# ---------------------------------------------------------------------------
# D3: get_history() L2 row projection (§5.3/§6.1)
# ---------------------------------------------------------------------------


async def get_history(db: DBSession, target: Session, *, user_id: int) -> MessagesResponse:
    """Project the L2 rows for history rendering + pull the pending interrupt."""
    rows = await sessions_service.read_or_rebuild_l2(target)
    items = []
    for index, row in enumerate(rows):
        row_type = row.get("type")
        if row_type not in ("message", "tool_call", "summary"):
            row_type = "message"  # unknown future row kinds degrade to plain text
        items.append(
            HistoryItem(
                type=row_type,  # pyright: ignore[reportArgumentType]
                seq=int(row.get("seq") or index + 1),
                ts=str(row.get("ts") or ""),
                role=row.get("role"),
                content=row.get("content"),
                name=row.get("name"),
                summary=row.get("summary"),
                source=row.get("source"),
            )
        )

    pending_interrupt: Optional[InterruptPayload] = None
    if target.agent_app_id is not None:
        try:
            rt = await runtime.get_runtime(db, target.agent_app_id, user_id=user_id)
            projection = await rt.get_pending_interrupt(target.id)
            if projection is not None:
                pending_interrupt = InterruptPayload(**projection)
        except ValueError:
            # App deleted/unpublished: history still renders, interrupt state
            # is unreachable (§6.1 degrade).
            logger.info("chat_history_runtime_unavailable", session_id=target.id)
    return MessagesResponse(messages=items, pending_interrupt=pending_interrupt)


# ---------------------------------------------------------------------------
# D4: rebuild() disaster recovery (§6.2)
# ---------------------------------------------------------------------------


async def rebuild(db: DBSession, target: Session, *, user_id: int) -> RebuildResult:
    """Rehydrate the L1 checkpoint from the L2 rows (§6.2).

    Boundary: no readable L2 rows → ``NothingToRebuildError`` (API 422);
    thread paused on an interrupt → ``InterruptPendingError`` (API 409).
    Message rows re-inject verbatim (user→Human, assistant→AI), summary
    rows re-inject as HumanMessage, tool_call rows are skipped (their
    tool_call_id pairing cannot be restored) and counted, and display-only
    subagent rows (non-null ``source``) are skipped to keep the checkpoint
    context clean.
    """
    if target.agent_app_id is None:
        raise ChatServiceError("session has no bound agent app")
    rows = await sessions_service.read_or_rebuild_l2(target)
    if not rows:
        raise NothingToRebuildError("no readable L2 rows to rebuild from")

    rt = await runtime.get_runtime(db, target.agent_app_id, user_id=user_id)
    pending = await rt.get_pending_interrupt(target.id)
    if pending is not None:
        raise InterruptPendingError("thread is paused on an interrupt; resolve it before rebuilding")

    rebuilt: list[BaseMessage] = []
    skipped_tool_calls = 0
    skipped_subagent_messages = 0
    for row in rows:
        row_type = row.get("type")
        content = str(row.get("content") or "")
        if row_type == "tool_call":
            skipped_tool_calls += 1
            continue
        if row.get("source"):
            # Display-only subagent row: never re-inject (§6.2).
            skipped_subagent_messages += 1
            continue
        if row_type == "summary":
            # SummarizationMiddleware's summary_message shape (§6.2)
            rebuilt.append(HumanMessage(content=content))
        elif row.get("role") == "assistant":
            rebuilt.append(AIMessage(content=content))
        else:
            rebuilt.append(HumanMessage(content=content))

    await runtime.delete_thread_checkpoint(target.id)
    await rt.rebuild_thread(target.id, rebuilt)
    return RebuildResult(
        rebuilt_messages=len(rebuilt),
        skipped_tool_calls=skipped_tool_calls,
        skipped_subagent_messages=skipped_subagent_messages,
        l2_source_lines=len(rows),
    )


# ---------------------------------------------------------------------------
# D5: get_traces() chat trace query (§7.3)
# ---------------------------------------------------------------------------


async def get_traces(db: DBSession, target: Session, *, limit: int = 100) -> list[ChatTraceItem]:
    """List this session's chat trace rows, newest first (§7.3)."""
    stmt = (
        select(SubAgentTrace)
        .where(col(SubAgentTrace.source) == "chat", col(SubAgentTrace.session_id) == target.id)
        .order_by(col(SubAgentTrace.created_at).desc())
        .limit(limit)
    )
    rows = db.exec(stmt).all()
    return [
        ChatTraceItem(
            id=row.id,
            status=row.status,
            turns=row.turns,
            duration_seconds=row.duration_seconds,
            error=row.error,
            created_at=str(row.created_at),
            events=row.events,
        )
        for row in rows
    ]


# ---------------------------------------------------------------------------
# D6: async streaming + polling support
# ---------------------------------------------------------------------------


async def start_background_stream(
    db: DBSession,
    target: Session,
    messages: list[Message],
    *,
    user_id: int,
    username: Optional[str],
) -> str:
    """Use the live projector but require replay for every background-only task."""
    bridge = await start_chat_stream(db, target, messages, user_id=user_id, username=username, require_replay=True)
    bridge.disconnect()
    return bridge.task_id


async def _authorized_snapshot(task_id: str, cursor: int, session_id: str) -> task_buffer.StreamTaskSnapshot:
    metadata = await task_buffer.get_stream_task_metadata(task_id)
    if metadata.session_id != session_id:
        raise LookupError("task not found")
    return await task_buffer.read_stream_task(task_id, cursor)


async def get_task_updates(task_id: str, cursor: int, session_id: str) -> TaskUpdatesResponse:
    """Strict replay: missing and unavailable are distinct from complete."""
    snapshot = await _authorized_snapshot(task_id, cursor, session_id)
    return TaskUpdatesResponse(
        events=[StreamEvent(**event) for event in snapshot.events],
        status=snapshot.status,  # pyright: ignore[reportArgumentType]
        next_cursor=snapshot.next_cursor,
        replay_state=snapshot.replay_state,
        replay_incomplete=snapshot.replay_incomplete,
        run_id=snapshot.run_id,
    )


async def get_task_status(task_id: str, session_id: str) -> TaskStatusResponse:
    """Keep legacy status/counters alongside strict replay completeness."""
    snapshot = await _authorized_snapshot(task_id, 0, session_id)
    done = next((event for event in reversed(snapshot.events) if event["type"] == "done"), {})
    return TaskStatusResponse(
        status=snapshot.status,  # pyright: ignore[reportArgumentType]
        message_count=done.get("message_count", sum(event["type"] == "message" for event in snapshot.events)),
        interrupted=done.get("interrupted", any(event["type"] == "interrupt" for event in snapshot.events)),
        replay_state=snapshot.replay_state,
        replay_incomplete=snapshot.replay_incomplete,
        run_id=snapshot.run_id,
    )
