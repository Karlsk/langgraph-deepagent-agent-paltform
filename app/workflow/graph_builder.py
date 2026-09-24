"""Graph builder: v2 WorkflowDefinition -> compiled langgraph StateGraph (CONTRACT §4.9).

Six-step frozen build order: ``create_state`` -> structural validation ->
``add_node`` (uniform factory ctor, VarPool write path) -> edges (ConditionTree
routers via ``evaluate_condition``; multiple unconditional out-edges = native
fan-out) -> explicit serial body wiring (Send adapters are upgraded separately) ->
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

import structlog
from collections.abc import Callable, Mapping
from copy import deepcopy
from datetime import datetime, timezone
from typing import Any, Literal, NamedTuple
from uuid import uuid4

from langchain_core.runnables import RunnableLambda
from langgraph.graph import END, StateGraph

from app.workflow.conditions import evaluate_condition
from app.workflow.dsl import ConditionOp, ConditionTree, Edge, FieldType, FieldDef, StateVar, WorkflowDefinition
from app.workflow.models import (
    ConditionNotMatchedError,
    ConfigError,
    WorkflowValidationError,
)
from app.workflow.nodes.base import BaseNode
from app.workflow.nodes.factory import create_node
from app.workflow.nodes.loop_node import ROUTE_CONTINUE, ROUTE_EXIT, LoopConfig, LoopNode, cursor_channel_for
from app.workflow.ports import NodeDeps
from app.workflow.state import create_state, parallel_body_members
from app.workflow.topology import TopologyAnalysis, analyze_topology
from app.workflow.validation import effective_outputs
from app.workflow.var_pool import VarPool

logger = structlog.get_logger(__name__)

_BASE_LIMIT = 25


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
        state_model = create_state(defn)  # 1
        topology = self._validate_definition(defn, default_edges)  # 2, before any node factory call
        graph = StateGraph(state_model)
        nodes_map = self._add_nodes(graph, defn, topology)  # 3
        self._add_edges(graph, defn, nodes_map, default_edges, topology)  # 4 loop 环在步骤 4 内编译（V-16）
        graph.set_entry_point(_graph_name(defn.entry_point, _loop_nodes(nodes_map)))
        compiled = graph.compile()  # 5
        loop_cursors = {key: node.cursor_name for key, node in _loop_nodes(nodes_map).items()}
        return BuildResult(compiled_graph=compiled, nodes_map=nodes_map, loop_cursors=loop_cursors)  # 6

    def recursion_limit(self, defn: WorkflowDefinition) -> int:
        """Legacy estimate pending the verified Fix-01 compiler cost ledger.

        Task 8 replaces this historical base-25 calculation with CONTRACT §4.9
        W+1 and accounts for all generated nodes, including effective offline
        default routes. Task 7 only shares the ordinary-cycle topology facts;
        this estimate must not be cited as the new budget implementation.
        """
        limit = _BASE_LIMIT
        for node in defn.nodes:
            if node.type == "loop":
                config = LoopConfig.model_validate(node.config)
                limit += config.max_iterations * (len(config.body) + 1)
        for cycle in _dispatch_cycles(defn):
            limit += defn.max_cycles * (len(cycle) + 1)
        return limit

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
        effective = _effective_definition(defn, default_edges) if self.no_match_policy == "default" else defn
        analysis = analyze_topology(effective)
        if analysis.issues:
            detail = f"workflow {workflow_id!r}: " + "; ".join(f"{issue.code}: {issue.message}" for issue in analysis.issues)
            if any(
                issue.code == "ENTRY_MISSING" or (issue.code == "GRAPH_TOPOLOGY_INVALID" and issue.path[0] == "edges")
                for issue in analysis.issues
            ):
                raise ValueError(detail)
            raise WorkflowValidationError(detail)
        return analysis

    def _add_nodes(
        self, graph: StateGraph, defn: WorkflowDefinition, topology: TopologyAnalysis
    ) -> dict[str, BaseNode]:
        """Create each node through the uniform factory ctor and attach its runnable.

        A loop is the sanctioned exception to "one DSL key = one graph node":
        V-16 registers its cursor under ``{key}.__cursor__`` instead, so the
        declared key stays in ``nodes_map`` (audit, catalog) but is never
        executable on its own. A parallel loop adds two more synthetic nodes
        (``__body__`` / ``__finalize__``) and takes its body members out of the
        graph, since one Send instance runs the whole chain.
        """
        nodes_map: dict[str, BaseNode] = {}
        owners = _output_projection(defn, topology)
        parallel_bodies = parallel_body_members(defn)
        for node_def in defn.nodes:
            ctor_kwargs: dict[str, Any] = {}
            if node_def.type == "http":
                ctor_kwargs["allow_private_networks"] = defn.features.allow_private_networks
            try:
                node = create_node(node_def, deps=self._deps, **ctor_kwargs)
                if isinstance(node, LoopNode):
                    node.validate_config()  # items / while 二选一（§5.1）+ 并行守卫
                nodes_map[node_def.key] = node
                if node_def.key in parallel_bodies:
                    continue  # 由所属 loop 的 __body__ 包装节点执行，不单独入图
                graph_name = node.cursor_name if isinstance(node, LoopNode) else node_def.key
                runnable: Any = node.build_runnable()
                owner_keys = [key for key in owners if owners[key] == [node_def.key]]
                if owner_keys:
                    runnable = _projected_runnable(runnable, node_def.key, owner_keys)
                graph.add_node(graph_name, runnable)
            except Exception:
                logger.exception("node_build_failed", workflow_id=defn.workflow_id, node_key=node_def.key)
                raise
        loops = _loop_nodes(nodes_map)
        _add_parallel_bodies(graph, nodes_map, loops, owners)
        return nodes_map

    def _add_edges(
        self,
        graph: StateGraph,
        defn: WorkflowDefinition,
        nodes_map: dict[str, BaseNode],
        default_edges: dict[str, str] | None,
        topology: TopologyAnalysis,
    ) -> None:
        """Group edges by source; mixing normal and conditional edges per source is rejected (C3).

        Loop cursors consume their own exit edge. Serial body edges are routed
        verbatim in declaration order; only entry and terminal cursor links
        are synthesized from shared facts. Parallel instance adaptation remains
        owned by the Send body compiler.
        """
        loops = _loop_nodes(nodes_map)
        _wire_loops(graph, defn, loops, _loop_exits(topology, loops), topology)
        normal: dict[str, list[Edge]] = {}
        conditional: dict[str, list[Edge]] = {}
        for edge in _routed_edges(defn, loops, topology):
            bucket = conditional if edge.condition is not None else normal
            bucket.setdefault(edge.source, []).append(edge)
        for source, edges in normal.items():
            for edge in edges:
                # 多无条件出边 = fan-out（原生并行，CONTRACT §4.9 步骤 4）
                graph.add_edge(source, _graph_name(edge.target, loops))
        for source, edges in conditional.items():
            default_target = self._resolve_default_target(defn, source, nodes_map, default_edges)
            router = self._build_condition_router(defn.workflow_id, source, list(edges), default_target)
            # EXP-G4/G5：path_map 把字面量 "END" 映射为 END 对象
            path_map: dict[Any, Any] = {edge.target: _graph_name(edge.target, loops) for edge in edges}
            if default_target is not None:
                path_map[default_target] = _graph_name(default_target, loops)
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


def _projected_runnable(runnable: Any, node_key: str, projected_keys: list[str]) -> Any:
    """Wrap a terminal node's runnable so its run also merges the workflow ``output``."""
    channel = f"nodes__{node_key}__outputs"
    keys = set(projected_keys)

    def _project(updates: Any) -> Any:
        node_outputs = dict(updates.get(channel) or {})
        projected = {key: node_outputs[key] for key in sorted(keys & set(node_outputs))}
        return {**updates, "output": projected}

    return runnable | RunnableLambda(_project)


def _loop_nodes(nodes_map: Mapping[str, BaseNode]) -> dict[str, LoopNode]:
    """The loop instances of one build, keyed by DSL node key."""
    return {key: node for key, node in nodes_map.items() if isinstance(node, LoopNode)}


def _graph_name(key: str, loops: Mapping[str, LoopNode]) -> Any:
    """Graph node name of a DSL key: a loop is represented by its cursor (V-16)."""
    if key == "END":
        return END
    node = loops.get(key)
    return node.cursor_name if node is not None else key


def _loop_exits(topology: TopologyAnalysis, loops: Mapping[str, LoopNode]) -> dict[str, str]:
    """Validated loop nodes have one ordinary successor, or implicitly terminate."""
    edges = topology.outer_edges
    return {key: next((edge.target for edge in edges if edge.source == key), "END") for key in loops}


def _add_parallel_bodies(
    graph: StateGraph,
    nodes_map: Mapping[str, BaseNode],
    loops: Mapping[str, LoopNode],
    owners: Mapping[str, list[str]],
) -> None:
    """Register the two synthetic nodes of every parallel loop (``__body__`` / ``__finalize__``).

    ``__finalize__`` is the loop's only ``collected`` writer, so the V-23 output
    projection attaches to it rather than to the cursor.
    """
    for key, node in loops.items():
        if not node.parallel:
            continue
        node.bind_body_nodes({member: nodes_map[member] for member in node.body})
        graph.add_node(node.body_name, node.build_body_runnable())
        finalize: Any = node.build_finalize_runnable()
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
    """Wire shared serial entry/terminal facts; Send adapters are upgraded in Task 9."""
    for key, node in loops.items():
        body = topology.bodies[key]
        if node.parallel:
            graph.add_conditional_edges(
                node.cursor_name,
                node.build_router(),
                {node.body_name: node.body_name, node.finalize_name: node.finalize_name},
            )
            graph.add_edge(node.body_name, node.finalize_name)
            graph.add_edge(node.finalize_name, _graph_name(exits[key], loops))
        else:
            path_map: dict[Any, Any] = {
                ROUTE_CONTINUE: _graph_name(body.entry, loops),
                ROUTE_EXIT: _graph_name(exits[key], loops),
            }
            graph.add_conditional_edges(node.cursor_name, node.build_router(), path_map)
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


def _check_input_type(field: FieldDef, value: Any) -> bool:
    """Scalar input types are strict (bool is not int, float accepts int); containers loose."""
    if field.type == FieldType.str:
        return isinstance(value, str)
    if field.type == FieldType.int:
        return isinstance(value, int) and not isinstance(value, bool)
    if field.type == FieldType.float:
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if field.type == FieldType.bool:
        return isinstance(value, bool)
    return True


def _validated_input(defn: WorkflowDefinition, payload: Mapping[str, Any]) -> dict[str, Any]:
    """Validate the payload against the workflow inputs contract and fill defaults."""
    declared = {field.key: field for field in defn.inputs}
    missing = sorted(key for key, field in declared.items() if field.required and key not in payload)
    if missing:
        msg = f"workflow '{defn.workflow_id}': missing required input keys: {missing}"
        raise WorkflowValidationError(msg)
    extra = sorted(set(payload) - set(declared))
    if extra:
        msg = f"workflow '{defn.workflow_id}': unexpected input keys: {extra}"
        raise WorkflowValidationError(msg)
    for key, field in declared.items():
        if key in payload and not _check_input_type(field, payload[key]):
            msg = (
                f"workflow '{defn.workflow_id}': input {key!r} expects "
                f"{field.type.value}, got {type(payload[key]).__name__}"
            )
            raise WorkflowValidationError(msg)
    resolved: dict[str, Any] = dict(payload)
    for key, field in declared.items():
        if key not in resolved and field.default is not None:
            resolved[key] = deepcopy(field.default)
    return resolved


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


def _state_var_default(var: StateVar) -> Any:
    """Normalize a state var default to its channel value (add -> list)."""
    default = deepcopy(var.default)
    if var.reducer == "add":
        if default is None:
            return []
        return default if isinstance(default, list) else [default]
    return default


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
    and the loop cursor channels start empty — a parallel loop's body channels
    start as empty lists, matching their append-only reducer (§4.10).
    """
    state: dict[str, Any] = {
        "sys": {
            "trace_id": uuid4().hex,
            "run_id": uuid4().hex,
            "started_at": datetime.now(timezone.utc).isoformat(),
        },
        "input": deepcopy(_validated_input(defn, payload)),
        "config": deepcopy(defn.config),
        "secrets": _resolved_secrets(defn, secrets_env),
        "output": {},
    }
    for name, var in defn.state.items():
        state[f"state__{name}"] = _state_var_default(var)
    parallel_bodies = parallel_body_members(defn)
    for node in defn.nodes:
        if node.key in parallel_bodies:
            state[f"nodes__{node.key}__outputs"] = []
            state[f"nodes__{node.key}__meta"] = []
        else:
            state[f"nodes__{node.key}__outputs"] = {}
            state[f"nodes__{node.key}__meta"] = {}
        if node.type == "loop":
            state[cursor_channel_for(node.key)] = {}
    return state
