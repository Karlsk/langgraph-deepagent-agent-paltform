"""Host-only Langfuse adapter; engine ports and business messages stay SDK-free."""

import re
import uuid
from collections.abc import Iterator, Mapping
from contextlib import ExitStack, contextmanager
from dataclasses import replace
from typing import Any, override
from uuid import UUID

from langfuse import get_client
from langfuse.langchain import CallbackHandler

from app.core.config import settings
from app.services.workflow.db_run_recorder import _sanitize
from app.workflow._audit import _LLM_INVOCATION, _RUN_CONTEXT, _record_best_effort
from app.workflow.ports import RunContext


def _mask_workflow_observation(*, data: Any, **kwargs: Any) -> Any:
    """Sanitize SDK persistence copies; usage_details bypasses this generic mask."""
    return _sanitize(data, max_len=500)


class WorkflowCallbackHandler(CallbackHandler):
    """Isolate the SDK's private runs mapping behind a guarded attempt handoff."""

    @override
    def on_chain_start(
        self, serialized: Any, inputs: Any, *, run_id: UUID, parent_run_id: UUID | None = None, **kwargs: Any
    ) -> Any:
        """A caller-pinned trace wins over an unrelated upstream SDK trace.

        Keep LangChain's manager intact. Only this SDK adapter drops its
        incompatible observation parent, letting the active host root own it.
        """

        def start() -> None:
            sdk_parent = parent_run_id
            ctx = _RUN_CONTEXT.get()
            runs = getattr(self, "runs", None)
            parent = runs.get(parent_run_id) if isinstance(runs, Mapping) else None
            trace_id = getattr(parent, "trace_id", None)
            if ctx is not None and isinstance(trace_id, str) and trace_id != ctx.trace_id:
                sdk_parent = None
            super(WorkflowCallbackHandler, self).on_chain_start(
                serialized, inputs, run_id=run_id, parent_run_id=sdk_parent, **kwargs
            )

        _record_best_effort(start)

    @override
    def on_chat_model_start(
        self, serialized: Any, messages: Any, *, run_id: UUID, parent_run_id: UUID | None = None, **kwargs: Any
    ) -> Any:
        """Let the genuine SDK create the generation before retrieving its IDs."""

        def start() -> None:
            super(WorkflowCallbackHandler, self).on_chat_model_start(
                serialized, messages, run_id=run_id, parent_run_id=parent_run_id, **kwargs
            )
            probe = _LLM_INVOCATION.get()
            ctx = _RUN_CONTEXT.get()
            runs = getattr(self, "runs", None)
            observation = runs.get(run_id) if isinstance(runs, Mapping) else None
            span_id = getattr(observation, "id", None)
            trace_id = getattr(observation, "trace_id", None)
            if probe is not None and isinstance(span_id, str) and re.fullmatch(r"[0-9a-f]{16}", span_id):
                if ctx is None or trace_id == ctx.trace_id:
                    probe.callback_run_id = str(run_id)
                    probe.span_id = span_id

        _record_best_effort(start)

    @override
    def on_llm_end(self, response: Any, *, run_id: UUID, parent_run_id: UUID | None = None, **kwargs: Any) -> Any:
        """Capture usage for this exact callback run, then let the SDK end it."""

        def capture() -> None:
            probe = _LLM_INVOCATION.get()
            if probe is not None and probe.callback_run_id == str(run_id):
                usage = response.generations[-1][-1].message.usage_metadata or {}
                probe.tokens = {
                    target: value if type(value := usage.get(source)) is int else 0
                    for target, source in (("in", "input_tokens"), ("out", "output_tokens"), ("total", "total_tokens"))
                }

        def finish() -> None:
            super(WorkflowCallbackHandler, self).on_llm_end(
                response, run_id=run_id, parent_run_id=parent_run_id, **kwargs
            )

        _record_best_effort(capture)
        _record_best_effort(finish)


@contextmanager
def _workflow_trace(workflow_id: str, run_ctx: RunContext | None) -> Iterator[RunContext]:
    """Keep the SDK scope outside the registry's start/invoke/finish lifecycle.

    Chat roots inherit an actual active trace only when the caller has not
    supplied an ID. Nested registry runs retain the same callback parent chain.
    SDK enter/exit failures cannot replace a business result or exception.
    """
    ctx = replace(run_ctx) if run_ctx is not None else RunContext(run_id=uuid.uuid4().hex, workflow_id=workflow_id)
    stack = ExitStack()

    def enter() -> None:
        nonlocal ctx
        client = get_client(public_key=settings.LANGFUSE_PUBLIC_KEY)
        active_trace = client.get_current_trace_id()
        active_span = client.get_current_observation_id()
        valid_active = isinstance(active_trace, str) and re.fullmatch(r"[0-9a-f]{32}", active_trace)
        ctx = replace(ctx, trace_id=ctx.trace_id or (active_trace if valid_active else uuid.uuid4().hex))
        trace_context: Any = {"trace_id": ctx.trace_id}
        if active_trace == ctx.trace_id and active_span:
            trace_context["parent_span_id"] = active_span
        stack.enter_context(
            client.start_as_current_observation(
                name="workflow_run", trace_context=trace_context, metadata={"workflow_run_id": ctx.run_id}
            )
        )

    if settings.LANGFUSE_TRACING_ENABLED:
        _record_best_effort(enter)
    try:
        yield ctx
    finally:
        _record_best_effort(stack.close)
