"""Target scope, original reference legality, and literal binding contracts."""

from typing import Any

import pytest

from app.schemas.workflow_debug import DebugPrepareRequest
from app.workflow import validation
from app.workflow.dsl import (
    ConditionTree,
    Edge,
    FieldDef,
    FieldType,
    MemoryConfig,
    Node,
    SecretRef,
    StateVar,
    WorkflowDefinition,
)
from app.workflow.value_resolver import resolve_value
from app.workflow.var_pool import VarPool
from tests.unit.workflow.p4_fixtures import caller, leaf
from tests.unit.workflow.test_subworkflow_validation import facts
from tests.unit.workflow.p6_debug_fixtures import debug_body, debug_definition, debug_nested_json, debug_python

pytestmark = pytest.mark.unit


def analyze(definition: Any, **kwargs: Any) -> Any:
    """Analyze the selected target with caller-supplied immutable facts."""
    return validation._analyze_debug_target(
        definition,
        node_key=kwargs.pop("node_key", "emit"),
        ctx=kwargs.pop("ctx", validation.ValidationContext()),
        allow_pin=kwargs.pop("allow_pin", True),
    )


def values(target: Any, bindings: Any = (), context: Any = None) -> Any:
    """Validate bindings and explicit simulation context without executing nodes."""
    return validation._validate_debug_values(target, bindings, context or {})


def test_target_ignores_unrelated_bad_config() -> None:
    """Target ignores unrelated bad config."""
    definition = debug_definition({"ref": ["nodes", "before", "outputs", "value"]})
    definition.nodes.insert(0, debug_python("before"))
    definition.nodes[0].config = {"code": "broken"}
    definition.nodes.append(Node(key="unused", type="subworkflow", config={"workflow_id": "missing"}))
    definition.entry_point = "before"
    definition.edges = [Edge(source="before", target="emit")]
    target, report = analyze(definition)
    assert report.ok, report.issues
    assert target.requirements[0].binding_path == ("nodes", "before", "outputs", "value")


@pytest.mark.parametrize(
    ("source", "code"),
    [
        ("emit", "REF_NOT_GUARANTEED"),
        ("after", "REF_DOWNSTREAM"),
        ("sibling", "REF_SIBLING_INVISIBLE"),
        ("absent", "REF_NOT_FOUND"),
    ],
)
def test_invalid_scope_cannot_be_repaired_with_binding(source: str, code: str) -> None:
    """Invalid scope cannot be repaired with binding."""
    definition = debug_definition({"ref": ["nodes", source, "outputs", "value"]})
    definition.nodes += [debug_python("after"), debug_python("sibling")]
    definition.edges = [Edge(source="emit", target="after")]
    target, report = analyze(definition)
    assert target is None
    assert code in {issue.code for issue in report.issues}


def test_target_rejects_ambiguous_related_scope() -> None:
    """Target rejects ambiguous related scope."""
    definition = debug_definition({"ref": ["nodes", "start", "outputs", "value"]})
    definition.nodes += [debug_python(key) for key in ("start", "left", "right", "cross")]
    definition.entry_point = "start"
    definition.edges = [
        Edge(source=a, target=b)
        for a, b in [
            ("start", "left"),
            ("start", "right"),
            ("left", "cross"),
            ("right", "cross"),
            ("left", "emit"),
            ("cross", "emit"),
        ]
    ]
    target, report = analyze(definition)
    assert target is None
    assert "GRAPH_JOIN_AMBIGUOUS" in {issue.code for issue in report.issues}


def test_bindings_are_literal_and_detached() -> None:
    """Bindings are literal and detached."""
    expression = {"ref": ["input", "payload"]}
    definition = debug_definition(expression, fields=[FieldDef(key="payload", type=FieldType.json)])
    target, report = analyze(definition)
    assert report.ok
    literal = {"text": "${input.secret}", "nested": {"ref": ["secrets", "hidden"]}}
    state, report = values(target, [(("input", "payload"), literal)])
    assert report.ok, report.issues
    resolved = resolve_value(expression, VarPool(state))
    assert resolved == literal
    resolved["nested"]["ref"].append("changed")
    assert literal == {"text": "${input.secret}", "nested": {"ref": ["secrets", "hidden"]}}


@pytest.mark.parametrize(
    ("bindings", "code"),
    [
        ([(("input", "payload"), {}), (("input", "payload"), {})], "DEBUG_BINDING_CONFLICT"),
        ([(("input", "payload"), {}), (("input", "payload", "child"), 1)], "DEBUG_BINDING_CONFLICT"),
        ([(("input", "unused"), 1)], "DEBUG_BINDING_CONFLICT"),
        ([(("input", "payload"), float("nan"))], "DEBUG_INPUT_INVALID"),
        ([], "DEBUG_INPUT_MISSING"),
    ],
)
def test_binding_conflicts_and_finite_values(bindings: Any, code: str) -> None:
    """Binding conflicts and finite values."""
    target, _ = analyze(debug_definition({"ref": ["input", "payload"]}, fields=[FieldDef(key="payload", type="json")]))
    _, report = values(target, bindings)
    assert code in {issue.code for issue in report.issues}


@pytest.mark.parametrize(
    ("kind", "value", "valid"),
    [
        ("int", True, False),
        ("float", True, False),
        ("float", 2, True),
        ("int", None, False),
        ("json", None, True),
        ("list", {}, False),
        ("str", 2, False),
    ],
)
def test_strict_binding_types(kind: Any, value: Any, valid: bool) -> None:
    """Strict binding types."""
    target, _ = analyze(debug_definition({"ref": ["input", "payload"]}, fields=[FieldDef(key="payload", type=kind)]))
    _, report = values(target, [(("input", "payload"), value)])
    assert report.ok is valid


def test_required_default_does_not_supply_missing_binding() -> None:
    """Required default does not supply missing binding."""
    target, _ = analyze(debug_definition({"ref": ["input", "payload"]}, fields=[FieldDef(key="payload", default="x")]))
    _, report = values(target)
    assert not report.ok
    assert target.requirements[0].has_default is True


def test_optional_input_and_state_defaults() -> None:
    """Optional input and state defaults."""
    definition = debug_definition(
        ["${input.payload}", {"ref": ["state", "items"]}],
        fields=[FieldDef(key="payload", required=False, default="fallback"), FieldDef(key="unused")],
    )
    definition.state = {"items": StateVar(type="list", reducer="add")}
    target, report = analyze(definition)
    assert report.ok
    state, report = values(target)
    assert report.ok, report.issues
    assert state["input"] == {"payload": "fallback"}
    assert state["state__items"] == []


def test_object_child_only_and_shortest_actually_referenced_path() -> None:
    """Object child only and shortest actually referenced path."""
    field = FieldDef(key="payload", type="object", fields=[FieldDef(key="left"), FieldDef(key="right")])
    definition = debug_definition({"ref": ["input", "payload", "left"]}, fields=[field])
    target, report = analyze(definition)
    assert report.ok
    assert target.requirements[0].binding_path == ("input", "payload", "left")
    state, report = values(target, [(("input", "payload", "left"), "x")])
    assert report.ok
    assert state["input"] == {"payload": {"left": "x"}}
    definition.nodes[0].inputs["value"] = [{"ref": ["input", "payload", "left"]}, {"ref": ["input", "payload"]}]
    target, _ = analyze(definition)
    assert [r.binding_path for r in target.requirements] == [("input", "payload"), ("input", "payload")]
    _, report = values(target, [(("input", "payload"), {"left": "x"})])
    assert not report.ok
    _, report = values(target, [(("input", "payload"), {"left": "x", "right": "y", "extra": "z"})])
    assert not report.ok


@pytest.mark.parametrize(
    ("ref", "code"), [(["input", "payload", "child"], "JSON_BLACKBOX_PATH"), (["input", "payload", ""], "REF_INVALID")]
)
def test_reference_blackbox_and_shape(ref: list[str], code: str) -> None:
    """Reference blackbox and shape."""
    _, report = analyze(debug_definition({"ref": ref}, fields=[FieldDef(key="payload", type="json")]))
    assert code in {issue.code for issue in report.issues}


def test_context_body_defaults_and_guards() -> None:
    """Context body defaults and guards."""
    target, report = analyze(debug_body("${sys.iteration_index} ${sys.iteration_item}"))
    assert report.ok
    assert target.loop_context.item_required is True
    _, report = values(target)
    assert not report.ok
    state, report = values(target, context={"iteration_item": None})
    assert report.ok
    assert state["sys"] == {"iteration_index": 0, "iteration_item": None}
    _, report = values(target, context={"iteration_index": True, "iteration_item": 1})
    assert not report.ok
    target, _ = analyze(debug_body("literal"))
    _, report = values(target, context={"iteration_item": 1})
    assert not report.ok
    state, report = values(target, context={"iteration_index": 4})
    assert report.ok and state["sys"]["iteration_index"] == 4


def test_body_outside_and_while_item_are_rejected() -> None:
    """Body outside and while item are rejected."""
    definition = debug_body("value")
    definition.nodes.append(debug_python("outside", {"ref": ["nodes", "emit", "outputs", "value"]}))
    definition.edges = [Edge(source="repeat", target="outside")]
    _, report = analyze(definition, node_key="outside")
    assert "REF_LOOP_SCOPE" in {issue.code for issue in report.issues}
    target, _ = analyze(debug_body("${sys.iteration_index}", mode="while"))
    _, report = values(target, context={"iteration_item": 1})
    assert not report.ok
    target, _ = analyze(debug_definition())
    _, report = values(target, context={"iteration_index": 0})
    assert not report.ok


def test_chat_history_applies_memory_policy_without_query_or_session() -> None:
    """Chat history applies memory policy without query or session."""
    definition = debug_definition("${sys.history_text}")
    definition.kind = "chat"
    definition.features.memory = MemoryConfig(enabled=True, strategy="window", window=1)
    definition = type(definition).model_validate(definition.model_dump())
    target, report = analyze(definition)
    assert report.ok
    history = [{"role": "user", "content": "first"}, {"role": "assistant", "content": "界\nlast"}]
    state, report = values(target, context={"history": history})
    assert report.ok
    assert state["sys"] == {"history": history[-1:], "history_text": 'assistant: "\\u754c\\nlast"'}
    definition.features.memory.enabled = False
    target, _ = analyze(definition)
    state, report = values(target, context={"history": history})
    assert report.ok and state["sys"]["history"] == []


def test_extra_history_and_server_owned_bindings_are_rejected() -> None:
    """Extra history and server owned bindings are rejected."""
    target, _ = analyze(debug_definition())
    _, report = values(target, context={"history": []})
    assert not report.ok
    definition = debug_definition("${config.value} ${sys.run_id} ${secrets.token}")
    definition.config = {"value": "literal"}
    definition.secrets = {"token": SecretRef(env="DEBUG_TOKEN")}
    definition = type(definition).model_validate(definition.model_dump())
    target, report = analyze(definition)
    assert report.ok
    assert [r.source for r in target.requirements] == ["definition", "generated", "host"]
    for path in [("config", "value"), ("sys", "run_id"), ("secrets", "token")]:
        _, report = values(target, [(path, "override")])
        assert "DEBUG_BINDING_CONFLICT" in {issue.code for issue in report.issues}


@pytest.mark.parametrize("kind", ["loop", "unknown", "neo4j", "assign"])
def test_unsupported_node_types(kind: str) -> None:
    """Unsupported node types."""
    definition = debug_definition()
    definition.nodes[0].type = kind
    _, report = analyze(definition)
    assert report.issues[0].code == "DEBUG_NODE_UNSUPPORTED"


def test_disconnected_bad_topology_does_not_block_target() -> None:
    """Disconnected bad topology does not block target."""
    definition = debug_definition()
    definition.nodes.append(Node(key="bad_loop", type="loop", config={"body": []}))
    definition.edges.append(Edge(source="bad_loop", target="missing"))
    target, report = analyze(definition)
    assert target is not None and report.ok


def test_repeated_reference_uses_preserve_order_and_escaped_templates() -> None:
    """Repeated reference uses preserve order and escaped templates."""
    definition = debug_definition(
        ["${input.payload}", {"ref": ["input", "payload"]}, "$${input.missing}"], fields=[FieldDef(key="payload")]
    )
    target, report = analyze(definition)
    assert report.ok
    assert len(target.requirements) == 1
    assert target.requirements[0].uses == (
        ("definition", "nodes", "0", "inputs", "value", "0"),
        ("definition", "nodes", "0", "inputs", "value", "1"),
    )
    state, report = values(target, [(("input", "payload"), "${x}")])
    assert report.ok
    assert resolve_value(target.node.inputs["value"], VarPool(state)) == ["${x}", "${x}", "${input.missing}"]


def test_optional_parent_default_supplies_actually_referenced_child() -> None:
    """Optional parent default supplies actually referenced child."""
    field = FieldDef(
        key="payload",
        type="object",
        required=False,
        default={"left": "default"},
        fields=[FieldDef(key="left"), FieldDef(key="unrelated", required=False)],
    )
    target, _ = analyze(debug_definition({"ref": ["input", "payload", "left"]}, fields=[field]))
    assert target.requirements[0].has_default is True
    assert target.requirements[0].default == "default"
    state, report = values(target)
    assert report.ok, report.issues
    assert state["input"] == {"payload": {"left": "default"}}


def test_nonfinite_default_is_preparation_error() -> None:
    """Nonfinite default is preparation error."""
    _, report = analyze(
        debug_definition(
            {"ref": ["input", "payload"]},
            fields=[FieldDef(key="payload", type="json", required=False, default=float("nan"))],
        )
    )
    assert not report.ok
    assert "DEBUG_INPUT_INVALID" in {issue.code for issue in report.issues}


def test_subworkflow_source_only_syncs_output_without_validating_unrun_mapping() -> None:
    """Subworkflow source only syncs output without validating unrun mapping."""
    child = leaf()
    definition = debug_definition({"ref": ["nodes", "source", "outputs", "value"]})
    source = caller(pin=None).nodes[0]
    source.key = "source"
    source.config["inputs_mapping"] = {"unused": "wrong"}
    definition.nodes.insert(0, source)
    definition.entry_point = "source"
    definition.edges = [Edge(source="source", target="emit")]
    target, report = analyze(definition, ctx=facts(child))
    assert report.ok, report.issues
    assert target.definition.nodes[0].config["version"] == 1
    assert target.requirements[0].type == "str"
    assert source.config["version"] is None
    _, report = analyze(definition, ctx=facts(child), allow_pin=False)
    assert "SUBWORKFLOW_CONFIG_INVALID" in {issue.code for issue in report.issues}


def test_selected_subworkflow_checks_full_child_and_mapping_types() -> None:
    """Selected subworkflow checks full child and mapping types."""
    child = leaf()
    child.inputs = [FieldDef(key="payload", type="list")]
    definition = caller()
    definition.inputs = [FieldDef(key="payload", type="str")]
    definition.nodes[0].config["inputs_mapping"] = {"payload": {"ref": ["input", "payload"]}}
    _, report = analyze(definition, node_key="call_child", ctx=facts(child))
    assert "REF_TYPE_INCOMPATIBLE" in {issue.code for issue in report.issues}
    definition.inputs[0].type = FieldType.list
    target, report = analyze(definition, node_key="call_child", ctx=facts(child))
    assert report.ok, report.issues
    assert target.requirements[0].uses == (("definition", "nodes", "0", "config", "inputs_mapping", "payload"),)
    child.nodes[0].config["code"] = "broken"
    _, report = analyze(definition, node_key="call_child", ctx=facts(child))
    assert "PYTHON_MAIN_MISSING" in {issue.code for issue in report.issues}


@pytest.mark.parametrize(
    "payload",
    [
        {"history": [{"role": "system", "content": "secret"}]},
        {"history": [{"role": "user", "content": 1}]},
        {"history": None},
        {"session_id": "fake"},
    ],
)
def test_pure_context_guard_matches_http_boundary(payload: dict[str, Any]) -> None:
    """Pure context guard matches http boundary."""
    definition = debug_definition("${sys.history}")
    definition.kind = "chat"
    target, _ = analyze(definition)
    _, report = values(target, context=payload)
    assert not report.ok
    assert "secret" not in report.model_dump_json()


def test_optional_missing_ref_is_not_silently_null() -> None:
    """Optional missing ref is not silently null."""
    target, _ = analyze(
        debug_definition({"ref": ["input", "payload"]}, fields=[FieldDef(key="payload", type="json", required=False)])
    )
    _, report = values(target)
    assert not report.ok
    state, report = values(target, [(("input", "payload"), None)])
    assert report.ok and state["input"]["payload"] is None


def test_actual_reference_to_missing_optional_object_child_is_rejected() -> None:
    """Actual reference to missing optional object child is rejected."""
    field = FieldDef(key="payload", type="object", fields=[FieldDef(key="child", required=False)])
    target, _ = analyze(
        debug_definition([{"ref": ["input", "payload"]}, {"ref": ["input", "payload", "child"]}], fields=[field])
    )
    _, report = values(target, [(("input", "payload"), {})])
    assert "DEBUG_INPUT_MISSING" in {issue.code for issue in report.issues}


def test_output_ambiguous_provider_is_not_binding_permission() -> None:
    """Output ambiguous provider is not binding permission."""
    definition = debug_definition({"ref": ["output", "value"]})
    definition.outputs = [FieldDef(key="value", type="json")]
    definition.nodes.append(debug_python("other"))
    _, report = analyze(definition)
    assert "OUTPUT_KEY_UNPROJECTED" in {issue.code for issue in report.issues}


def test_while_item_expression_is_illegal_before_values() -> None:
    """While item expression is illegal before values."""
    _, report = analyze(debug_body({"ref": ["sys", "iteration_item"]}, mode="while"))
    assert "REF_LOOP_SCOPE" in {issue.code for issue in report.issues}


def test_required_input_default_null_is_explicit_in_description() -> None:
    """Required input default null is explicit in description."""
    target, report = analyze(
        debug_definition({"ref": ["input", "payload"]}, fields=[FieldDef(key="payload", type="json", default=None)])
    )
    assert report.ok
    assert target.requirements[0].has_default is True and target.requirements[0].default is None
    _, report = values(target)
    assert not report.ok


def test_source_only_subworkflow_does_not_require_execution_mapping() -> None:
    """Source only subworkflow does not require execution mapping."""
    definition = debug_definition({"ref": ["nodes", "source", "outputs", "value"]})
    source = Node(
        key="source", type="subworkflow", config={"workflow_id": "child", "version": 1, "timeout": "unfinished"}
    )
    definition.nodes.insert(0, source)
    definition.entry_point = "source"
    definition.edges = [Edge(source="source", target="emit")]
    target, report = analyze(definition, ctx=facts(leaf()))
    assert report.ok, report.issues
    assert target.requirements[0].type == "str"
    assert target.definition.nodes[0].config == source.config


def test_unneeded_connected_topology_does_not_block_input_only_node() -> None:
    """Unneeded connected topology does not block input only node."""
    definition = debug_definition({"ref": ["input", "payload"]}, fields=[FieldDef(key="payload")])
    definition.nodes.append(debug_python("after"))
    definition.edges = [Edge(source="emit", target="after"), Edge(source="after", target="unknown")]
    target, report = analyze(definition)
    assert target is not None and report.ok, report.issues


def test_binding_path_is_a_segment_tuple_and_deep_values_do_not_crash() -> None:
    """Binding path is a segment tuple and deep values do not crash."""
    target, _ = analyze(debug_definition({"ref": ["input", "payload"]}, fields=[FieldDef(key="payload", type="json")]))
    _, report = values(target, [(("input", "", "payload"), "x")])
    assert not report.ok
    cyclic: list[Any] = []
    cyclic.append(cyclic)
    _, report = values(target, [(("input", "payload"), cyclic)])
    assert "DEBUG_INPUT_INVALID" in {issue.code for issue in report.issues}


def test_nested_default_must_remain_finite_after_normalization() -> None:
    """Nested default must remain finite after normalization."""
    field = FieldDef(
        key="payload", type="object", fields=[FieldDef(key="child", type="json", required=False, default=float("nan"))]
    )
    target, report = analyze(debug_definition({"ref": ["input", "payload"]}, fields=[field]))
    if target is None:
        assert "DEBUG_INPUT_INVALID" in {issue.code for issue in report.issues}
        return
    _, report = values(target, [(("input", "payload"), {})])
    assert "DEBUG_INPUT_INVALID" in {issue.code for issue in report.issues}


def test_needed_reference_scope_with_missing_entry_has_original_code() -> None:
    """Needed reference scope with missing entry has original code."""
    definition = debug_definition({"ref": ["nodes", "before", "outputs", "value"]})
    definition.nodes.insert(0, debug_python("before"))
    definition.entry_point = "missing"
    definition.edges = [Edge(source="before", target="emit")]
    _, report = analyze(definition)
    assert "ENTRY_MISSING" in {issue.code for issue in report.issues}


def test_open_namespace_keys_do_not_become_field_declarations() -> None:
    """Open namespace keys do not become field declarations."""
    definition = debug_definition("${config.api-key} ${secrets.api-key}")
    definition.config = {"api-key": "example"}
    definition.secrets = {"api-key": SecretRef(env="API_KEY")}
    target, report = analyze(definition)
    assert report.ok, report.issues
    assert [item.type for item in target.requirements] == ["json", "json"]
    state, report = values(target)
    assert report.ok and state["config"] == {"api-key": "example"}
    assert "secrets" not in state


@pytest.mark.parametrize("second_provider", [False, True])
def test_output_source_discovery_uses_pinned_terminal_contract(second_provider: bool) -> None:
    """Stale terminal outputs neither hide the sole provider nor a duplicate one."""
    definition = debug_definition({"ref": ["output", "value"]})
    definition.outputs = [FieldDef(key="value")]
    definition.nodes[0].outputs = [FieldDef(key="result", type="json")]
    definition.nodes[0].config["code"] = 'def main(value):\n    return {"result": value}'
    definition.nodes.insert(
        0, Node(key="source", type="subworkflow", config={"workflow_id": "child", "version": 1}, outputs=[])
    )
    definition.entry_point = "source"
    definition.edges = [Edge(source="source", target="emit"), Edge(source="source", target="END")]
    if second_provider:
        definition.nodes.append(debug_python("other"))
        definition.edges.append(Edge(source="source", target="other"))
    # Nonterminal unrun child has no bearing on output projection discovery.
    definition.nodes += [Node(key="unrelated", type="subworkflow", config={}), debug_python("unused_end")]
    definition.nodes[-1].outputs = []
    definition.edges.append(Edge(source="unrelated", target="unused_end"))
    target, report = analyze(definition, ctx=facts(leaf()))
    if second_provider:
        assert target is None and "OUTPUT_KEY_UNPROJECTED" in {issue.code for issue in report.issues}
    else:
        assert report.ok and target is not None, report.issues
        assert target.definition.nodes[0].outputs[0].key == "value"
        assert definition.nodes[0].outputs == []


@pytest.mark.parametrize("back_to_target", [False, True])
def test_dangling_successor_only_blocks_when_it_can_reenter_proof(back_to_target: bool) -> None:
    """A malformed future edge cannot invalidate a proven predecessor unless it reenters."""
    definition = debug_definition({"ref": ["nodes", "before", "outputs", "value"]})
    definition.nodes.insert(0, debug_python("before"))
    definition.nodes.append(debug_python("after"))
    definition.entry_point = "before"
    definition.edges = [
        Edge(source="before", target="emit"),
        Edge(source="emit", target="after"),
        Edge(source="after", target="missing"),
    ]
    if back_to_target:
        definition.edges.append(Edge(source="missing", target="emit"))
    target, report = analyze(definition)
    if back_to_target:
        assert target is None
        assert any(
            issue.code == "GRAPH_TOPOLOGY_INVALID" and issue.path == ("definition", "edges", "2", "target")
            for issue in report.issues
        )
    else:
        assert target is not None and report.ok, report.issues
        assert len(target.definition.edges) == 3


def test_selected_node_key_reuses_original_structure_rule() -> None:
    """Typed draft validation still rejects the selected node's invalid DSL key."""
    definition = debug_definition()
    definition.nodes[0].key = "Bad-Key"
    definition.entry_point = "Bad-Key"
    definition = WorkflowDefinition.model_validate(definition.model_dump(mode="json"))
    target, report = analyze(definition, node_key="Bad-Key")
    assert target is None
    assert [(issue.code, issue.path) for issue in report.issues] == [
        ("NODE_KEY_INVALID", ("definition", "nodes", "0", "key"))
    ]


@pytest.mark.parametrize("location", ["input", "state", "config"])
def test_deep_finite_defaults_return_safe_preflight_issue(location: str) -> None:
    """All draft copy channels fail safely before recursively copying deep finite JSON."""
    definition = debug_definition({"ref": [location, "payload"]})
    deep = debug_nested_json(600)
    if location == "input":
        definition.inputs = [FieldDef(key="payload", type="json", required=False, default=deep)]
        expected = ("definition", "inputs", "0", "default")
    elif location == "state":
        definition.state = {"payload": StateVar(type="json", default=deep)}
        expected = ("definition", "state", "payload", "default")
    else:
        definition.config = {"payload": deep}
        expected = ("definition", "config", "payload")
    target, report = analyze(definition)
    assert target is None
    assert any(issue.code == "DEBUG_INPUT_INVALID" and issue.path == expected for issue in report.issues)
    assert all("leaf" not in issue.message for issue in report.issues)


def test_deep_finite_binding_does_not_escape_copy_boundary() -> None:
    """Private callers receive a report rather than deepcopy/VarPool recursion errors."""
    target, _ = analyze(debug_definition({"ref": ["input", "payload"]}, fields=[FieldDef(key="payload", type="json")]))
    _, report = values(target, [(("input", "payload"), debug_nested_json(600))])
    assert any(
        issue.code == "DEBUG_INPUT_INVALID" and issue.path == ("bindings", "0", "value") for issue in report.issues
    )


def test_representable_nested_default_can_be_copied_and_read() -> None:
    """Finite JSON accepted by the serializer remains detached through actual VarPool reads."""
    definition = debug_definition(
        {"ref": ["input", "payload"]},
        fields=[FieldDef(key="payload", type="json", required=False, default=debug_nested_json(100))],
    )
    request = DebugPrepareRequest.model_validate_json(DebugPrepareRequest(definition=definition).model_dump_json())
    target, report = analyze(request.definition)
    assert report.ok and target is not None
    state, report = values(target)
    assert report.ok
    copied = VarPool(state).get(("input", "payload"))
    for _ in range(100):
        copied = copied[0]
    assert copied == "leaf"


@pytest.mark.parametrize(
    ("conditional", "bypass", "valid"), [(False, False, True), (True, False, False), (False, True, False)]
)
def test_original_alternative_exits_cannot_invent_a_required_join(
    conditional: bool, bypass: bool, valid: bool
) -> None:
    """Keep alternative and escaping-arm facts when proving a required join."""
    definition = debug_definition({"ref": ["nodes", "right", "outputs", "value"]})
    definition.nodes += [debug_python(key) for key in ("start", "left", "right", "after", "exit")]
    definition.entry_point = "start"
    condition = ConditionTree(op="truthy", left=True) if conditional else None
    definition.edges = [
        Edge(source="start", target="left", condition=condition),
        Edge(source="start", target="right", condition=condition),
        Edge(source="left", target="emit"),
        Edge(source="right", target="emit"),
        Edge(source="emit", target="after"),
        Edge(source="after", target="missing"),
    ]
    if bypass:
        definition.edges[3].condition = ConditionTree(op="truthy", left=True)
        definition.edges.append(Edge(source="right", target="exit", condition=ConditionTree(op="truthy", left=True)))
    target, report = analyze(definition)
    if valid:
        assert target is not None and report.ok, report.issues
    else:
        assert target is None
        assert "REF_NOT_GUARANTEED" in {issue.code for issue in report.issues}


def test_irrelevant_successor_cycle_does_not_erase_predecessor_proof() -> None:
    """A future malformed cycle cannot turn a proven prior value into a missing guarantee."""
    definition = debug_definition({"ref": ["nodes", "before", "outputs", "value"]})
    definition.nodes += [debug_python("before"), debug_python("after")]
    definition.entry_point = "before"
    definition.edges = [
        Edge(source="before", target="emit"),
        Edge(source="emit", target="after"),
        Edge(source="after", target="after"),
    ]
    target, report = analyze(definition)
    assert target is not None and report.ok, report.issues


def test_ownership_ambiguity_remains_part_of_required_scope() -> None:
    """Both original owners of the selected body member must participate in proof."""
    definition = debug_body({"ref": ["sys", "iteration_index"]})
    definition.nodes.append(Node(key="other", type="loop", config={"items": [], "body": ["emit"]}))
    target, report = analyze(definition)
    assert target is None
    assert "LOOP_NESTED_CROSS" in {issue.code for issue in report.issues}


def test_unknown_original_predecessor_cannot_establish_guarantee() -> None:
    """A relevant undeclared source reports its original edge index."""
    definition = debug_definition({"ref": ["nodes", "before", "outputs", "value"]})
    definition.nodes.append(debug_python("before"))
    definition.entry_point = "before"
    definition.edges = [Edge(source="before", target="emit"), Edge(source="missing", target="emit")]
    target, report = analyze(definition)
    assert target is None
    assert any(
        issue.code == "GRAPH_TOPOLOGY_INVALID" and issue.path == ("definition", "edges", "1", "source")
        for issue in report.issues
    )


@pytest.mark.parametrize("source_only", [False, True])
def test_selected_child_default_copy_is_also_preflighted(source_only: bool) -> None:
    """Pinned snapshot defaults cannot crash either declaration or real-child preparation."""
    child = leaf()
    child.outputs[0].default = debug_nested_json(600)
    if source_only:
        definition = debug_definition({"ref": ["nodes", "source", "outputs", "value"]})
        definition.nodes.insert(
            0, Node(key="source", type="subworkflow", config={"workflow_id": "child", "version": 1})
        )
        definition.entry_point = "source"
        definition.edges = [Edge(source="source", target="emit")]
        key = "emit"
    else:
        definition = caller()
        key = "call_child"
    target, report = analyze(definition, ctx=facts(child), node_key=key)
    assert target is None
    assert any(
        issue.code == "DEBUG_INPUT_INVALID"
        and issue.path is not None
        and issue.path[:3] == ("definition", "nodes", "0")
        for issue in report.issues
    )


def test_deep_context_item_is_rejected_before_overlay_copy() -> None:
    """Context item has the same serializer and copy preflight as bindings."""
    target, report = analyze(debug_body({"ref": ["sys", "iteration_item"]}))
    assert report.ok
    _, report = values(target, context={"iteration_item": debug_nested_json(600)})
    assert any(
        issue.code == "DEBUG_INPUT_INVALID" and issue.path == ("context", "iteration_item") for issue in report.issues
    )


@pytest.mark.parametrize(
    ("selected", "source", "code"),
    [
        ("emit", "before", None),
        ("before", "emit", "REF_DOWNSTREAM"),
        ("finish", "before", "CYCLE_MEMBER_INVISIBLE"),
        ("finish", "emit", None),
    ],
)
def test_scoped_cycle_keeps_round_entry_and_exit_visibility(selected: str, source: str, code: str | None) -> None:
    """Scoping retains all original SCC members, backedges and conditional exits."""
    definition = debug_definition()
    definition.nodes = [debug_python(key) for key in ("before", "emit", "finish", "after")]
    next(node for node in definition.nodes if node.key == selected).inputs["value"] = {
        "ref": ["nodes", source, "outputs", "value"]
    }
    definition.entry_point = "before"
    definition.edges = [
        Edge(source="before", target="emit"),
        Edge(source="emit", target="before", condition=ConditionTree(op="truthy", left=True)),
        Edge(source="emit", target="finish", condition=ConditionTree(op="truthy", left=True)),
        Edge(source="finish", target="after"),
        Edge(source="after", target="missing"),
    ]
    target, report = analyze(definition, node_key=selected)
    if code is None:
        assert report.ok and target is not None, report.issues
    else:
        assert target is None and code in {issue.code for issue in report.issues}


def test_nested_actual_child_default_is_preflighted_but_source_only_internals_are_not() -> None:
    """Only actual selected calls need complete descendant copy capability."""
    child = caller("child", child_id="grandchild")
    grandchild = leaf("grandchild")
    grandchild.inputs = [FieldDef(key="payload", type="json", required=False, default=debug_nested_json(600))]
    definition = caller()
    target, report = analyze(definition, ctx=facts(child, grandchild), node_key="call_child")
    assert target is None and any(issue.code == "DEBUG_INPUT_INVALID" for issue in report.issues)
    definition.nodes.append(debug_python("emit", {"ref": ["nodes", "call_child", "outputs", "value"]}))
    definition.edges = [Edge(source="call_child", target="emit")]
    target, report = analyze(definition, ctx=facts(child, grandchild))
    assert target is not None and report.ok, report.issues
