"""EXP-P6-03 installed DSL/ref feasibility; recipes are test-local, never product code."""

import json
import re
from copy import deepcopy
from importlib.metadata import version
from typing import Annotated, Any

import pytest
from pydantic import TypeAdapter, ValidationError
from rich.console import Console

from app.workflow.dsl import Edge, FieldDef, Node, WorkflowDefinition
from app.workflow.models import InvalidRefError
from app.workflow.value_resolver import TEMPLATE_RE, extract_ref_paths, parse_ref_string, rewrite_ref_paths
from app.workflow.var_pool import RefPath

pytestmark = pytest.mark.unit


def _wire_field(field: FieldDef) -> dict[str, Any]:
    """Preserve declaration presence without changing ordinary model_dump."""
    data = field.model_dump(mode="json")
    if "default" not in field.model_fields_set:
        data.pop("default")
    if field.fields is not None:
        data["fields"] = [_wire_field(child) for child in field.fields]
    return data


def _wire_node(node: Node) -> dict[str, Any]:
    """Apply the field recipe solely to declared outputs, never arbitrary config."""
    data = node.model_dump(mode="json")
    data["outputs"] = [_wire_field(field) for field in node.outputs]
    return data


def _one_pass(value: Any, keys: dict[str, str], bindings: dict[RefPath, RefPath]) -> Any:
    """Validate via formal extraction, transform original complete paths once."""
    paths = extract_ref_paths(value)
    transformed = {}
    for path in paths:
        if len(path) >= 2 and path[0] == "nodes" and path[1] in keys:
            transformed[path] = ("nodes", keys[path[1]], *path[2:])
        else:
            transformed[path] = bindings.get(path, path)

    def placeholder(match: re.Match[str]) -> str:
        if match.group(1):
            return match.group(0)
        return "${" + ".".join(transformed[parse_ref_string(match.group(2))]) + "}"

    def walk(item: Any) -> Any:
        if isinstance(item, dict) and set(item) == {"ref"}:
            path = extract_ref_paths(item)[0]
            return {"ref": list(transformed[path])}
        if isinstance(item, str):
            return TEMPLATE_RE.sub(placeholder, item)
        if isinstance(item, list):
            return [walk(child) for child in item]
        if isinstance(item, dict):
            return {key: walk(child) for key, child in item.items()}
        return item

    return walk(value)


def _runtime_positions(node: Node, keys: dict[str, str], bindings: dict[RefPath, RefPath]) -> Node:
    """Only the frozen executable value locations enter the local recipe."""
    result = node.model_copy(deep=True)
    result.inputs = _one_pass(result.inputs, keys, bindings)
    positions = {"subworkflow": ("inputs_mapping",), "loop": ("items", "while", "exit_when")}
    for key in positions.get(node.type, ()):
        if key in result.config:
            result.config[key] = _one_pass(result.config[key], keys, bindings)
    return result


@pytest.mark.parametrize("node_type", ["llm", "http", "python", "react", "subworkflow", "loop", "future_plugin"])
def test_declaration_wire_roundtrip(node_type: str) -> None:
    """Absent/null/falsy/nested defaults and unknown config survive JSON reparsing."""
    fields = [{"key": "absent"}, {"key": "null", "default": None}]
    fields += [{"key": f"value_{i}", "type": "json", "default": value} for i, value in enumerate([False, 0, "", [], {}])]
    fields.append({"key": "tree", "type": "object", "fields": [{"key": "branch", "type": "object", "fields": [{"key": "absent"}, {"key": "null", "default": None}]}]})
    config = {"unknown": {"fields": fields, "default": None, "code": "$${nodes.fetch.outputs.x}", "unicode": "草稿"}, "opaque": [None, False, 0]}
    node = Node.model_validate({"key": "fetch", "type": node_type, "config": config, "outputs": fields, "is_answer": True})
    before = deepcopy(node)
    ordinary = node.model_dump(mode="json")
    assert ordinary["outputs"][0]["default"] is None  # characterize unchanged legacy dump
    data = _wire_node(node)
    assert "default" not in data["outputs"][0]
    assert data["outputs"][1]["default"] is None
    nested = data["outputs"][-1]["fields"][0]["fields"]
    assert "default" not in nested[0] and nested[1]["default"] is None
    reparsed = Node.model_validate_json(json.dumps(data, ensure_ascii=False))
    assert "default" not in reparsed.outputs[0].model_fields_set
    assert "default" in reparsed.outputs[1].model_fields_set
    assert _wire_node(reparsed) == data
    assert reparsed.config == config and reparsed.is_answer is True
    reparsed.config["unknown"]["opaque_mutation"] = "isolated"
    assert node == before and node.model_dump(mode="json") == ordinary


def test_empty_target_component_assembly() -> None:
    """Use actual field annotations before assembly, with no dummy node or entry."""
    raw = {"schema_version": "2", "workflow_id": "new_target", "entry_point": "", "nodes": [], "edges": [], "inputs": [{"key": "request"}], "config": {"opaque": "keep"}, "ui_layout": {"view": {"zoom": 1}}}
    before = deepcopy(raw)
    with pytest.raises(ValidationError, match="at least one node"):
        WorkflowDefinition.model_validate(raw)
    components = {
        name: TypeAdapter(Annotated[WorkflowDefinition.model_fields[name].annotation, WorkflowDefinition.model_fields[name]]).validate_python(value)
        for name, value in raw.items()
    }
    assert components["nodes"] == [] and components["entry_point"] == ""
    assert isinstance(components["inputs"][0], FieldDef)
    with pytest.raises(ValidationError):
        TypeAdapter(WorkflowDefinition.model_fields["nodes"].annotation).validate_python([{"key": "bad", "type": "python", "selected": True}])
    snippet = Node(key="copied", type="future_plugin", config={"opaque": "value"})
    assembled = WorkflowDefinition.model_validate({**components, "nodes": [snippet]})
    assert assembled.entry_point == "" and [node.key for node in assembled.nodes] == ["copied"]
    assert assembled.config == raw["config"] and raw == before
    # Component assembly proves parse feasibility only: an unwired empty entry is still draft.
    with pytest.raises(ValidationError, match="at least one node"):
        WorkflowDefinition.model_validate(raw)


def test_single_pass_path_recipe_and_legacy_control() -> None:
    """External target keys cannot cascade through internal renaming; escapes stay raw."""
    keys = {"fetch": "fetch_copy", "fetch_copy": "fetch_copy_2"}
    bindings = {("input", "fetch"): ("nodes", "fetch", "outputs", "response"), ("input", "fetch", "child"): ("config", "replacement")}
    original = [{"ref": ["nodes", "fetch", "outputs", "response"]}, {"ref": ["nodes", "fetch_copy", "outputs", "response"]}, {"ref": ["input", "fetch"]}, {"ref": ["input", "fetch", "child"]}, "x=${nodes.fetch.outputs.response}; y=${input.fetch}; literal=$${nodes.fetch.outputs.response}", "nodes.fetch.outputs.response", {"nested": [{"ref": ["state", "fetch"]}, {"ref": ["config", "fetch"]}, {"ref": ["secrets", "fetch"]}, {"ref": ["sys", "iteration_item"]}]}, {"ref": ["input", "fetch"], "annotation": "literal object"}]
    before = deepcopy(original)
    expected = [{"ref": ["nodes", "fetch_copy", "outputs", "response"]}, {"ref": ["nodes", "fetch_copy_2", "outputs", "response"]}, {"ref": ["nodes", "fetch", "outputs", "response"]}, {"ref": ["config", "replacement"]}, "x=${nodes.fetch_copy.outputs.response}; y=${nodes.fetch.outputs.response}; literal=$${nodes.fetch.outputs.response}", "nodes.fetch.outputs.response", original[6], original[7]]
    assert _one_pass(original, keys, bindings) == expected
    assert original == before
    legacy = rewrite_ref_paths(original, keys)
    assert legacy[2] == {"ref": ["input", "fetch_copy"]}
    assert legacy[4].endswith("literal=${nodes.fetch.outputs.response}")
    assert legacy[6]["nested"][0] == {"ref": ["state", "fetch_copy"]}
    # The control remains different, and the original helper has not been patched.
    assert legacy != expected and rewrite_ref_paths(original, keys) == legacy
    value = {"ref": ["nodes", "fetch", "outputs", "response"]}
    static = {"code": "${nodes.fetch.outputs.response}", "model": "fetch", "provider": "${input.fetch}", "unknown": {"ref": ["input", "fetch"]}}
    for kind in ("python", "future_plugin", "subworkflow", "loop"):
        node = Node(key="selected", type=kind, inputs={"value": value}, outputs=[FieldDef(key="result", default=value)], config={**static, "inputs_mapping": {"value": value}, "items": value, "while": {"op": "eq", "left": value, "right": "${input.fetch}"}, "exit_when": {"op": "truthy", "left": value}, "body": ["fetch"]})
        result = _runtime_positions(node, keys, bindings)
        assert result.inputs["value"]["ref"][1] == "fetch_copy"
        assert all(result.config[name] == content for name, content in static.items())
        assert result.outputs == node.outputs and result.config["body"] == ["fetch"]
        for position in ("inputs_mapping", "items", "while", "exit_when"):
            active = kind == "subworkflow" and position == "inputs_mapping" or kind == "loop" and position != "inputs_mapping"
            assert result.config[position] == (_one_pass(node.config[position], keys, bindings) if active else node.config[position])
    edge = Edge(source="fetch", target="fetch_copy", label="${input.fetch}", condition={"op": "eq", "left": value, "right": "${input.fetch}"})
    rewritten = edge.model_copy(deep=True)
    assert rewritten.condition is not None and edge.condition is not None
    rewritten.condition.left = _one_pass(edge.condition.left, keys, bindings)
    rewritten.condition.right = _one_pass(edge.condition.right, keys, bindings)
    assert rewritten.condition.left["ref"][1] == "fetch_copy"
    assert rewritten.condition.right == "${nodes.fetch.outputs.response}"
    assert rewritten.label == edge.label


@pytest.mark.parametrize("value", [{"ref": []}, {"ref": ["input", ""]}, {"ref": ["input", 0]}, {"ref": "input.x"}, "${input..x}", "${}"])
def test_formal_invalid_ref_grammar(value: Any) -> None:
    """Reject precisely the malformed shapes already rejected by formal extraction."""
    with pytest.raises(InvalidRefError):
        extract_ref_paths(value)
    with pytest.raises(InvalidRefError):
        _one_pass(value, {}, {})


def test_formal_ref_grammar_and_actual_dependency_versions() -> None:
    """Formal parser handles empty segments only; namespace proof belongs to validation."""
    assert parse_ref_string("nodes.fetch.outputs.value") == ("nodes", "fetch", "outputs", "value")
    assert parse_ref_string("unknown.segment") == ("unknown", "segment")
    for invalid in ("", ".input", "input.", "input..x"):
        with pytest.raises(InvalidRefError):
            parse_ref_string(invalid)
    assert extract_ref_paths(["$${input.}", "input.x", "${input.x} ${input.x}", {"ref": ["input", "y"]}]) == [("input", "x"), ("input", "y")]
    Console().print_json(data={"installed_versions": {name: version(name) for name in ("pydantic", "langgraph", "langchain-core", "pytest", "psycopg", "psycopg-pool")}})
