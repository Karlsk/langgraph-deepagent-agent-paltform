"""Invocation-private audit context, independent of graph business channels.

Registry owns run tokens; each BaseNode invocation owns its NodeMeta token and
calls both recorder methods in the same context (including LangGraph workers).
Host callbacks may enrich the active metadata without widening VarPool/NodeDeps.
"""

from collections.abc import Callable
from contextvars import ContextVar
from dataclasses import dataclass
from traceback import extract_tb
from typing import Any

import structlog

from app.workflow.ports import NodeMeta, RunContext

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


@dataclass
class _LLMInvocation:
    """One synchronous model attempt; callback workers mutate only this probe."""

    callback_run_id: str | None = None
    span_id: str | None = None
    tokens: dict[str, int] | None = None


_LLM_INVOCATION: ContextVar[_LLMInvocation | None] = ContextVar("workflow_llm_invocation", default=None)
