"""Formal writers and completion proofs over real conditional/parallel topology."""

import pytest

from app.workflow import output_bindings
from app.workflow.dsl import Edge, FieldDef, Node, WorkflowDefinition
from app.workflow.graph_builder import GraphBuilder, build_initial_state
from app.workflow.models import WorkflowValidationError
from app.workflow.topology import analyze_topology
from app.workflow.validation import Phase, ValidationContext, check_publish_gate

pytestmark = pytest.mark.unit


def work(key: str) -> Node:
    """Make a genuine pure business node, independent of formal results."""
    return Node(
        key=key,
        type="python",
        config={"code": "def main(): return {'ready': True}", "sandboxed": False},
        outputs=[FieldDef(key="ready", type="bool")],
    )


def outlet(key: str, field: str = "summary", value: str = "ok") -> Node:
    """Bind a real literal result with a declared schema."""
    return Node(key=key, type="output", inputs={field: value}, outputs=[FieldDef(key=field)])


def edge(source: str, target: str, condition: bool | str | None = None) -> Edge:
    """Strings select unknown input values; booleans are statically foldable."""
    predicate = (
        None
        if condition is None
        else (
            {"op": "eq", "left": {"ref": ["input", "choice"]}, "right": condition}
            if isinstance(condition, str)
            else {"op": "truthy", "left": condition}
        )
    )
    return Edge(source=source, target=target, condition=predicate)


def flow(nodes: list[Node], edges: list[Edge], fields: list[FieldDef] | None = None) -> WorkflowDefinition:
    """Declare only current task bindings, using an explicit outer entry."""
    raw = WorkflowDefinition(
        workflow_id="formal_proof",
        entry_point=nodes[0].key,
        inputs=[FieldDef(key="choice")],
        nodes=nodes,
        edges=edges,
        outputs=fields if fields is not None else [FieldDef(key="summary")],
    )
    prepared, issues = output_bindings.normalize_output_definition(raw)
    assert not issues, issues
    return prepared


def writers(definition: WorkflowDefinition) -> list[output_bindings.OutputStaticIssue]:
    """Check the approved pure interface without constructing executable nodes."""
    return output_bindings.check_output_writers(definition, analyze_topology(definition))


def publish(definition: WorkflowDefinition) -> list:
    """Check required groups using the frozen publish entry point."""
    return check_publish_gate(definition, ValidationContext(phase=Phase.publish))


def run(definition: WorkflowDefinition, choice: str) -> dict:
    """Execute native StateGraph routing without network or model doubles."""
    builder = GraphBuilder()
    graph = builder.build_graph(definition).compiled_graph
    return graph.invoke(
        build_initial_state(definition, {"choice": choice}, secrets_env={}),
        config={"recursion_limit": builder.recursion_limit(definition)},
    )["output"]


def test_exclusive_same_field_covers_required_and_only_chosen_value() -> None:
    """Alternative formal writers collectively satisfy one required result."""
    definition = flow(
        [work("choose"), outlet("a", value="A"), outlet("b", value="B")],
        [edge("choose", "a", "a"), edge("choose", "b", True)],
    )
    assert writers(definition) == []
    assert publish(definition) == []
    assert run(definition, "a") == {"summary": "A"}
    assert run(definition, "b") == {"summary": "B"}


def test_required_cannot_be_proved_by_union_of_outputs() -> None:
    """A successful output-free branch cannot borrow a sibling's required field."""
    definition = flow(
        [work("choose"), outlet("a"), work("skip")], [edge("choose", "a", "a"), edge("choose", "skip", True)]
    )
    assert [(i.code, i.path) for i in publish(definition)] == [("PUBLISH_OUTPUTS_INCOMPLETE", ("outputs", "0"))]
    definition.outputs[0].required = False
    assert publish(definition) == []


def test_parallel_same_field_reports_both_writer_bindings_and_build_rejects() -> None:
    """Coexecuting writers fail statically, even when their values are identical."""
    definition = flow([work("split"), outlet("a"), outlet("b")], [edge("split", "a"), edge("split", "b")])
    assert {(i.code, i.path) for i in writers(definition)} == {
        ("OUTPUT_WRITER_CONFLICT", ("nodes", str(i), "inputs", "summary")) for i in (1, 2)
    }
    with pytest.raises(WorkflowValidationError, match="OUTPUT_WRITER_CONFLICT"):
        GraphBuilder().build_graph(definition)


def test_parallel_distinct_fields_and_common_output_after_unequal_join() -> None:
    """Parallel contributions merge; unequal branches join before a single writer."""
    definition = flow(
        [work("split"), outlet("a", "first"), outlet("b", "second")],
        [edge("split", "a"), edge("split", "b")],
        [FieldDef(key="first"), FieldDef(key="second")],
    )
    assert writers(definition) == publish(definition) == []
    assert run(definition, "any") == {"first": "ok", "second": "ok"}
    definition = flow(
        [work("split"), work("left"), work("right"), work("long"), work("join"), outlet("out")],
        [
            edge("split", "left"),
            edge("split", "right"),
            edge("left", "join"),
            edge("right", "long"),
            edge("long", "join"),
            edge("join", "out"),
        ],
    )
    assert writers(definition) == publish(definition) == []
    assert run(definition, "any") == {"summary": "ok"}


def test_shared_and_join_then_exclusive_outputs_is_one_choice() -> None:
    """The same joined router is executed once, so both result branches are exclusive."""
    definition = flow(
        [work("split"), work("left"), work("right"), work("long"), work("join"), outlet("a"), outlet("b")],
        [
            edge("split", "left"),
            edge("split", "right"),
            edge("left", "join"),
            edge("right", "long"),
            edge("long", "join"),
            edge("join", "a", "a"),
            edge("join", "b", True),
        ],
    )
    assert writers(definition) == publish(definition) == []
    assert run(definition, "a") == run(definition, "b") == {"summary": "ok"}


@pytest.mark.parametrize("overlap", [False, True])
def test_independent_choices_or_overlapping_arms_do_not_prove_exclusion(overlap: bool) -> None:
    """An ancestor set or two locally conditional decisions is not a mutual exclusion proof."""
    if overlap:
        definition = flow(
            [work("choose"), work("arm"), outlet("a"), outlet("b")],
            [edge("choose", "arm", "a"), edge("choose", "b", True), edge("arm", "a"), edge("arm", "b")],
        )
    else:
        definition = flow(
            [work("split"), work("left"), work("right"), outlet("a"), outlet("b")],
            [edge("split", "left"), edge("split", "right"), edge("left", "a", True), edge("right", "b", True)],
        )
    assert {i.code for i in writers(definition)} == {"OUTPUT_WRITER_CONFLICT"}


@pytest.mark.parametrize("first", [False, True])
def test_ordered_static_routes_prune_inactive_writer_and_missing_path(first: bool) -> None:
    """False routes and edges after a true route cannot invent a contributing execution."""
    definition = flow(
        [work("choose"), outlet("a"), outlet("b"), work("skip")],
        [edge("choose", "skip", False), edge("choose", "a", first), edge("choose", "b", True)],
    )
    assert writers(definition) == publish(definition) == []
    assert run(definition, "any") == {"summary": "ok"}
    definition.edges = [edge("choose", "a", False), edge("choose", "skip", True)]
    assert [(i.code, i.path) for i in publish(definition)] == [("PUBLISH_OUTPUTS_INCOMPLETE", ("outputs", "0"))]


def test_duplicate_conditional_edges_do_not_duplicate_a_writer() -> None:
    """First-match routing chooses one target, including repeated target declarations."""
    definition = flow(
        [work("choose"), outlet("a"), outlet("b")],
        [edge("choose", "a", "a"), edge("choose", "a", "again"), edge("choose", "b", True)],
    )
    assert writers(definition) == publish(definition) == []


def test_loop_zero_rounds_and_cycle_successful_exit_proof() -> None:
    """A formal binding to collected survives zero rounds; an exit outside a cycle provides once."""
    loop = Node(key="loop", type="loop", config={"body": ["body"], "items": []})
    out = Node(key="out", type="output", inputs={"collected": {"ref": ["nodes", "loop", "outputs", "collected"]}})
    definition = flow([loop, work("body"), out], [edge("loop", "out")], [FieldDef(key="collected", type="list")])
    assert writers(definition) == publish(definition) == []
    assert run(definition, "any") == {"collected": []}
    definition = flow(
        [work("choose"), work("again"), outlet("out")],
        [edge("choose", "again", "again"), edge("choose", "out", True), edge("again", "choose")],
    )
    assert publish(definition) == []
    assert run(definition, "end") == {"summary": "ok"}


def test_cycle_router_cannot_certify_multiple_exclusive_writers() -> None:
    """A repeatable choice is conservatively rejected as an exclusion certificate."""
    definition = flow(
        [work("choose"), work("again"), outlet("a"), outlet("b")],
        [
            edge("choose", "again", "again"),
            edge("choose", "a", "a"),
            edge("choose", "b", True),
            edge("again", "choose"),
        ],
    )
    assert {i.code for i in writers(definition)} == {"OUTPUT_WRITER_CONFLICT"}


def test_default_routing_uses_effective_topology_for_conflicts() -> None:
    """Compiler fallback must not bypass the same-writer conflict proof."""
    definition = flow(
        [work("split"), work("left"), work("right"), outlet("a"), outlet("b")],
        [edge("split", "left"), edge("split", "right"), edge("left", "END", False), edge("right", "b")],
    )
    with pytest.raises(WorkflowValidationError, match="OUTPUT_WRITER_CONFLICT"):
        GraphBuilder(no_match_policy="default").build_graph(definition, default_edges={"left": "a"})


def test_schema_conflict_does_not_silently_weaken_object_fields() -> None:
    """Same-name structured providers must agree before routing proofs are considered."""
    a = Node(key="a", type="output", inputs={"summary": {"title": "A"}})
    b = Node(key="b", type="output", inputs={"summary": {"count": 0}})
    raw = WorkflowDefinition(
        workflow_id="shape",
        entry_point="choose",
        nodes=[work("choose"), a, b],
        edges=[edge("choose", "a", "a"), edge("choose", "b", True)],
    )
    _, issues = output_bindings.normalize_output_definition(raw)
    assert [(i.code, i.path) for i in issues] == [("OUTPUT_SCHEMA_CONFLICT", ("nodes", "2", "outputs"))]


def test_publish_uses_normalized_binding_contract_without_mutating_draft() -> None:
    """Pure inference precedes publication; missing binding declarations never prove a result."""
    definition = WorkflowDefinition(
        workflow_id="inferred",
        entry_point="out",
        nodes=[Node(key="out", type="output", inputs={"summary": "ok"})],
        outputs=[FieldDef(key="summary")],
    )
    before = definition.model_dump_json()
    assert publish(definition) == []
    assert definition.model_dump_json() == before
    definition.nodes[0].inputs = {}
    definition.nodes[0].outputs = [FieldDef(key="summary")]
    assert [(i.code, i.path) for i in publish(definition)] == [("PUBLISH_OUTPUTS_INCOMPLETE", ("outputs", "0"))]
