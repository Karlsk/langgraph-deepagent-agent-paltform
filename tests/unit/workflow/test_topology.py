"""Fix-01 shared topology: pure save/build facts, independent of declaration order."""

from __future__ import annotations

import pytest

from app.workflow.catalog import build_catalog
from app.workflow.dsl import ConditionTree, Edge, FieldDef, Node, WorkflowDefinition
from app.workflow.graph_builder import GraphBuilder, _output_projection
from app.workflow.models import WorkflowValidationError
from app.workflow.topology import analyze_topology
from app.workflow.validation import ValidationContext, check_contracts, check_structure, validate_definition
from tests.unit.workflow.test_graph_builder import make_definition, make_node

pytestmark = pytest.mark.unit


def edge(source: str, target: str, conditional: bool = False) -> Edge:
    """Edge."""
    return Edge(source=source, target=target, condition=ConditionTree(op="truthy", left=True) if conditional else None)


def loop(body: list[str], *, key: str = "batch", parallel: bool = False) -> Node:
    """Loop."""
    return Node(key=key, type="loop", config={"items": [1], "body": body, "parallel": parallel})


def body_definition(members: list[str], edges: list[Edge]) -> WorkflowDefinition:
    """Body definition."""
    return make_definition(
        entry_point="batch", nodes=[loop(members), *(make_node(key) for key in members)], edges=edges
    )


def assert_issue(defn: WorkflowDefinition, code: str, path: tuple[str, ...], node_key: str) -> None:
    """Assert issue."""
    issues = check_structure(defn, ValidationContext())
    issue = next((item for item in issues if item.code == code and item.path == path), None)
    assert issue is not None, [(item.code, item.path) for item in issues]
    assert node_key in issue.message
    payload = validate_definition(defn, ValidationContext()).to_http_422()
    assert {"field": "/".join(path), "code": code, "message": issue.message} in payload


def test_multimember_body_requires_explicit_edges() -> None:
    """Multimember body requires explicit edges."""
    assert_issue(body_definition(["a", "b"], []), "LOOP_BODY_INVALID", ("nodes", "0", "config", "body"), "batch")


@pytest.mark.parametrize(
    "source,target,segment,key", [("ghost", "a", "source", "ghost"), ("a", "ghost", "target", "a")]
)
def test_unknown_edge_endpoints_are_structured(source: str, target: str, segment: str, key: str) -> None:
    """Unknown edge endpoints are structured."""
    assert_issue(make_definition(edges=[edge(source, target)]), "GRAPH_TOPOLOGY_INVALID", ("edges", "0", segment), key)


def test_mixed_edge_kinds_rejected_before_factory() -> None:
    """Mixed edge kinds rejected before factory."""
    defn = make_definition(nodes=[make_node("a"), make_node("b")], edges=[edge("a", "b"), edge("a", "END", True)])
    assert_issue(defn, "GRAPH_TOPOLOGY_INVALID", ("edges", "1"), "a")


@pytest.mark.parametrize("outer,inner", [(False, False), (False, True), (True, False), (True, True)])
def test_all_direct_loop_nesting_is_forbidden(outer: bool, inner: bool) -> None:
    """All direct loop nesting is forbidden."""
    defn = make_definition(
        entry_point="batch",
        nodes=[loop(["inner"], parallel=outer), loop(["a"], key="inner", parallel=inner), make_node("a")],
        edges=[],
    )
    assert_issue(defn, "LOOP_NESTING_FORBIDDEN", ("nodes", "0", "config", "body"), "batch")


@pytest.mark.parametrize(
    "edges",
    [
        [],
        [edge("a", "b"), edge("b", "a")],
        [edge("a", "c"), edge("b", "c")],
        [edge("a", "b", True), edge("a", "c", True)],
    ],
)
def test_body_requires_single_entry_terminal_and_acyclic_connected_graph(edges: list[Edge]) -> None:
    """Body requires single entry terminal and acyclic connected graph."""
    assert_issue(
        body_definition(["a", "b", "c"], edges), "LOOP_BODY_INVALID", ("nodes", "0", "config", "body"), "batch"
    )


def test_plain_body_fanout_has_specific_code() -> None:
    """Plain body fanout has specific code."""
    defn = body_definition(["a", "b", "c", "d"], [edge("a", "b"), edge("a", "c"), edge("b", "d"), edge("c", "d")])
    assert_issue(defn, "LOOP_BODY_FANOUT", ("edges", "1"), "a")


@pytest.mark.parametrize(
    "source,target,code",
    [("a", "END", "LOOP_BODY_INVALID"), ("a", "batch", "LOOP_EDGE_BACK_TO_LOOP"), ("batch", "a", "LOOP_BODY_INVALID")],
)
def test_body_boundary_bypass_is_rejected(source: str, target: str, code: str) -> None:
    """Body boundary bypass is rejected."""
    assert_issue(body_definition(["a"], [edge(source, target)]), code, ("edges", "0"), source)


def test_body_entry_cannot_be_workflow_entry() -> None:
    """Body entry cannot be workflow entry."""
    defn = body_definition(["a"], [])
    defn.entry_point = "a"
    assert_issue(defn, "LOOP_BODY_INVALID", ("entry_point",), "a")


def test_loop_body_never_projects_workflow_outputs() -> None:
    """Loop body never projects workflow outputs."""
    defn = body_definition(["a"], [])
    defn.outputs = [FieldDef(key="value")]
    assert [i.code for i in check_contracts(defn, ValidationContext())] == ["OUTPUT_BINDING_INVALID"]
    assert _output_projection(defn) == {}
    defn.outputs = [FieldDef(key="collected", type="list")]
    assert [i.code for i in check_contracts(defn, ValidationContext())] == ["OUTPUT_BINDING_INVALID"]
    assert _output_projection(defn) == {}
    assert build_catalog(defn).nodes["a"].loop_key == "batch"


def test_invalid_topology_fails_before_unknown_plugin_instantiation() -> None:
    """Invalid topology fails before unknown plugin instantiation."""
    defn = make_definition(
        entry_point="batch", nodes=[loop(["a", "b"]), Node(key="a", type="missing_plugin"), make_node("b")], edges=[]
    )
    with pytest.raises(WorkflowValidationError, match="NODE_TYPE_UNKNOWN"):
        GraphBuilder().build_graph(defn)


def test_body_order_is_edges_not_member_or_node_order() -> None:
    """Body order is edges not member or node order."""
    edges = [
        edge("choose", "right", True),
        edge("choose", "left", True),
        edge("left", "finish"),
        edge("right", "finish"),
    ]
    defn = body_definition(["finish", "right", "choose", "left"], edges)
    analysis = analyze_topology(defn)
    assert analysis.issues == ()
    body = analysis.bodies["batch"]
    assert (body.entry, body.terminal, body.longest_path) == ("choose", "finish", 3)
    assert [item.index for item in body.edges] == [0, 1, 2, 3]
    assert analysis.guaranteed_before["finish"] == frozenset({"choose"})
    assert "batch" not in analysis.guaranteed_before["choose"]
    defn.nodes.reverse()
    defn.nodes[-1].config["body"].reverse()
    shuffled = analyze_topology(defn)
    assert shuffled.bodies == analysis.bodies
    assert shuffled.guaranteed_before == analysis.guaranteed_before
    with pytest.raises(TypeError):
        analysis.body_owner["choose"] = "other"  # type: ignore[index]
    defn.edges[0].target = "left"
    assert body.edges[0].target == "right"


def test_subworkflow_body_member_is_not_expanded_or_instantiated() -> None:
    """Subworkflow body member is not expanded or instantiated."""
    defn = body_definition(["a"], [])
    defn.nodes[1] = Node(key="a", type="subworkflow", config={"workflow_id": "not_loaded"})
    facts = analyze_topology(defn)
    assert facts.issues == ()
    assert facts.bodies["batch"].members == frozenset({"a"})


def test_exclusive_merge_intersects_and_parallel_join_unions_guarantees() -> None:
    """Exclusive merge intersects and parallel join unions guarantees."""
    edges = [edge("a", "left", True), edge("a", "right", True), edge("left", "finish"), edge("right", "finish")]
    defn = make_definition(nodes=[make_node(key) for key in ["a", "left", "right", "finish"]], edges=edges)
    facts = analyze_topology(defn)
    assert facts.guaranteed_before["finish"] == frozenset({"a"})
    assert facts.joins == ()
    defn.edges[:2] = [edge("a", "left"), edge("a", "right")]
    facts = analyze_topology(defn)
    assert facts.guaranteed_before["finish"] == frozenset({"a", "left", "right"})
    assert len(facts.joins) == 1
    region = facts.joins[0]
    assert (region.source, region.join) == ("a", "finish")
    assert [branch.members for branch in region.branches] == [frozenset({"left"}), frozenset({"right"})]
    assert [[item.index for item in branch.completion_edges] for branch in region.branches] == [[2], [3]]


def test_unequal_fanout_with_inner_condition_produces_one_arm_boundary() -> None:
    """Unequal fanout with inner condition produces one arm boundary."""
    keys = ["a", "choose", "short", "long", "longer", "left_done", "right", "join"]
    edges = [
        edge("a", "choose"),
        edge("a", "right"),
        edge("choose", "short", True),
        edge("choose", "long", True),
        edge("long", "longer"),
        edge("short", "left_done"),
        edge("longer", "left_done"),
        edge("left_done", "join"),
        edge("right", "join"),
    ]
    facts = analyze_topology(make_definition(nodes=[make_node(key) for key in keys], edges=edges))
    assert facts.issues == ()
    assert facts.guaranteed_before["join"] == frozenset({"a", "choose", "left_done", "right"})
    assert len(facts.joins) == 1
    assert [item.source for item in facts.joins[0].branches[0].completion_edges] == ["left_done"]


def test_crossing_join_is_rejected() -> None:
    """Crossing join is rejected."""
    keys = ["a", "left", "right", "cross", "join"]
    edges = [
        edge("a", "left"),
        edge("a", "right"),
        edge("left", "cross"),
        edge("left", "join"),
        edge("right", "cross"),
        edge("cross", "join"),
    ]
    defn = make_definition(nodes=[make_node(key) for key in keys], edges=edges)
    assert_issue(defn, "GRAPH_JOIN_AMBIGUOUS", ("nodes", "0"), "a")


@pytest.mark.parametrize("external", [False, True])
def test_cycle_entry_is_semantic_and_stable(external: bool) -> None:
    """Cycle entry is semantic and stable."""
    keys = ["b", "a", "exit", "end"] + (["seed"] if external else [])
    edges = [edge("a", "b"), edge("b", "exit"), edge("exit", "a", True), edge("exit", "end", True)] + (
        [edge("seed", "a")] if external else []
    )
    defn = make_definition(
        entry_point="seed" if external else "a", nodes=[make_node(key) for key in keys], edges=edges
    )
    facts = analyze_topology(defn)
    assert facts.issues == ()
    assert facts.cycle_entries == {frozenset({"a", "b", "exit"}): "a"}
    assert facts.guaranteed_before["a"] == (frozenset({"seed"}) if external else frozenset())
    assert facts.guaranteed_before["b"] == (frozenset({"seed", "a"}) if external else frozenset({"a"}))
    defn.nodes.reverse()
    assert analyze_topology(defn).cycle_entries == facts.cycle_entries
    assert analyze_topology(defn).guaranteed_before == facts.guaranteed_before


def test_cycle_multiple_external_entries_are_rejected() -> None:
    """Cycle multiple external entries are rejected."""
    defn = make_definition(
        entry_point="seed",
        nodes=[make_node(key) for key in ["seed", "a", "b", "end"]],
        edges=[
            edge("seed", "a", True),
            edge("seed", "b", True),
            edge("a", "b"),
            edge("b", "a", True),
            edge("b", "end", True),
        ],
    )
    assert_issue(defn, "CYCLE_ENTRY_AMBIGUOUS", ("nodes", "1"), "a")


def test_loop_containing_external_cycle_is_rejected() -> None:
    """Loop containing external cycle is rejected."""
    defn = make_definition(
        entry_point="batch",
        nodes=[loop(["a"]), make_node("a"), make_node("after")],
        edges=[edge("batch", "after"), edge("after", "batch", True), edge("after", "END", True)],
    )
    assert_issue(defn, "LOOP_EDGE_BACK_TO_LOOP", ("nodes", "0"), "batch")


def test_cycle_residual_round_cycle_is_rejected() -> None:
    """Cycle residual round cycle is rejected."""
    keys = ["a", "b", "c", "end"]
    edges = [edge("a", "b"), edge("b", "c", True), edge("b", "end", True), edge("c", "b", True), edge("c", "a", True)]
    assert_issue(
        make_definition(nodes=[make_node(k) for k in keys], edges=edges), "GRAPH_TOPOLOGY_INVALID", ("nodes", "0"), "a"
    )


@pytest.mark.parametrize("parallel", [False, True])
def test_multiple_round_returns_must_be_exclusive(parallel: bool) -> None:
    """Multiple round returns must be exclusive."""
    edges = [
        edge("a", "left", not parallel),
        edge("a", "right", not parallel),
        edge("left", "a", True),
        edge("left", "END", True),
        edge("right", "a", True),
        edge("right", "END", True),
    ]
    defn = make_definition(nodes=[make_node(k) for k in ["a", "left", "right"]], edges=edges)
    if parallel:
        assert_issue(defn, "GRAPH_TOPOLOGY_INVALID", ("nodes", "0"), "a")
    else:
        assert analyze_topology(defn).issues == ()


def test_structured_fanout_round_reentry_after_join_is_allowed() -> None:
    """Structured fanout round reentry after join is allowed."""
    edges = [
        edge("a", "left"),
        edge("a", "right"),
        edge("left", "join"),
        edge("right", "join"),
        edge("join", "a", True),
        edge("join", "END", True),
    ]
    facts = analyze_topology(
        make_definition(nodes=[make_node(k) for k in ["a", "left", "right", "join"]], edges=edges)
    )
    assert facts.issues == ()
    assert facts.guaranteed_before["join"] == frozenset({"a", "left", "right"})
    assert facts.joins[0].join == "join"


@pytest.mark.parametrize("conditional", [False, True])
def test_real_serial_compiler_consumes_explicit_shuffled_body(conditional: bool) -> None:
    """Real serial compiler consumes explicit shuffled body."""
    members = ["finish", "right", "choose", "left"] if conditional else ["finish", "choose", "left"]
    edges = [edge("choose", "left", conditional), edge("left", "finish")]
    if conditional:
        edges += [edge("choose", "right", True), edge("right", "finish")]
    defn = body_definition(members, edges)
    result = GraphBuilder().build_graph(defn)
    updates = list(result.compiled_graph.stream({}, stream_mode="updates"))
    executed = [key for update in updates for key in update]
    assert executed.count("choose") == 1
    assert executed.count("left") == 1
    assert executed.count("finish") == 1
    assert "right" not in executed
    assert executed.index("choose") < executed.index("left") < executed.index("finish")


def test_conditional_end_source_is_also_a_projection_candidate() -> None:
    """An explicit conditional exit contributes even when another path continues."""
    defn = make_definition(
        nodes=[make_node("a"), make_node("b", inputs={"other": "b"})],
        edges=[edge("a", "END", True), edge("a", "b", True)],
        outputs=[FieldDef(key="value")],
    )
    facts = analyze_topology(defn)
    assert facts.terminals == frozenset({"a", "b"})
    assert _output_projection(defn) == {}
    assert [issue.code for issue in check_contracts(defn, ValidationContext())] == ["OUTPUT_BINDING_INVALID"]
    assert [entry.path for entry in build_catalog(defn).nodes["a"].outputs] == [["nodes", "a", "outputs", "value"]]
    defn.nodes[1] = make_node("b")
    assert [issue.code for issue in check_contracts(defn, ValidationContext())] == ["OUTPUT_BINDING_INVALID"]
    assert _output_projection(defn) == {}


def test_workflow_entry_has_no_previously_produced_nodes() -> None:
    """An unexecuted node pointing at entry is not an initialized upstream value."""
    facts = analyze_topology(make_definition(nodes=[make_node("a"), make_node("unused")], edges=[edge("unused", "a")]))
    assert facts.guaranteed_before["a"] == frozenset()


def test_nested_fanouts_sharing_join_preserve_all_completed_arm_facts() -> None:
    """Inner completed AND tokens must not become exclusive alternatives outside."""
    keys = ["a", "inner", "x", "y", "right", "join"]
    edges = [
        edge("a", "inner"),
        edge("a", "right"),
        edge("inner", "x"),
        edge("inner", "y"),
        edge("x", "join"),
        edge("y", "join"),
        edge("right", "join"),
    ]
    facts = analyze_topology(make_definition(nodes=[make_node(k) for k in keys], edges=edges))
    assert facts.issues == ()
    assert {region.source for region in facts.joins} == {"a", "inner"}
    assert facts.guaranteed_before["join"] == frozenset({"a", "inner", "x", "y", "right"})


def test_conditional_paths_inside_arm_may_complete_at_outer_join() -> None:
    """A completion boundary groups exclusive edge alternatives into one token."""
    keys = ["a", "choose", "x", "y", "right", "join"]
    edges = [
        edge("a", "choose"),
        edge("a", "right"),
        edge("choose", "x", True),
        edge("choose", "y", True),
        edge("x", "join"),
        edge("y", "join"),
        edge("right", "join"),
    ]
    facts = analyze_topology(make_definition(nodes=[make_node(k) for k in keys], edges=edges))
    assert facts.issues == ()
    assert len(facts.joins[0].branches[0].completion_edges) == 2
    assert facts.guaranteed_before["join"] == frozenset({"a", "choose", "right"})


def test_independent_loop_arms_share_a_join_and_keep_private_body_guarantees() -> None:
    """A loop is one outer arm; its output is unavailable inside its own body."""
    defn = make_definition(
        nodes=[
            make_node("a"),
            loop(["x"], key="left"),
            loop(["y"], key="right", parallel=True),
            make_node("x"),
            make_node("y"),
            make_node("join"),
        ],
        edges=[edge("a", "left"), edge("a", "right"), edge("left", "join"), edge("right", "join")],
    )
    facts = analyze_topology(defn)
    assert facts.issues == ()
    assert facts.guaranteed_before["join"] == frozenset({"a", "left", "right"})
    assert facts.guaranteed_before["x"] == facts.guaranteed_before["y"] == frozenset({"a"})
    assert facts.outer_nodes == frozenset({"a", "left", "right", "join"})


@pytest.mark.parametrize(
    "edges,code,path",
    [
        ([edge("a", "a")], "CYCLE_NO_CONDITIONAL_EXIT", ("nodes", "0")),
        (
            [edge("a", "b"), edge("b", "a", True), edge("b", "END", True), edge("a", "END")],
            "CYCLE_UNCONDITIONAL_EXIT",
            ("edges", "3"),
        ),
    ],
)
def test_cycle_exit_guards_are_structured(edges: list[Edge], code: str, path: tuple[str, ...]) -> None:
    """Ordinary SCC exit constraints are validated before execution."""
    defn = make_definition(nodes=[make_node("a"), make_node("b")], edges=edges)
    assert_issue(defn, code, path, "a")


def test_duplicate_owner_and_cross_body_edge_have_precise_locations() -> None:
    """Cross-loop sharing and crossing edges retain their specific diagnostics."""
    defn = make_definition(
        entry_point="left", nodes=[loop(["x"], key="left"), loop(["x"], key="right"), make_node("x")], edges=[]
    )
    assert_issue(defn, "LOOP_NESTED_CROSS", ("nodes", "1", "config", "body"), "right")
    defn.nodes[1].config["body"] = ["y"]
    defn.nodes.append(make_node("y"))
    defn.edges = [edge("x", "y")]
    assert_issue(defn, "LOOP_BODY_INVALID", ("edges", "0"), "x")


def test_unknown_plugin_valid_draft_can_be_validated_and_catalogued() -> None:
    """The analyzer and its save/editor consumers never require installed plugins."""
    defn = make_definition(
        nodes=[Node(key="a", type="missing_plugin", outputs=[FieldDef(key="result")])],
        edges=[],
        outputs=[FieldDef(key="result")],
        result_bindings={"a": {"result": {"ref": ["nodes", "a", "outputs", "result"]}}},
    )
    assert [issue.code for issue in validate_definition(defn, ValidationContext()).issues] == ["NODE_TYPE_UNKNOWN"]
    assert [issue.code for issue in validate_definition(defn, ValidationContext()).issues] == ["NODE_TYPE_UNKNOWN"]
    assert build_catalog(defn).nodes["a"].outputs[0].path == ["nodes", "a", "outputs", "result"]


def test_early_conditional_round_return_is_exclusive_with_later_return() -> None:
    """Taking an early return skips later nodes even though both sources can execute."""
    edges = [
        edge("a", "early"),
        edge("early", "a", True),
        edge("early", "later", True),
        edge("later", "a", True),
        edge("later", "END", True),
    ]
    facts = analyze_topology(make_definition(nodes=[make_node(k) for k in ["a", "early", "later"]], edges=edges))
    assert facts.issues == ()
    assert facts.cycle_entries == {frozenset({"a", "early", "later"}): "a"}


def test_default_route_preserves_fallback_to_an_undeclared_conditional_target() -> None:
    """Offline default routes remain allowed and appear in effective compiler facts."""
    defn = make_definition(
        nodes=[make_node("a"), make_node("selected"), make_node("fallback")],
        edges=[Edge(source="a", target="selected", condition=ConditionTree(op="truthy", left=False))],
    )
    built = GraphBuilder(no_match_policy="default").build_graph(defn, default_edges={"a": "fallback"})
    executed = [key for update in built.compiled_graph.stream({}, stream_mode="updates") for key in update]
    assert executed == ["a", "fallback"]
    assert len(defn.edges) == 1


@pytest.mark.parametrize("body_source", [False, True])
def test_default_route_cannot_cross_body_boundary(body_source: bool) -> None:
    """Fallback alternatives receive the same scope validation as declared edges."""
    defn = make_definition(
        nodes=[make_node("a"), loop(["body", "finish"]), make_node("body"), make_node("finish")],
        edges=[edge("a", "batch", True), edge("body", "finish", True)],
    )
    defaults = {"a": "batch", "body": "finish"}
    defaults["body" if body_source else "a"] = "END" if body_source else "body"
    with pytest.raises(WorkflowValidationError, match="LOOP_BODY_INVALID"):
        GraphBuilder(no_match_policy="default").build_graph(defn, default_edges=defaults)


def test_default_route_changes_compiler_join_guarantees_without_mutating_dsl() -> None:
    """An extra exclusive fallback becomes part of the branch's completion proof."""
    keys = ["a", "choose", "left", "fallback", "right", "join"]
    edges = [
        edge("a", "choose"),
        edge("a", "right"),
        edge("choose", "left", True),
        edge("left", "join"),
        edge("fallback", "join"),
        edge("right", "join"),
    ]
    defn = make_definition(nodes=[make_node(k) for k in keys], edges=edges)
    facts = GraphBuilder(no_match_policy="default")._validate_definition(defn, {"choose": "fallback"})
    assert facts.guaranteed_before["join"] == frozenset({"a", "choose", "right"})
    assert facts.joins[0].branches[0].members == frozenset({"choose", "left", "fallback"})
    assert [item.source for item in facts.joins[0].branches[0].completion_edges] == ["left", "fallback"]
    assert len(defn.edges) == 6


def test_entry_inside_arm_does_not_activate_the_unreachable_split() -> None:
    """Only entry-reachable arms can contribute AND completion guarantees."""
    defn = make_definition(
        entry_point="left",
        nodes=[make_node(key) for key in ["a", "left", "right", "join"]],
        edges=[edge("a", "left"), edge("a", "right"), edge("left", "join"), edge("right", "join")],
    )
    facts = analyze_topology(defn)
    assert facts.issues == ()
    assert facts.joins == ()
    assert facts.guaranteed_before["join"] == frozenset({"left"})
    assert facts.guaranteed_before["right"] == frozenset()
    defn.nodes[-1] = make_node("join", inputs={"value": {"ref": ["nodes", "left", "outputs", "value"]}})
    built = GraphBuilder().build_graph(defn)
    updates = list(built.compiled_graph.stream({}, stream_mode="updates"))
    assert [key for update in updates for key in update] == ["left", "join"]
    assert updates[-1]["join"]["nodes__join__outputs"] == {"value": "from_left"}


def test_completed_join_does_not_make_later_exclusive_returns_coactive() -> None:
    """A common AND completion ends branch independence before a later choice."""
    defn = make_definition(
        nodes=[make_node(key) for key in ["a", "left", "right", "join", "later"]],
        edges=[
            edge("a", "left"),
            edge("a", "right"),
            edge("left", "join"),
            edge("right", "join"),
            edge("join", "a", True),
            edge("join", "later", True),
            edge("later", "a", True),
            edge("later", "END", True),
        ],
    )
    facts = analyze_topology(defn)
    assert facts.issues == ()
    assert facts.cycle_entries == {frozenset({"a", "left", "right", "join", "later"}): "a"}
    assert [(region.source, region.join) for region in facts.joins] == [("a", "join")]
    assert facts.guaranteed_before["join"] == frozenset({"a", "left", "right"})
    assert facts.guaranteed_before["later"] == frozenset({"a", "left", "right", "join"})
    GraphBuilder().build_graph(defn)


def test_new_parallel_returns_after_completed_join_are_still_rejected() -> None:
    """Completing one fan-out cannot legitimize an independent later fan-out return."""
    keys = ["a", "left", "right", "join", "later_left", "later_right"]
    edges = [
        edge("a", "left"),
        edge("a", "right"),
        edge("left", "join"),
        edge("right", "join"),
        edge("join", "later_left"),
        edge("join", "later_right"),
        edge("later_left", "a", True),
        edge("later_left", "END", True),
        edge("later_right", "a", True),
        edge("later_right", "END", True),
    ]
    facts = analyze_topology(make_definition(nodes=[make_node(key) for key in keys], edges=edges))
    assert "GRAPH_TOPOLOGY_INVALID" in {issue.code for issue in facts.issues}


def test_unreachable_crossing_region_keeps_its_structural_diagnostic() -> None:
    """Filtering activation facts must not silently accept malformed draft regions."""
    keys = ["entry", "a", "left", "right", "cross", "join"]
    edges = [
        edge("a", "left"),
        edge("a", "right"),
        edge("left", "cross"),
        edge("left", "join"),
        edge("right", "cross"),
        edge("cross", "join"),
    ]
    defn = make_definition(entry_point="entry", nodes=[make_node(key) for key in keys], edges=edges)
    assert "GRAPH_JOIN_AMBIGUOUS" in {issue.code for issue in analyze_topology(defn).issues}
