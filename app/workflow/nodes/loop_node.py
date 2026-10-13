"""``loop`` node: cursor step, exit channels and the collected aggregate (CONTRACT §4.8/V-16).

A loop is **not** an executable node: AD-V2-15 compiles it into a parent-graph
cycle — a private ``{key}.__cursor__`` node plus a back edge from the last body
member (spec-p2 §5.2). This module owns everything the compiler needs from the
loop side:

* :class:`LoopConfig` — the frozen config model (``items`` / ``while``
  mutually exclusive and required, explicit ``body`` members, ``max_iterations``
  safety valve, ``exit_when``, ``check_before_first``, parallel knobs);
* :meth:`LoopNode.build_runnable` — the cursor step: aggregate the round that
  just finished into ``collected`` (V-11), decide the route through the three
  §5.3 exit channels, then publish its private cursor for next-round views;
* :meth:`LoopNode.build_router` — reads the route the cursor just wrote.
  EXP-LOOPCYCLE-4 measured that a conditional-edge router sees its source
  node's own writes in the same super-step, so the decision is taken once, in
  the cursor, and never re-evaluated.

Semantics frozen by CONTRACT §6: do-while (V-09 — ``exit_when`` / ``while`` are
evaluated only after a body round, unless ``check_before_first``), while-mode
safety valve (V-10 — ``loop_max_iterations_hit`` warning then a normal exit, or
``LoopLimitExceededError`` under ``raise_on_max``) and the collected shape
``[{iteration_index, outputs: {<body_key>: {...}}}]`` (V-11). ``iteration_index``
is 0-based and identical in ``sys`` and in ``collected``.

Body channels are LastValue, so each round overwrites the previous one (V-21);
``collected`` is the only product that survives the loop (V-08).

``parallel: true`` compiles to the ``Send`` map-reduce form instead (EXP-SEND):
the cursor becomes a dispatcher, one ``{key}.__body__`` instance runs the whole
conditional body per item under a per-loop ``max_concurrency`` semaphore, and
``{key}.__finalize__`` sorts the appended instances into ``collected`` (V-11).
Every item is dispatched at once, so the round-boundary knobs (``while``,
``exit_when``, ``check_before_first``) are rejected on the parallel form.

Dependency red-line: langgraph/langchain public API + app.workflow internals
only; never app.core / app.services.
"""

from __future__ import annotations

import threading
import uuid
from collections.abc import Callable, Mapping
from copy import deepcopy
from typing import Any, Literal, override

import structlog
from langchain_core.runnables import Runnable, RunnableConfig, RunnableLambda
from langgraph.types import Send

from app.workflow._audit import _LOOP_AUDIT, _RUN_CONTEXT
from app.workflow.conditions import evaluate_condition
from app.workflow.node_types import builtin_node_descriptor
from app.workflow.dsl import FieldDef
from app.workflow.loop_config import LoopConfig as LoopConfig
from app.workflow.models import (
    ContractMismatchError,
    LoopLimitExceededError,
    WorkflowValidationError,
)
from app.workflow.nodes.base import BaseNode
from app.workflow.nodes.factory import register_node_type
from app.workflow.ports import NodeDeps, NodeMeta
from app.workflow.rules import _check_deadline
from app.workflow.value_resolver import resolve_value
from app.workflow.var_pool import VarPool

logger = structlog.get_logger(__name__)

CURSOR_SUFFIX = ".__cursor__"
BODY_SUFFIX = ".__body__"
FINALIZE_SUFFIX = ".__finalize__"
ROUTE_CONTINUE: Literal["continue"] = "continue"
ROUTE_EXIT: Literal["exit"] = "exit"
# Per-instance label inside the Send payload (EXP-SEND-6); never a state channel.
ITERATION_KEY = "__iteration__"

DEFAULT_OUTPUTS: list[FieldDef] = builtin_node_descriptor("loop").default_outputs


def cursor_channel_for(key: str) -> str:
    """Private cursor channel of loop ``key`` (V-16).

    Mirrored by ``state._cursor_channel`` (state.py may not import node
    modules); ``tests/unit/workflow/test_loop_node.py`` is the drift gate.
    """
    return f"loop__{key}__cursor"


class LoopNode(BaseNode):
    """Loop node: compiles to a cursor + cycle instead of running as a node (V-16)."""

    def __init__(
        self,
        key: str,
        config: LoopConfig | dict[str, Any],
        inputs: dict[str, Any] | None = None,
        outputs: list[FieldDef] | None = None,
        deps: NodeDeps | None = None,
    ) -> None:
        """Validate the config shape and materialize the ``collected`` contract (§4.8)."""
        cfg = (
            config.model_copy(deep=True)
            if isinstance(config, LoopConfig)
            else LoopConfig.model_validate(deepcopy(config or {}))
        )
        contract = outputs if outputs is not None else [field.model_copy(deep=True) for field in DEFAULT_OUTPUTS]
        super().__init__(key, "loop", cfg.model_dump(by_alias=True), contract, deps)
        self._loop_config = cfg
        self.inputs = deepcopy(inputs or {})
        self._body_graph: Any = None
        self._child_limit = 0

    @property
    def cursor_name(self) -> str:
        """Graph node name of this loop's cursor (CONTRACT §4.9 ``loop_cursors``)."""
        return f"{self.key}{CURSOR_SUFFIX}"

    @property
    def cursor_channel(self) -> str:
        """Private state channel holding ``{index, items, route}`` (V-16)."""
        return cursor_channel_for(self.key)

    @property
    def outputs_channel(self) -> str:
        """Channel carrying the loop's only outward product, ``collected`` (V-08)."""
        return f"nodes__{self.key}__outputs"

    @property
    def body(self) -> list[str]:
        """Declared body members; explicit edges determine execution order."""
        return list(self._loop_config.body)

    @property
    def max_iterations(self) -> int:
        """Safety-valve bound (§5.3 ②), the loop term of ``recursion_limit`` (§4.9)."""
        return self._loop_config.max_iterations

    @property
    def parallel(self) -> bool:
        """True for the ``Send`` map-reduce form: one body instance per item."""
        return self._loop_config.parallel

    @property
    def max_concurrency(self) -> int:
        """Upper bound of simultaneously running body instances (§4.8)."""
        return self._loop_config.max_concurrency

    @property
    def body_name(self) -> str:
        """Graph node name running one body instance of a parallel loop."""
        return f"{self.key}{BODY_SUFFIX}"

    @property
    def finalize_name(self) -> str:
        """Graph node name aggregating every instance into ``collected`` (V-11)."""
        return f"{self.key}{FINALIZE_SUFFIX}"

    def _bind_body_graph(self, compiled: Any, child_limit: int) -> None:
        """Bind the verified conditional child and its immutable ledger budget."""
        self._body_graph = compiled
        self._child_limit = child_limit

    def _iteration_view(self, state: Any) -> dict[str, Any]:
        """Detached node/router view; never publish iteration keys to global sys."""
        data = deepcopy(dict(state))
        cursor = data.get(self.cursor_channel) or {}
        system = data.get("sys") or {}
        system.pop("iteration_index", None)
        system.pop("iteration_item", None)
        system["iteration_index"] = int(cursor.get("index", 1)) - 1
        items = cursor.get("items")
        if items is not None:
            system["iteration_item"] = deepcopy(items[system["iteration_index"]])
        elif "item" in cursor:
            system["iteration_item"] = deepcopy(cursor["item"])
        data["sys"] = system
        return data

    @override
    def validate_config(self) -> None:
        """Exactly one iteration driver: ``items`` (foreach) or ``while`` (condition).

        The parallel form is foreach-only and has no round boundary, so ``while``
        and the round-boundary exits are rejected on it.
        """
        cfg = self._loop_config
        if cfg.items is None and cfg.while_ is None:
            msg = f"LoopNode '{self.key}': config.items or config.while is required (foreach / while mode)"
            raise WorkflowValidationError(msg)
        if cfg.items is not None and cfg.while_ is not None:
            msg = f"LoopNode '{self.key}': config.items and config.while are mutually exclusive"
            raise WorkflowValidationError(msg)
        if cfg.parallel and cfg.while_ is not None:
            msg = (
                f"LoopNode '{self.key}': parallel requires config.items (foreach) — a while "
                "condition has no item set to dispatch"
            )
            raise WorkflowValidationError(msg)
        if cfg.parallel and (cfg.exit_when is not None or cfg.check_before_first):
            msg = (
                f"LoopNode '{self.key}': parallel dispatches every item at once, so the "
                "round-boundary knobs exit_when / check_before_first do not apply"
            )
            raise WorkflowValidationError(msg)

    @override
    def execute(self, pool: VarPool) -> dict[str, Any]:
        """Loops have no execute path — the cursor is the execution unit (V-16)."""
        msg = (
            f"LoopNode '{self.key}' has no execute path: it compiles to the cursor node "
            f"'{self.cursor_name}' plus a body back edge (V-16)"
        )
        raise WorkflowValidationError(msg)

    @override
    def build_runnable(self) -> Runnable:
        """The cursor node: serial round boundary, or the parallel dispatcher."""
        step = self._dispatch_step if self.parallel else self._cursor_step
        return RunnableLambda(self._audited_step(step, terminal=False))

    def build_router(self) -> Callable[[Any], Any]:
        """Conditional-edge router: the serial route, or the parallel Send fan-out."""
        if self._loop_config.parallel:
            return self._build_send_router()
        channel = self.cursor_channel
        key = self.key

        def router(state: Any) -> str:
            data = state if isinstance(state, Mapping) else dict(state)
            route = (data.get(channel) or {}).get("route")
            if route not in (ROUTE_CONTINUE, ROUTE_EXIT):
                msg = f"LoopNode '{key}': cursor channel holds no route decision (got {route!r})"
                raise ContractMismatchError(msg)
            return str(route)

        return router

    # --- parallel (Send) form --------------------------------------------

    def build_body_runnable(self) -> Runnable:
        """One Send instance invokes a compiled conditional child (§4.9).

        ``max_concurrency`` is a compile-time per-loop semaphore (EXP-SEND-7):
        the graph-wide config knob of the same name would also throttle
        unrelated fan-out branches.
        """
        gate = threading.Semaphore(self._loop_config.max_concurrency)

        def _fn(state: dict, config: RunnableConfig) -> dict:
            data = state if isinstance(state, Mapping) else dict(state)
            iteration = dict(data.get(ITERATION_KEY) or {})
            index = int(iteration.get("index", 0))
            with gate:
                return self._run_instance(dict(data), index, iteration.get("item"), config)

        return RunnableLambda(_fn)

    def build_finalize_runnable(self) -> Runnable:
        """Aggregate the appended instances into ``collected`` (V-11).

        EXP-SEND-9: the add-reducer append order is the task order and the API
        promises nothing, so the index sort here is a requirement.
        """

        def _fn(state: dict) -> dict:
            data = state if isinstance(state, Mapping) else dict(state)
            pool = VarPool(dict(data), writer_key=self.key)
            entries = {entry["iteration_index"]: entry for entry in data.get(self._entries_channel) or []}
            expected = len((data.get(self.cursor_channel) or {}).get("items") or [])
            if set(entries) != set(range(expected)):
                raise ContractMismatchError(f"LoopNode '{self.key}': incomplete parallel instances")
            pool.set("collected", [entries[index] for index in sorted(entries)])
            updates = pool.drain()
            logger.debug(
                "loop_parallel_finalized",
                node=self.key,
                iterations=len(updates[self.outputs_channel]["collected"]),
            )
            return updates

        return RunnableLambda(self._audited_step(_fn, terminal=True))

    def _audited_step(self, step: Callable[[dict], dict], *, terminal: bool) -> Callable[[dict], dict]:
        """Bind opaque loop identity around recorder calls across synthetic ticks."""

        def invoke(state: dict) -> dict:
            data = dict(state)
            cursor = dict(data.get(self.cursor_channel) or {})
            activation = cursor.get("activation_id")
            audit = _LOOP_AUDIT.get()
            ctx = _RUN_CONTEXT.get()
            recorder = self.deps.recorder if self.deps is not None else None
            if audit is None or ctx is None:
                return step(data)
            if activation is None:
                activation = uuid.uuid4().hex
                audit.start(self.key, activation, recorder, ctx.run_id, {})
            meta = NodeMeta()
            try:
                _check_deadline()
                updates = step(data)
                _check_deadline()
                next_cursor = dict(updates.get(self.cursor_channel) or cursor)
                next_cursor["activation_id"] = activation
                updates[self.cursor_channel] = next_cursor
                if next_cursor.get("reason") == "max_iterations":
                    audit.bound_hit(self.key, activation)
                    meta.meta = {"warnings": ["loop_max_iterations_hit"]}
                if terminal or (not self.parallel and next_cursor.get("route") == ROUTE_EXIT):
                    audit.finish(
                        self.key, activation, recorder, ctx.run_id, updates.get(self.outputs_channel), None, meta
                    )
                return updates
            except Exception as exc:
                if isinstance(exc, LoopLimitExceededError) or cursor.get("reason") == "max_iterations":
                    meta.meta = {"warnings": ["loop_max_iterations_hit"]}
                audit.finish(self.key, activation, recorder, ctx.run_id, None, f"{type(exc).__name__}: {exc}", meta)
                raise

        return invoke

    def _build_send_router(self) -> Callable[[Any], Any]:
        """Fan out one Send per item; an empty item list goes straight to finalize.

        EXP-SEND-1/6: a Send payload *replaces* the node input, so the router
        packs the state snapshot next to the per-instance ``__iteration__``.
        """
        body_name = self.body_name
        finalize_name = self.finalize_name
        channel = self.cursor_channel
        key = self.key

        def router(state: Any) -> Any:
            data = state if isinstance(state, Mapping) else dict(state)
            items = list((data.get(channel) or {}).get("items") or [])
            if not items:
                return finalize_name
            snapshot = deepcopy(dict(data))
            logger.debug("loop_parallel_fanout", node=key, instances=len(items))
            return [
                Send(body_name, {**deepcopy(snapshot), ITERATION_KEY: {"index": index, "item": deepcopy(item)}})
                for index, item in enumerate(items)
            ]

        return router

    def _dispatch_step(self, state: dict) -> dict:
        """Resolve the items once and publish them for the Send router."""
        data = state if isinstance(state, Mapping) else dict(state)
        items = self._resolve_items(VarPool(dict(data)))
        reason = "max_iterations" if len(items) > self.max_iterations else "items_exhausted"
        if len(items) > self.max_iterations:
            if self._loop_config.raise_on_max:
                raise LoopLimitExceededError(f"LoopNode '{self.key}' exceeded max_iterations={self.max_iterations}")
            logger.warning(
                "loop_max_iterations_hit",
                node=self.key,
                max_iterations=self.max_iterations,
                iterations=self.max_iterations,
            )
            items = items[: self.max_iterations]
        updates: dict[str, Any] = {self.cursor_channel: {"index": 0, "items": items, "reason": reason}}
        if items:
            return updates
        # Empty items still route to finalize; publish complete empty outputs now.
        writer = VarPool(dict(data), writer_key=self.key)
        writer.set("collected", [])
        updates.update(writer.drain())
        logger.debug("loop_exited", node=self.key, reason="items_empty", iterations=0)
        return updates

    @property
    def _entries_channel(self) -> str:
        """Private aggregation channel, never a node outputs dictionary."""
        return f"loop__{self.key}__entries"

    def _run_instance(
        self,
        data: dict[str, Any],
        index: int,
        item: Any,
        config: RunnableConfig,
    ) -> dict[str, Any]:
        """Invoke one isolated conditional child with inherited checkpoint config."""
        view = deepcopy({key: value for key, value in data.items() if key != ITERATION_KEY})
        view[self.cursor_channel] = {"index": index + 1, "item": deepcopy(item)}
        for key in self.body:
            view[f"nodes__{key}__outputs"] = {}
            view[f"nodes__{key}__meta"] = {}
        completed = self._body_graph.invoke(view, {**config, "recursion_limit": self._child_limit})
        outputs = self._body_snapshot(completed)
        logger.debug("loop_parallel_instance_done", node=self.key, iteration_index=index)
        return {self._entries_channel: [{"iteration_index": index, "outputs": outputs}]}

    # --- cursor step ------------------------------------------------------

    def _cursor_step(self, data: dict[str, Any]) -> dict[str, Any]:
        """One cursor invocation = one loop boundary (§5.2 / §5.3).

        ``index`` counts the rounds already dispatched, so on entry the round
        ``index - 1`` has just finished and is aggregated here — which is what
        gives ``exit_when`` / ``while`` their do-while timing (V-09).
        """
        cfg = self._loop_config
        cursor = dict(data.get(self.cursor_channel) or {})
        index = int(cursor.get("index", 0))
        items = list(cursor["items"]) if cursor.get("items") is not None else None
        view = VarPool(self._iteration_view(data) if index > 0 else data)
        if index == 0 and cfg.items is not None:
            items = self._resolve_items(view)

        collected = list((data.get(self.outputs_channel) or {}).get("collected") or [])
        if index > 0:
            collected.append({"iteration_index": index - 1, "outputs": self._body_snapshot(data)})

        route, reason = self._decide(index, items, view)
        outputs_writer = VarPool(data, writer_key=self.key)
        outputs_writer.set("collected", collected)
        updates: dict[str, Any] = outputs_writer.drain()
        updates[self.cursor_channel] = {"index": index, "items": items, "route": route, "reason": reason}
        if route == ROUTE_EXIT:
            logger.debug("loop_exited", node=self.key, reason=reason, iterations=index)
            return updates

        # Explicit writes persist round cleanup through native checkpoints.
        for key in self.body:
            updates[f"nodes__{key}__outputs"] = {}
            updates[f"nodes__{key}__meta"] = {}
        updates[self.cursor_channel] = {"index": index + 1, "items": items, "route": route}
        logger.debug("loop_iteration_started", node=self.key, iteration_index=index)
        return updates

    def _resolve_items(self, view: VarPool) -> list[Any]:
        """Resolve the ``items`` value syntax once, on the first cursor entry."""
        resolved = resolve_value(self._loop_config.items, view)
        if not isinstance(resolved, list):
            msg = (
                f"LoopNode '{self.key}': config.items resolved to {type(resolved).__name__}, "
                "expected a list of iteration items"
            )
            raise WorkflowValidationError(msg)
        return list(resolved)

    def _body_snapshot(self, data: Mapping[str, Any]) -> dict[str, Any]:
        """Only successful current-round body nodes, including empty outputs (V-11)."""
        return {
            key: deepcopy(dict(data.get(f"nodes__{key}__outputs") or {}))
            for key in self.body
            if (data.get(f"nodes__{key}__meta") or {}).get("finished_at")
        }

    def _decide(self, index: int, items: list[Any] | None, view: VarPool) -> tuple[str, str]:
        """The three §5.3 exit channels, judged in frozen order."""
        cfg = self._loop_config
        if cfg.items is not None and index >= len(items or []):
            return ROUTE_EXIT, "items_exhausted"
        if index >= cfg.max_iterations:
            if cfg.raise_on_max:
                msg = f"LoopNode '{self.key}' exceeded max_iterations={cfg.max_iterations}"
                raise LoopLimitExceededError(msg)
            logger.warning(
                "loop_max_iterations_hit",
                node=self.key,
                max_iterations=cfg.max_iterations,
                iterations=index,
            )
            return ROUTE_EXIT, "max_iterations"
        # do-while (V-09): business exits are judged only after a body round,
        # unless check_before_first opts into a pre-body evaluation.
        if index > 0 or cfg.check_before_first:
            if cfg.exit_when is not None and evaluate_condition(cfg.exit_when, view):
                return ROUTE_EXIT, "exit_when"
            if cfg.while_ is not None and not evaluate_condition(cfg.while_, view):
                return ROUTE_EXIT, "while_false"
        return ROUTE_CONTINUE, ""


register_node_type("loop", LoopNode, descriptor=builtin_node_descriptor("loop"))
