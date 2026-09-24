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
  §5.3 exit channels, then inject ``sys.iteration_index`` / ``sys.iteration_item``
  for the next round (V-06: ``sys.*`` writes belong to cursor nodes only);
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
body chain per item under a per-loop ``max_concurrency`` semaphore, and
``{key}.__finalize__`` sorts the appended instances into ``collected`` (V-11).
Every item is dispatched at once, so the round-boundary knobs (``while``,
``exit_when``, ``check_before_first``) are rejected on the parallel form.

Dependency red-line: langgraph/langchain public API + app.workflow internals
only; never app.core / app.services.
"""

from __future__ import annotations

import threading
from collections.abc import Callable, Mapping, Sequence
from typing import Any, Literal, override

import structlog
from langchain_core.runnables import Runnable, RunnableLambda
from langgraph.types import Send
from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.workflow.conditions import evaluate_condition
from app.workflow.dsl import ConditionTree, FieldDef, FieldType
from app.workflow.models import (
    ContractMismatchError,
    LoopLimitExceededError,
    WorkflowValidationError,
)
from app.workflow.nodes.base import BaseNode
from app.workflow.nodes.factory import register_node_type
from app.workflow.ports import NodeDeps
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

DEFAULT_OUTPUTS: list[FieldDef] = [FieldDef(key="collected", type=FieldType.list)]


def cursor_channel_for(key: str) -> str:
    """Private cursor channel of loop ``key`` (V-16).

    Mirrored by ``state._cursor_channel`` (state.py may not import node
    modules); ``tests/unit/workflow/test_loop_node.py`` is the drift gate.
    """
    return f"loop__{key}__cursor"


class LoopConfig(BaseModel):
    """Loop node configuration (CONTRACT §4.8, field set frozen)."""

    model_config = ConfigDict(extra="forbid")

    items: Any | None = None  # 值语法（list）；items/while 二选一必填
    while_: ConditionTree | None = Field(default=None, alias="while")
    body: list[str]  # 显式成员，非空不重复
    max_iterations: int = Field(default=100, ge=1)
    exit_when: ConditionTree | None = None
    check_before_first: bool = False
    parallel: bool = False
    max_concurrency: int = Field(default=5, ge=1)
    raise_on_max: bool = False

    @field_validator("body")
    @classmethod
    def _body_non_empty_and_unique(cls, value: list[str]) -> list[str]:
        """Reject an empty body and duplicated members (§5.1: explicit membership)."""
        if not value:
            msg = "loop body must declare at least one member"
            raise ValueError(msg)
        duplicates = sorted({key for key in value if value.count(key) > 1})
        if duplicates:
            msg = f"loop body members must be unique, got duplicates: {duplicates}"
            raise ValueError(msg)
        return value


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
        cfg = config if isinstance(config, LoopConfig) else LoopConfig.model_validate(config or {})
        contract = outputs if outputs is not None else [field.model_copy(deep=True) for field in DEFAULT_OUTPUTS]
        super().__init__(key, "loop", cfg.model_dump(by_alias=True), contract, deps)
        self._loop_config = cfg
        self.inputs = dict(inputs or {})
        self._nested_loops: list[str] = []
        self._body_nodes: dict[str, BaseNode] = {}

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
        """Declared body members, in execution order."""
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

    def bind_body_nodes(self, nodes: Mapping[str, BaseNode]) -> None:
        """Record the body member instances the parallel wrapper runs (compile time).

        Mirrors :meth:`bind_nested_loops`: a binding, not run state (V-15).
        """
        self._body_nodes = dict(nodes)

    def bind_nested_loops(self, keys: list[str]) -> None:
        """Record the body members that are loops themselves (compile-time, V-16).

        A nested cursor keeps its own index, so the enclosing cursor resets it —
        and the nested ``collected`` — at the start of every round; without that
        the inner loop would run once and stay exhausted for the rest of the
        outer iterations.
        """
        self._nested_loops = list(keys)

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
        if self._loop_config.parallel:
            return RunnableLambda(self._dispatch_step)

        def _fn(state: dict) -> dict:
            data = state if isinstance(state, Mapping) else dict(state)
            return self._cursor_step(dict(data))

        return RunnableLambda(_fn)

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
        """One Send instance = one whole body chain run (§4.10, EXP-SEND-6).

        ``max_concurrency`` is a compile-time per-loop semaphore (EXP-SEND-7):
        the graph-wide config knob of the same name would also throttle
        unrelated fan-out branches.
        """
        gate = threading.Semaphore(self._loop_config.max_concurrency)
        members = [(key, self._body_nodes[key].build_runnable()) for key in self.body]

        def _fn(state: dict) -> dict:
            data = state if isinstance(state, Mapping) else dict(state)
            iteration = dict(data.get(ITERATION_KEY) or {})
            index = int(iteration.get("index", 0))
            with gate:
                return self._run_instance(dict(data), index, iteration.get("item"), members)

        return RunnableLambda(_fn)

    def build_finalize_runnable(self) -> Runnable:
        """Aggregate the appended instances into ``collected`` (V-11).

        EXP-SEND-9: the add-reducer append order is the task order and the API
        promises nothing, so the index sort here is a requirement.
        """
        body_keys = list(self.body)

        def _fn(state: dict) -> dict:
            data = state if isinstance(state, Mapping) else dict(state)
            pool = VarPool(dict(data), writer_key=self.key)
            pool.set("collected", _collect_instances(data, body_keys))
            updates = pool.drain()
            logger.debug(
                "loop_parallel_finalized",
                node=self.key,
                iterations=len(updates[self.outputs_channel]["collected"]),
            )
            return updates

        return RunnableLambda(_fn)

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
            snapshot = dict(data)
            logger.debug("loop_parallel_fanout", node=key, instances=len(items))
            return [
                Send(body_name, {**snapshot, ITERATION_KEY: {"index": index, "item": item}})
                for index, item in enumerate(items)
            ]

        return router

    def _dispatch_step(self, state: dict) -> dict:
        """Resolve the items once and publish them for the Send router."""
        data = state if isinstance(state, Mapping) else dict(state)
        items = self._resolve_items(VarPool(dict(data)))
        updates: dict[str, Any] = {self.cursor_channel: {"index": 0, "items": items}}
        if items:
            return updates
        # EXP-SEND-5：零 Send 会跳过整条 body/finalize 分支，collected 只能由分发器写
        writer = VarPool(dict(data), writer_key=self.key)
        writer.set("collected", [])
        updates.update(writer.drain())
        logger.debug("loop_exited", node=self.key, reason="items_empty", iterations=0)
        return updates

    def _run_instance(
        self,
        data: dict[str, Any],
        index: int,
        item: Any,
        members: Sequence[tuple[str, Runnable]],
    ) -> dict[str, Any]:
        """Run the body chain once for ``index``, on a private view of the snapshot.

        Each member goes through its own ``build_runnable`` — the frozen §4.7
        execution unit, outputs contract gate included — and its outputs are fed
        back into the view so the next member reads *this* instance's results.
        """
        view = {key: value for key, value in data.items() if key != ITERATION_KEY}
        view["sys"] = {**(data.get("sys") or {}), "iteration_index": index, "iteration_item": item}
        updates: dict[str, Any] = {}
        for key, runnable in members:
            drained = dict(runnable.invoke(view))
            outputs = dict(drained.get(f"nodes__{key}__outputs") or {})
            meta = dict(drained.get(f"nodes__{key}__meta") or {})
            meta["iteration_index"] = index
            view[f"nodes__{key}__outputs"] = outputs
            updates[f"nodes__{key}__outputs"] = [{"iteration_index": index, "outputs": outputs}]
            updates[f"nodes__{key}__meta"] = [meta]
        logger.debug("loop_parallel_instance_done", node=self.key, iteration_index=index)
        return updates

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
        view = VarPool(data)
        if index == 0 and cfg.items is not None:
            items = self._resolve_items(view)

        collected = list((data.get(self.outputs_channel) or {}).get("collected") or [])
        if index > 0:
            collected.append({"iteration_index": index - 1, "outputs": self._body_snapshot(data)})

        route, reason = self._decide(index, items, view)
        outputs_writer = VarPool(data, writer_key=self.key)
        outputs_writer.set("collected", collected)
        updates: dict[str, Any] = outputs_writer.drain()
        updates[self.cursor_channel] = {"index": index, "items": items, "route": route}
        if route == ROUTE_EXIT:
            logger.debug("loop_exited", node=self.key, reason=reason, iterations=index)
            return updates

        system_writer = VarPool(data, writer_key=self.cursor_name)
        system_writer.set_system("iteration_index", index)
        if items is not None:
            system_writer.set_system("iteration_item", items[index])
        updates.update(system_writer.drain())
        # 嵌套 loop：本轮重新开跑，游标与 collected 归零（否则内层首轮后即耗尽）
        for nested in self._nested_loops:
            updates[cursor_channel_for(nested)] = {}
            updates[f"nodes__{nested}__outputs"] = {}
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
        """This round's body outputs, keyed by body member in declared order (V-11)."""
        return {key: dict(data.get(f"nodes__{key}__outputs") or {}) for key in self.body}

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


def _collect_instances(data: Mapping[str, Any], body_keys: Sequence[str]) -> list[dict[str, Any]]:
    """Group the appended body entries into the V-11 ``collected`` shape, index order.

    The body channels of a parallel loop are append-only lists of
    ``{"iteration_index", "outputs"}`` (§4.10), one entry per instance and body
    member; entries of the same index are merged into one round.
    """
    per_index: dict[int, dict[str, Any]] = {}
    for key in body_keys:
        for entry in data.get(f"nodes__{key}__outputs") or []:
            index = int(entry["iteration_index"])
            per_index.setdefault(index, {})[key] = dict(entry.get("outputs") or {})
    return [{"iteration_index": index, "outputs": per_index[index]} for index in sorted(per_index)]


register_node_type("loop", LoopNode)
