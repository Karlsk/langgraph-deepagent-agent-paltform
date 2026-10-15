"""Offline gates: characterize the existing scope/type proof, without a second algorithm."""

import pytest

from app.workflow.dsl import ConditionOp, ConditionTree, Edge, FieldDef, FieldType, Node, WorkflowDefinition
from app.workflow.validation import (
    ValidationContext,
    WorkflowMeta,
    _RefPhase,
    _RefScope,
    _RefSite,
    _check_ref_site,
    _node_ref_sites,
)

pytestmark = pytest.mark.unit


def _definition(nodes: list[Node], edges: list[Edge]) -> WorkflowDefinition:
    return WorkflowDefinition(workflow_id="editor_probe", entry_point=nodes[0].key, nodes=nodes, edges=edges)


def test_edge_can_read_source_only_after_completion() -> None:
    """A source output is usable by its edge, but not by its own inputs."""
    definition = _definition(
        [Node(key="source", type="llm"), Node(key="sink", type="llm")], [Edge(source="source", target="sink")]
    )
    scope = _RefScope.build(definition)
    for phase, expected in ((_RefPhase.before_node, ["REF_NOT_GUARANTEED"]), (_RefPhase.after_node, [])):
        site = _RefSite(
            ("edges", "0", "condition", "left"),
            ("nodes", "source", "outputs", "response"),
            "source",
            None,
            True,
            phase,
        )
        assert [issue.code for issue in _check_ref_site(definition, scope, site)] == expected


@pytest.mark.parametrize("initial,expected", [(False, []), (True, ["CHECK_BEFORE_FIRST_SCOPE"])])
def test_loop_boundary_preserves_conservative_initial_restriction(initial: bool, expected: list[str]) -> None:
    """The existing first-check restriction also applies at the late boundary."""
    definition = _definition(
        [
            Node(key="loop", type="loop", config={"body": ["body"], "items": [], "check_before_first": initial}),
            Node(key="body", type="llm"),
        ],
        [],
    )
    scope = _RefScope.build(definition)
    site = _RefSite(
        ("nodes", "0", "config", "exit_when", "left"),
        ("nodes", "body", "outputs", "response"),
        "loop",
        None,
        True,
        _RefPhase.loop_boundary,
    )
    assert [issue.code for issue in _check_ref_site(definition, scope, site)] == expected


def test_dispatch_backedge_does_not_make_previous_round_output_available() -> None:
    """A backedge never licenses stale outputs from the preceding round."""
    definition = _definition(
        [Node(key="first", type="llm"), Node(key="last", type="llm")],
        [
            Edge(source="first", target="last"),
            Edge(source="last", target="first", condition=ConditionTree(op=ConditionOp.truthy, left=True)),
            Edge(source="last", target="END", condition=ConditionTree(op=ConditionOp.truthy, left=False)),
        ],
    )
    site = _RefSite(
        ("nodes", "0", "inputs", "user_prompt"),
        ("nodes", "last", "outputs", "response"),
        "first",
        "user_prompt",
        True,
        _RefPhase.before_node,
    )
    assert [issue.code for issue in _check_ref_site(definition, _RefScope.build(definition), site)] == [
        "REF_DOWNSTREAM"
    ]


def test_selected_child_field_drives_mapping_type_and_integer_widens_only_to_float() -> None:
    """An exact child field governs type checking, including numeric widening."""
    child = WorkflowDefinition(
        workflow_id="child",
        version=2,
        entry_point="child_node",
        nodes=[Node(key="child_node", type="llm")],
        inputs=[FieldDef(key="amount", type=FieldType.float)],
    )
    node = Node(
        key="call",
        type="subworkflow",
        config={"workflow_id": "child", "version": 2, "inputs_mapping": {"amount": {"ref": ["input", "amount"]}}},
    )
    definition = _definition([node], [])
    ctx = ValidationContext(
        known_workflows={"child": WorkflowMeta(workflow_id="child", kind="task")},
        workflow_versions={"child": {2: child}},
    )
    sites = list(_node_ref_sites(node, 0, ctx))
    assert len(sites) == 1
    site = sites[0]
    assert isinstance(site, _RefSite)
    assert site.field is not None and site.field.type == FieldType.float
    for actual, expected in ((FieldType.int, []), (FieldType.bool, ["REF_TYPE_INCOMPATIBLE"])):
        definition.inputs = [FieldDef(key="amount", type=actual)]
        assert [issue.code for issue in _check_ref_site(definition, _RefScope.build(definition), site)] == expected
