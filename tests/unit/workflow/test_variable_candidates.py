"""Consumer identity, scope, type filtering and declaration-only candidate projection."""

from importlib import import_module
from importlib.util import find_spec
from typing import Any

import pytest

from app.workflow.dsl import (
    ConditionOp,
    SecretRef,
    ConditionTree,
    Edge,
    FieldDef,
    FieldType,
    Node,
    StateVar,
    WorkflowDefinition,
)
from app.workflow.editor_contracts import VariableConsumer
from app.workflow.validation import ValidationContext, WorkflowMeta

pytestmark = pytest.mark.unit


def _build(
    definition: WorkflowDefinition,
    *,
    path: list[str] | None = None,
    owner: str = "consumer",
    phase: str = "input",
    mode: str = "ref",
    accepted: list[FieldType] | None = None,
    ctx: ValidationContext | None = None,
) -> tuple[Any, Any]:
    assert find_spec("app.workflow.variable_candidates") is not None, "consumer projection is not implemented"
    consumer = VariableConsumer.model_validate(
        {
            "node_key": owner,
            "field_path": path or ["nodes", "1", "inputs", "user_prompt"],
            "phase": phase,
            "binding_mode": mode,
        }
    )
    return import_module("app.workflow.variable_candidates").build_variable_candidates(
        definition, consumer, ctx=ctx or ValidationContext(), accepted_types=accepted
    )


def _definition() -> WorkflowDefinition:
    return WorkflowDefinition(
        workflow_id="candidate_test",
        entry_point="producer",
        nodes=[
            Node(key="producer", type="llm", inputs={"user_prompt": "offline"}),
            Node(key="consumer", type="llm", inputs={"user_prompt": "edit me"}),
            Node(key="future", type="llm", inputs={"user_prompt": "offline"}),
        ],
        edges=[Edge(source="producer", target="consumer"), Edge(source="consumer", target="future")],
        inputs=[
            FieldDef(key="text"),
            FieldDef(key="count", type=FieldType.int),
            FieldDef(key="flag", type=FieldType.bool),
            FieldDef(key="record", type=FieldType.object, fields=[FieldDef(key="name")]),
            FieldDef(key="raw", type=FieldType.json),
        ],
        state={"rows": StateVar(type=FieldType.list, default=[], reducer="add")},
        config={"endpoint": {"private": "never-a-sample"}},
        secrets={"token": SecretRef(env="SECRET_ENV")},
    )


def _entries(result: Any) -> dict[tuple[str, ...], Any]:
    candidates, report = result
    assert report.ok and candidates is not None
    return {tuple(entry.path): entry for entry in candidates.entries}


def test_whole_ref_types_and_template_stringification_are_explicit() -> None:
    """A string slot filters whole values but can interpolate numbers and objects."""
    definition = _definition()
    ref = _entries(_build(definition))
    template = _entries(_build(definition, mode="template"))
    assert ref["input", "text"].available
    for path in [("input", "count"), ("input", "flag"), ("input", "record"), ("state", "rows")]:
        assert not ref[path].available and ref[path].reason == "REF_TYPE_INCOMPATIBLE"
        assert template[path].available and template[path].reason is None
    assert ref["nodes", "producer", "outputs", "response"].available
    assert not ref["nodes", "consumer", "outputs", "response"].available
    assert not ref["nodes", "future", "outputs", "response"].available
    assert not any(path[0] == "secrets" or path[:2] == ("input", "raw") and len(path) > 2 for path in ref)
    assert "never-a-sample" not in str(ref)


def test_client_types_only_narrow_and_list_slots_cannot_be_templates() -> None:
    """Untrusted accepted_types never expands a slot or enables stringification of lists."""
    definition = _definition()
    narrowed = _entries(_build(definition, accepted=[FieldType.int]))
    assert not any(entry.available for entry in narrowed.values())
    empty = _entries(_build(definition, accepted=[]))
    assert not any(entry.available for entry in empty.values())
    candidates, report = _build(definition, path=["nodes", "1", "inputs", "messages"], mode="template")
    assert candidates is None and [i.code for i in report.issues] == ["VARIABLE_CONSUMER_INVALID"]
    assert report.issues[0].path == ("consumer", "binding_mode")


@pytest.mark.parametrize(
    "path,owner,phase",
    [
        (["nodes", "1", "config", "code"], "consumer", "input"),
        (["nodes", "1", "inputs", "user_prompt"], "producer", "input"),
        (["nodes", "9", "inputs", "user_prompt"], "consumer", "input"),
        (["nodes", "01", "inputs", "user_prompt"], "consumer", "input"),
        (["nodes", "1", "inputs", "user_prompt"], "consumer", "edge-condition"),
        (["nodes", "1", "inputs", "undeclared_port"], "consumer", "input"),
        (["nodes", "1", "inputs", "messages", "0", "role"], "consumer", "input"),
        (["nodes", "1", "inputs", "user_prompt", "ref", "0"], "consumer", "input"),
    ],
)
def test_static_paths_foreign_owners_and_ref_internals_cannot_be_consumers(
    path: list[str], owner: str, phase: str
) -> None:
    """Only actual runtime value leaves may request scoped candidates."""
    definition = _definition()
    definition.nodes[1].inputs["user_prompt"] = {"ref": ["input", "text"]}
    definition.nodes[1].inputs["messages"] = [{"role": "user", "content": "text"}]
    candidates, report = _build(definition, path=path, owner=owner, phase=phase)
    assert candidates is None and not report.ok
    assert {i.code for i in report.issues} == {"VARIABLE_CONSUMER_INVALID"}
    assert all(i.path and i.path[0] == "consumer" for i in report.issues)


def test_absent_editable_leaf_and_message_content_are_real_consumers() -> None:
    """A missing input value is editable without forging a whole placeholder document."""
    definition = _definition()
    del definition.nodes[1].inputs["user_prompt"]
    assert _entries(_build(definition))["input", "text"].available
    definition.nodes[1].inputs["messages"] = [{"role": "user", "content": "text"}]
    assert _entries(_build(definition, path=["nodes", "1", "inputs", "messages", "0", "content"]))[
        "input", "count"
    ].available


def test_edge_phase_uses_source_and_allows_source_completed_outputs() -> None:
    """An edge reads its source after completion, never another node identity."""
    definition = _definition()
    definition.edges[0].condition = ConditionTree(op=ConditionOp.truthy, left=True)
    definition = WorkflowDefinition.model_validate(definition.model_dump())
    entries = _entries(
        _build(definition, owner="producer", path=["edges", "0", "condition", "left"], phase="edge-condition")
    )
    assert entries["nodes", "producer", "outputs", "response"].available
    assert not entries["nodes", "consumer", "outputs", "response"].available
    candidates, report = _build(
        definition, owner="consumer", path=["edges", "0", "condition", "left"], phase="edge-condition"
    )
    assert candidates is None and not report.ok


def test_exact_child_field_types_and_nested_fields_drive_consumers() -> None:
    """Selected child numeric inputs allow int widening and reject bool independently of client hints."""
    definition = _definition()
    definition.nodes[1] = Node(
        key="consumer", type="subworkflow", config={"workflow_id": "child", "version": 2, "inputs_mapping": {}}
    )
    child = WorkflowDefinition(
        workflow_id="child",
        version=2,
        entry_point="body",
        nodes=[Node(key="body", type="python")],
        inputs=[
            FieldDef(key="amount", type=FieldType.float),
            FieldDef(key="record", type=FieldType.object, fields=[FieldDef(key="count", type=FieldType.int)]),
        ],
    )
    ctx = ValidationContext(
        known_workflows={"child": WorkflowMeta(workflow_id="child", kind="task")},
        workflow_versions={"child": {2: child}},
    )
    path = ["nodes", "1", "config", "inputs_mapping", "amount"]
    entries = _entries(_build(definition, path=path, ctx=ctx))
    assert entries["input", "count"].available and not entries["input", "flag"].available
    definition.nodes[1].config["inputs_mapping"] = {"record": {}}
    entries = _entries(_build(definition, path=[*path[:-1], "record", "count"], ctx=ctx))
    assert entries["input", "count"].available and not entries["input", "text"].available


@pytest.mark.parametrize(
    "initial,phase,expected",
    [
        (False, "loop-condition-late", True),
        (True, "loop-condition-initial", False),
        (True, "loop-condition-late", False),
    ],
)
def test_loop_phase_cannot_bypass_initial_body_restriction(initial: bool, phase: str, expected: bool) -> None:
    """The shared proof retains conservative Loop evaluation semantics."""
    definition = WorkflowDefinition(
        workflow_id="loop_candidate",
        entry_point="loop",
        nodes=[
            Node(
                key="loop",
                type="loop",
                config={
                    "body": ["body"],
                    "items": [],
                    "check_before_first": initial,
                    "exit_when": {"op": "truthy", "left": False},
                },
            ),
            Node(key="body", type="llm", inputs={"user_prompt": "offline"}),
        ],
    )
    entries = _entries(
        _build(definition, path=["nodes", "0", "config", "exit_when", "left"], owner="loop", phase=phase)
    )
    entry = entries["nodes", "body", "outputs", "response"]
    assert entry.available is expected
    if not expected:
        assert entry.reason == "CHECK_BEFORE_FIRST_SCOPE"
    if not initial:
        candidates, report = _build(
            definition,
            path=["nodes", "0", "config", "exit_when", "left"],
            owner="loop",
            phase="loop-condition-initial",
        )
        assert candidates is None and not report.ok


def test_revision_is_stable_content_and_declarations_point_to_normalized_dsl() -> None:
    """Candidate responses are detached, contain no samples and change identity with the document or mode."""
    definition = _definition()
    original = definition.model_dump_json()
    result, report = _build(definition)
    assert report.ok
    again, _ = _build(definition.model_copy(deep=True))
    assert result.revision == again.revision
    changed, _ = _build(definition, mode="template")
    assert result.revision != changed.revision
    entries = _entries((result, report))
    assert entries["input", "record", "name"].declaration_path == ["inputs", "3", "fields", "0"]
    assert entries["state", "rows"].declaration_path == ["state", "rows"]
    assert entries["config", "endpoint"].declaration_path == ["config", "endpoint"]
    assert entries["sys", "trace_id"].declaration_path == []
    assert entries["nodes", "producer", "meta", "finished_at"].declaration_path == ["nodes", "0"]
    result.entries[0].path.append("mutated")
    assert definition.model_dump_json() == original


def test_mutually_exclusive_siblings_and_loop_body_remain_unavailable_outside_scope() -> None:
    """Global node declarations never override branch or Loop visibility."""
    definition = _definition()
    definition.nodes[2].key = "other"
    definition.edges = [
        Edge(
            source="producer",
            target="consumer",
            condition=ConditionTree(op=ConditionOp.eq, left={"ref": ["input", "flag"]}, right=True),
        ),
        Edge(
            source="producer",
            target="other",
            condition=ConditionTree(op=ConditionOp.eq, left={"ref": ["input", "flag"]}, right=False),
        ),
    ]
    entries = _entries(_build(definition))
    assert entries["nodes", "other", "outputs", "response"].reason == "REF_SIBLING_INVISIBLE"
    definition.nodes[0] = Node(key="producer", type="loop", config={"items": [], "body": ["other"]})
    definition.edges = [Edge(source="producer", target="consumer")]
    entries = _entries(_build(definition))
    assert entries["nodes", "other", "outputs", "response"].reason == "REF_LOOP_SCOPE"


def test_candidates_do_not_reintroduce_previous_dispatch_round_values() -> None:
    """The projection uses the same round expansion proof as runtime admission."""
    definition = _definition()
    definition.edges = [
        Edge(source="producer", target="consumer"),
        Edge(source="consumer", target="producer", condition=ConditionTree(op=ConditionOp.truthy, left=True)),
        Edge(source="consumer", target="END", condition=ConditionTree(op=ConditionOp.truthy, left=False)),
    ]
    entries = _entries(_build(definition, owner="producer", path=["nodes", "0", "inputs", "user_prompt"]))
    assert entries["nodes", "consumer", "outputs", "response"].reason == "REF_DOWNSTREAM"


def test_same_named_nested_fields_locate_each_fields_container() -> None:
    """Repeated names at different object depths must still yield an actual DSL declaration locator."""
    definition = _definition()
    definition.inputs = [FieldDef(key="record", type=FieldType.object, fields=[FieldDef(key="record")])]
    entries = _entries(_build(definition))
    assert entries["input", "record", "record"].declaration_path == ["inputs", "0", "fields", "0"]


def test_revision_distinguishes_omitted_default_from_explicit_null() -> None:
    """Different default-presence semantics cannot share an authoritative projection identity."""
    definition = _definition()
    definition.inputs = [FieldDef(key="optional", required=False)]
    omitted, _ = _build(definition)
    definition.inputs = [FieldDef(key="optional", required=False, default=None)]
    explicit, _ = _build(definition)
    assert omitted.revision != explicit.revision


def test_edge_source_must_exist_as_a_real_node() -> None:
    """An invalid edge source cannot bypass visibility by impersonating a consumer."""
    definition = _definition()
    definition.edges[0] = Edge(
        source="missing", target="consumer", condition=ConditionTree(op=ConditionOp.truthy, left=True)
    )
    candidates, report = _build(
        definition, owner="missing", path=["edges", "0", "condition", "left"], phase="edge-condition"
    )
    assert candidates is None and not report.ok
    assert report.issues[0].path == ("consumer", "node_key")


def test_absent_leaf_cannot_invent_a_field_inside_a_closed_child_object() -> None:
    """A valid current mapping cannot be used to invent an unconstrained consumer beside its declared fields."""
    definition = _definition()
    definition.nodes[1] = Node(
        key="consumer",
        type="subworkflow",
        config={"workflow_id": "child", "version": 2, "inputs_mapping": {"record": {"count": 1}}},
    )
    child = WorkflowDefinition(
        workflow_id="child",
        version=2,
        entry_point="body",
        nodes=[Node(key="body", type="python")],
        inputs=[FieldDef(key="record", type=FieldType.object, fields=[FieldDef(key="count", type=FieldType.int)])],
    )
    ctx = ValidationContext(
        known_workflows={"child": WorkflowMeta(workflow_id="child", kind="task")},
        workflow_versions={"child": {2: child}},
    )
    candidates, report = _build(
        definition, path=["nodes", "1", "config", "inputs_mapping", "record", "invented"], ctx=ctx
    )
    assert candidates is None and not report.ok
    child.inputs[0] = FieldDef(key="record", type=FieldType.json)
    assert _entries(
        _build(definition, path=["nodes", "1", "config", "inputs_mapping", "record", "invented"], ctx=ctx)
    )["input", "count"].available
