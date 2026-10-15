"""Workflow registry runtime: process-level registry and run lifecycle (CONTRACT §4.11).

v2 execution chain, frozen six-step order: resolve definition (version-pinned,
compile cache keyed ``(id, version)``) -> ``build_initial_state`` ->
``recorder.start_run`` -> ``invoke`` with ``recursion_limit`` -> projected
output channel -> ``recorder.finish_run``. No per-workflow run lock
(TC-P3-07): ``_meta_lock`` guards only the definition/compile maps; graph
state channels make concurrent runs of one workflow safe. ``_RUN_STACK`` /
``_RUN_CONTEXT`` ContextVars follow the paired set/reset discipline (S11/S23)
so cycle/depth guards and parent-run transparency never leak between runs.
``delete_workflow`` stays the sole deletion entry keeping the internal maps in
lock-step (C6/H7/S13).

Reconciliation note (private method vs frozen port): ``_run_nested`` satisfies
the frozen §4.12 ``WorkflowRunner`` callable exactly in its three positional
parameters ``(workflow_id, payload, caller_label)``; the keyword-only
``version``/``parent`` extension carries the §4.11 sketch's transparency
fields without widening the public port.

Dependency red-line: stdlib + app.workflow internals only; never import
app.core.* (AD-02).
"""

from __future__ import annotations

import os
import threading
import uuid
from collections.abc import Iterator, Mapping
from contextlib import ExitStack, contextmanager
from contextvars import ContextVar, Token
from copy import deepcopy
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

import structlog
import yaml
from pydantic import ValidationError

from app.workflow import dsl
from app.workflow.answer_stream import _ANSWER_STREAM_POLICY, _AnswerStreamPolicy, answer_stream_source
from app.workflow._audit import (
    _LOOP_AUDIT,
    _NODE_META,
    _RUN_CONTEXT,
    _LoopAudit,
    _log_safe_exception,
    _record_best_effort,
)
from app.workflow._events import _EVENT_SINK, _emit_with_fallback, _sanitize_event_data
from app.workflow._callbacks import _invocation_config
from app.workflow.dsl import WorkflowDefinition
from app.workflow.snippet_models import _snippet_wire
from app.workflow.graph_builder import BuildResult, GraphBuilder, _compiled_budget, build_initial_state
from app.workflow.models import (
    ContractMismatchError,
    ExecutionLog,
    NestedWorkflowError,
    RunResult,
    WorkflowNotFoundError,
)
from app.workflow.nodes.base import (  # noqa: SLF001 — token reset per S11
    _RUN_COLLECTOR,
    BaseNode,
    set_run_collector,
)
from app.workflow.outputs_contract import _ANSWER_COLLECTOR, _AnswerCollector, extract_answer, validate_outputs
from app.workflow.output_bindings import normalize_output_definition
from app.workflow.ports import NodeDeps, RunContext, RunEvent, RunRecorder
from app.workflow.rules import (
    SubWorkflowNodeConfig,
    _check_deadline,
    _deadline_scope,
    check_cycle,
    check_depth,
    check_nesting_kind,
)

logger = structlog.get_logger(__name__)

# Workflows currently executing, outermost first (S23). Pushed by execute_workflow
# and reset in its finally, the same paired discipline as the run collector (S11), so
# it never leaks between runs and never crosses threads or coroutines.
_RUN_STACK: ContextVar[tuple[str, ...]] = ContextVar("workflow_run_stack", default=())

# Private host selection is invocation-local and registry-specific. LangGraph
# propagates this context into nested nodes and parallel Send workers.
_SELECTED_VERSIONS: ContextVar[
    tuple[
        WorkflowRegistry,
        Mapping[tuple[str, int], dsl.WorkflowDefinition],
        tuple[str, int],
        Mapping[tuple[str, int], dict[str, str] | None],
    ]
    | None
] = ContextVar("workflow_selected_versions", default=None)
_ACTIVE_DEFINITION: ContextVar[dsl.WorkflowDefinition | None] = ContextVar("workflow_active_definition", default=None)


class RunLogCollector:
    """Run-scoped execution-log collector (H1/H3, implements RunLogCollectorLike).

    Decoupled from shared node instances: nodes mirror each ``log_execution``
    entry into the active collector via the ContextVar hook, so coverage spans
    every node actually executed in this run regardless of creation path (H3).
    """

    def __init__(self, run_id: str) -> None:
        """Bind the collector to one run identifier."""
        self.run_id = run_id
        self._logs: list[ExecutionLog] = []
        self._lock = threading.Lock()

    def add(self, log: ExecutionLog) -> None:
        """Append one log entry; collection itself is thread-safe."""
        with self._lock:
            self._logs.append(log)

    def collect(self) -> list[ExecutionLog]:
        """Return a timestamp-sorted copy of all collected logs."""
        with self._lock:
            return sorted(self._logs, key=lambda log: log.timestamp)


class WorkflowRegistry:
    """Process-level registry of DSL workflows (CONTRACT §4.11).

    Storage model: a current definition per ID, explicit version facts, and a
    successful compile cache keyed ``(id, version)``. Effective default routes
    are versioned facts and part of each compile identity. ``register_workflow`` compiles eagerly
    (fail-fast graph validation, node instances available for queries);
    ``register_uncompiled`` stores only and lets the first execute compile.
    An unchanged refresh preserves its successful compile. Changed same-version
    content drops the stale cache entry so the next
    run recompiles; older loaded versions remain available even when cold until
    ``delete_workflow`` removes every ``(id, *)`` entry.
    """

    def __init__(
        self,
        *,
        no_match_policy: Literal["raise", "default"] = "raise",
        deps: NodeDeps | None = None,
        max_nesting_depth: int = 3,
        recorder: RunRecorder | None = None,
    ) -> None:
        """Create an empty registry; ``recorder=None`` means no run audit (CLI path).

        ``deps`` is copied with two slots overridden: ``workflow_runner`` is
        this registry's bound ``_run_nested`` (self-injection, §4.12) and
        ``recorder`` mirrors the effective recorder (ctor argument wins over a
        deps-carried one). ``max_nesting_depth`` (S23) counts workflows allowed
        on the run stack at once, outermost included: the default 3 runs
        ``a -> b -> c`` and rejects a fourth.
        """
        self._max_nesting_depth = max_nesting_depth
        self._recorder = recorder if recorder is not None else (deps.recorder if deps is not None else None)
        self._deps = NodeDeps(
            chat_model_factory=deps.chat_model_factory if deps is not None else None,
            workflow_runner=self._run_nested,
            tool_resolver=deps.tool_resolver if deps is not None else None,
            recorder=self._recorder,
            event_sink=deps.event_sink if deps is not None else None,
            callbacks=deps.callbacks if deps is not None else None,
            neo4j=deps.neo4j if deps is not None else None,
        )
        self._builder = GraphBuilder(no_match_policy=no_match_policy, deps=self._deps)
        self._definitions: dict[str, dsl.WorkflowDefinition] = {}
        self._registered_versions: dict[tuple[str, int], dsl.WorkflowDefinition] = {}
        self._compiled: dict[tuple[str, int], tuple[dsl.WorkflowDefinition, BuildResult, dict[str, str] | None]] = {}
        self._registered_default_edges: dict[tuple[str, int], dict[str, str] | None] = {}
        # Inheritance default for new registrations only, never an execution source.
        self._default_edges: dict[str, dict[str, str]] = {}
        self._meta_lock = threading.RLock()

    # -- registration ---------------------------------------------------------

    def register_workflow(
        self,
        defn: WorkflowDefinition,
        *,
        default_edges: dict[str, str] | None = None,
    ) -> str:
        """Store a definition and compile it eagerly (S13 atomic replace).

        Eager compilation fails fast on graph-level violations and fills the
        compile cache for ``(id, version)``, making node instances available
        to queries before any run. A failed replacement leaves the previous
        definition and successful compile intact.
        """
        defn = defn.model_copy(deep=True)
        workflow_id = defn.workflow_id
        with self._meta_lock:
            key = (workflow_id, defn.version)
            edges = deepcopy(
                default_edges
                if default_edges is not None
                else self._registered_default_edges.get(key, self._default_edges.get(workflow_id))
            )
            result = self._builder.build_graph(self._execution_view(defn), default_edges=edges)
            self._definitions[workflow_id] = defn
            self._registered_versions[key] = defn
            self._registered_default_edges[key] = edges
            if edges is not None:
                self._default_edges[workflow_id] = edges
            self._compiled[key] = (defn, result, deepcopy(edges))
        return workflow_id

    def register_uncompiled(self, definition: dsl.WorkflowDefinition) -> str:
        """Store a definition without compiling; the first execute compiles it (lazy).

        Same storage as ``register_workflow`` (S13 atomic replace semantics);
        only the eager compile is skipped, which is what the API save path uses.
        """
        definition = definition.model_copy(deep=True)
        workflow_id = definition.workflow_id
        with self._meta_lock:
            if self._definitions.get(workflow_id) == definition:
                return workflow_id
            self._definitions[workflow_id] = definition
            key = (workflow_id, definition.version)
            self._registered_versions[key] = definition
            self._registered_default_edges[key] = deepcopy(
                self._registered_default_edges.get(key, self._default_edges.get(workflow_id))
            )
            self._compiled.pop(key, None)
        return workflow_id

    def delete_workflow(self, workflow_id: str) -> bool:
        """Sole deletion entry (C6/H7): drop all internal map entries atomically."""
        with self._meta_lock:
            existed = workflow_id in self._definitions
            self._definitions.pop(workflow_id, None)
            self._default_edges.pop(workflow_id, None)
            for key in [key for key in self._registered_versions if key[0] == workflow_id]:
                del self._registered_versions[key]
                self._registered_default_edges.pop(key, None)
            for key in [key for key in self._compiled if key[0] == workflow_id]:
                del self._compiled[key]
        return existed

    # -- core access ----------------------------------------------------------

    def get_workflow(self, workflow_id: str, *, version: int | None = None) -> Any:
        """Return the compiled graph; raise WorkflowNotFoundError for unknown ids/versions."""
        return self._resolve(workflow_id, version)[1].compiled_graph

    def has_workflow(self, workflow_id: str) -> bool:
        """Check whether a workflow id is registered."""
        with self._meta_lock:
            return workflow_id in self._definitions

    def list_workflows(self) -> list[str]:
        """Return registered workflow ids in sorted order."""
        with self._meta_lock:
            return sorted(self._definitions)

    def execute_workflow(
        self,
        workflow_id: str,
        payload: dict[str, Any],
        *,
        version: int | None = None,
        run_ctx: RunContext | None = None,
    ) -> RunResult:
        """Run one workflow through the frozen six-step chain and return the RunResult.

        Steps (order frozen, CONTRACT §4.11): resolve definition -> build
        initial state (inputs contract, secrets from ``os.environ``, V-04) ->
        ``recorder.start_run`` -> ``invoke`` with ``recursion_limit`` and the
        deps callbacks -> read the projected ``output`` channel ->
        ``recorder.finish_run``. Exceptions from any step after resolution are
        caught and recorded as a failed RunResult with partial logs (D6);
        ``finish_run`` closes failures after start; an initial-state failure
        precedes start and therefore creates no audit row.
        Log collection stays run-scoped (S11): the collector ContextVar is set
        and reset in finally around the invoke. The workflow id is pushed onto
        ``_RUN_STACK`` for the duration of the run (S23), which is what lets a
        nested call see its callers and reject cycles or excess depth.
        """
        selection = _SELECTED_VERSIONS.get()
        if selection is None or selection[0] is not self:
            with ExitStack() as invocation:
                with self._meta_lock:
                    definition = self._definition_for(workflow_id, version)
                    # Enter the scope under the same lock that chooses definitions:
                    # publication cannot pair old facts with new compile options.
                    invocation.enter_context(
                        self._selected_versions(self._registered_versions, root=(workflow_id, definition.version))
                    )
                return self.execute_workflow(workflow_id, payload, version=definition.version, run_ctx=run_ctx)
        definition, build = self._resolve(workflow_id, version)  # 1
        run_id = run_ctx.run_id if run_ctx is not None else uuid.uuid4().hex
        ctx = self._build_run_context(definition, run_id, run_ctx)
        runtime_definition = self._execution_view(definition)
        stack_token = _RUN_STACK.set((*_RUN_STACK.get(), workflow_id))
        context_token: Token[RunContext | None] | None = None
        loop_audit = _LoopAudit(self._deps.event_sink)
        loop_token = _LOOP_AUDIT.set(loop_audit)
        collector = None if ctx.mode == "single_node" else RunLogCollector(run_id)
        collector_token = set_run_collector(collector)
        answer_collector = _AnswerCollector()
        answer_token = _ANSWER_COLLECTOR.set(answer_collector)
        started_at = datetime.now()
        output: dict[str, Any] = {}
        status: Literal["success", "failed"] = "success"
        error_message: str | None = None
        start_reached = False
        definition_token = _ACTIVE_DEFINITION.set(runtime_definition)
        answer_stream_policy = (
            _AnswerStreamPolicy(run_id, source)
            if definition.features.streaming
            and (_EVENT_SINK.get() is not None or self._deps.event_sink is not None)
            and ctx.root_run_id == run_id
            and (source := answer_stream_source(definition)) is not None
            else None
        )
        answer_stream_token = _ANSWER_STREAM_POLICY.set(answer_stream_policy)
        try:
            initial = build_initial_state(runtime_definition, payload, secrets_env=dict(os.environ))  # 2
            ctx = replace(ctx, input_data=deepcopy(initial["input"]))
            context_token = _RUN_CONTEXT.set(ctx)
            initial["sys"]["run_id"] = ctx.run_id
            initial["sys"]["trace_id"] = ctx.trace_id
            start_reached = True
            if self._recorder is not None:
                _record_best_effort(self._recorder.start_run, ctx)  # 3
            _emit_with_fallback(
                RunEvent(
                    type="run_started",
                    run_id=run_id,
                    status="running",
                    workflow_id=ctx.workflow_id,
                    workflow_version=ctx.workflow_version,
                    root_run_id=ctx.root_run_id,
                    parent_run_id=ctx.parent_run_id,
                    parent_node_key=ctx.parent_node_key,
                ),
                self._deps.event_sink,
            )
            with _compiled_budget(build.compiled_graph):
                config = _invocation_config(self._deps.callbacks)
                config["recursion_limit"] = self._builder.recursion_limit(definition)
            final = build.compiled_graph.invoke(initial, config=config)  # 4
            _check_deadline()
            output = dict(final.get("output") or {})  # 5 projected channel (V-23)
            output_errors = (
                validate_outputs(runtime_definition, output)
                if runtime_definition.kind == "task" or runtime_definition.outputs
                else []
            )
            if output_errors:
                details = "; ".join(f"{error.field}: {error.message}" for error in output_errors)
                raise ContractMismatchError(f"workflow output contract invalid: {details}")
            if definition.kind == "chat":
                output["answer"] = extract_answer(definition, answer_collector.snapshot(output))
        except Exception as exc:  # noqa: BLE001 — safe logger retains frames and failed RunResult
            if answer_stream_policy is not None and answer_stream_policy.visible_execution_id is not None:
                _emit_with_fallback(
                    RunEvent(
                        type="answer_reset",
                        run_id=run_id,
                        root_run_id=ctx.root_run_id,
                        workflow_id=ctx.workflow_id,
                        workflow_version=ctx.workflow_version,
                        node_key=answer_stream_policy.node_key,
                        node_type="llm",
                        execution_id=answer_stream_policy.visible_execution_id,
                        attempt=answer_stream_policy.visible_attempt,
                    ),
                    self._deps.event_sink,
                )
                answer_stream_policy.visible_execution_id = None
            _log_safe_exception(logger, "workflow_execution_failed", exc, workflow_id=workflow_id, run_id=run_id)
            status = "failed"
            error_message = f"{type(exc).__name__}: {exc}"
        finally:
            if start_reached:
                loop_audit.drain(self._recorder, run_id, error_message or "workflow ended before loop completion")
            _LOOP_AUDIT.reset(loop_token)
            _ANSWER_COLLECTOR.reset(answer_token)
            _RUN_COLLECTOR.reset(collector_token)  # noqa: SLF001 — paired set/reset (S11)
            if context_token is not None:
                _RUN_CONTEXT.reset(context_token)
            _RUN_STACK.reset(stack_token)
            _ACTIVE_DEFINITION.reset(definition_token)
            _ANSWER_STREAM_POLICY.reset(answer_stream_token)
        finished_at = datetime.now()
        result = RunResult(
            workflow_id=workflow_id,
            run_id=run_id,
            output=output,
            execution_logs=collector.collect() if collector is not None else [],
            started_at=started_at,
            finished_at=finished_at,
            status=status,
            error_message=error_message,
            workflow_version=definition.version,
            root_run_id=ctx.root_run_id,
        )
        if self._recorder is not None and start_reached:
            _record_best_effort(self._recorder.finish_run, run_id, result)  # 6 (failure path included)
        if start_reached:
            _emit_with_fallback(
                RunEvent(
                    type="run_finished",
                    run_id=run_id,
                    status=status,
                    workflow_id=ctx.workflow_id,
                    workflow_version=ctx.workflow_version,
                    root_run_id=ctx.root_run_id,
                    parent_run_id=ctx.parent_run_id,
                    parent_node_key=ctx.parent_node_key,
                    duration_ms=result.duration_ms,
                    error=_sanitize_event_data(error_message) if error_message is not None else None,
                ),
                self._deps.event_sink,
            )
        return result

    # -- nesting (S23/S24) ----------------------------------------------------

    def _run_nested(
        self,
        workflow_id: str,
        payload: dict[str, Any],
        caller_label: str,
        *,
        version: int | None = None,
        parent: RunContext | None = None,
    ) -> dict[str, Any]:
        """Execute a referenced workflow on behalf of a ``subworkflow`` node.

        This bound method is the ``WorkflowRunner`` injected through NodeDeps,
        so nodes never learn what a registry is (red line 2) and the compiled
        graph holds no registry snapshot (H5). Guards run **before**
        recursing, so a cycle or excess depth is refused rather than
        discovered as a ``RecursionError``.

        The child RunContext is derived from ``parent`` when passed, else from
        the active ``_RUN_CONTEXT``: independent ``run_id``, ``trigger``
        rewritten to ``"subworkflow"``, ``parent_run_id``/``parent_node_key``
        set, ``root_run_id`` threaded from the outermost run.

        Returns:
            The frozen three-key envelope ``{"output", "run_id",
            "inner_log_count"}`` (CONTRACT §4.15). ``output`` is the inner
            workflow's projected output dict; the outer trace keeps only the
            subworkflow node's own summary entry (no prefix flattening, P3's
            recorder owns inner rows).

        Raises:
            NestedWorkflowError: If the id is already on the run stack (a
                cycle, self-reference included), the depth limit is reached,
                or the inner run failed.
            WorkflowNotFoundError: If the referenced workflow is not
                registered — existence is deliberately a runtime check (S18).
        """
        stack = _RUN_STACK.get()
        call_path = (*stack, workflow_id)
        path = " -> ".join(call_path)
        references = {key: {child} for key, child in zip(call_path[:-1], call_path[1:], strict=True)}
        if check_cycle(references):
            msg = f"nested workflow cycle detected: {path}"
            raise NestedWorkflowError(msg)
        if check_depth(references, self._max_nesting_depth):
            msg = f"nested workflow depth limit {self._max_nesting_depth} exceeded: {path}"
            raise NestedWorkflowError(msg)

        parent_definition = _ACTIVE_DEFINITION.get()
        if parent_definition is None:
            raise NestedWorkflowError("missing active parent definition")
        caller_node = next((node for node in parent_definition.nodes if node.key == caller_label), None)
        if caller_node is None or caller_node.type != "subworkflow":
            raise NestedWorkflowError("missing configured subworkflow caller")
        cfg = SubWorkflowNodeConfig.model_validate(caller_node.config)
        if cfg.workflow_id != workflow_id or cfg.version is None or (version is not None and version != cfg.version):
            raise NestedWorkflowError("subworkflow requires the configured pinned version")
        version = cfg.version
        parent_ctx = parent if parent is not None else _RUN_CONTEXT.get()
        run_id = uuid.uuid4().hex
        if parent_ctx is not None:
            ctx = RunContext(
                run_id=run_id,
                workflow_id=workflow_id,
                mode=parent_ctx.mode,
                trigger="subworkflow",
                root_run_id=parent_ctx.root_run_id or parent_ctx.run_id,
                parent_run_id=parent_ctx.run_id,
                parent_node_key=caller_label,
                session_id=parent_ctx.session_id,
                trace_id=parent_ctx.trace_id,
                created_by=parent_ctx.created_by,
            )
        else:
            ctx = RunContext(
                run_id=run_id,
                workflow_id=workflow_id,
                trigger="subworkflow",
                root_run_id=run_id,
                parent_node_key=caller_label,
            )
        meta = _NODE_META.get()
        if meta is not None:
            meta.sub_run_id = run_id
        with _deadline_scope(cfg.timeout):
            child_definition = self._execution_view(self._definition_for(workflow_id, cfg.version))
            check_nesting_kind(parent_definition.kind, child_definition.kind)
            result = self.execute_workflow(workflow_id, payload, version=version, run_ctx=ctx)
            if result.status == "failed":
                msg = f"nested workflow '{workflow_id}' failed at '{caller_label}': {result.error_message}"
                raise NestedWorkflowError(msg)
            logger.debug(
                "nested_workflow_completed",
                workflow_id=workflow_id,
                caller=caller_label,
                inner_run_id=result.run_id,
                inner_log_count=len(result.execution_logs),
                depth=len(stack) + 1,
            )
            # Scope exit checks the deadline after the complete return value is
            # prepared; copying selected fields is part of this child call.
            return {
                "output": {
                    field.key: deepcopy(result.output[field.key])
                    for field in child_definition.outputs
                    if field.key in result.output
                },
                "run_id": result.run_id,
                "inner_log_count": len(result.execution_logs),
            }

    # -- queries --------------------------------------------------------------

    def get_workflow_definition(self, workflow_id: str) -> dsl.WorkflowDefinition | None:
        """Return a detached definition, or None for unknown ids."""
        with self._meta_lock:
            definition = self._definitions.get(workflow_id)
            return definition.model_copy(deep=True) if definition is not None else None

    def get_uncompiled(self, workflow_id: str) -> dsl.WorkflowDefinition | None:
        """Alias over the unified definition store (api compat; retired with the API rework)."""
        with self._meta_lock:
            definition = self._definitions.get(workflow_id)
            return definition.model_copy(deep=True) if definition is not None else None

    def list_uncompiled(self) -> list[str]:
        """Alias over the unified definition store (api compat; retired with the API rework)."""
        with self._meta_lock:
            return sorted(self._definitions)

    def get_node_by_name(self, workflow_id: str, node_name: str) -> BaseNode | None:
        """Return the node instance from the latest compiled version, or None when absent."""
        with self._meta_lock:
            definition = self._definitions.get(workflow_id)
            if definition is None:
                return None
            cached = self._compiled.get((workflow_id, definition.version))
            if cached is None:
                return None
            return cached[1].nodes_map.get(node_name)

    def get_registry_stats(self) -> dict[str, Any]:
        """Return registry-level counters and ids."""
        with self._meta_lock:
            return {
                "workflow_count": len(self._definitions),
                "workflow_ids": self.list_workflows(),
                "node_count": sum(len(entry[1].nodes_map) for entry in self._compiled.values()),
            }

    # -- internals ------------------------------------------------------------

    @contextmanager
    def _selected_versions(
        self,
        definitions: Mapping[tuple[str, int], dsl.WorkflowDefinition],
        *,
        root: tuple[str, int],
    ) -> Iterator[None]:
        """Atomically bind detached definitions and versioned options; never publish them."""
        selected = {}
        options = {}
        with self._meta_lock:
            for key, definition in definitions.items():
                if key != (definition.workflow_id, definition.version):
                    raise ValueError("selected workflow version identity mismatch")
                selected[key] = definition.model_copy(deep=True)
                # Detached host facts need no locally registered compile options.
                # Never borrow options belonging to a different same-version body.
                options[key] = (
                    deepcopy(self._registered_default_edges.get(key))
                    if self._registered_versions.get(key) == definition
                    else None
                )
            token = _SELECTED_VERSIONS.set((self, selected, root, options))
        try:
            yield
        finally:
            _SELECTED_VERSIONS.reset(token)

    def _definition_for(self, workflow_id: str, version: int | None) -> dsl.WorkflowDefinition:
        """Read a loaded fact; scoped lookups must never escape into registry/cache."""
        with self._meta_lock:
            selection = _SELECTED_VERSIONS.get()
            if selection is not None and selection[0] is self:
                if version is None and workflow_id == selection[2][0]:
                    version = selection[2][1]
                definition = selection[1].get((workflow_id, version)) if version is not None else None
            elif version is None:
                definition = self._definitions.get(workflow_id)
            else:
                definition = self._registered_versions.get((workflow_id, version))
            if definition is None:
                raise WorkflowNotFoundError(f"workflow '{workflow_id}' version {version} not found")
            return definition

    def _execution_view(self, definition: dsl.WorkflowDefinition) -> dsl.WorkflowDefinition:
        """Derive current contracts from exact selected facts without rewriting their bodies."""
        return self._contract_view(definition, frozenset())

    def _contract_view(
        self, definition: dsl.WorkflowDefinition, seen: frozenset[tuple[str, int]]
    ) -> dsl.WorkflowDefinition:
        view = definition.model_copy(deep=True)
        seen = seen | {(definition.workflow_id, definition.version)}
        for node in view.nodes:
            if node.type != "subworkflow":
                continue
            cfg = SubWorkflowNodeConfig.model_validate(node.config)
            if cfg.version is None:
                continue  # The runner rejects missing pins before starting a child.
            try:
                child = self._definition_for(cfg.workflow_id, cfg.version)
            except WorkflowNotFoundError:
                continue  # Preserve runtime dangling-reference failure semantics.
            if (child.workflow_id, child.version) not in seen and len(seen) <= self._max_nesting_depth:
                node.outputs = deepcopy(self._contract_view(child, seen).outputs)
        normalized, issues = normalize_output_definition(view)
        return view if issues else normalized

    def _resolve(
        self,
        workflow_id: str,
        version: int | None,
    ) -> tuple[dsl.WorkflowDefinition, BuildResult]:
        """Compile loaded version facts, retaining successful caches only for matching contracts."""
        with self._meta_lock:
            definition = self._definition_for(workflow_id, version)
            view = self._execution_view(definition)
            key = (workflow_id, definition.version)
            selection = _SELECTED_VERSIONS.get()
            options = (
                selection[3] if selection is not None and selection[0] is self else self._registered_default_edges
            )
            edges = deepcopy(options.get(key))
            cached = self._compiled.get(key)
            contracts_match = (
                cached is not None
                and cached[0] == definition
                and cached[2] == edges
                and all(
                    cached[1].nodes_map[node.key].outputs == node.outputs
                    for node in view.nodes
                    if node.type == "subworkflow"
                )
            )
            if cached is not None and cached[0] == definition and contracts_match:
                return definition, cached[1]
            result = self._builder.build_graph(view, default_edges=edges)
            registered = self._registered_versions.get(key)
            if registered is None or (registered == definition and self._registered_default_edges.get(key) == edges):
                self._compiled[key] = (definition, result, deepcopy(edges))
            return definition, result

    @staticmethod
    def _build_run_context(
        definition: dsl.WorkflowDefinition,
        run_id: str,
        run_ctx: RunContext | None,
    ) -> RunContext:
        """Fold the resolved definition's authority into the run context.

        The caller keeps run_id/session/trace/created_by; ``workflow_id``,
        ``workflow_version`` and ``kind`` come from the resolved definition
        (the pin is what actually ran), and an empty ``root_run_id`` defaults
        to this run (itself the root).
        """
        base = run_ctx if run_ctx is not None else RunContext(run_id=run_id, workflow_id=definition.workflow_id)
        return replace(
            base,
            workflow_id=definition.workflow_id,
            workflow_version=definition.version,
            kind=definition.kind,
            root_run_id=base.root_run_id or base.run_id,
            trace_id=base.trace_id or uuid.uuid4().hex,
            definition_snapshot=(
                ""
                if base.mode == "single_node"
                else yaml.safe_dump(_snippet_wire(definition), allow_unicode=True, sort_keys=True)
            ),
        )


def load_definitions_from_dir(directory: str | Path) -> list[dsl.WorkflowDefinition]:
    """Recursively load schema-2 DSL definitions from *.yaml/*.yml files.

    v2-only (the legacy v1 loader is retired): every file must parse through
    ``dsl.load_dsl_from_yaml``, which rejects anything without
    ``schema_version: "2"``. Files are parsed in file-name order (full path
    breaks ties). Any single file failure raises ValueError carrying the file
    path (fail fast); an empty or missing directory logs a warning and
    returns an empty list.
    """
    root = Path(directory)
    paths = sorted([*root.rglob("*.yaml"), *root.rglob("*.yml")], key=lambda path: (path.name, str(path)))
    if not paths:
        logger.warning("no_workflow_definitions_found", directory=str(root))
        return []
    definitions: list[dsl.WorkflowDefinition] = []
    for path in paths:
        try:
            definitions.append(dsl.load_dsl_from_yaml(path))
        except (ValueError, ValidationError) as exc:
            raise ValueError(f"failed to load workflow definition from {path}: {exc}") from exc
    return definitions
