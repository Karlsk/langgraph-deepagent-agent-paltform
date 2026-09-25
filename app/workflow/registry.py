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
from contextlib import contextmanager
from contextvars import ContextVar, Token
from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

import structlog
import yaml
from pydantic import ValidationError

from app.workflow import dsl
from app.workflow._audit import _LOOP_AUDIT, _NODE_META, _RUN_CONTEXT, _LoopAudit, _record_best_effort
from app.workflow._callbacks import _invocation_config
from app.workflow.graph_builder import BuildResult, GraphBuilder, _compiled_budget, build_initial_state
from app.workflow.models import (
    ExecutionLog,
    NestedWorkflowError,
    WorkflowNotFoundError,
)
from app.workflow.nodes.base import (  # noqa: SLF001 — token reset per S11
    _RUN_COLLECTOR,
    BaseNode,
    set_run_collector,
)
from app.workflow.ports import NodeDeps, RunContext, RunRecorder

logger = structlog.get_logger(__name__)

# Workflows currently executing, outermost first (S23). Pushed by execute_workflow
# and reset in its finally, the same paired discipline as the run collector (S11), so
# it never leaks between runs and never crosses threads or coroutines.
_RUN_STACK: ContextVar[tuple[str, ...]] = ContextVar("workflow_run_stack", default=())

# Private host selection is invocation-local and registry-specific. LangGraph
# propagates this context into nested nodes and parallel Send workers.
_SELECTED_DEFINITIONS: ContextVar[tuple[WorkflowRegistry, Mapping[str, dsl.WorkflowDefinition | None]] | None] = (
    ContextVar("workflow_selected_definitions", default=None)
)


@dataclass(frozen=True)
class RunResult:
    """Immutable outcome of a single workflow run (v1 shape + version/root columns)."""

    workflow_id: str
    run_id: str
    output: dict[str, Any]
    execution_logs: list[ExecutionLog]
    started_at: datetime
    finished_at: datetime
    status: Literal["success", "failed"] = "success"
    error_message: str | None = None
    workflow_version: int = 1
    root_run_id: str = ""

    @property
    def duration_ms(self) -> float:
        """Wall-clock duration of the run in milliseconds."""
        return (self.finished_at - self.started_at).total_seconds() * 1000.0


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

    Storage model: one latest ``dsl.WorkflowDefinition`` per id plus a compile
    cache keyed ``(id, version)``. ``register_workflow`` compiles eagerly
    (fail-fast graph validation, node instances available for queries);
    ``register_uncompiled`` stores only and lets the first execute compile.
    An unchanged refresh preserves its successful compile. Changed same-version
    content drops the stale cache entry so the next
    run recompiles; older pinned versions keep their cached graphs until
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
        self._compiled: dict[tuple[str, int], tuple[dsl.WorkflowDefinition, BuildResult]] = {}
        self._default_edges: dict[str, dict[str, str]] = {}
        self._meta_lock = threading.RLock()

    # -- registration ---------------------------------------------------------

    def register_workflow(
        self,
        definition: dsl.WorkflowDefinition,
        *,
        default_edges: dict[str, str] | None = None,
    ) -> str:
        """Store a definition and compile it eagerly (S13 atomic replace).

        Eager compilation fails fast on graph-level violations and fills the
        compile cache for ``(id, version)``, making node instances available
        to queries before any run. A failed replacement leaves the previous
        definition and successful compile intact.
        """
        definition = definition.model_copy(deep=True)
        workflow_id = definition.workflow_id
        with self._meta_lock:
            edges = dict(default_edges) if default_edges is not None else self._default_edges.get(workflow_id)
            result = self._builder.build_graph(definition, default_edges=edges)
            self._definitions[workflow_id] = definition
            if edges is not None:
                self._default_edges[workflow_id] = edges
            self._compiled[(workflow_id, definition.version)] = (definition, result)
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
            self._compiled.pop((workflow_id, definition.version), None)
        return workflow_id

    def delete_workflow(self, workflow_id: str) -> bool:
        """Sole deletion entry (C6/H7): drop all internal map entries atomically."""
        with self._meta_lock:
            if workflow_id not in self._definitions:
                return False
            self._definitions.pop(workflow_id, None)
            self._default_edges.pop(workflow_id, None)
            for key in [key for key in self._compiled if key[0] == workflow_id]:
                del self._compiled[key]
        return True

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
        definition, build = self._resolve(workflow_id, version)  # 1
        run_id = run_ctx.run_id if run_ctx is not None else uuid.uuid4().hex
        ctx = self._build_run_context(definition, run_id, run_ctx)
        stack_token = _RUN_STACK.set((*_RUN_STACK.get(), workflow_id))
        context_token: Token[RunContext | None] | None = None
        loop_audit = _LoopAudit()
        loop_token = _LOOP_AUDIT.set(loop_audit)
        collector = RunLogCollector(run_id)
        collector_token = set_run_collector(collector)
        started_at = datetime.now()
        output: dict[str, Any] = {}
        status: Literal["success", "failed"] = "success"
        error_message: str | None = None
        start_reached = False
        try:
            initial = build_initial_state(definition, payload, secrets_env=dict(os.environ))  # 2
            ctx = replace(ctx, input_data=deepcopy(initial["input"]))
            context_token = _RUN_CONTEXT.set(ctx)
            initial["sys"]["run_id"] = ctx.run_id
            initial["sys"]["trace_id"] = ctx.trace_id
            start_reached = True
            if self._recorder is not None:
                _record_best_effort(self._recorder.start_run, ctx)  # 3
            with _compiled_budget(build.compiled_graph):
                config = _invocation_config(self._deps.callbacks)
                config["recursion_limit"] = self._builder.recursion_limit(definition)
            final = build.compiled_graph.invoke(initial, config=config)  # 4
            output = dict(final.get("output") or {})  # 5 projected channel (V-23)
        except Exception as exc:
            logger.exception("workflow_execution_failed", workflow_id=workflow_id, run_id=run_id)
            status = "failed"
            error_message = f"{type(exc).__name__}: {exc}"
        finally:
            if self._recorder is not None and start_reached:
                loop_audit.drain(self._recorder, run_id, error_message or "workflow ended before loop completion")
            _LOOP_AUDIT.reset(loop_token)
            _RUN_COLLECTOR.reset(collector_token)  # noqa: SLF001 — paired set/reset (S11)
            if context_token is not None:
                _RUN_CONTEXT.reset(context_token)
            _RUN_STACK.reset(stack_token)
        finished_at = datetime.now()
        result = RunResult(
            workflow_id=workflow_id,
            run_id=run_id,
            output=output,
            execution_logs=collector.collect(),
            started_at=started_at,
            finished_at=finished_at,
            status=status,
            error_message=error_message,
            workflow_version=definition.version,
            root_run_id=ctx.root_run_id,
        )
        if self._recorder is not None and start_reached:
            _record_best_effort(self._recorder.finish_run, run_id, result)  # 6 (failure path included)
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
        path = " -> ".join((*stack, workflow_id))
        if workflow_id in stack:
            msg = f"nested workflow cycle detected: {path}"
            raise NestedWorkflowError(msg)
        if len(stack) >= self._max_nesting_depth:
            msg = f"nested workflow depth limit {self._max_nesting_depth} exceeded: {path}"
            raise NestedWorkflowError(msg)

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
        result = self.execute_workflow(workflow_id, payload, version=version, run_ctx=ctx)
        if result.status == "failed":
            msg = f"nested workflow '{workflow_id}' failed: {result.error_message}"
            raise NestedWorkflowError(msg)
        logger.debug(
            "nested_workflow_completed",
            workflow_id=workflow_id,
            caller=caller_label,
            inner_run_id=result.run_id,
            inner_log_count=len(result.execution_logs),
            depth=len(stack) + 1,
        )
        return {
            "output": result.output,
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
    def _selected_definitions(self, definitions: Mapping[str, dsl.WorkflowDefinition | None]) -> Iterator[None]:
        """Bind a host-refreshed current tree for one invocation, never republish it."""
        selected = {
            key: value.model_copy(deep=True) if value is not None else None for key, value in definitions.items()
        }
        token = _SELECTED_DEFINITIONS.set((self, selected))
        try:
            yield
        finally:
            _SELECTED_DEFINITIONS.reset(token)

    def _resolve(
        self,
        workflow_id: str,
        version: int | None,
    ) -> tuple[dsl.WorkflowDefinition, BuildResult]:
        """Version-pinned resolution through the compile cache.

        ``version=None`` resolves the latest definition and compiles it when
        the cache holds no entry for the *same* definition object (a
        re-registered same version recompiles). An explicit old version must
        already be cached; anything else is a WorkflowNotFoundError, never a
        silent fallback.
        """
        with self._meta_lock:
            selection = _SELECTED_DEFINITIONS.get()
            scoped = selection is not None and selection[0] is self
            definition = (
                selection[1].get(workflow_id)
                if scoped and selection is not None
                else self._definitions.get(workflow_id)
            )
            if definition is None:
                msg = f"workflow not found: {workflow_id}"
                raise WorkflowNotFoundError(msg)
            if version is not None and version != definition.version:
                cached = self._compiled.get((workflow_id, version))
                if cached is None:
                    msg = f"workflow '{workflow_id}' version {version} not found"
                    raise WorkflowNotFoundError(msg)
                return cached
            cached = self._compiled.get((workflow_id, definition.version))
            if cached is not None and (cached[0] is definition or (scoped and cached[0] == definition)):
                return cached
            result = self._builder.build_graph(definition, default_edges=self._default_edges.get(workflow_id))
            current = self._definitions.get(workflow_id)
            if current is not None and (current is definition or (scoped and current == definition)):
                self._compiled[(workflow_id, definition.version)] = (current, result)
            return (definition, result)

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
            definition_snapshot=yaml.safe_dump(definition.model_dump(mode="json"), allow_unicode=True, sort_keys=True),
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
