"""P6-03 export proves source scope before dropping boundary edges."""

import json
from copy import deepcopy
from dataclasses import FrozenInstanceError
from typing import Any

import pytest

from app.workflow import validation
from app.workflow.snippet import _export_snippet, _snippet_selection
from app.workflow.snippet_models import SnippetLimits, _snippet_wire
from app.workflow.validation import ValidationContext
from tests.unit.workflow.snippet_fixtures import loop_definition, ordinary_definition, pinned_subworkflow_context

pytestmark = pytest.mark.unit


def export(
    draft: dict[str, Any], *keys: str, ctx: ValidationContext | None = None, limits: SnippetLimits | None = None
) -> Any:
    """Export."""
    return _export_snippet(draft, node_keys=keys, ctx=ctx or ValidationContext(), limits=limits or SnippetLimits())


def codes(result: Any) -> set[str]:
    """Codes."""
    return {issue.code for issue in result.report.issues}


def test_body_selection_expands_complete_loop() -> None:
    """Body selection expands complete loop."""
    result = export(loop_definition(), "body_b")
    assert result.report.ok, result.report
    assert result.selected_node_keys == ["body_b"]
    assert result.expanded_node_keys == ["loop", "body_b", "body_a"]
    assert [(e.source, e.target, e.label) for e in result.snippet.edges] == [("body_a", "body_b", "internal")]
    assert [(e.source, e.target) for e in result.omitted_edges] == [("before", "loop"), ("loop", "after")]
    assert result.snippet.dependencies == []


def test_source_visibility_proved_before_cutting_edges() -> None:
    """Source visibility proved before cutting edges."""
    draft = ordinary_definition()
    draft["nodes"][1]["inputs"]["data"] = {"ref": ["nodes", "after", "meta", "finished_at"]}
    result = export(draft, "copy")
    assert result.snippet is None and "REF_DOWNSTREAM" in codes(result)


def test_omitted_edge_conditions_are_only_described() -> None:
    """Omitted edge conditions are only described."""
    draft = ordinary_definition()
    draft["edges"][1]["condition"] = {"op": "eq", "left": {"ref": ["input", "missing"]}, "right": 1}
    result = export(draft, "copy")
    assert result.report.ok
    assert len(result.snippet.dependencies) == 1
    assert result.omitted_edges[1].has_condition is True
    assert "condition" not in result.omitted_edges[1].model_dump()


def test_unrelated_semantics_do_not_block() -> None:
    """Unrelated semantics do not block."""
    draft = ordinary_definition()
    draft["outputs"] = [{"key": "unfinished"}]
    draft["nodes"] += [
        {"key": "bad", "type": "python", "config": {"code": "bad syntax"}},
        {"key": "unavailable", "type": "subworkflow", "config": {}},
    ]
    assert export(draft, "copy").report.ok


@pytest.mark.parametrize("keys", [(), ("missing",), ("copy", "copy"), ("END",)])
def test_selection_is_exact(keys: tuple[str, ...]) -> None:
    """Selection is exact."""
    result = export(ordinary_definition(), *keys)
    assert result.snippet is None and "SNIPPET_SELECTION_INVALID" in codes(result)


@pytest.mark.parametrize(
    "mutation,expected",
    [
        ("missing", "LOOP_MEMBER_MISSING"),
        ("shared", "LOOP_NESTED_CROSS"),
        ("nested", "LOOP_NESTING_FORBIDDEN"),
        ("fanout", "LOOP_BODY_FANOUT"),
        ("disconnected", "LOOP_BODY_INVALID"),
        ("cross", "LOOP_BODY_INVALID"),
        ("driver", "LOOP_CONFIG_INVALID"),
        ("duplicate", "LOOP_BODY_INVALID"),
    ],
)
def test_related_loop_rejections(mutation: str, expected: str) -> None:
    """Related loop rejections."""
    draft = loop_definition()
    loop = draft["nodes"][1]
    if mutation == "missing":
        loop["config"]["body"].append("missing")
    if mutation == "shared":
        draft["nodes"].append({"key": "other", "type": "loop", "config": {"body": ["body_b"], "items": []}})
    if mutation == "nested":
        loop["config"]["body"].append("other")
        draft["nodes"].append({"key": "other", "type": "loop", "config": {"body": ["after"], "items": []}})
    if mutation == "fanout":
        loop["config"]["body"].append("after")
        draft["edges"] = draft["edges"][:2] + [{"source": "body_a", "target": "after"}]
    if mutation == "disconnected":
        draft["edges"].pop(1)
    if mutation == "cross":
        draft["edges"].append({"source": "body_b", "target": "after"})
    if mutation == "driver":
        loop["config"]["while"] = {"op": "eq", "left": 1, "right": 1}
    if mutation == "duplicate":
        loop["config"]["body"].append("body_b")
    result = export(draft, "body_b")
    assert result.snippet is None and expected in codes(result), result.report


def test_cross_body_reference_rejected() -> None:
    """Cross body reference rejected."""
    draft = loop_definition()
    draft["nodes"] += [
        {"key": "other", "type": "loop", "config": {"body": ["other_body"], "items": []}},
        {"key": "other_body", "type": "future_plugin", "outputs": [{"key": "value"}]},
    ]
    draft["nodes"][2]["inputs"]["a"] = {"ref": ["nodes", "other_body", "outputs", "value"]}
    assert "REF_LOOP_SCOPE" in codes(export(draft, "body_b"))


def test_multiple_loops_and_source_order() -> None:
    """Multiple loops and source order."""
    draft = loop_definition()
    draft["nodes"] += [
        {"key": "other", "type": "loop", "config": {"body": ["other_body"], "items": []}},
        {"key": "other_body", "type": "future_plugin"},
    ]
    result = export(draft, "other_body", "body_a")
    assert result.report.ok
    assert result.selected_node_keys == ["body_a", "other_body"]
    assert result.expanded_node_keys == ["loop", "body_b", "body_a", "other", "other_body"]


def test_export_pins_only_copy_and_syncs_child_outputs() -> None:
    """Export pins only copy and syncs child outputs."""
    draft = ordinary_definition()
    draft["nodes"][1] = {
        "key": "copy",
        "type": "subworkflow",
        "config": {"workflow_id": "child", "inputs_mapping": {}},
        "outputs": [{"key": "stale"}],
    }
    ctx = pinned_subworkflow_context()
    before, facts = deepcopy(draft), ctx.model_copy(deep=True)
    result = export(draft, "copy", ctx=ctx)
    assert result.report.ok, result.report
    node = result.snippet.nodes[0]
    assert node.config == {"workflow_id": "child", "version": 2, "inputs_mapping": {}}
    assert [field.key for field in node.outputs] == ["value"]
    assert "default" not in _snippet_wire(node)["outputs"][0]
    assert "SUBWORKFLOW_VERSION_PINNED" in codes(result)
    notice = next(issue for issue in result.report.issues if issue.code == "SUBWORKFLOW_VERSION_PINNED")
    assert notice.path == ("nodes", "1", "config", "version") and "2" in notice.message
    assert draft == before and ctx == facts
    node.outputs[0].description = "changed"
    assert ctx == facts


def test_pinned_version_does_not_upgrade() -> None:
    """Pinned version does not upgrade."""
    draft = ordinary_definition()
    draft["nodes"][1] = {
        "key": "copy",
        "type": "subworkflow",
        "config": {"workflow_id": "child", "version": 2, "inputs_mapping": {}},
    }
    ctx = pinned_subworkflow_context()
    ctx.known_workflows["child"].versions.append(3)
    assert export(draft, "copy", ctx=ctx).snippet.nodes[0].config["version"] == 2


@pytest.mark.parametrize(
    "failure,expected",
    [
        ("missing", "SUBWORKFLOW_NOT_FOUND"),
        ("chat", "NEST_CHAT_FORBIDDEN"),
        ("cycle", "NEST_CYCLE"),
        ("depth", "NEST_DEPTH"),
        ("invalid_child", "PYTHON_MAIN_MISSING"),
    ],
)
def test_necessary_child_closure(failure: str, expected: str) -> None:
    """Necessary child closure."""
    draft = ordinary_definition()
    draft["nodes"][1] = {
        "key": "copy",
        "type": "subworkflow",
        "config": {"workflow_id": "child", "version": 2, "inputs_mapping": {}},
    }
    ctx = pinned_subworkflow_context()
    child = ctx.workflow_versions["child"][2]
    if failure == "missing":
        ctx.workflow_versions.clear()
    if failure == "chat":
        child.kind = "chat"
    if failure == "cycle":
        draft["workflow_id"] = "child"
    if failure == "depth":
        ctx.max_nesting_depth = 1
    if failure == "invalid_child":
        child.nodes[0].type = "python"
        child.nodes[0].config = {"code": "pass"}
    result = export(draft, "copy", ctx=ctx)
    assert result.snippet is None and expected in codes(result), result.report


def test_dependencies_deduplicate_uses_without_defaults() -> None:
    """Dependencies deduplicate uses without defaults."""
    draft = ordinary_definition()
    draft["nodes"][1]["inputs"] = {
        "a": "${input.data} ${input.data.value} ${input.data}",
        "b": [{"ref": ["input", "data"]}],
        "c": {"ref": ["config", "opaque", "value"]},
        "d": {"ref": ["state", "counter"]},
        "e": {"ref": ["secrets", "token"]},
        "f": "${sys.trace_id}",
    }
    result = export(draft, "copy")
    assert result.report.ok
    deps = result.snippet.dependencies
    assert [item.path for item in deps] == [
        ["input", "data"],
        ["input", "data", "value"],
        ["config", "opaque", "value"],
        ["state", "counter"],
        ["secrets", "token"],
    ]
    assert deps[0].uses == [["nodes", "0", "inputs", "a"], ["nodes", "0", "inputs", "b", "0"]]
    assert deps[0].fields[0].key == "value" and deps[2].type is None and deps[4].type is None
    metadata = json.dumps([item.model_dump() for item in deps])
    assert all(text not in metadata for text in ["default", "private", "host_value", "PRIVATE_HOST_SECRET"])


def test_history_is_external_generated_is_internal() -> None:
    """History is external generated is internal."""
    draft = ordinary_definition()
    draft["kind"] = "chat"
    draft["inputs"] = []
    draft["nodes"][1]["inputs"] = {
        "history": {"ref": ["sys", "history"]},
        "text": "${sys.history_text}",
        "query": {"ref": ["input", "query"]},
        "run": "${sys.run_id} ${sys.started_at}",
    }
    assert [d.path for d in export(draft, "copy").snippet.dependencies] == [
        ["sys", "history"],
        ["sys", "history_text"],
        ["input", "query"],
    ]


@pytest.mark.parametrize(
    "ref,expected",
    [
        (["nodes", "copy", "outputs", "absent"], "REF_NOT_GUARANTEED"),
        (["input", "missing"], "REF_NOT_FOUND"),
        (["sys", "iteration_index"], "REF_LOOP_SCOPE"),
        (["input", "data", "value", "bad"], "REF_DEPTH_EXCEEDED"),
        (["input", ""], "REF_INVALID"),
    ],
)
def test_relevant_ref_rejected(ref: list[str], expected: str) -> None:
    """Relevant ref rejected."""
    draft = ordinary_definition()
    draft["nodes"][1]["inputs"] = {"x": {"ref": ref}}
    assert expected in codes(export(draft, "copy"))


def test_isolated_raw_unknown_config_and_default_presence() -> None:
    """Isolated raw unknown config and default presence."""
    draft = ordinary_definition()
    before = deepcopy(draft)
    result = export(draft, "copy")
    assert result.report.ok
    wire = _snippet_wire(result.snippet)
    assert wire["nodes"][0]["config"] == draft["nodes"][1]["config"]
    assert "default" not in wire["nodes"][0]["outputs"][0] and wire["nodes"][0]["outputs"][1]["default"] is None
    result.snippet.nodes[0].config["default"] = "changed"
    result.snippet.layout["copy"]["x"] = 99
    assert draft == before
    with pytest.raises(FrozenInstanceError):
        result.snippet = None


def test_canonical_layout_keeps_selected_positions_and_extra_fields() -> None:
    """Copy actual v2 node records, preserving relative positions and extra data."""
    draft = ordinary_definition()
    draft["ui_layout"]["copy"] = {"x": 999, "y": 999}  # Unrelated workflow metadata.
    result = export(draft, "copy", "after")
    assert result.report.ok, result.report
    assert result.snippet.layout == {
        "copy": {"x": 10, "y": 20, "extra": {"default": None}},
        "after": {"x": 320, "y": 180},
    }
    assert result.snippet.layout["after"]["x"] - result.snippet.layout["copy"]["x"] == 310
    assert result.snippet.layout["after"]["y"] - result.snippet.layout["copy"]["y"] == 160
    assert "viewport" not in result.snippet.layout and "before" not in result.snippet.layout
    result.snippet.layout["copy"]["extra"]["default"] = "changed"
    assert draft["ui_layout"]["nodes"]["copy"]["extra"]["default"] is None
    draft["ui_layout"]["nodes"]["after"]["x"] = -1
    assert result.snippet.layout["after"]["x"] == 320


def test_canonical_layout_includes_complete_expanded_loop() -> None:
    """An individually selected body member carries every owner/body position."""
    result = export(loop_definition(), "body_b")
    assert result.report.ok, result.report
    assert result.snippet.layout == {
        "loop": {"x": 100, "y": 20, "extra": {"collapsed": False}},
        "body_b": {"x": 240, "y": 140},
        "body_a": {"x": 120, "y": 100},
    }


def test_canonical_layout_node_named_nodes_uses_its_own_record() -> None:
    """A valid node key cannot confuse the v2 layout container with its record."""
    draft = ordinary_definition()
    draft["nodes"][1]["key"] = "nodes"
    draft["edges"][0]["target"] = "nodes"
    draft["edges"][1]["source"] = "nodes"
    draft["ui_layout"]["nodes"]["nodes"] = {"x": 40, "y": 60, "plugin": {"tag": "selected"}}
    result = export(draft, "nodes")
    assert result.report.ok, result.report
    assert result.snippet.layout == {"nodes": {"x": 40, "y": 60, "plugin": {"tag": "selected"}}}


@pytest.mark.parametrize("layout", [None, {}, {"viewport": {"zoom": 2}}, {"nodes": {"before": {"x": 0, "y": 0}}}])
def test_canonical_layout_without_selected_position_stays_empty(layout: dict[str, Any] | None) -> None:
    """Missing positions are left for the existing canvas default projection."""
    draft = ordinary_definition()
    if layout is None:
        draft.pop("ui_layout")
    else:
        draft["ui_layout"] = layout
    result = export(draft, "copy")
    assert result.report.ok, result.report
    assert result.snippet.layout == {}


def test_canonical_layout_keeps_extra_only_record_without_coordinates() -> None:
    """A node record's extra data survives even when no position is supplied."""
    draft = ordinary_definition()
    draft["ui_layout"]["nodes"]["copy"] = {"extra": {"default": None}}
    result = export(draft, "copy")
    assert result.report.ok, result.report
    assert result.snippet.layout == {"copy": {"extra": {"default": None}}}


@pytest.mark.parametrize("container", [None, [], "invalid", 17, False])
def test_canonical_layout_rejects_non_object_node_container(container: Any) -> None:
    """Invalid layout containers return shape diagnostics instead of exceptions."""
    draft = ordinary_definition()
    draft["ui_layout"]["nodes"] = container
    before = deepcopy(draft)
    result = export(draft, "copy")
    assert result.snippet is None and not result.report.ok
    assert [(issue.code, issue.path) for issue in result.report.issues] == [
        ("DSL_SHAPE_INVALID", ("definition", "ui_layout", "nodes"))
    ]
    assert draft == before


@pytest.mark.parametrize(
    "limits",
    [SnippetLimits(nodes=2), SnippetLimits(graph_nodes=4), SnippetLimits(graph_edges=3), SnippetLimits(json_depth=2)],
)
def test_bounded_selection_before_facts(limits: SnippetLimits) -> None:
    """Bounded selection before facts."""
    expanded, report = _snippet_selection(loop_definition(), node_keys=("body_b",), limits=limits)
    assert not expanded and not report.ok and any(issue.code == "SNIPPET_LIMIT_EXCEEDED" for issue in report.issues)


def test_child_capacity_is_checked_before_full_validation() -> None:
    """Child capacity is checked before full validation."""
    draft = ordinary_definition()
    draft["nodes"][1] = {
        "key": "copy",
        "type": "subworkflow",
        "config": {"workflow_id": "child", "version": 2, "inputs_mapping": {}},
    }
    result = export(draft, "copy", ctx=pinned_subworkflow_context(), limits=SnippetLimits(graph_nodes=3))
    assert result.snippet is None and "SNIPPET_LIMIT_EXCEEDED" in codes(result)


def test_source_adapter_dataclasses_and_deep_isolation() -> None:
    """Source adapter dataclasses and deep isolation."""
    draft = ordinary_definition()
    before = deepcopy(draft)
    scope = validation._validate_snippet_source(draft, selected_keys=("copy",), ctx=ValidationContext())
    assert scope.report.ok and scope.expanded_keys == ("copy",)
    assert scope.ref_uses[0].path == ("nodes", "before", "outputs", "value")
    assert scope.ref_uses[0].location == ("nodes", "0", "inputs", "data")
    scope.definition.nodes[1].config["default"] = "changed"
    assert draft == before
    with pytest.raises(FrozenInstanceError):
        scope.selected_keys = ()


@pytest.mark.parametrize("mutation", ["nonfinite", "cycle"])
def test_child_json_shape_is_proved(mutation: str) -> None:
    """Malformed supplied facts must reject before copying or nesting recursion."""
    draft = ordinary_definition()
    draft["nodes"][1] = {
        "key": "copy",
        "type": "subworkflow",
        "config": {"workflow_id": "child", "version": 2, "inputs_mapping": {}},
    }
    ctx = pinned_subworkflow_context()
    config = ctx.workflow_versions["child"][2].nodes[0].config
    config["bad"] = float("nan") if mutation == "nonfinite" else config
    result = export(draft, "copy", ctx=ctx)
    assert result.snippet is None and "DSL_SHAPE_INVALID" in codes(result)


def test_selected_key_length_is_proved_before_projection() -> None:
    """An overlong original key has its specific code, not a layout shape error."""
    draft = ordinary_definition()
    key = "a" * 129
    draft["nodes"][1]["key"] = key
    draft["edges"][0]["target"] = key
    draft["edges"][1]["source"] = key
    result = export(draft, key)
    assert result.snippet is None and "NODE_KEY_INVALID" in codes(result)


def test_json_blackbox_and_registered_type_proofs() -> None:
    """Formal blackbox and destination types constrain directly read references."""
    draft = ordinary_definition()
    draft["inputs"] = [{"key": "data", "type": "json"}]
    draft["nodes"][1]["inputs"] = {"x": {"ref": ["input", "data", "child"]}}
    assert "JSON_BLACKBOX_PATH" in codes(export(draft, "copy"))
    draft["nodes"][1] = {"key": "copy", "type": "http", "inputs": {"url": {"ref": ["state", "counter"]}}}
    assert "REF_TYPE_INCOMPATIBLE" in codes(export(draft, "copy"))


def test_related_topology_ambiguity_and_endpoint_rejected() -> None:
    """Mixed routing and undeclared original boundary endpoints cannot manufacture proof."""
    draft = ordinary_definition()
    draft["edges"].append({"source": "before", "target": "after", "condition": {"op": "eq", "left": 1, "right": 1}})
    assert "GRAPH_TOPOLOGY_INVALID" in codes(export(draft, "copy"))
    draft = ordinary_definition()
    draft["edges"][1]["target"] = "undeclared"
    assert "GRAPH_TOPOLOGY_INVALID" in codes(export(draft, "copy"))


def test_retained_edge_uses_are_relative_and_internal_reads_remain_internal() -> None:
    """Condition positions reindex once and own completed outputs remain legal."""
    draft = ordinary_definition()
    draft["edges"][1]["condition"] = {
        "op": "eq",
        "left": "${input.data.value}",
        "right": {"ref": ["nodes", "copy", "outputs", "absent"]},
    }
    result = export(draft, "after", "copy")
    assert result.report.ok, result.report
    assert result.snippet.dependencies[-1].uses == [["edges", "0", "condition", "left"]]
    assert [d.path for d in result.snippet.dependencies] == [
        ["nodes", "before", "outputs", "value"],
        ["input", "data", "value"],
    ]


def test_subworkflow_mapping_and_parent_child_contract_proved() -> None:
    """Only real child mappings are scanned and strict child field types are proved."""
    draft = ordinary_definition()
    draft["nodes"][1] = {
        "key": "copy",
        "type": "subworkflow",
        "config": {"workflow_id": "child", "version": 2, "inputs_mapping": {"wrong": "${input.data.value}"}},
    }
    result = export(draft, "copy", ctx=pinned_subworkflow_context())
    assert result.snippet is None and "MAPPING_EXTRA_KEY" in codes(result)


def test_missing_loop_max_and_before_first_cursor_rejected() -> None:
    """Boundary conditions obey formal do-while timing and explicit safety caps."""
    draft = loop_definition()
    config = draft["nodes"][1]["config"]
    config.pop("items")
    config["while"] = {"op": "truthy", "left": {"ref": ["sys", "iteration_index"]}}
    assert "WHILE_MAX_ITERATIONS_REQUIRED" in codes(export(draft, "body_b"))
    config["max_iterations"] = 2
    config["check_before_first"] = True
    assert "CHECK_BEFORE_FIRST_SCOPE" in codes(export(draft, "body_b"))


def test_source_basic_component_shape_and_secret_structure_rejected() -> None:
    """Source parsing rejects ambiguous components and plaintext secret declarations."""
    for mutation in ("duplicate", "secret", "extra", "invalid_id", "nonfinite"):
        draft = ordinary_definition()
        if mutation == "duplicate":
            draft["nodes"].append(deepcopy(draft["nodes"][0]))
        if mutation == "secret":
            draft["secrets"]["token"] = {"value": "private"}
        if mutation == "extra":
            draft["nodes"][2]["unknown"] = True
        if mutation == "invalid_id":
            draft["workflow_id"] = "../private"
        if mutation == "nonfinite":
            draft["nodes"][1]["inputs"] = {"x": float("inf")}
        assert "DSL_SHAPE_INVALID" in codes(export(draft, "copy"))


def test_provider_declaration_capacity_ignores_unrelated_mapping_semantics() -> None:
    """Source-only providers need output facts and still consume bounded child capacity."""
    draft = ordinary_definition()
    draft["nodes"][0] = {
        "key": "before",
        "type": "subworkflow",
        "config": {"workflow_id": "child", "version": 2, "inputs_mapping": "broken", "unknown": True},
    }
    result = export(draft, "copy", ctx=pinned_subworkflow_context(), limits=SnippetLimits(graph_nodes=3))
    assert result.snippet is None and "SNIPPET_LIMIT_EXCEEDED" in codes(result)
    result = export(draft, "copy", ctx=pinned_subworkflow_context())
    assert result.report.ok and result.snippet.dependencies[0].type == "str"


def test_shared_rule_default_calls_keep_formal_behavior() -> None:
    """Optional snippet scoping cannot alter existing formal helper defaults."""
    draft = ordinary_definition()
    draft["nodes"][1] = {
        "key": "copy",
        "type": "subworkflow",
        "config": {"workflow_id": "child", "inputs_mapping": {"x": "${input.data.value}"}},
    }
    parsed = validation.WorkflowDefinition.model_validate(draft)
    node = parsed.nodes[1]
    assert list(validation._node_ref_sites(node, 1, ValidationContext())) == []
    preliminary = list(validation._node_ref_sites(node, 1, ValidationContext(), mapping_without_child=True))
    assert preliminary[0].ref == ("input", "data", "value")
    invalid = node.model_copy(update={"config": {**node.config, "unknown": True}})
    assert validation._subworkflow_config(invalid) is None
    assert validation._subworkflow_config(invalid, source_only=True).inputs_mapping == {}
    loop = validation.WorkflowDefinition.model_validate(loop_definition())
    loop.nodes[1].config["unknown"] = True
    assert any(issue.code == "LOOP_CONFIG_INVALID" for issue in validation._check_loop_configs(loop))
    assert validation._check_loop_configs(loop, node_keys=frozenset({"before"})) == []


def test_nested_pin_closure_missing_pin_and_accumulated_edges() -> None:
    """Historical calls require explicit pin and all actually needed graph edges count."""
    draft = ordinary_definition()
    draft["nodes"][1] = {
        "key": "copy",
        "type": "subworkflow",
        "config": {"workflow_id": "child", "version": 2, "inputs_mapping": {}},
    }
    ctx = pinned_subworkflow_context()
    grand = ctx.workflow_versions["child"][2].model_copy(deep=True, update={"workflow_id": "grand", "version": 1})
    ctx.workflow_versions["grand"] = {1: grand}
    ctx.known_workflows["grand"] = validation.WorkflowMeta(workflow_id="grand", kind="task", versions=[1])
    child = ctx.workflow_versions["child"][2]
    child.nodes[0].type = "subworkflow"
    child.nodes[0].config = {"workflow_id": "grand", "version": 1, "inputs_mapping": {}}
    assert export(draft, "copy", ctx=ctx).report.ok
    assert "SNIPPET_LIMIT_EXCEEDED" in codes(export(draft, "copy", ctx=ctx, limits=SnippetLimits(graph_nodes=4)))
    child.nodes[0].config.pop("version")
    assert "SUBWORKFLOW_CONFIG_INVALID" in codes(export(draft, "copy", ctx=ctx))


def test_internal_nodes_and_nested_declarations_preserved() -> None:
    """An ordinary disconnected selection preserves nested declaration presence and hides internal dependencies."""
    draft = ordinary_definition()
    draft["nodes"][0]["outputs"] = [
        {"key": "value", "type": "object", "fields": [{"key": "absent"}, {"key": "null", "default": None}]}
    ]
    draft["nodes"][1]["inputs"] = {"x": {"ref": ["nodes", "before", "outputs", "value", "absent"]}}
    draft["nodes"].append({"key": "isolated", "type": "future_plugin"})
    result = export(draft, "isolated", "copy", "before")
    assert result.report.ok and result.snippet.dependencies == []
    fields = _snippet_wire(result.snippet)["nodes"][0]["outputs"][0]["fields"]
    assert "default" not in fields[0] and fields[1]["default"] is None
    assert result.selected_node_keys == ["before", "copy", "isolated"]
