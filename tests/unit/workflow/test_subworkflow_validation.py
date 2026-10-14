"""Pure save validation of selected immutable child contracts."""

from typing import Any

import pytest

from app.core.config import Settings
from app.workflow import validation
from app.workflow.dsl import Edge, FieldDef, FieldType, Node, WorkflowDefinition
from app.workflow.validation import Severity, ValidationContext, WorkflowMeta, validate_definition
from tests.unit.workflow.p4_fixtures import bind_result, caller, historical_output_consumer, leaf
from tests.unit.workflow.semantic_plugins import register_semantic_plugins

pytestmark = pytest.mark.unit


def facts(*definitions: WorkflowDefinition, depth: int = 3) -> ValidationContext:
    """Supply independent selected-version facts without a database."""
    versions: dict[str, dict[int, WorkflowDefinition]] = {}
    for definition in definitions:
        versions.setdefault(definition.workflow_id, {})[definition.version] = definition
    return ValidationContext(
        known_workflows={
            key: WorkflowMeta(workflow_id=key, kind="task", versions=list(items)) for key, items in versions.items()
        },
        workflow_versions=versions,
        max_nesting_depth=depth,
    )


def codes(definition: WorkflowDefinition, ctx: ValidationContext) -> list[str]:
    """Codes."""
    return [issue.code for issue in validate_definition(definition, ctx).by_severity(Severity.error)]


def test_pin_syncs_output_before_parent_validation_and_preserves_nested_objects() -> None:
    """Pin syncs output before parent validation and preserves nested objects."""
    child = leaf(version=3)
    child.outputs[0].default = {"nested": ["original"]}
    parent = caller(pin=None)
    parent.nodes[0].outputs = []
    ctx = facts(child)
    before, facts_before = parent.model_dump(), ctx.model_dump()
    report = validate_definition(parent, ctx)
    assert report.ok, report
    assert [i.code for i in report.by_severity(Severity.warning)] == ["SUBWORKFLOW_VERSION_PINNED"]
    assert report.issues[0].path == ("nodes", "0", "config", "version")
    prepared, _ = validation._prepare_subworkflows(parent, ctx)
    assert prepared.nodes[0].config["version"] == 3
    assert prepared.nodes[0].outputs == child.outputs
    prepared.nodes[0].outputs[0].default["nested"].append("changed")
    assert parent.model_dump() == before
    assert ctx.model_dump() == facts_before


@pytest.mark.parametrize(
    "value, expected",
    [
        ({}, "MAPPING_MISSING_FIELD"),
        ({"items": [], "extra": 1}, "MAPPING_EXTRA_KEY"),
        ({"items": "text"}, "REF_TYPE_INCOMPATIBLE"),
        ({"items": "${input.source}"}, "REF_TYPE_INCOMPATIBLE"),
        ({"items": {"ref": ["input", "source"]}}, "REF_TYPE_INCOMPATIBLE"),
        ({"items": []}, None),
    ],
)
def test_mapping_selected_child_contract(value: dict[str, Any], expected: str | None) -> None:
    """Mapping selected child contract."""
    child = leaf()
    child.inputs = [FieldDef(key="items", type=FieldType.list)]
    parent = caller()
    parent.inputs = [FieldDef(key="source", type=FieldType.str)]
    parent.nodes[0].config["inputs_mapping"] = value
    actual = codes(parent, facts(child))
    assert actual == ([expected] if expected else [])


@pytest.mark.parametrize(
    "bad",
    [
        {"inherit_input": True},
        {"input_map": {}},
        {"surprise": "secret-value"},
        {"version": True},
        {"version": "1"},
        {"version": 0},
        {"timeout": False},
        {"timeout": "10"},
        {"timeout": 0},
        {"workflow_id": "../secret-value"},
        {"workflow_id": "inner child"},
        {"workflow_id": "a" * 65},
    ],
)
def test_invalid_configuration_is_precise_and_redacted(bad: dict[str, Any]) -> None:
    """Invalid configuration is precise and redacted."""
    parent = caller()
    parent.nodes[0].config.update(bad)
    report = validate_definition(parent, facts(leaf()))
    assert [i.code for i in report.issues] == ["SUBWORKFLOW_CONFIG_INVALID", "NODE_CONFIG_INVALID"]
    assert report.issues[0].path[:3] == ("nodes", "0", "config")
    assert "secret-value" not in report.model_dump_json()


def test_missing_mapping_is_rejected() -> None:
    """Missing mapping is rejected."""
    parent = caller()
    del parent.nodes[0].config["inputs_mapping"]
    assert codes(parent, facts(leaf())) == ["SUBWORKFLOW_CONFIG_INVALID", "NODE_CONFIG_INVALID"]


@pytest.mark.parametrize("kind", ["missing_current", "missing_snapshot", "wrong_id", "wrong_version"])
def test_missing_and_inconsistent_facts_are_rejected(kind: str) -> None:
    """Missing and inconsistent facts are rejected."""
    ctx = facts(leaf())
    if kind == "missing_current":
        ctx.known_workflows.clear()
    elif kind == "missing_snapshot":
        ctx.workflow_versions.clear()
    elif kind == "wrong_id":
        ctx.workflow_versions["child"][1].workflow_id = "other"
    else:
        ctx.workflow_versions["child"][1].version = 2
    assert codes(caller(), ctx) == ["SUBWORKFLOW_NOT_FOUND"]


def test_no_children_need_no_facts_but_children_do() -> None:
    """No children need no facts but children do."""
    assert validate_definition(leaf(), ValidationContext()).ok
    assert codes(caller(), ValidationContext()) == ["SUBWORKFLOW_NOT_FOUND"]


def test_selected_kind_and_pin_chain_ignore_latest_id_graph() -> None:
    """Selected kind and pin chain ignore latest id graph."""
    a1, b1 = leaf("A"), leaf("B")
    b2 = caller("B", child_id="A", version=2)
    parent = caller("A", child_id="B", version=2)
    assert validate_definition(parent, facts(a1, b1, b2)).ok
    parent.nodes[0].config["version"] = 2
    assert codes(parent, facts(a1, b1, b2)) == ["NEST_CYCLE"]
    b1.kind = "chat"
    b1.outputs = []
    parent.nodes[0].config["version"] = 1
    assert "NEST_CHAT_FORBIDDEN" in codes(parent, facts(a1, b1, b2))


def test_depth_and_unpinned_historical_chain() -> None:
    """Depth and unpinned historical chain."""
    child = caller("child", child_id="grandchild")
    ctx = facts(child, leaf("grandchild"))
    assert validate_definition(caller(), ctx).ok
    ctx.max_nesting_depth = 2
    assert codes(caller(), ctx) == ["NEST_DEPTH"]
    ctx.max_nesting_depth = 3
    child.nodes[0].config["version"] = None
    assert codes(caller(), ctx) == ["SUBWORKFLOW_CONFIG_INVALID"]


def test_nested_mapping_refs_keep_precise_paths_and_source_types() -> None:
    """Nested mapping refs keep precise paths and source types."""
    child = leaf()
    child.inputs = [
        FieldDef(key="payload", type=FieldType.object, fields=[FieldDef(key="items", type=FieldType.list)])
    ]
    parent = caller()
    parent.inputs = [FieldDef(key="source", type=FieldType.str)]
    parent.nodes[0].config["inputs_mapping"] = {"payload": {"items": {"ref": ["input", "source"]}}}
    report = validate_definition(parent, facts(child))
    assert [i.code for i in report.issues] == ["REF_TYPE_INCOMPATIBLE"]
    assert report.issues[0].path == ("nodes", "0", "config", "inputs_mapping", "payload", "items")


def test_mapping_refs_retain_visibility_and_json_blackbox_checks() -> None:
    """Mapping refs retain visibility and json blackbox checks."""
    child = leaf()
    child.inputs = [FieldDef(key="payload", type=FieldType.json)]
    parent = caller()
    parent.nodes.append(Node(key="later", type="plugin", outputs=[FieldDef(key="data", type=FieldType.json)]))
    parent.edges = [Edge(source="call_child", target="later"), Edge(source="later", target="END")]
    parent.outputs = []
    parent.nodes[0].config["inputs_mapping"] = {"payload": {"nested": {"ref": ["nodes", "later", "outputs", "data"]}}}
    assert "REF_DOWNSTREAM" in codes(parent, facts(child))
    parent.inputs = [FieldDef(key="data", type=FieldType.json)]
    parent.nodes[0].config["inputs_mapping"] = {"payload": {"ref": ["input", "data", "hidden"]}}
    assert "JSON_BLACKBOX_PATH" in codes(parent, facts(child))


def test_preparation_error_suppresses_dependent_output_noise() -> None:
    """A malformed caller gets its config issue, not downstream missing-output guesses."""
    register_semantic_plugins("plugin")
    parent = caller()
    parent.nodes[0].config["unknown"] = "secret-value"
    parent.nodes[0].outputs = []
    parent.nodes.append(
        Node(
            key="consume",
            type="plugin",
            inputs={"value": {"ref": ["nodes", "call_child", "outputs", "value"]}},
            outputs=parent.outputs,
        )
    )
    parent.edges = [Edge(source="call_child", target="consume"), Edge(source="consume", target="END")]
    bind_result(parent, source="consume", bindings={"value": {"ref": ["nodes", "consume", "outputs", "value"]}})
    assert codes(parent, facts(leaf())) == ["SUBWORKFLOW_CONFIG_INVALID", "NODE_CONFIG_INVALID"]


def test_output_refs_use_selected_child_contract_not_client_declaration() -> None:
    """Normalizing child outputs must precede downstream reference type checks."""
    parent = caller()
    parent.nodes[0].outputs[0].type = FieldType.list
    parent.nodes.append(
        Node(key="consume", type="llm", inputs={"messages": {"ref": ["nodes", "call_child", "outputs", "value"]}})
    )
    parent.edges = [Edge(source="call_child", target="consume"), Edge(source="consume", target="END")]
    parent.outputs = [FieldDef(key="response", type=FieldType.str)]
    bind_result(parent, source="consume", bindings={"response": {"ref": ["nodes", "consume", "outputs", "response"]}})
    assert codes(parent, facts(leaf())) == ["REF_TYPE_INCOMPATIBLE"]


def test_nested_historical_mapping_contract_is_validated() -> None:
    """A new parent cannot adopt a historical chain with an invalid child mapping."""
    grandchild = leaf("grandchild")
    grandchild.inputs = [FieldDef(key="items", type=FieldType.list)]
    child = caller("child", child_id="grandchild")
    child.nodes[0].config["inputs_mapping"] = {"items": "invalid"}
    report = validate_definition(caller(), facts(child, grandchild))
    assert [issue.code for issue in report.issues] == ["REF_TYPE_INCOMPATIBLE"]
    assert report.issues[0].path == ("nodes", "0", "config")


@pytest.mark.parametrize("selected_type", [FieldType.str, FieldType.list])
def test_historical_refs_use_selected_descendant_outputs_without_mutating_facts(selected_type: FieldType) -> None:
    """Historical declarations cannot disguise an incompatible selected output."""
    grandchild = leaf("grandchild")
    grandchild.outputs[0].type = selected_type
    grandchild.nodes[0].outputs[0].type = selected_type
    grandchild.nodes[1].outputs[0].type = selected_type
    child = historical_output_consumer()
    parent = caller()
    parent.outputs = [field.model_copy(deep=True) for field in child.outputs]
    bind_result(
        parent, source="call_child", bindings={"response": {"ref": ["nodes", "call_child", "outputs", "response"]}}
    )
    ctx = facts(child, grandchild)
    before, facts_before = parent.model_dump(), ctx.model_dump()
    report = validate_definition(parent, ctx)
    if selected_type is FieldType.str:
        assert [issue.code for issue in report.issues] == ["REF_TYPE_INCOMPATIBLE"]
        assert report.issues[0].path == ("nodes", "0", "config")
    else:
        assert report.ok, report
        assert report.issues == []
    assert parent.model_dump() == before
    assert ctx.model_dump() == facts_before


@pytest.mark.parametrize("value", ["0", "-1", "true", "1.5", ""])
def test_host_depth_rejects_nonpositive_or_noninteger_configuration(
    monkeypatch: pytest.MonkeyPatch, value: str
) -> None:
    """A bad host depth fails configuration before it can bypass the nesting guard."""
    monkeypatch.setenv("WORKFLOW_SUBWORKFLOW_MAX_DEPTH", value)
    with pytest.raises(ValueError, match="WORKFLOW_SUBWORKFLOW_MAX_DEPTH"):
        Settings()


def test_explicit_pin_uses_old_inputs_and_full_outputs_without_warning() -> None:
    """Current metadata and newest child contracts cannot override an explicit pin."""
    old = leaf()
    old.inputs = [FieldDef(key="items", type=FieldType.list)]
    old.outputs[0].description = "historical contract"
    latest = leaf(version=2)
    latest.inputs = [FieldDef(key="items", type=FieldType.str)]
    parent = caller(pin=1)
    parent.inputs = [FieldDef(key="source", type=FieldType.list)]
    parent.nodes[0].config["inputs_mapping"] = {"items": {"ref": ["input", "source"]}}
    ctx = facts(old, latest)
    ctx.known_workflows["child"].kind = "chat"
    report = validate_definition(parent, ctx)
    assert report.ok and report.issues == []
    normalized, _ = validation._prepare_subworkflows(parent, ctx)
    assert normalized.nodes[0].outputs == old.outputs


@pytest.mark.parametrize(
    "damage, expected",
    [
        ("entry", "ENTRY_MISSING"),
        ("code", "PYTHON_MAIN_MISSING"),
        ("missing_current", "SUBWORKFLOW_NOT_FOUND"),
        ("missing_snapshot", "SUBWORKFLOW_NOT_FOUND"),
    ],
)
def test_historical_chain_requires_valid_complete_facts(damage: str, expected: str) -> None:
    """A snapshot's valid outer schema cannot hide an invalid selected dependency."""
    grandchild = leaf("grandchild")
    child = caller("child", child_id="grandchild")
    ctx = facts(child, grandchild)
    if damage == "entry":
        grandchild.entry_point = "absent"
    elif damage == "code":
        grandchild.nodes[0].config["code"] = ""
    elif damage == "missing_current":
        ctx.known_workflows.pop("grandchild")
    else:
        ctx.workflow_versions.pop("grandchild")
    report = validate_definition(caller(), ctx)
    assert expected in [issue.code for issue in report.issues]
    assert not report.ok
    assert all(issue.path[:3] == ("nodes", "0", "config") for issue in report.issues)
