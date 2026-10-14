"""Graph builder: v2 WorkflowDefinition -> compiled langgraph StateGraph (CONTRACT §4.9).

Six-step frozen build order: ``create_state`` -> structural validation ->
``add_node`` (uniform factory ctor, VarPool write path) -> edges (ConditionTree
routers via ``evaluate_condition``; multiple unconditional out-edges = native
fan-out) -> explicit serial/parallel conditional body wiring ->
``recursion_limit``. ``build_initial_state`` is the run bootstrap pure function
replacing v1 ``VarPool.init_inputs/init_static``.

Design decisions recorded here (no frozen §4.x wording to the contrary):
- ``features.allow_private_networks`` reaches http nodes through the factory's
  verbatim ``**ctor_kwargs`` passthrough — §4.8 keeps the SSRF switch out of
  ``HTTPConfig`` and ``NodeDeps`` is frozen at seven slots.
- ``SecretRef.provider`` resolves through ``secrets_env[provider]``: the host
  decides the keying, the engine stays a pure function (V-04).
- Dispatch cycles for ``recursion_limit`` are the non-trivial strongly
  connected components of the node graph (AD-V2-15 extension, V-21): any cycle
  without a loop node is a dispatch back-edge cycle.

Dependency red-line: langgraph public API + app.workflow internals only; never
pull in app.core / app.services / registry internals (H5: the builder holds no
registry reference).
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from copy import deepcopy
from dataclasses import dataclass
from datetime import datetime, timezone
from types import MappingProxyType
from typing import Any, Literal, NamedTuple
from uuid import uuid4

from langchain_core.runnables import RunnableConfig, RunnableLambda
from langgraph.graph import END, StateGraph
import structlog

from app.workflow.conditions import evaluate_condition
from app.workflow.dsl import ConditionOp, ConditionTree, Edge, Node, WorkflowDefinition
from app.workflow.models import (
    ConditionNotMatchedError,
    ConfigError,
    WorkflowValidationError,
)
from app.workflow.node_types import check_node_static
from app.workflow.output_bindings import check_output_writers, normalize_output_definition
from app.workflow.nodes.base import BaseNode
from app.workflow.nodes.factory import create_node
from app.workflow.outputs_contract import (
    _ANSWER_COLLECTOR,
    _normalize_task_inputs,
    _normalize_chat_payload,
    _render_history_text,
    _state_var_default,
)
from app.workflow.loop_config import LoopConfig, _parsed_loop_configs
from app.workflow.nodes.loop_node import ROUTE_CONTINUE, ROUTE_EXIT, LoopNode, cursor_channel_for
from app.workflow.ports import NodeDeps
from app.workflow.rules import _check_deadline
from app.workflow.state import create_state, parallel_body_members
from app.workflow.topology import TopologyAnalysis, analyze_topology
from app.workflow.validation import _check_field_defs, effective_outputs
from app.workflow.var_pool import VarPool

logger = structlog.get_logger(__name__)


@dataclass(frozen=True)
class _CompletionPlan:
    """Resolved branch boundaries; names cannot collide with DSL node keys."""

    destinations: Mapping[int, str]
    owners: Mapping[str, str]
    barriers: tuple[tuple[tuple[str, ...], str], ...]


def _complete(state: Any) -> dict[str, Any]:  # noqa: ARG001
    """Emit only a native scheduling token, without changing business state."""
    return {}


def _completion_plan(topology: TopologyAnalysis) -> _CompletionPlan:
    """Collapse inner completion edge groups before their enclosing AND arms.

    Shared DSL joins need no extra business execution: an inner native barrier
    can terminate at its enclosing arm's completion token instead.
    """
    destinations: dict[int, str] = {}
    owners: dict[str, str] = {}
    barriers: list[tuple[tuple[str, ...], str]] = []
    groups: list[tuple[str, frozenset[int]]] = []
    for region in sorted(topology.joins, key=lambda item: sum(len(arm.members) for arm in item.branches)):
        tokens: list[str] = []
        combined: set[int] = set()
        for index, arm in enumerate(region.branches):
            name = f"{region.source}.__complete_{index}__"
            tokens.append(name)
            owners[name] = region.source
            ids = frozenset(edge.index for edge in arm.completion_edges)
            combined.update(ids)
            covered: set[int] = set()
            for position, (join, group) in enumerate(groups):
                if join == region.join and group <= ids and barriers[position][1] == region.join:
                    barriers[position] = (barriers[position][0], name)
                    covered.update(group)
            for edge_id in ids - covered:
                destinations[edge_id] = name
        barriers.append((tuple(tokens), region.join))
        groups.append((region.join, frozenset(combined)))
    return _CompletionPlan(MappingProxyType(destinations), MappingProxyType(owners), tuple(barriers))


def _edge_destination(topology: TopologyAnalysis, completion: _CompletionPlan, source: str, target: str) -> str:
    """Resolve routing with effective edge locators, never indexing raw predicates."""
    return next(
        (
            completion.destinations.get(edge.index, target)
            for edge in topology.edges
            if edge.source == source and edge.target == target
        ),
        target,
    )


@dataclass(frozen=True)
class _NodeCost:
    """One actual generated parent node and its disjoint billing region."""

    name: str
    region: str
    units: int = 1


@dataclass(frozen=True)
class _CostLedger:
    """Immutable W ledger, retained for the lifetime of one compiled graph."""

    nodes: tuple[_NodeCost, ...]
    serial: tuple[tuple[str, int, int], ...]  # key, longest path B, max iterations N
    parallel: tuple[tuple[str, int], ...]  # key, independent child limit B+1
    cycles: tuple[tuple[frozenset[str], int, int], ...]  # members, expanded C, max cycles
    completion: _CompletionPlan
    work: int


_ACTIVE_COST: ContextVar[_CostLedger | None] = ContextVar("workflow_compiled_cost", default=None)


@contextmanager
def _compiled_budget(compiled: Any) -> Iterator[None]:
    """Bind only the resolved graph's budget calculation, resetting even on failure."""
    token = _ACTIVE_COST.set(getattr(compiled, "_workflow_cost_ledger", None))
    try:
        yield
    finally:
        _ACTIVE_COST.reset(token)


def _cost_ledger(defn: WorkflowDefinition, topology: TopologyAnalysis, completion: _CompletionPlan) -> _CostLedger:
    """Bill the same generated node recipe used by wiring, never a last-build cache."""
    nodes: list[_NodeCost] = []
    serial: list[tuple[str, int, int]] = []
    parallel: list[tuple[str, int]] = []
    cycle_owner = {key: f"cycle:{entry}" for members, entry in topology.cycle_entries.items() for key in members}
    configs = {node.key: LoopConfig.model_validate(node.config) for node in defn.nodes if node.type == "loop"}
    for node in defn.nodes:
        key = node.key
        if key in configs:
            config = configs[key]
            region = f"loop:{key}"
            nodes.append(_NodeCost(f"{key}.__cursor__", region))
            body = topology.bodies[key]
            if config.parallel:
                nodes.extend((_NodeCost(f"{key}.__body__", region), _NodeCost(f"{key}.__finalize__", region)))
                parallel.append((key, body.longest_path + 1))
            else:
                serial.append((key, body.longest_path, config.max_iterations))
        elif key in topology.body_owner:
            owner = topology.body_owner[key]
            if not configs[owner].parallel:
                nodes.append(_NodeCost(key, f"loop:{owner}"))
        else:
            nodes.append(_NodeCost(key, cycle_owner.get(key, "ordinary")))
    nodes.extend(_NodeCost(name, cycle_owner.get(owner, "ordinary")) for name, owner in completion.owners.items())
    cycles = tuple(
        (members, sum(item.units for item in nodes if item.region == f"cycle:{entry}"), defn.max_cycles)
        for members, entry in topology.cycle_entries.items()
    )
    work = sum(item.units for item in nodes if item.region == "ordinary")
    work += sum(1 + rounds * (body + 1) for _, body, rounds in serial)
    work += sum(sum(item.units for item in nodes if item.region == f"loop:{key}") for key, _ in parallel)
    work += sum(cost * rounds for _, cost, rounds in cycles)
    return _CostLedger(tuple(nodes), tuple(serial), tuple(parallel), cycles, completion, work)


class BuildResult(NamedTuple):
    """Build output: compiled graph, node instances and loop cursor channels (CONTRACT §4.9)."""

    compiled_graph: Any  # langgraph CompiledStateGraph
    nodes_map: dict[str, BaseNode]  # collected by the registry for logs
    loop_cursors: dict[str, str]  # loop key -> f"{key}.__cursor__" (TC-P2-09)


class GraphBuilder:
    """Compiles a v2 WorkflowDefinition into an executable langgraph graph."""

    def __init__(
        self,
        *,
        no_match_policy: Literal["raise", "default"] = "raise",
        deps: NodeDeps | None = None,
    ) -> None:
        """Store the no-match routing policy and the injected node deps; no registry reference (H5)."""
        self.no_match_policy = no_match_policy
        self._deps = deps

    def build_graph(
        self,
        defn: WorkflowDefinition,
        *,
        default_edges: dict[str, str] | None = None,
    ) -> BuildResult:
        """Six-step build (CONTRACT §4.9, order frozen)."""
        defn, issues = normalize_output_definition(defn)
        if issues:
            raise WorkflowValidationError(
                "; ".join(f"{issue.code} at {'/'.join(issue.path)}: {issue.message}" for issue in issues)
            )
        state_model = create_state(defn)  # 1
        topology = self._validate_definition(defn, default_edges)  # 2, before any node factory call
        graph = StateGraph(state_model)
        completion = _completion_plan(topology)
        ledger = _cost_ledger(defn, topology, completion)
        nodes_map = self._add_nodes(graph, defn, topology, ledger, default_edges)  # 3
        for name in completion.owners:
            graph.add_node(name, RunnableLambda(_complete))
        for sources, target in completion.barriers:
            graph.add_edge(list(sources), _graph_name(target, _loop_nodes(nodes_map)))
        self._add_edges(
            graph, defn, nodes_map, default_edges, topology, completion
        )  # 4 loop 环在步骤 4 内编译（V-16）
        graph.set_entry_point(_graph_name(defn.entry_point, _loop_nodes(nodes_map)))
        compiled: Any = graph.compile()  # 5
        if {item.name for item in ledger.nodes} != set(graph.nodes):
            raise WorkflowValidationError("compiled node set differs from the execution cost ledger")
        compiled._workflow_cost_ledger = ledger  # private, owned by this exact compiled graph
        loop_cursors = {key: node.cursor_name for key, node in _loop_nodes(nodes_map).items()}
        return BuildResult(compiled_graph=compiled, nodes_map=nodes_map, loop_cursors=loop_cursors)  # 6

    def recursion_limit(self, defn: WorkflowDefinition) -> int:
        """Return the immutable resolved build budget, or analyze a standalone DSL."""
        ledger = _ACTIVE_COST.get()
        if ledger is None:
            topology = analyze_topology(defn)
            if topology.issues:
                raise WorkflowValidationError("; ".join(issue.message for issue in topology.issues))
            ledger = _cost_ledger(defn, topology, _completion_plan(topology))
        return ledger.work + 1

    def _validate_definition(
        self,
        defn: WorkflowDefinition,
        default_edges: dict[str, str] | None = None,
    ) -> TopologyAnalysis:
        """Graph-level validation (C5): every error names workflow_id and the offender."""
        workflow_id = defn.workflow_id
        if not workflow_id:
            msg = "workflow_id must be non-empty"
            raise ValueError(msg)
        static_issues = [(index, issue) for index, node in enumerate(defn.nodes) for issue in check_node_static(node)]
        if static_issues:
            raise WorkflowValidationError(
                "; ".join(
                    f"{issue.code} at nodes/{index}/{'/'.join(issue.path)}: {issue.message}"
                    for index, issue in static_issues
                )
            )
        field_issues = _check_field_defs(defn)
        if field_issues:
            raise WorkflowValidationError(
                "; ".join(f"{i.code} at {'/'.join(i.path or ())}: {i.message}" for i in field_issues)
            )
        effective = _effective_definition(defn, default_edges) if self.no_match_policy == "default" else defn
        analysis = analyze_topology(effective)
        if analysis.issues:
            detail = f"workflow {workflow_id!r}: " + "; ".join(
                f"{issue.code}: {issue.message}" for issue in analysis.issues
            )
            if any(
                issue.code == "ENTRY_MISSING" or (issue.code == "GRAPH_TOPOLOGY_INVALID" and issue.path[0] == "edges")
                for issue in analysis.issues
            ):
                raise ValueError(detail)
            raise WorkflowValidationError(detail)
        locations = check_output_writers(effective, analysis)
        if locations:
            raise WorkflowValidationError(
                "; ".join(f"{issue.code} at {'/'.join(issue.path)}: {issue.message}" for issue in locations)
            )
        return analysis

    def _add_nodes(
        self,
        graph: StateGraph,
        defn: WorkflowDefinition,
        topology: TopologyAnalysis,
        ledger: _CostLedger,
        default_edges: dict[str, str] | None,
    ) -> dict[str, BaseNode]:
        """Create each node through the uniform factory ctor and attach its runnable.

        A loop is the sanctioned exception to "one DSL key = one graph node":
        V-16 registers its cursor under ``{key}.__cursor__`` instead, so the
        declared key stays in ``nodes_map`` (audit, catalog) but is never
        executable on its own. A parallel loop adds two more synthetic nodes
        (``__body__`` / ``__finalize__``) and takes its body members out of the
        graph, since one Send instance runs the whole body wrapper.
        """
        output_keys = {node.key for node in defn.nodes if node.type == "output"}
        nodes_map: dict[str, BaseNode] = {}
        owners = _output_projection(defn, topology)
        parallel_bodies = parallel_body_members(defn)
        for node_def in defn.nodes:
            try:
                node = _create_runtime_node(node_def, defn, self._deps)
                if isinstance(node, LoopNode):
                    node.validate_config()  # items / while 二选一（§5.1）+ 并行守卫
                nodes_map[node_def.key] = node
            except Exception:
                logger.exception("node_build_failed", workflow_id=defn.workflow_id, node_key=node_def.key)
                raise
        loops = _loop_nodes(nodes_map)
        for member, owner in topology.body_owner.items():
            nodes_map[member]._audit_loop_channel = loops[owner].cursor_channel
        for key, node in nodes_map.items():
            if key in parallel_bodies:
                continue
            try:
                graph_name = node.cursor_name if isinstance(node, LoopNode) else key
                runnable: Any = _answer_runnable(node.build_runnable(), defn, key)
                if isinstance(node, LoopNode):
                    runnable = _deadline_runnable(runnable)
                if key in topology.body_owner:
                    scope = loops[topology.body_owner[key]]
                    runnable = RunnableLambda(scope._iteration_view) | runnable
                owner_keys = [output for output in owners if owners[output] == [key]]
                if defn.kind == "task" and key in output_keys:
                    runnable = _formal_output_runnable(runnable, key)
                elif owner_keys:
                    runnable = _projected_runnable(runnable, key, owner_keys)
                graph.add_node(graph_name, runnable)
            except Exception:
                logger.exception("node_build_failed", workflow_id=defn.workflow_id, node_key=key)
                raise
        _add_parallel_bodies(graph, nodes_map, loops, owners, defn, topology, ledger, self, default_edges)
        return nodes_map

    def _add_edges(
        self,
        graph: StateGraph,
        defn: WorkflowDefinition,
        nodes_map: dict[str, BaseNode],
        default_edges: dict[str, str] | None,
        topology: TopologyAnalysis,
        completion: _CompletionPlan,
    ) -> None:
        """Group edges by source; mixing normal and conditional edges per source is rejected (C3).

        Loop cursors consume their own exit edge. Serial body edges are routed
        verbatim in declaration order; only entry and terminal cursor links
        are synthesized from shared facts. Parallel instance adaptation remains
        owned by the Send body compiler.
        """
        loops = _loop_nodes(nodes_map)
        _wire_loops(graph, defn, loops, _loop_exits(topology, loops, completion), topology)
        normal: dict[str, list[Edge]] = {}
        conditional: dict[str, list[Edge]] = {}
        for edge in _routed_edges(defn, loops, topology):
            bucket = conditional if edge.condition is not None else normal
            bucket.setdefault(edge.source, []).append(edge)
        for source, edges in normal.items():
            for edge in edges:
                # 多无条件出边 = fan-out（原生并行，CONTRACT §4.9 步骤 4）
                graph.add_edge(
                    source, _graph_name(_edge_destination(topology, completion, source, edge.target), loops)
                )
        for source, edges in conditional.items():
            default_target = self._resolve_default_target(defn, source, nodes_map, default_edges)
            router = self._build_condition_router(defn.workflow_id, source, list(edges), default_target)
            # EXP-G4/G5：path_map 把字面量 "END" 映射为 END 对象
            path_map: dict[Any, Any] = {
                edge.target: _graph_name(_edge_destination(topology, completion, source, edge.target), loops)
                for edge in edges
            }
            if default_target is not None:
                path_map[default_target] = _graph_name(
                    _edge_destination(topology, completion, source, default_target), loops
                )
            if source in topology.body_owner:
                scope = loops[topology.body_owner[source]]
                router = _scoped_router(router, scope)
            graph.add_conditional_edges(source, router, path_map)

    def _resolve_default_target(
        self,
        defn: WorkflowDefinition,
        source: str,
        nodes_map: dict[str, BaseNode],
        default_edges: dict[str, str] | None,
    ) -> str | None:
        """S6: policy='default' requires a valid default_edges[source] at build time."""
        if self.no_match_policy != "default":
            return None
        target = (default_edges or {}).get(source)
        if target is None:
            msg = (
                f"workflow '{defn.workflow_id}': no_match_policy='default' "
                f"but default_edges has no entry for source '{source}'"
            )
            raise ValueError(msg)
        if target not in nodes_map and target != "END":
            msg = f"workflow '{defn.workflow_id}': default target '{target}' for source '{source}' is invalid"
            raise ValueError(msg)
        return target

    def _build_condition_router(
        self,
        workflow_id: str,
        source: str,
        conditional_edges: list[Edge],
        default_target: str | None,
    ) -> Callable[[Any], str]:
        """Closure over the edge copy, default target and policy (C3, S6).

        Each edge is evaluated in declaration order through the shared
        ``evaluate_condition``; the first hit wins. Operand misses raise
        MissingRefError (never silent False). Debug output records only the
        matched target, never the state (H6).
        """
        edges = list(conditional_edges)
        policy = self.no_match_policy

        def router(state: Any) -> str:
            pool = VarPool(state if isinstance(state, Mapping) else dict(state))
            for edge in edges:
                if evaluate_condition(edge.condition, pool):  # type: ignore[arg-type]
                    logger.debug("condition_route_matched", workflow_id=workflow_id, source=source, target=edge.target)
                    return edge.target
            if policy == "default" and default_target is not None:
                logger.debug("condition_route_default", workflow_id=workflow_id, source=source, target=default_target)
                return default_target
            conditions = [edge.condition.model_dump() if edge.condition else None for edge in edges]
            msg = f"No condition matched for source '{source}'; evaluated conditions: {conditions}"
            raise ConditionNotMatchedError(msg)

        return router


def _scoped_router(router: Callable[[Any], str], loop: LoopNode) -> Callable[[Any], str]:
    """Apply the same local cursor view to condition operands as business inputs."""

    def scoped(state: Any) -> str:
        return router(loop._iteration_view(state))

    return scoped


def _effective_definition(
    defn: WorkflowDefinition,
    default_edges: Mapping[str, str] | None,
) -> WorkflowDefinition:
    """Analyze offline fallback routes as last exclusive alternatives, on a copy.

    Only analysis sees these synthetic condition edges. Runtime routers still
    receive the original declared conditions and their explicit default target.
    """
    nodes = {node.key for node in defn.nodes}
    sources = dict.fromkeys(edge.source for edge in defn.edges if edge.condition is not None)
    extra: list[Edge] = []
    for source in sources:
        target = (default_edges or {}).get(source)
        if target is None:
            raise ValueError(
                f"workflow '{defn.workflow_id}': no_match_policy='default' requires default_edges['{source}']"
            )
        if target not in nodes and target != "END":
            raise ValueError(
                f"workflow '{defn.workflow_id}': default target '{target}' for '{source}' is not a declared node or END"
            )
        if not any(edge.source == source and edge.target == target for edge in defn.edges):
            extra.append(Edge(source=source, target=target, condition=ConditionTree(op=ConditionOp.truthy, left=True)))
    return defn.model_copy(deep=True, update={"edges": [*(edge.model_copy(deep=True) for edge in defn.edges), *extra]})


def _output_projection(defn: WorkflowDefinition, topology: TopologyAnalysis | None = None) -> dict[str, list[str]]:
    """Terminal-node ownership map for the workflow outputs contract (V-23).

    Shared V-23 candidates have no outer successor or an explicit END edge,
    including a conditional exit with another continuing path. Body members
    never project; only their owner's completed ``collected`` can leave scope. Each outputs key
    maps to every terminal node that owns a same-named output key; only unique
    owners project at runtime.
    Ownership is judged on the *effective* contract (declared outputs, else the
    node type's defaults) so it agrees with the save-time OUTPUT_KEY_UNPROJECTED
    check; ambiguous and unmatched keys are skipped defensively here because
    compilation also runs on definitions saved before that check existed.
    """
    if defn.kind == "task":
        return {}
    terminals = (topology or analyze_topology(defn)).terminals
    contract_keys = {output.key for output in defn.outputs}
    owners: dict[str, list[str]] = {}
    for node in defn.nodes:
        if node.key not in terminals:
            continue
        for output in effective_outputs(node):
            if output.key in contract_keys:
                owners.setdefault(output.key, []).append(node.key)
    return owners


def _answer_runnable(runnable: Any, defn: WorkflowDefinition, node_key: str) -> Any:
    """Record success immediately after the frozen runnable returns its updates."""
    node = next(node for node in defn.nodes if node.key == node_key)
    if defn.kind != "chat" or not node.is_answer or node.type not in {"llm", "react"}:
        return runnable
    field = "response" if node.type == "llm" else "result"
    channel = f"nodes__{node_key}__outputs"

    def _invoke(state: dict, config: RunnableConfig) -> dict:
        updates = runnable.invoke(state, config=config)
        collector = _ANSWER_COLLECTOR.get()
        if collector is not None:
            collector.record(node_key, updates.get(channel, {}).get(field))
        return updates

    return RunnableLambda(_invoke)


def _formal_output_runnable(runnable: Any, node_key: str) -> Any:
    """Publish the already checked complete binding dictionary without projection."""
    channel = f"nodes__{node_key}__outputs"

    def publish(updates: dict[str, Any]) -> dict[str, Any]:
        return {**updates, "output": deepcopy(updates[channel])}

    return runnable | RunnableLambda(publish)


def _projected_runnable(runnable: Any, node_key: str, projected_keys: list[str]) -> Any:
    """Wrap a terminal node's runnable so its run also merges the workflow ``output``."""
    channel = f"nodes__{node_key}__outputs"
    keys = set(projected_keys)

    def _project(updates: Any) -> Any:
        node_outputs = dict(updates.get(channel) or {})
        projected = {key: node_outputs[key] for key in sorted(keys & set(node_outputs))}
        # Built-in containers also survive checkpoint pending-write serialization.
        return {**updates, "output": [sorted(keys), projected]}

    return runnable | RunnableLambda(_project)


def _loop_nodes(nodes_map: Mapping[str, BaseNode]) -> dict[str, LoopNode]:
    """The loop instances of one build, keyed by DSL node key."""
    return {key: node for key, node in nodes_map.items() if isinstance(node, LoopNode)}


def _deadline_boundary(value: Any) -> Any:
    """Check synthetic scheduling/publication without touching graph state."""
    _check_deadline()
    return value


def _deadline_runnable(runnable: Any) -> Any:
    """Keep native invocation/config propagation and wait for actual completion."""
    return RunnableLambda(_deadline_boundary) | runnable | RunnableLambda(_deadline_boundary)


def _deadline_router(router: Callable[[Any], Any]) -> Callable[[Any], Any]:
    """Guard both route evaluation and publication of parallel Send instances."""

    def checked(state: Any) -> Any:
        _check_deadline()
        route = router(state)
        _check_deadline()
        return route

    return checked


def _graph_name(key: str, loops: Mapping[str, LoopNode]) -> Any:
    """Graph node name of a DSL key: a loop is represented by its cursor (V-16)."""
    if key == "END":
        return END
    node = loops.get(key)
    return node.cursor_name if node is not None else key


def _loop_exits(
    topology: TopologyAnalysis, loops: Mapping[str, LoopNode], completion: _CompletionPlan
) -> dict[str, str]:
    """Validated loop nodes have one ordinary successor, or implicitly terminate."""
    edges = topology.outer_edges
    return {
        key: next(
            (completion.destinations.get(edge.index, edge.target) for edge in edges if edge.source == key), "END"
        )
        for key in loops
    }


def _add_parallel_bodies(
    graph: StateGraph,
    nodes_map: Mapping[str, BaseNode],
    loops: Mapping[str, LoopNode],
    owners: Mapping[str, list[str]],
    defn: WorkflowDefinition,
    topology: TopologyAnalysis,
    ledger: _CostLedger,
    builder: GraphBuilder,
    default_edges: dict[str, str] | None,
) -> None:
    """Register the two synthetic nodes of every parallel loop (``__body__`` / ``__finalize__``).

    ``__finalize__`` is the loop's only ``collected`` writer, so the V-23 output
    projection attaches to it rather than to the cursor.
    """
    for key, node in loops.items():
        if not node.parallel:
            continue
        body = topology.bodies[key]
        child = StateGraph(create_state(defn))
        for member in sorted(body.members):
            runnable = RunnableLambda(node._iteration_view) | _answer_runnable(
                nodes_map[member].build_runnable(), defn, member
            )
            child.add_node(member, runnable)
        grouped: dict[str, list[Edge]] = {}
        for edge in defn.edges:
            if edge.source in body.members:
                grouped.setdefault(edge.source, []).append(edge)
        for source, edges in grouped.items():
            if edges[0].condition is None:
                child.add_edge(source, edges[0].target)
            else:
                default = builder._resolve_default_target(defn, source, dict(nodes_map), default_edges)
                router = builder._build_condition_router(defn.workflow_id, source, edges, default)
                targets: dict[Any, Any] = {edge.target: edge.target for edge in edges}
                if default is not None:
                    targets[default] = default
                child.add_conditional_edges(source, _scoped_router(router, node), targets)
        child.set_entry_point(body.entry)
        child.add_edge(body.terminal, END)
        node._bind_body_graph(child.compile(), dict(ledger.parallel)[key])
        graph.add_node(node.body_name, _deadline_runnable(node.build_body_runnable()))
        finalize: Any = _deadline_runnable(node.build_finalize_runnable())
        owner_keys = [output for output in owners if owners[output] == [key]]
        if owner_keys:
            finalize = _projected_runnable(finalize, key, owner_keys)
        graph.add_node(node.finalize_name, finalize)


def _wire_loops(
    graph: StateGraph,
    defn: WorkflowDefinition,
    loops: Mapping[str, LoopNode],
    exits: Mapping[str, str],
    topology: TopologyAnalysis,
) -> None:
    """Wire shared serial entry/terminal facts and the parallel wrapper lifecycle."""
    for key, node in loops.items():
        body = topology.bodies[key]
        if node.parallel:
            graph.add_conditional_edges(
                node.cursor_name,
                _deadline_router(node.build_router()),
                {node.body_name: node.body_name, node.finalize_name: node.finalize_name},
            )
            graph.add_edge(node.body_name, node.finalize_name)
            graph.add_edge(node.finalize_name, _graph_name(exits[key], loops))
        else:
            path_map: dict[Any, Any] = {
                ROUTE_CONTINUE: _graph_name(body.entry, loops),
                ROUTE_EXIT: _graph_name(exits[key], loops),
            }
            graph.add_conditional_edges(node.cursor_name, _deadline_router(node.build_router()), path_map)
            graph.add_edge(body.terminal, node.cursor_name)
        logger.debug(
            "loop_compiled",
            workflow_id=defn.workflow_id,
            node=key,
            cursor=node.cursor_name,
            body=sorted(body.members),
            parallel=node.parallel,
            exit_target=exits[key],
        )


def _routed_edges(
    defn: WorkflowDefinition,
    loops: Mapping[str, LoopNode],
    topology: TopologyAnalysis,
) -> list[Edge]:
    """Keep outer edges and serial body's explicit ordered routing edges."""
    return [
        defn.edges[edge.index]
        for edge in topology.edges
        if edge.index < len(defn.edges)
        and edge.source not in loops
        and not (edge.source in topology.body_owner and loops[topology.body_owner[edge.source]].parallel)
    ]


def _dispatch_cycles(defn: WorkflowDefinition) -> list[list[str]]:
    """Compatibility projection of the shared ordinary SCC facts."""
    return [sorted(members) for members in analyze_topology(defn).cycle_entries]


def _create_runtime_node(node_def: Node, defn: WorkflowDefinition, deps: NodeDeps | None) -> BaseNode:
    """Shared formal construction, including workflow HTTP policy and audit inputs."""
    kwargs = {"allow_private_networks": defn.features.allow_private_networks} if node_def.type == "http" else {}
    node = create_node(node_def, deps=deps, **kwargs)
    node._audit_inputs = deepcopy(node_def.inputs)
    return node


def _initial_system() -> dict[str, Any]:
    """Allocate the same real identities for full and target-only bootstrap."""
    return {"trace_id": uuid4().hex, "run_id": uuid4().hex, "started_at": datetime.now(timezone.utc).isoformat()}


def _resolved_secrets(defn: WorkflowDefinition, secrets_env: Mapping[str, str]) -> dict[str, str]:
    """Resolve every declared secret ref through the host-injected env (V-04).

    ``env`` refs look up ``secrets_env[env]``; ``provider`` refs look up
    ``secrets_env[provider]`` (the host decides the keying). A missing source
    raises ConfigError naming the source — never the value.
    """
    resolved: dict[str, str] = {}
    for name, ref in defn.secrets.items():
        source = ref.env if ref.env is not None else ref.provider
        value = secrets_env.get(source) if source is not None else None
        if value is None:
            kind = "env" if ref.env is not None else "provider"
            msg = f"workflow '{defn.workflow_id}': secret {name!r} references missing {kind} source {source!r}"
            raise ConfigError(msg)
        resolved[name] = value
    return resolved


def build_initial_state(
    defn: WorkflowDefinition,
    payload: dict[str, Any],
    *,
    secrets_env: Mapping[str, str],
) -> dict[str, Any]:
    """Run bootstrap pure function (CONTRACT §4.9), the astream/invoke input.

    ``input`` = detached contract-validated payload with defaults filled;
    ``config`` = detached ``defn.config``; ``secrets`` = resolved refs; ``sys`` =
    ``{trace_id, run_id, started_at}``; ``state__{var}`` = declared default
    (the dispatch-cycle first-round safety, v2.1.0); ``output``, ``nodes__*``
    and loop cursor channels start empty. Only private parallel completed-instance
    channels start as lists; node outputs/meta always start as dictionaries.
    """
    chat_history: list[dict[str, str]] | None = None
    if defn.kind == "chat":
        query, chat_history = _normalize_chat_payload(defn, payload)
        input_data = {"query": query}
    else:
        input_data = _normalize_task_inputs(defn, payload)
    state: dict[str, Any] = {
        "sys": _initial_system(),
        "input": input_data,
        "config": deepcopy(defn.config),
        "secrets": _resolved_secrets(defn, secrets_env),
        "output": {},
    }
    if chat_history is not None:
        state["sys"]["history"] = chat_history
        state["sys"]["history_text"] = _render_history_text(chat_history)
    loops = _parsed_loop_configs(defn)
    for name, var in defn.state.items():
        state[f"state__{name}"] = _state_var_default(var)
    for node in defn.nodes:
        state[f"nodes__{node.key}__outputs"] = {}
        state[f"nodes__{node.key}__meta"] = {}
        if node.type == "loop":
            state[cursor_channel_for(node.key)] = {}
            if node.key in loops and loops[node.key].parallel:
                state[f"loop__{node.key}__entries"] = []
    return state
