"""Graph builder: v2 WorkflowDefinition -> compiled langgraph StateGraph (CONTRACT §4.9).

Six-step frozen build order: ``create_state`` -> structural validation ->
``add_node`` (uniform factory ctor, VarPool write path) -> edges (ConditionTree
routers via ``evaluate_condition``; multiple unconditional out-edges = native
fan-out) -> loop compilation (TC-P2-09, empty until the loop DSL lands) ->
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
from app.workflow.dsl import Edge, FieldType, FieldDef, StateVar, WorkflowDefinition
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
        self._validate_definition(defn)  # 2 (dispatch cycle checks land with the loop DSL)
        graph = StateGraph(state_model)
        nodes_map = self._add_nodes(graph, defn)  # 3
        self._add_edges(graph, defn, nodes_map, default_edges)  # 4 loop 环在步骤 4 内编译（V-16）
        graph.set_entry_point(_graph_name(defn.entry_point, _loop_nodes(nodes_map)))
        compiled = graph.compile()  # 5
        loop_cursors = {key: node.cursor_name for key, node in _loop_nodes(nodes_map).items()}
        return BuildResult(compiled_graph=compiled, nodes_map=nodes_map, loop_cursors=loop_cursors)  # 6

    def recursion_limit(self, defn: WorkflowDefinition) -> int:
        """Frozen formula (CONTRACT §4.9, v2.1.0 extension).

        ``25 + Σ loops(max_iterations × (len(body) + 1))
        + Σ dispatch_cycles(max_cycles × (环内节点数 + 1))``. Dispatch cycles are
        the non-trivial SCCs of the node graph; a loop contributes its own term
        instead — EXP-LOOPCYCLE-1 measured ``len(body) + 1`` super-steps per
        round, and the base 25 absorbs the +2 constant overhead (START step and
        final exit routing step).
        """
        limit = _BASE_LIMIT
        for node in defn.nodes:
            if node.type == "loop":
                config = LoopConfig.model_validate(node.config)
                limit += config.max_iterations * (len(config.body) + 1)
        for cycle in _dispatch_cycles(defn):
            limit += defn.max_cycles * (len(cycle) + 1)
        return limit

    def _validate_definition(self, defn: WorkflowDefinition) -> None:
        """Graph-level validation (C5): every error names workflow_id and the offender."""
        workflow_id = defn.workflow_id
        if not workflow_id:
            msg = "workflow_id must be non-empty"
            raise ValueError(msg)
        node_keys = {node.key for node in defn.nodes}
        if defn.entry_point not in node_keys:
            msg = f"workflow '{workflow_id}': entry_point '{defn.entry_point}' not in nodes {sorted(node_keys)}"
            raise ValueError(msg)
        for edge in defn.edges:
            if edge.source not in node_keys:
                msg = f"workflow '{workflow_id}': edge source '{edge.source}' not in nodes {sorted(node_keys)}"
                raise ValueError(msg)
            if edge.target not in node_keys and edge.target != "END":
                msg = (
                    f"workflow '{workflow_id}': edge target '{edge.target}' "
                    f"not in nodes {sorted(node_keys)} or literal 'END'"
                )
                raise ValueError(msg)

    def _add_nodes(self, graph: StateGraph, defn: WorkflowDefinition) -> dict[str, BaseNode]:
        """Create each node through the uniform factory ctor and attach its runnable.

        A loop is the sanctioned exception to "one DSL key = one graph node":
        V-16 registers its cursor under ``{key}.__cursor__`` instead, so the
        declared key stays in ``nodes_map`` (audit, catalog) but is never
        executable on its own. A parallel loop adds two more synthetic nodes
        (``__body__`` / ``__finalize__``) and takes its body members out of the
        graph, since one Send instance runs the whole chain.
        """
        nodes_map: dict[str, BaseNode] = {}
        owners = _output_projection(defn)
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
                logger.error("node_build_failed", workflow_id=defn.workflow_id, node_key=node_def.key)
                raise
        loops = _loop_nodes(nodes_map)
        for node in loops.values():
            node.bind_nested_loops([member for member in node.body if member in loops])
        _reject_parallel_nesting(defn, loops)
        _add_parallel_bodies(graph, nodes_map, loops, owners)
        return nodes_map

    def _add_edges(
        self,
        graph: StateGraph,
        defn: WorkflowDefinition,
        nodes_map: dict[str, BaseNode],
        default_edges: dict[str, str] | None,
    ) -> None:
        """Group edges by source; mixing normal and conditional edges per source is rejected (C3).

        Loop compilation (V-16) runs first and consumes two declared edge
        classes: a loop key's out-edge is its single exit target, and an
        intra-body edge is replaced by the synthesized body chain (cursor ->
        body[0] -> ... -> body[-1] -> cursor). Remaining edges keep their DSL
        keys and resolve to graph names through :func:`_graph_name`, which maps
        a loop key to its cursor.
        """
        loops = _loop_nodes(nodes_map)
        owner = _body_owner(defn, loops)
        _wire_loops(graph, defn, loops, _loop_exits(defn, loops))
        normal: dict[str, list[Edge]] = {}
        conditional: dict[str, list[Edge]] = {}
        for edge in _routed_edges(defn, loops, owner):
            bucket = conditional if edge.condition is not None else normal
            bucket.setdefault(edge.source, []).append(edge)
        for source in normal.keys() & conditional.keys():
            msg = f"workflow '{defn.workflow_id}': source '{source}' mixes normal and conditional edges"
            raise ValueError(msg)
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


def _output_projection(defn: WorkflowDefinition) -> dict[str, list[str]]:
    """Terminal-node ownership map for the workflow outputs contract (V-23).

    A terminal node is one with no out-edge to another node (edges to END
    don't disqualify; a fan-out terminal that also flows onward loses its
    terminal status). Loop body members are never terminal — the compiler gives
    each one a successor — and V-08 keeps their outputs inside the body, so the
    only loop product that can be projected is ``collected``. Each outputs key
    maps to every terminal node that owns a same-named output key; only unique
    owners project at runtime.
    Ownership is judged on the *effective* contract (declared outputs, else the
    node type's defaults) so it agrees with the save-time OUTPUT_KEY_UNPROJECTED
    check; ambiguous and unmatched keys are skipped defensively here because
    compilation also runs on definitions saved before that check existed.
    """
    non_terminal = {edge.source for edge in defn.edges if edge.target != "END"}
    for body in _declared_bodies(defn).values():
        non_terminal.update(body)
    contract_keys = {output.key for output in defn.outputs}
    owners: dict[str, list[str]] = {}
    for node in defn.nodes:
        if node.key in non_terminal:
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


def _declared_bodies(defn: WorkflowDefinition) -> dict[str, list[str]]:
    """Body members per loop key straight from the DSL config (never edge-inferred).

    Tolerant of a malformed config on purpose: this only feeds projection
    bookkeeping, while ``create_node`` / ``LoopConfig`` own the loud failure.
    """
    bodies: dict[str, list[str]] = {}
    for node in defn.nodes:
        body = node.config.get("body") if node.type == "loop" else None
        if isinstance(body, list):
            bodies[node.key] = [member for member in body if isinstance(member, str)]
    return bodies


def _graph_name(key: str, loops: Mapping[str, LoopNode]) -> Any:
    """Graph node name of a DSL key: a loop is represented by its cursor (V-16)."""
    if key == "END":
        return END
    node = loops.get(key)
    return node.cursor_name if node is not None else key


def _body_owner(defn: WorkflowDefinition, loops: Mapping[str, LoopNode]) -> dict[str, str]:
    """Map every body member to its enclosing loop (LOOP_MEMBER_MISSING / LOOP_NESTED_CROSS)."""
    declared = {node.key for node in defn.nodes}
    owner: dict[str, str] = {}
    for key, node in loops.items():
        for member in node.body:
            if member not in declared:
                msg = (
                    f"workflow '{defn.workflow_id}': loop '{key}' body member '{member}' "
                    f"is not a declared node {sorted(declared)}"
                )
                raise WorkflowValidationError(msg)
            previous = owner.get(member)
            if previous is not None and previous != key:
                msg = (
                    f"workflow '{defn.workflow_id}': body member '{member}' is claimed by loops "
                    f"'{previous}' and '{key}' — nested loops must not cross-contain"
                )
                raise WorkflowValidationError(msg)
            owner[member] = key
    return owner


def _loop_exits(defn: WorkflowDefinition, loops: Mapping[str, LoopNode]) -> dict[str, str]:
    """One exit target per loop (V-16: ``{continue: body[0], exit: 唯一下游}``).

    Resolution order: the loop's own declared out-edge (unconditional, single
    distinct target); else — when the loop sits inside another body — the next
    body member, or the enclosing cursor when it is the last member; else END.
    """
    declared: dict[str, list[str]] = {}
    for edge in defn.edges:
        if edge.source not in loops:
            continue
        if edge.condition is not None:
            msg = (
                f"workflow '{defn.workflow_id}': out-edge of loop '{edge.source}' must be "
                "unconditional — the cursor router owns the loop's single branch"
            )
            raise WorkflowValidationError(msg)
        declared.setdefault(edge.source, []).append(edge.target)
    exits: dict[str, str | None] = dict.fromkeys(loops, None)
    for key, targets in declared.items():
        if len(set(targets)) > 1:
            msg = (
                f"workflow '{defn.workflow_id}': loop '{key}' must have exactly one downstream "
                f"target, got {sorted(set(targets))}"
            )
            raise WorkflowValidationError(msg)
        exits[key] = targets[0]
    for parent in loops.values():
        body = parent.body
        for position, member in enumerate(body[:-1]):
            if member in loops and exits[member] is None:
                exits[member] = body[position + 1]
        if body[-1] in loops and exits[body[-1]] is None:
            exits[body[-1]] = parent.cursor_name  # 已是图节点名（非 DSL key）
    return {key: (target or "END") for key, target in exits.items()}


def _reject_parallel_nesting(defn: WorkflowDefinition, loops: Mapping[str, LoopNode]) -> None:
    """Reject a parallel loop nested inside another loop, in either direction.

    A nested loop compiles to a graph cycle, which cannot run inside one Send
    instance; an enclosing loop re-runs its body, and the parallel member's
    append-only channels (§4.10) cannot be reset between the rounds.
    """
    for key, node in loops.items():
        for member in node.body:
            if member not in loops:
                continue
            if node.parallel:
                msg = (
                    f"workflow '{defn.workflow_id}': parallel loop '{key}' cannot contain loop "
                    f"'{member}' — a nested loop compiles to a graph cycle, which cannot run "
                    "inside one Send instance"
                )
                raise WorkflowValidationError(msg)
            if loops[member].parallel:
                msg = (
                    f"workflow '{defn.workflow_id}': loop '{key}' cannot contain the parallel "
                    f"loop '{member}' — its append-only body channels cannot be reset between "
                    "the enclosing rounds"
                )
                raise WorkflowValidationError(msg)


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
) -> None:
    """Compile each loop: cursor route + linear body chain + back edge = parent-graph cycle (V-16).

    A parallel loop gets the Send shape instead: cursor fan-out -> one body
    instance per item -> finalize -> the loop's single exit.
    """
    for key, node in loops.items():
        body = node.body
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
                ROUTE_CONTINUE: _graph_name(body[0], loops),
                ROUTE_EXIT: _graph_name(exits[key], loops),
            }
            graph.add_conditional_edges(node.cursor_name, node.build_router(), path_map)
            for position, member in enumerate(body[:-1]):
                if member not in loops:  # 嵌套 loop 经自己的 exit 抵达下一成员
                    graph.add_edge(member, _graph_name(body[position + 1], loops))
            if body[-1] not in loops:
                graph.add_edge(body[-1], node.cursor_name)  # 回边 → 图环 = 迭代
        logger.debug(
            "loop_compiled",
            workflow_id=defn.workflow_id,
            node=key,
            cursor=node.cursor_name,
            body=body,
            parallel=node.parallel,
            exit_target=exits[key],
        )


def _routed_edges(
    defn: WorkflowDefinition,
    loops: Mapping[str, LoopNode],
    owner: Mapping[str, str],
) -> list[Edge]:
    """Declared edges minus the ones loop compilation owns, with body scope enforced (V-08)."""
    routed: list[Edge] = []
    for edge in defn.edges:
        if edge.source in loops:
            continue  # loop 出边 = exit，已由 _loop_exits 消费
        loop_key = owner.get(edge.source)
        if loop_key is not None:
            _check_body_edge(defn, edge, loop_key, loops[loop_key], owner)
            continue  # body 内部边 = 链，已由 _wire_loops 合成
        if edge.target in owner:
            msg = (
                f"workflow '{defn.workflow_id}': '{edge.target}' is inside loop "
                f"'{owner[edge.target]}' and can only be entered through its cursor"
            )
            raise WorkflowValidationError(msg)
        routed.append(edge)
    return routed


def _check_body_edge(
    defn: WorkflowDefinition,
    edge: Edge,
    loop_key: str,
    loop: LoopNode,
    owner: Mapping[str, str],
) -> None:
    """A body member's out-edge must be the chain link to the next member (§5.4)."""
    body = loop.body
    if edge.target == loop_key:
        msg = (
            f"workflow '{defn.workflow_id}': edge '{edge.source}' -> '{loop_key}' flows back into "
            "the loop itself (LOOP_EDGE_BACK_TO_LOOP); the compiler synthesizes the back edge"
        )
        raise WorkflowValidationError(msg)
    position = body.index(edge.source)
    expected = body[position + 1] if position + 1 < len(body) else None
    if edge.condition is not None or edge.target != expected or owner.get(edge.target) != loop_key:
        msg = (
            f"workflow '{defn.workflow_id}': body of loop '{loop_key}' must be the linear chain "
            f"{body}, so '{edge.source}' may only flow to {expected!r} — got '{edge.target}' "
            "(LOOP_BODY_FANOUT)"
        )
        raise WorkflowValidationError(msg)


def _dispatch_cycles(defn: WorkflowDefinition) -> list[list[str]]:
    """Return the node keys of every non-trivial SCC (dispatch back-edge cycles, V-21)."""
    adjacency: dict[str, list[str]] = {node.key: [] for node in defn.nodes}
    for edge in defn.edges:
        if edge.target != "END" and edge.target in adjacency:
            adjacency[edge.source].append(edge.target)
    index = 0
    indices: dict[str, int] = {}
    lowlinks: dict[str, int] = {}
    on_stack: set[str] = set()
    stack: list[str] = []
    cycles: list[list[str]] = []

    def strongconnect(vertex: str) -> None:
        nonlocal index
        indices[vertex] = index
        lowlinks[vertex] = index
        index += 1
        stack.append(vertex)
        on_stack.add(vertex)
        for successor in adjacency[vertex]:
            if successor not in indices:
                strongconnect(successor)
                lowlinks[vertex] = min(lowlinks[vertex], lowlinks[successor])
            elif successor in on_stack:
                lowlinks[vertex] = min(lowlinks[vertex], indices[successor])
        if lowlinks[vertex] == indices[vertex]:
            component: list[str] = []
            while True:
                member = stack.pop()
                on_stack.discard(member)
                component.append(member)
                if member == vertex:
                    break
            if len(component) > 1 or vertex in adjacency[vertex]:
                cycles.append(sorted(component))

    for key in adjacency:
        if key not in indices:
            strongconnect(key)
    return cycles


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
