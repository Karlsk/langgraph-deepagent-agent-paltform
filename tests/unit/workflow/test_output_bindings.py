"""Formal output type inference uses declarations, never sample guesses."""

import pytest

from app.workflow.dsl import FieldDef, Node, WorkflowDefinition
from app.workflow.output_bindings import normalize_output_definition

pytestmark = pytest.mark.unit


def _definition(*, bindings: dict, outputs: list[FieldDef] | None = None, flow: list[FieldDef] | None = None) -> WorkflowDefinition:
    return WorkflowDefinition(workflow_id="test_output", entry_point="llm", nodes=[
        Node(key="llm", type="llm", inputs={"user_prompt": "hi"}),
        Node(key="http", type="http", inputs={"url": "https://offline.invalid"}, outputs=[FieldDef(key="response", type="object", fields=[FieldDef(key="order_id", type="int")])]),
        Node(key="out", type="output", inputs=bindings, outputs=outputs or []),
    ], outputs=flow or [])


def test_ref_rename_and_object_child_keep_original_type() -> None:
    """Binding names change while declared scalar source types remain intact."""
    definition, issues = normalize_output_definition(_definition(bindings={"summary": {"ref": ["nodes", "llm", "outputs", "response"]}, "order_id": {"ref": ["nodes", "http", "outputs", "response", "order_id"]}}))
    assert not issues
    assert [(f.key, f.type.value) for f in definition.nodes[-1].outputs] == [("summary", "str"), ("order_id", "int")]
    assert [(f.key, f.type.value, f.required) for f in definition.outputs] == [("summary", "str", True), ("order_id", "int", True)]


def test_literal_false_zero_empty_list_types() -> None:
    """Bool precedes int and empty arrays remain arrays, including inside objects."""
    definition, issues = normalize_output_definition(_definition(bindings={"flag": False, "count": 0, "items": [], "record": {"flag": False, "count": 0}, "text": "${nodes.llm.outputs.response}"}))
    assert not issues
    assert [(f.key, f.type.value) for f in definition.outputs] == [("flag", "bool"), ("count", "int"), ("items", "list"), ("record", "object"), ("text", "str")]
    assert [(f.key, f.type.value) for f in definition.outputs[3].fields or []] == [("flag", "bool"), ("count", "int")]


def test_unknown_ref_type_needs_explicit_declaration() -> None:
    """Host-owned unknown types need a declaration rather than a guessed string."""
    source = _definition(bindings={"value": {"ref": ["secrets", "credential"]}})
    _, issues = normalize_output_definition(source)
    assert [(i.code, i.path) for i in issues] == [("OUTPUT_BINDING_INVALID", ("nodes", "2", "inputs", "value"))]
    source.nodes[-1].outputs = [FieldDef(key="value", type="json")]
    normalized, issues = normalize_output_definition(source)
    assert not issues and normalized.outputs[0].type.value == "json"


def test_normalization_is_idempotent_and_detached() -> None:
    """Normalization retains caller metadata and cannot mutate any supplied tree."""
    source = _definition(bindings={"summary": {"ref": ["nodes", "llm", "outputs", "response"]}}, flow=[FieldDef(key="summary", required=False, description="business", default="fallback")])
    normalized, issues = normalize_output_definition(source)
    again, next_issues = normalize_output_definition(normalized)
    assert not issues and not next_issues
    assert normalized == again
    assert normalized.outputs[0].required is False
    assert normalized.outputs[0].default == "fallback" and normalized.outputs[0].description == "business"
    normalized.nodes[-1].inputs["summary"]["ref"][-1] = "mutated"
    assert source.nodes[-1].inputs["summary"]["ref"][-1] == "response"
    assert source.nodes[-1].outputs == []


def test_stale_flow_fields_and_incompatible_declarations_are_errors() -> None:
    """Neither stale declarations nor mismatched bindings may be silently repaired."""
    _, stale = normalize_output_definition(_definition(bindings={"summary": "ok"}, flow=[FieldDef(key="old")]))
    assert any(i.code == "OUTPUT_BINDING_INVALID" and i.path == ("outputs", "0") for i in stale)
    _, mismatch = normalize_output_definition(_definition(bindings={"count": 0}, outputs=[FieldDef(key="count", type="str")]))
    assert any(i.code == "OUTPUT_BINDING_TYPE_MISMATCH" and i.path == ("nodes", "2", "inputs", "count") for i in mismatch)


def test_same_name_object_schema_conflicts() -> None:
    """Different branch object structures cannot form one shared result field."""
    source = _definition(bindings={"value": {"id": 1}})
    source.nodes.append(Node(key="other", type="output", inputs={"value": {"label": "text"}}))
    _, issues = normalize_output_definition(source)
    assert any(i.code == "OUTPUT_SCHEMA_CONFLICT" for i in issues)


def test_object_schema_agreement_does_not_depend_on_field_order() -> None:
    """Equivalent object keys/types on exclusive exits have one business schema."""
    source = _definition(bindings={"record": {"id": 0, "label": "text"}})
    source.nodes.append(Node(key="other", type="output", inputs={"record": {"label": "text", "id": 1}}))
    _, issues = normalize_output_definition(source)
    assert not issues
