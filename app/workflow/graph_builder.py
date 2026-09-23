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
from app.workflow.ports import NodeDeps
from app.workflow.state import create_state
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
        self._validate_definition(defn)  # 2 (loop/dispatch cycle checks land with the loop DSL)
        graph = StateGraph(state_model)
        nodes_map = self._add_nodes(graph, defn)  # 3
        self._add_edges(graph, defn, nodes_map, default_edges)  # 4
        graph.set_entry_point(defn.entry_point)
        compiled = graph.compile()  # 5 loop compilation: loop_cursors stay empty until TC-P2-09
        return BuildResult(compiled_graph=compiled, nodes_map=nodes_map, loop_cursors={})  # 6

    def recursion_limit(self, defn: WorkflowDefinition) -> int:
        """Frozen formula (CONTRACT §4.9, v2.1.0 extension).

        ``25 + Σ loops(max_iterations × (len(body) + 1))
        + Σ dispatch_cycles(max_cycles × (环内节点数 + 1))``. Dispatch cycles are
        the non-trivial SCCs of the node graph; the loop term is zero until the
        loop DSL lands (TC-P2-09).
        """
        limit = _BASE_LIMIT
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
        """Create each node through the uniform factory ctor and attach its runnable."""
        nodes_map: dict[str, BaseNode] = {}
        owners = _output_projection(defn)
        for node_def in defn.nodes:
            ctor_kwargs: dict[str, Any] = {}
            if node_def.type == "http":
                ctor_kwargs["allow_private_networks"] = defn.features.allow_private_networks
            try:
                node = create_node(node_def, deps=self._deps, **ctor_kwargs)
                runnable: Any = node.build_runnable()
                owner_keys = [key for key in owners if owners[key] == [node_def.key]]
                if owner_keys:
                    runnable = _projected_runnable(runnable, node_def.key, owner_keys)
                graph.add_node(node_def.key, runnable)
            except Exception:
                logger.error("node_build_failed", workflow_id=defn.workflow_id, node_key=node_def.key)
                raise
            nodes_map[node_def.key] = node
        return nodes_map

    def _add_edges(
        self,
        graph: StateGraph,
        defn: WorkflowDefinition,
        nodes_map: dict[str, BaseNode],
        default_edges: dict[str, str] | None,
    ) -> None:
        """Group edges by source; mixing normal and conditional edges per source is rejected (C3)."""
        normal: dict[str, list[Edge]] = {}
        conditional: dict[str, list[Edge]] = {}
        for edge in defn.edges:
            bucket = conditional if edge.condition is not None else normal
            bucket.setdefault(edge.source, []).append(edge)
        for source in normal.keys() & conditional.keys():
            msg = f"workflow '{defn.workflow_id}': source '{source}' mixes normal and conditional edges"
            raise ValueError(msg)
        for source, edges in normal.items():
            for edge in edges:
                # 多无条件出边 = fan-out（原生并行，CONTRACT §4.9 步骤 4）
                graph.add_edge(source, END if edge.target == "END" else edge.target)
        for source, edges in conditional.items():
            default_target = self._resolve_default_target(defn, source, nodes_map, default_edges)
            router = self._build_condition_router(defn.workflow_id, source, list(edges), default_target)
            # EXP-G4/G5：path_map 把字面量 "END" 映射为 END 对象
            path_map: dict[Any, Any] = {edge.target: (END if edge.target == "END" else edge.target) for edge in edges}
            if default_target is not None:
                path_map[default_target] = END if default_target == "END" else default_target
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
    terminal status). Each outputs key maps to every terminal node that owns
    a same-named output key; only unique owners project at runtime.
    Ownership is judged on the *effective* contract (declared outputs, else the
    node type's defaults) so it agrees with the save-time OUTPUT_KEY_UNPROJECTED
    check; ambiguous and unmatched keys are skipped defensively here because
    compilation also runs on definitions saved before that check existed.
    """
    non_terminal = {edge.source for edge in defn.edges if edge.target != "END"}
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

    ``input`` = contract-validated payload with defaults filled;
    ``config`` = ``defn.config``; ``secrets`` = resolved refs; ``sys`` =
    ``{trace_id, run_id, started_at}``; ``state__{var}`` = declared default
    (the dispatch-cycle first-round safety, v2.1.0); ``output`` and
    ``nodes__*`` start empty.
    """
    state: dict[str, Any] = {
        "sys": {
            "trace_id": uuid4().hex,
            "run_id": uuid4().hex,
            "started_at": datetime.now(timezone.utc).isoformat(),
        },
        "input": _validated_input(defn, payload),
        "config": dict(defn.config),
        "secrets": _resolved_secrets(defn, secrets_env),
        "output": {},
    }
    for name, var in defn.state.items():
        state[f"state__{name}"] = _state_var_default(var)
    for node in defn.nodes:
        state[f"nodes__{node.key}__outputs"] = {}
        state[f"nodes__{node.key}__meta"] = {}
    return state
