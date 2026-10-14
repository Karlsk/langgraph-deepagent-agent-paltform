"""Invocation-private audit context, independent of graph business channels.

Registry owns run tokens; each BaseNode invocation owns its NodeMeta token and
calls both recorder methods in the same context (including LangGraph workers).
Host callbacks may enrich the active metadata without widening VarPool/NodeDeps.
"""

from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, datetime
from threading import Lock
from traceback import extract_tb
from typing import Any

import structlog

from app.workflow._events import _EVENT_SINK, _emit_with_fallback, _sanitize_event_data
from app.workflow.ports import EventSink, NodeMeta, RunContext, RunEvent, RunRecorder

logger = structlog.get_logger(__name__)

_RUN_CONTEXT: ContextVar[RunContext | None] = ContextVar("workflow_run_context", default=None)
_NODE_META: ContextVar[NodeMeta | None] = ContextVar("workflow_node_audit_meta", default=None)


def _record_best_effort(action: Callable[..., None], *args: Any) -> None:
    """Isolate audit outages and log safe traceback locations, never SQL/payloads.

    Exception strings, chained exceptions and frame locals may contain arbitrary
    DB parameters. Explicit frame locations retain diagnostics without handing
    the original exception object to host traceback processors.
    """
    try:
        action(*args)
    except Exception as exc:  # noqa: BLE001 — the frozen audit port is best effort
        _log_failure(
            getattr(action, "__name__", type(action).__name__),
            type(exc).__name__,
            [
                {"file": frame.filename, "line": frame.lineno, "function": frame.name}
                for frame in extract_tb(exc.__traceback__)
            ],
        )


def _log_failure(action: str, exception_type: str, traceback: list[dict[str, Any]]) -> None:
    """Keep even the stdlib fallback exception free of original payloads.

    Host renderers consume exc_info before forwarding to Logger.exception,
    which re-reads the active exception. Log under a safe exception with its
    chain suppressed; this frame holds only already-safe diagnostics.
    """
    try:
        raise RuntimeError("workflow audit recorder failed") from None
    except RuntimeError:
        logger.exception(
            "workflow_recorder_failed",
            action=action,
            exception_type=exception_type,
            traceback=traceback,
        )


def _log_safe_exception(event_logger: Any, event: str, exception: BaseException, **context: Any) -> None:
    """Keep original frame locations, excluding exception payloads and frame locals."""
    exception_type = type(exception).__name__
    traceback = [
        {"file": frame.filename, "line": frame.lineno, "function": frame.name}
        for frame in extract_tb(exception.__traceback__)
    ]
    del exception  # no original payload reaches rich traceback locals
    try:
        raise RuntimeError(f"{event}: {exception_type}") from None
    except RuntimeError:
        event_logger.exception(event, exception_type=exception_type, traceback=traceback, **context)


@dataclass
class _LLMInvocation:
    """One synchronous model attempt; callback workers mutate only this probe."""

    callback_run_id: str | None = None
    span_id: str | None = None
    tokens: dict[str, int] | None = None


_LLM_INVOCATION: ContextVar[_LLMInvocation | None] = ContextVar("workflow_llm_invocation", default=None)


# The engine carries opaque activation tags only. Persisted row IDs remain
# host-owned; this binding is set just for a recorder call, never across ticks.
_LOOP_ACTIVATION: ContextVar[str | None] = ContextVar("workflow_loop_activation", default=None)


class _LoopAudit:
    """One run's pending logical loops, shared by its graph workers."""

    def __init__(self, sink: EventSink | None = None) -> None:
        self._pending: dict[tuple[str, str], datetime] = {}
        self._bounded: set[tuple[str, str]] = set()
        self._lock = Lock()
        self._sink = sink

    def start(self, key: str, activation: str, recorder: RunRecorder | None, run_id: str, inputs: dict) -> None:
        """Keep an opaque tag even if the best-effort start fails."""
        with self._lock:
            self._pending[(key, activation)] = datetime.now(UTC)
        token = _LOOP_ACTIVATION.set(activation)
        try:
            if recorder is not None:
                _record_best_effort(recorder.start_node, run_id, key, "loop", inputs)
        finally:
            _LOOP_ACTIVATION.reset(token)
        ctx = _RUN_CONTEXT.get()
        if ctx is not None:
            _emit_with_fallback(
                RunEvent(
                    type="node_started",
                    run_id=run_id,
                    node_key=key,
                    node_type="loop",
                    status="running",
                    execution_id=activation,
                    workflow_id=ctx.workflow_id,
                    workflow_version=ctx.workflow_version,
                    root_run_id=ctx.root_run_id,
                    parent_run_id=ctx.parent_run_id,
                    parent_node_key=ctx.parent_node_key,
                ),
                self._sink,
            )

    def bound_hit(self, key: str, activation: str) -> None:
        """Remember a dispatch decision if later body failure requires draining."""
        with self._lock:
            self._bounded.add((key, activation))

    def finish(
        self,
        key: str,
        activation: str,
        recorder: RunRecorder | None,
        run_id: str,
        outputs: dict | None,
        error: str | None,
        meta: NodeMeta,
    ) -> None:
        """Finish each activation once, including DB outage paths."""
        with self._lock:
            if (key, activation) not in self._pending:
                return
            started_at = self._pending.pop((key, activation))
            if (key, activation) in self._bounded:
                meta.meta = {"warnings": ["loop_max_iterations_hit"]}
                self._bounded.remove((key, activation))
        token = _LOOP_ACTIVATION.set(activation)
        meta.execution_id = activation
        try:
            if recorder is not None:
                _record_best_effort(recorder.finish_node, run_id, key, outputs, error, meta)
        finally:
            _LOOP_ACTIVATION.reset(token)
        ctx = _RUN_CONTEXT.get()
        if ctx is not None and (_EVENT_SINK.get() is not None or self._sink is not None):
            _emit_with_fallback(
                RunEvent(
                    type="node_finished",
                    run_id=run_id,
                    node_key=key,
                    node_type="loop",
                    outputs=_sanitize_event_data(outputs) if outputs is not None else None,
                    duration_ms=(datetime.now(UTC) - started_at).total_seconds() * 1000,
                    status="failed" if error is not None else "success",
                    execution_id=activation,
                    workflow_id=ctx.workflow_id,
                    workflow_version=ctx.workflow_version,
                    root_run_id=ctx.root_run_id,
                    parent_run_id=ctx.parent_run_id,
                    parent_node_key=ctx.parent_node_key,
                    attempt=meta.attempt,
                    error=_sanitize_event_data(error) if error is not None else None,
                ),
                self._sink,
            )

    def drain(self, recorder: RunRecorder | None, run_id: str, error: str) -> None:
        """Close unfinished loops after graph workers settle, before finish_run."""
        with self._lock:
            pending = tuple(self._pending)
        for key, activation in pending:
            self.finish(key, activation, recorder, run_id, None, error, NodeMeta())


_LOOP_AUDIT: ContextVar[_LoopAudit | None] = ContextVar("workflow_loop_audit", default=None)
