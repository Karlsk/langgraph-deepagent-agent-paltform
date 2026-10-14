"""Detached formal output normalization using DSL declarations only."""

from collections.abc import Mapping
from copy import deepcopy
from itertools import combinations
from typing import Any

from pydantic import BaseModel, ValidationError

from app.workflow.conditions import evaluate_condition_static
from app.workflow.models import InvalidRefError
from app.workflow.dsl import FIELD_KEY_RE, FieldDef, FieldType, WorkflowDefinition
from app.workflow.node_output_contracts import effective_node_outputs
from app.workflow.node_types import get_node_descriptor
from app.workflow.topology import TopologyAnalysis


class OutputStaticIssue(BaseModel):
    """One output issue located at a complete DSL path."""

    code: str
    path: tuple[str, ...]
    message: str


def _shape(field: FieldDef) -> tuple[Any, ...]:
    return (
        field.type,
        None
        if field.fields is None
        else tuple((f.key, f.required, _shape(f)) for f in sorted(field.fields, key=lambda item: item.key)),
    )


def _declared_leaf(fields: list[FieldDef], segments: list[str]) -> FieldDef | None:
    current: FieldDef | None = None
    for key in segments:
        current = next((field for field in fields if field.key == key), None)
        if current is None:
            return None
        fields = current.fields or []
    return current


def _ref_field(defn: WorkflowDefinition, path: list[str]) -> FieldDef | None:
    if len(path) < 2:
        return None
    if path[0] == "input":
        return _declared_leaf(defn.inputs, path[1:])
    if path[0] == "state" and len(path) == 2 and path[1] in defn.state:
        return FieldDef(key="value", type=defn.state[path[1]].type)
    if path[0] == "nodes" and len(path) >= 3 and path[2] == "outputs":
        node = next((node for node in defn.nodes if node.key == path[1]), None)
        if node is not None:
            descriptor = get_node_descriptor(node.type)
            try:
                fields = effective_node_outputs(node, defaults=descriptor.default_outputs if descriptor else [])
            except ValueError:
                return None
            if len(path) == 3:
                return FieldDef(key="outputs", type=FieldType.object, fields=fields)
            return _declared_leaf(fields, path[3:])
    if path[0] == "nodes" and len(path) == 4 and path[2:] == ["meta", "finished_at"]:
        return FieldDef(key="value", type=FieldType.str)
    if path[0] == "sys" and len(path) == 2:
        types = {
            "trace_id": FieldType.str,
            "run_id": FieldType.str,
            "started_at": FieldType.str,
            "history": FieldType.list,
            "history_text": FieldType.str,
            "iteration_index": FieldType.int,
            "iteration_item": FieldType.json,
        }
        if path[1] in types:
            return FieldDef(key="value", type=types[path[1]])
    return None


def _infer(defn: WorkflowDefinition, key: str, value: Any, declared: FieldDef | None) -> FieldDef | None:
    if isinstance(value, Mapping) and set(value) == {"ref"}:
        path = value["ref"]
        source = (
            _ref_field(defn, path) if isinstance(path, list) and all(isinstance(p, str) and p for p in path) else None
        )
        return source.model_copy(deep=True, update={"key": key, "required": True}) if source else None
    if isinstance(value, str):
        kind = FieldType.str
    elif isinstance(value, bool):
        kind = FieldType.bool
    elif isinstance(value, int):
        kind = FieldType.int
    elif isinstance(value, float):
        kind = FieldType.float
    elif isinstance(value, list):
        kind = FieldType.list
    elif isinstance(value, Mapping):
        fields: list[FieldDef] = []
        for child_key, child_value in value.items():
            if not isinstance(child_key, str) or not FIELD_KEY_RE.fullmatch(child_key):
                return None
            child_declared = next((f for f in declared.fields or [] if f.key == child_key), None) if declared else None
            field = _infer(defn, child_key, child_value, child_declared)
            if field is None:
                if child_declared is None:
                    return None
                field = child_declared.model_copy(deep=True)
            fields.append(field)
        return FieldDef(key=key, type=FieldType.object, fields=fields)
    else:
        return None
    return FieldDef(key=key, type=kind)


def normalize_output_definition(defn: WorkflowDefinition) -> tuple[WorkflowDefinition, list[OutputStaticIssue]]:
    """Infer binding types and merge flow fields without mutating or weakening declarations."""
    normalized = defn.model_copy(deep=True)
    issues: list[OutputStaticIssue] = []

    def issue(code: str, path: tuple[str, ...], message: str) -> None:
        issues.append(OutputStaticIssue(code=code, path=path, message=message))

    for index, node in enumerate(normalized.nodes):
        if node.type != "llm":
            continue
        try:
            node.outputs = effective_node_outputs(node, defaults=[])
            if normalized.kind == "chat" and node.config.get("output_mode") == "structured":
                issue(
                    "NODE_CONFIG_INVALID",
                    ("nodes", str(index), "config", "output_mode"),
                    "structured LLM generation is only available to task workflows",
                )
        except ValidationError:
            issue("NODE_CONFIG_INVALID", ("nodes", str(index), "config"), "invalid LLM mode or configuration")
        except ValueError:
            issue(
                "OUTPUT_SCHEMA_CONFLICT",
                ("nodes", str(index), "outputs"),
                "LLM outputs conflict with the generation mode",
            )

    if normalized.kind != "task":
        return normalized, issues
    providers: dict[str, FieldDef] = {}
    for index, node in enumerate(normalized.nodes):
        if node.type != "output":
            continue
        declarations = {field.key: field for field in node.outputs}
        fields: list[FieldDef] = []
        for key, value in node.inputs.items():
            path = ("nodes", str(index), "inputs", key)
            if not FIELD_KEY_RE.fullmatch(key):
                issue("OUTPUT_BINDING_INVALID", path, "output binding name is invalid")
                continue
            declared = declarations.get(key)
            inferred = _infer(normalized, key, value, declared)
            if inferred is None and declared is None:
                issue("OUTPUT_BINDING_INVALID", path, "source type is unknown; declare the binding field")
                continue
            if inferred is not None and declared is not None and _shape(inferred) != _shape(declared):
                issue("OUTPUT_BINDING_TYPE_MISMATCH", path, "binding type conflicts with its declaration")
                continue
            field = deepcopy(declared or inferred)
            if field is None:
                continue
            fields.append(field)
            previous = providers.get(key)
            if previous is not None and _shape(previous) != _shape(field):
                issue(
                    "OUTPUT_SCHEMA_CONFLICT",
                    ("nodes", str(index), "outputs"),
                    "output providers declare different types or object schemas",
                )
            else:
                providers[key] = field
        for _key in declarations.keys() - node.inputs.keys():
            issue("OUTPUT_BINDING_INVALID", ("nodes", str(index), "outputs"), "declared output has no binding")
        node.outputs = fields
    flow = {field.key: field for field in normalized.outputs}
    for index, field in enumerate(normalized.outputs):
        provider = providers.get(field.key)
        if provider is None:
            issue("OUTPUT_BINDING_INVALID", ("outputs", str(index)), "flow field has no formal output provider")
        elif _shape(field) != _shape(provider):
            issue(
                "OUTPUT_SCHEMA_CONFLICT",
                ("outputs", str(index)),
                "flow output type conflicts with formal output providers",
            )
    for key, field in providers.items():
        if key not in flow:
            normalized.outputs.append(field.model_copy(deep=True, update={"required": True, "default": None}))
    return normalized, issues


def _output_location_issues(defn: WorkflowDefinition, facts: TopologyAnalysis) -> list[OutputStaticIssue]:
    """Formal bindings are task outer exits and cannot be repeated by a loop/cycle."""
    cycles = set().union(*facts.cycle_entries) if facts.cycle_entries else set()
    issues: list[OutputStaticIssue] = []
    for index, node in enumerate(defn.nodes):
        if node.type != "output":
            continue
        if defn.kind != "task" or node.key in facts.body_owner or node.key in cycles:
            issues.append(
                OutputStaticIssue(
                    code="GRAPH_TOPOLOGY_INVALID",
                    path=("nodes", str(index)),
                    message="output must be an outer task exit, outside loop bodies and cycles",
                )
            )
        for edge_index, source, target in dict.fromkeys(
            [(i, e.source, e.target) for i, e in enumerate(defn.edges)]
            + [(e.index, e.source, e.target) for e in facts.edges]
        ):
            if source == node.key and target != "END":
                issues.append(
                    OutputStaticIssue(
                        code="GRAPH_TOPOLOGY_INVALID",
                        path=("edges", str(edge_index)),
                        message="output cannot have a business successor",
                    )
                )
    return issues


def check_output_writers(defn: WorkflowDefinition, facts: TopologyAnalysis) -> list[OutputStaticIssue]:
    """Prove disjoint first-match arms under a common dominating, nonrepeatable gate."""
    issues = _output_location_issues(defn, facts)
    if defn.kind != "task":
        return issues
    outgoing: dict[str, list[str]] = {}
    conditional: set[str] = set()
    invalid_gates: set[str] = set()
    for source in facts.outer_nodes:
        targets: list[str] = []
        for edge in facts.outer_edges:
            if edge.source != source:
                continue
            if edge.conditional:
                conditional.add(source)
                if edge.index >= len(defn.edges) or (condition := defn.edges[edge.index].condition) is None:
                    # Mismatched facts cannot certify a conditional exclusion.
                    invalid_gates.add(source)
                    targets.append(edge.target)
                    continue
                try:
                    matches = evaluate_condition_static(condition)
                except InvalidRefError:
                    targets.append(edge.target)
                    continue
                if not matches:
                    continue
                targets.append(edge.target)
                break
            targets.append(edge.target)
        outgoing[source] = targets

    def reachable(start: str) -> frozenset[str]:
        seen: set[str] = set()
        pending = [start]
        while pending:
            key = pending.pop()
            if key in seen or key == "END":
                continue
            seen.add(key)
            pending.extend(outgoing.get(key, []))
        return frozenset(seen)

    active = reachable(defn.entry_point)
    cycles = set().union(*facts.cycle_entries) if facts.cycle_entries else set()
    gates = {
        source: {target: reachable(target) for target in set(outgoing[source])}
        for source in (((conditional & active) - cycles - invalid_gates) if not facts.issues else ())
    }

    def exclusive(left: str, right: str) -> bool:
        common = facts.guaranteed_before.get(left, frozenset()) & facts.guaranteed_before.get(right, frozenset())
        for gate in common & gates.keys():
            arms = gates[gate]
            left_arms = {target for target, members in arms.items() if left in members}
            right_arms = {target for target, members in arms.items() if right in members}
            if len(left_arms) == len(right_arms) == 1 and left_arms.isdisjoint(right_arms):
                return True
        return False

    writers: dict[str, list[tuple[int, str]]] = {}
    for index, node in enumerate(defn.nodes):
        if node.type == "output" and node.key in active:
            for key in node.inputs:
                writers.setdefault(key, []).append((index, node.key))
    conflict_paths: set[tuple[str, ...]] = set()
    for key, providers in writers.items():
        for left, right in combinations(providers, 2):
            if exclusive(left[1], right[1]):
                continue
            for index, _ in (left, right):
                path = ("nodes", str(index), "inputs", key)
                if path not in conflict_paths:
                    conflict_paths.add(path)
                    issues.append(
                        OutputStaticIssue(
                            code="OUTPUT_WRITER_CONFLICT",
                            path=path,
                            message=f"formal output field {key!r} may be written together; use one common output",
                        )
                    )
    return issues
