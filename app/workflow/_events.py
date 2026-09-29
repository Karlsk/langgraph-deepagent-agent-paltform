"""Run-scoped event forwarding for workflow execution."""

import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from traceback import extract_tb
from typing import Any

import structlog

from app.workflow.logging_conf import SECRET_KEY_PATTERNS, redact
from app.workflow.ports import EventSink, RunEvent

logger = structlog.get_logger(__name__)
_EVENT_SINK: ContextVar[EventSink | None] = ContextVar("workflow_run_event_sink", default=None)
_SECRET_TEXT_RE = re.compile(
    r'(?P<key>["\']?(?:'
    + "|".join(re.escape(part) for part in SECRET_KEY_PATTERNS)
    + r')["\']?\s*[:=]\s*)(?P<value>"[^"]*"|\'[^\']*\'|(?:Basic|Bearer)\s+\S+|\S+)',
    re.IGNORECASE,
)


@contextmanager
def use_run_event_sink(sink: EventSink) -> Iterator[None]:
    """Bind an event sink for a workflow invocation."""
    token = _EVENT_SINK.set(sink)
    try:
        yield
    finally:
        _EVENT_SINK.reset(token)


def emit_run_event(event: RunEvent) -> None:
    """Forward an event without changing the business result."""
    _emit_with_fallback(event, None)


def _sanitize_event_data(value: Any) -> Any:
    """Apply audit-compatible key/text masking and the 10,000-character limit."""
    try:
        return _sanitize_event_data_inner(value)
    except Exception as exc:  # noqa: BLE001 — arbitrary node output cannot break execution
        try:
            raise RuntimeError("workflow event sanitization failed") from None
        except RuntimeError:
            logger.exception("workflow_event_sanitization_failed", exception_type=type(exc).__name__)
        return None


def _sanitize_event_data_inner(value: Any) -> Any:
    """Normalize and recursively mask a single event field."""
    normalized = redact(value, max_len=10_000)
    if isinstance(normalized, dict):
        return {key: _sanitize_event_data_inner(item) for key, item in normalized.items()}
    if isinstance(normalized, list):
        return [_sanitize_event_data_inner(item) for item in normalized]
    if isinstance(normalized, str):
        return _SECRET_TEXT_RE.sub(r"\g<key>***", normalized)
    return normalized


def _emit_with_fallback(event: RunEvent, fallback: EventSink | None) -> None:
    """Prefer the scoped sink; a static injection supports direct/CLI runs."""
    sink = _EVENT_SINK.get() or fallback
    if sink is None:
        return
    try:
        sink.emit(event)
    except Exception as exc:  # noqa: BLE001 — event delivery is best effort
        locations = [
            {"file": frame.filename, "line": frame.lineno, "function": frame.name}
            for frame in extract_tb(exc.__traceback__)
        ]
        try:
            raise RuntimeError("workflow event sink failed") from None
        except RuntimeError:
            logger.exception("workflow_event_sink_failed", exception_type=type(exc).__name__, traceback=locations)
