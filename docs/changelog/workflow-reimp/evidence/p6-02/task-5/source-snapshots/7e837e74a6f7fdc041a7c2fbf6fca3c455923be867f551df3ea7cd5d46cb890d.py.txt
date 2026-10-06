"""Private isolated formal Runnable execution; no host or persistence dependencies."""

from collections.abc import Mapping
from contextlib import ExitStack
from contextvars import ContextVar
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime
from threading import Event
from typing import Any, Literal

from app.workflow._audit import (
    _LLM_INVOCATION,
    _LOOP_ACTIVATION,
    _LOOP_AUDIT,
    _NODE_META,
    _RUN_CONTEXT,
    _record_best_effort,
)
from app.workflow._callbacks import _invocation_config
from app.workflow._events import _EVENT_SINK
from app.workflow.answer_stream import _ANSWER_STREAM_POLICY
from app.workflow.dsl import WorkflowDefinition
from app.workflow.graph_builder import _create_runtime_node
from app.workflow.models import RunResult
from app.workflow.nodes.base import _RUN_COLLECTOR
from app.workflow.nodes.loop_node import cursor_channel_for
from app.workflow.outputs_contract import _ANSWER_COLLECTOR
from app.workflow.ports import NodeDeps, NodeMeta, RunContext, RunRecorder
from app.workflow.registry import _ACTIVE_DEFINITION, _RUN_STACK, WorkflowRegistry
from app.workflow.rules import _DEADLINE, _DEADLINE_OBSERVED, _check_deadline, _deadline_scope
from app.workflow.validation import _DebugTarget
from app.workflow.var_pool import channel_name_for


@dataclass(frozen=True)
class _SingleNodeOutcome:
    result: RunResult
    failure_reason: Literal["EXECUTION_FAILED", "TIMEOUT"] | None
    diagnostic_outputs: dict[str, Any] | None


class _TargetRecorder:
    """Forward the frozen port, keeping only the selected node's actual return reference.

    This transient diagnostic is execution data, never an additional process log.
    Child activations only reach the request's bounded host recorder.
    """

    def __init__(self, delegate: RunRecorder | None, run_id: str, node_key: str) -> None:
        self.delegate = delegate
        self.run_id = run_id
        self.node_key = node_key
        self.output: dict[str, Any] | None = None

    def start_run(self, ctx: RunContext) -> None:
        if self.delegate is not None:
            self.delegate.start_run(ctx)

    def finish_run(self, run_id: str, result: RunResult) -> None:
        if self.delegate is not None:
            self.delegate.finish_run(run_id, result)

    def start_node(self, run_id: str, node_key: str, node_type: str, inputs: dict) -> None:
        if self.delegate is not None:
            self.delegate.start_node(run_id, node_key, node_type, inputs)

    def finish_node(self, run_id: str, node_key: str, outputs: dict | None, error: str | None, meta: NodeMeta) -> None:
        if run_id == self.run_id and node_key == self.node_key:
            self.output = outputs
        if self.delegate is not None:
            self.delegate.finish_node(run_id, node_key, outputs, error, meta)


def _bind_context(scope: ExitStack, context: ContextVar[Any], value: Any) -> None:
    """Register each actual token immediately, including exceptional scope exits."""
    token = context.set(value)
    scope.callback(context.reset, token)


def _execute_single_node(
    target: _DebugTarget,
    state: dict[str, Any],
    *,
    deps: NodeDeps,
    selected: Mapping[tuple[str, int], WorkflowDefinition],
    run_ctx: RunContext,
    timeout_seconds: int,
    max_nesting_depth: int,
) -> _SingleNodeOutcome:
    """Execute exactly one newly constructed node in a fresh request-local registry."""
    recorder = _TargetRecorder(deps.recorder, run_ctx.run_id, target.node.key)
    local_deps = NodeDeps(
        chat_model_factory=deps.chat_model_factory,
        tool_resolver=deps.tool_resolver,
        recorder=recorder,
        callbacks=deps.callbacks,
        neo4j=deps.neo4j,
    )
    registry = WorkflowRegistry(deps=local_deps, recorder=recorder, max_nesting_depth=max_nesting_depth)
    definition = target.definition
    expired = Event()
    started_at = datetime.now()
    output: dict[str, Any] = {}
    error: str | None = None
    status: Literal["success", "failed"] = "success"
    with ExitStack() as scope:
        # A root is independent of the caller's run, SSE, loop and deadline scopes.
        bindings: tuple[tuple[ContextVar[Any], Any], ...] = (
            (_RUN_CONTEXT, run_ctx),
            (_RUN_STACK, (definition.workflow_id,)),
            (_ACTIVE_DEFINITION, definition),
            (_RUN_COLLECTOR, None),
            (_NODE_META, None),
            (_LOOP_AUDIT, None),
            (_LOOP_ACTIVATION, None),
            (_LLM_INVOCATION, None),
            (_ANSWER_COLLECTOR, None),
            (_EVENT_SINK, None),
            (_ANSWER_STREAM_POLICY, None),
            (_DEADLINE, None),
            (_DEADLINE_OBSERVED, expired),
        )
        for context, value in bindings:
            _bind_context(scope, context, value)
        scope.enter_context(registry._selected_versions(selected, root=(definition.workflow_id, definition.version)))
        try:
            with _deadline_scope(min(timeout_seconds, definition.features.timeout)):
                _record_best_effort(recorder.start_run, run_ctx)
                node = _create_runtime_node(target.node, definition, registry._deps)
                initial = deepcopy(state)
                if target.loop_context is not None:
                    channel = cursor_channel_for(target.loop_context.loop_key)
                    node._audit_loop_channel = channel
                    initial[channel] = {"index": initial["sys"]["iteration_index"] + 1}
                    if "iteration_item" in initial["sys"]:
                        initial[channel]["item"] = deepcopy(initial["sys"]["iteration_item"])
                updates = node.build_runnable().invoke(initial, config=_invocation_config(deps.callbacks))
                _check_deadline()
                channel, _ = channel_name_for(("nodes", target.node.key, "outputs"))
                output = updates[channel]
        except Exception as exc:  # noqa: BLE001 — business failures become a terminal result
            status = "failed"
            error = f"{type(exc).__name__}: {exc}"
            output = {}
        result = RunResult(
            workflow_id=definition.workflow_id,
            run_id=run_ctx.run_id,
            output=output,
            execution_logs=[],
            started_at=started_at,
            finished_at=datetime.now(),
            status=status,
            error_message=error,
            workflow_version=definition.version,
            root_run_id=run_ctx.root_run_id,
        )
        _record_best_effort(recorder.finish_run, run_ctx.run_id, result)
    reason: Literal["EXECUTION_FAILED", "TIMEOUT"] | None = None
    if status == "failed":
        reason = "TIMEOUT" if expired.is_set() else "EXECUTION_FAILED"
    return _SingleNodeOutcome(result, reason, recorder.output if status == "failed" else None)
