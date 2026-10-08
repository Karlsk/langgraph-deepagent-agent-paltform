"""P6-03 shared contracts: lossless declarations and strict snippet boundaries."""

import json
from copy import deepcopy
from hashlib import sha256
from typing import Any

import pytest
from pydantic import ValidationError

from app.schemas.workflow_snippet import (
    SnippetExportRequest,
    SnippetExportResponse,
    SnippetPrepareRequest,
    SnippetPrepareResponse,
)
from app.workflow.dsl import FieldDef, Node, WorkflowDefinition
from app.workflow.snippet_models import (
    SnippetBinding,
    SnippetDependency,
    SnippetDocument,
    SnippetFieldShape,
    SnippetLimits,
    SnippetNotice,
    SnippetOmittedEdge,
    SnippetPatch,
    SnippetVariable,
    _snippet_wire,
)
from app.workflow.validation import ISSUE_CODES, Phase

pytestmark = pytest.mark.unit


def _document(**updates: Any) -> dict[str, Any]:
    """Provide a hand-written minimal versioned wire document."""
    return {
        "format": "workflow-snippet", "snippet_version": 1, "schema_version": "2",
        "source": {"workflow_id": "source", "kind": "task"},
        "nodes": [{"key": "fetch", "type": "future_plugin"}],
        "edges": [], "layout": {}, "dependencies": [], **updates,
    }


def _shape(depth: int) -> dict[str, Any]:
    """Build declaration chains for the independent fields depth boundary."""
    if depth == 1:
        return {"key": "leaf", "type": "str"}
    return {"key": "tree", "type": "object", "fields": [_shape(depth - 1)]}


@pytest.mark.parametrize("node_type", ["llm", "http", "python", "react", "subworkflow", "loop", "future_plugin"])
def test_snippet_wire_preserves_absence_and_null(node_type: str) -> None:
    """Materializing undeclared default or stripping opaque config loses meaning."""
    fields = [{"key": "absent"}, {"key": "null", "default": None}]
    fields += [{"key": f"falsy_{i}", "type": "json", "default": value} for i, value in enumerate([False, 0, "", [], {}])]
    fields += [{"key": "tree", "type": "object", "fields": [{"key": "branch", "type": "object", "fields": fields[:2]}]}]
    config = {"unknown": {"default": None, "fields": fields, "code": "$${nodes.fetch.outputs.x}", "unicode": "草稿"}}
    document = SnippetDocument.model_validate(_document(nodes=[{"key": "fetch", "type": node_type, "config": config, "outputs": fields, "is_answer": True}]))
    ordinary = document.nodes[0].model_dump(mode="json")
    before = deepcopy(document)
    wire = json.loads(json.dumps(_snippet_wire(document), ensure_ascii=False, allow_nan=False))
    outputs = wire["nodes"][0]["outputs"]
    assert "default" not in outputs[0]
    assert outputs[1]["default"] is None
    assert [field["default"] for field in outputs[2:7]] == [False, 0, "", [], {}]
    nested = outputs[-1]["fields"][0]["fields"]
    assert "default" not in nested[0] and nested[1]["default"] is None
    assert wire["nodes"][0]["config"] == config
    reparsed = SnippetDocument.model_validate_json(json.dumps(wire))
    assert "default" not in reparsed.nodes[0].outputs[0].model_fields_set
    assert "default" in reparsed.nodes[0].outputs[1].model_fields_set
    assert json.loads(reparsed.model_dump_json()) == wire
    reparsed.nodes[0].config["mutated"] = True
    assert document == before
    assert document.nodes[0].model_dump(mode="json") == ordinary
    assert ordinary["outputs"][0]["default"] is None


@pytest.mark.parametrize("field,value", [("format", "other"), ("snippet_version", True), ("snippet_version", "1"), ("snippet_version", 1.0), ("snippet_version", 2), ("schema_version", 2), ("schema_version", "1")])
def test_format_version_is_strict(field: str, value: Any) -> None:
    """Coercion must never admit an unsupported format or bool version."""
    with pytest.raises(ValidationError):
        SnippetDocument.model_validate(_document(**{field: value}))


@pytest.mark.parametrize("updates", [
    {"extra": True}, {"source": {"workflow_id": "x", "kind": "task", "extra": True}},
    {"nodes": [{"key": "fetch", "type": "http", "selected": True}]},
    {"layout": {"fetch": {"x": float("nan")}}}, {"layout": {"fetch": {"y": float("inf")}}},
    {"layout": {"fetch": {"x": "2"}}}, {"layout": {"fetch": {"y": True}}},
    {"layout": {"missing": {"x": 1}}}, {"layout": {"fetch": []}},
    {"nodes": []}, {"nodes": [{"key": "fetch", "type": "http"}] * 2},
    {"nodes": [{"key": "Bad", "type": "http"}]},
    {"edges": [{"source": "fetch", "target": "END"}]},
    {"edges": [{"source": "missing", "target": "fetch"}]},
])
def test_extra_keys_and_nonfinite_layout_rejected(updates: dict[str, Any]) -> None:
    """Only valid snippet components and their own finite layout are accepted."""
    with pytest.raises(ValidationError):
        SnippetDocument.model_validate(_document(**updates))


def test_layout_extra_data_and_edge_labels_survive_wire() -> None:
    """Typed layout must retain plugin position metadata and routing labels."""
    data = _document(nodes=[{"key": "fetch", "type": "x"}, {"key": "next", "type": "x"}], edges=[{"source": "fetch", "target": "next", "label": "keep", "condition": {"op": "eq", "left": {"ref": ["input", "x"]}, "right": False}}], layout={"fetch": {"x": 1.5, "y": -2, "plugin": {"default": None}}})
    wire = _snippet_wire(SnippetDocument.model_validate(data))
    assert wire["layout"] == data["layout"]
    assert wire["edges"][0]["label"] == "keep"
    assert wire["edges"][0]["condition"]["right"] is False


@pytest.mark.parametrize("model,data", [
    (SnippetFieldShape, {"key": "x", "default": None}),
    (SnippetFieldShape, {"key": "x", "value": "secret"}),
    (SnippetDependency, {"path": ["config", "x"], "type": None, "fields": None, "uses": [], "default": "secret"}),
    (SnippetVariable, {"path": ["secrets", "x"], "type": None, "fields": None, "scope": "global", "env": "HOST_SECRET"}),
    (SnippetBinding, {"source": ["input", "x"], "target": ["input", "y"], "value": None}),
    (SnippetFieldShape, {"key": "x", "type": "json", "fields": [{"key": "y"}]}),
])
def test_dependencies_have_no_values_or_defaults(model: Any, data: dict[str, Any]) -> None:
    """Descriptions and path bindings cannot smuggle values or host secret names."""
    with pytest.raises(ValidationError):
        model.model_validate(data)


@pytest.mark.parametrize("path", [[], ["input", ""], ["input", 1], "input.x"])
def test_reference_segments_are_strict(path: Any) -> None:
    """No missing, coerced, or dotted-string path segments at the model boundary."""
    for data in ({"source": path, "target": ["input", "x"]}, {"source": ["input", "x"], "target": path}):
        with pytest.raises(ValidationError):
            SnippetBinding.model_validate(data)
    with pytest.raises(ValidationError):
        SnippetDependency.model_validate({"path": path, "type": None, "fields": None, "uses": []})


def test_key_length_and_field_depth_are_distinct() -> None:
    """The 128 key limit and three-level declaration boundary are independent."""
    document = SnippetDocument.model_validate(_document(nodes=[{"key": "a" * 128, "type": "x", "outputs": [_shape(3)]}]))
    assert len(document.nodes[0].key) == 128
    with pytest.raises(ValidationError, match="NODE_KEY_INVALID"):
        SnippetDocument.model_validate(_document(nodes=[{"key": "a" * 129, "type": "x"}]))
    with pytest.raises(ValidationError, match="FIELDS_DEPTH_INVALID"):
        SnippetDocument.model_validate(_document(nodes=[{"key": "fetch", "type": "x", "outputs": [_shape(4)]}]))
    assert SnippetFieldShape.model_validate(_shape(3)).fields is not None
    with pytest.raises(ValidationError, match="FIELDS_DEPTH_INVALID"):
        SnippetFieldShape.model_validate(_shape(4))


@pytest.mark.parametrize("name", ["request_bytes", "response_bytes", "nodes", "graph_nodes", "graph_edges", "json_depth"])
@pytest.mark.parametrize("value", [0, -1, True, "1", 1.5])
def test_limits_are_strict_positive_integers(name: str, value: Any) -> None:
    """Invalid deployment limits cannot silently coerce or disable capacity checks."""
    with pytest.raises(ValidationError):
        SnippetLimits.model_validate({name: value})


def test_definition_keeps_raw_presence_and_empty_target() -> None:
    """Raw request identity must not gain absent declarations or dummy nodes."""
    raw = {"workflow_id": "new_target", "entry_point": "", "nodes": [], "inputs": [{"key": "absent"}, {"key": "null", "default": None}], "config": {"unused": False}}
    snippet = _document()
    before = deepcopy(raw)
    request = SnippetPrepareRequest.model_validate({"definition": raw, "snippet": snippet})
    assert request.definition == raw and request.snippet == snippet
    assert json.loads(request.model_dump_json())["definition"] == raw
    assert "default" not in request.definition["inputs"][0]
    assert request.definition["inputs"][1]["default"] is None
    def fingerprint(value: Any) -> str:
        """Compute the specified canonical hash directly from the raw JSON."""
        return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode()).hexdigest()
    changed = deepcopy(raw)
    changed["inputs"][0]["default"] = None
    assert fingerprint(request.definition) != fingerprint(changed)
    request.definition["config"]["unused"] = True
    assert raw == before
    with pytest.raises(ValidationError, match="at least one node"):
        WorkflowDefinition.model_validate(raw)


@pytest.mark.parametrize("keys", [[], ["fetch", "fetch"], ["END"], [True], [1]])
def test_export_selection_rejects_invalid_list(keys: Any) -> None:
    """The request cannot accept empty, repeated, END, or coerced selections."""
    with pytest.raises(ValidationError):
        SnippetExportRequest.model_validate({"definition": {}, "node_keys": keys})


def test_http_responses_preserve_declarations_and_shared_shapes() -> None:
    """Response serialization must keep real component declarations through JSON."""
    document = SnippetDocument.model_validate(_document(nodes=[{"key": "fetch", "type": "x", "outputs": [{"key": "absent"}, {"key": "null", "default": None}]}]))
    dependency = SnippetDependency(path=["input", "request"], type="object", fields=[SnippetFieldShape(key="child")], uses=[["nodes", "0", "inputs", "value"]])
    variable = SnippetVariable(path=["config", "unknown"], type=None, fields=None, scope="global")
    notice = SnippetNotice(code="SNIPPET_BINDING_MISSING", field="bindings", message="missing")
    limits = SnippetLimits()
    exported = SnippetExportResponse(snippet=document, selected_node_keys=["fetch"], expanded_node_keys=["fetch"], omitted_edges=[SnippetOmittedEdge(source="fetch", target="END", label=None, has_condition=False)], warnings=[], limits=limits)
    prepared = SnippetPrepareResponse(ready_to_apply=True, prepared=SnippetPatch(nodes=document.nodes, edges=[], layout={}), key_mapping={"fetch": "fetch"}, requirements=[dependency], variables=[variable], remaining_dependencies=[], blocking_issues=[], draft_issues=[notice], warnings=[], target_hash="a" * 64, snippet_hash="b" * 64, limits=limits)
    for response, key in ((exported, "snippet"), (prepared, "prepared")):
        wire = json.loads(response.model_dump_json())
        assert "default" not in wire[key]["nodes"][0]["outputs"][0]
        assert wire[key]["nodes"][0]["outputs"][1]["default"] is None
    assert prepared.variables[0].loop_key is None
    assert exported.snippet.nodes[0].__class__ is Node
    assert exported.snippet.nodes[0].outputs[0].__class__ is FieldDef
    assert json.loads(limits.model_dump_json()) == {"request_bytes": 4194304, "response_bytes": 4194304, "nodes": 512, "graph_nodes": 2048, "graph_edges": 8192, "json_depth": 64}
    incomplete = prepared.model_copy(update={"ready_to_apply": False, "prepared": None})
    assert json.loads(incomplete.model_dump_json())["prepared"] is None
    assert _snippet_wire({"default": None, "values": [False, 0, ""]}) == {"default": None, "values": [False, 0, ""]}
    assert {"SNIPPET_FORMAT_UNSUPPORTED", "SNIPPET_SELECTION_INVALID", "SNIPPET_BINDING_MISSING", "SNIPPET_BINDING_INVALID", "SNIPPET_DEFINITION_MISMATCH", "SNIPPET_LIMIT_EXCEEDED"} <= ISSUE_CODES
    assert [phase.value for phase in Phase] == ["save", "publish", "migrate"]


def test_response_json_schema_retains_component_contracts() -> None:
    """Lossless serialization must still describe actual typed HTTP response fields."""
    for mode in ("validation", "serialization"):
        schema = SnippetExportResponse.model_json_schema(mode=mode)
        assert schema["properties"]["snippet"]["$ref"].endswith("/SnippetDocument")
        assert schema["$defs"]["SnippetDocument"]["properties"]["nodes"]["items"]["$ref"].endswith("/Node")
        assert schema["$defs"]["SnippetFieldShape"]["additionalProperties"] is False
    request = SnippetExportRequest.model_validate({"definition": {}, "node_keys": ["fetch"]})
    assert request.node_keys == ["fetch"]


def test_finite_integer_layout_does_not_overflow_float_conversion() -> None:
    """Finite JSON integers must not raise a native float conversion overflow."""
    coordinate = 10 ** 400
    snippet = SnippetDocument.model_validate(_document(layout={"fetch": {"x": coordinate}}))
    assert json.loads(snippet.model_dump_json())["layout"]["fetch"]["x"] == coordinate
