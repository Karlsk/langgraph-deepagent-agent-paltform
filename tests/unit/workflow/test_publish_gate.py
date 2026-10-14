"""P5 pure publish proof: every successful execution must supply its contracts."""

from typing import Literal

import pytest

from app.workflow.dsl import ConditionTree, Edge, FieldDef, Node, WorkflowDefinition
from app.workflow.validation import (
    Phase,
    ValidationContext,
    ValidationIssue,
    WorkflowMeta,
    check_publish_gate,
    validate_definition,
)
from tests.unit.workflow.p4_fixtures import caller, leaf

pytestmark = pytest.mark.unit


def node(key: str, *outputs: str, answer: bool = False) -> Node:
    """Build a pure declared producer; tests never instantiate executable nodes."""
    if outputs:
        return Node(
            key=key,
            type="python",
            config={"code": "def main():\n    return " + repr(dict.fromkeys(outputs, "fixture value"))},
            outputs=[FieldDef(key=name) for name in outputs],
        )
    return Node(key=key, type="llm", inputs={"user_prompt": "fixture prompt"}, is_answer=answer)


def edge(source: str, target: str, conditional: bool = False) -> Edge:
    """Use distinct input values so ordered alternatives are genuinely feasible."""
    return Edge(
        source=source,
        target=target,
        condition=ConditionTree(op="eq", left={"ref": ["input", "query"]}, right=target) if conditional else None,
    )


def flow(
    nodes: list[Node], edges: list[Edge], *outputs: str, kind: Literal["task", "chat"] = "task"
) -> WorkflowDefinition:
    """Make a graph whose first declaration is its explicit entry."""
    if kind == "task":
        nodes = [
            item.model_copy(
                deep=True,
                update={"type": "output", "config": {}, "inputs": {f.key: "fixture value" for f in item.outputs}},
            )
            if item.outputs and any(f.key in outputs for f in item.outputs)
            else item
            for item in nodes
        ]
    return WorkflowDefinition(
        workflow_id="publish-proof",
        kind=kind,
        entry_point=nodes[0].key,
        nodes=nodes,
        edges=edges,
        outputs=[FieldDef(key=key) for key in outputs],
        inputs=[FieldDef(key="query")] if kind == "task" else [],
    )


def gate(defn: WorkflowDefinition) -> list[ValidationIssue]:
    """Call the frozen checker with no infrastructure dependencies."""
    return check_publish_gate(defn, ValidationContext(phase=Phase.publish))


def test_linear_task_and_both_chat_outlets_pass() -> None:
    """The gate must not reject a proven output or marked nonterminal Answer."""
    assert gate(flow([node("emit", "value")], [], "value")) == []
    assert gate(flow([node("emit", "answer")], [], "answer", kind="chat")) == []
    assert gate(flow([node("reply", answer=True), node("done")], [edge("reply", "done")], kind="chat")) == []


@pytest.mark.parametrize("kind,output", [("task", "value"), ("chat", "answer")])
def test_conditional_success_exit_cannot_skip_required_provider(kind: Literal["task", "chat"], output: str) -> None:
    """A provider on only one mutually exclusive exit cannot meet publication."""
    defn = flow(
        [node("choose"), node("emit", output), node("skip")],
        [edge("choose", "emit", True), edge("choose", "skip", True)],
        output,
        kind=kind,
    )
    issues = gate(defn)
    issue = next(item for item in issues if item.code == "PUBLISH_OUTPUTS_INCOMPLETE")
    assert issue.path == ("outputs", "0")
    assert output in issue.message and "emit" in issue.message and "outputs/0" in issue.message
    assert all(item.phase is Phase.publish for item in issues)
    if kind == "chat":
        assert any(item.code == "ANSWER_OUTLET_MISSING" for item in issues)


def test_alternative_answer_nodes_collectively_cover_all_paths() -> None:
    """Different branch-local Answers satisfy one disjunctive outlet obligation."""
    defn = flow(
        [node("choose"), node("left", answer=True), node("right", answer=True), node("done")],
        [edge("choose", "left", True), edge("choose", "right", True), edge("left", "done"), edge("right", "done")],
        kind="chat",
    )
    assert gate(defn) == []
    defn.nodes[2].is_answer = False
    issues = gate(defn)
    assert [item.code for item in issues] == ["ANSWER_OUTLET_MISSING"]
    assert issues[0].path == ("nodes", "1", "is_answer")


def test_answer_does_not_exempt_extra_required_chat_citation() -> None:
    """Even with an always-produced Answer, an optional branch cannot supply citation."""
    defn = flow(
        [node("reply", answer=True), node("emit", "citation"), node("skip")],
        [edge("reply", "emit", True), edge("reply", "skip", True)],
        "citation",
        kind="chat",
    )
    assert [item.code for item in gate(defn)] == ["PUBLISH_OUTPUTS_INCOMPLETE"]
    defn.outputs[0].required = False
    assert gate(defn) == []


def test_declared_answer_precedence_cannot_fall_back_to_marked_node() -> None:
    """Runtime field precedence is honored even when a marked Answer always runs."""
    defn = flow(
        [node("reply", answer=True), node("emit", "answer", "citation"), node("skip")],
        [edge("reply", "emit", True), edge("reply", "skip", True)],
        "answer",
        "citation",
        kind="chat",
    )
    issues = gate(defn)
    assert [(item.code, item.path) for item in issues if item.code == "PUBLISH_OUTPUTS_INCOMPLETE"] == [
        ("PUBLISH_OUTPUTS_INCOMPLETE", ("outputs", "0")),
        ("PUBLISH_OUTPUTS_INCOMPLETE", ("outputs", "1")),
    ]
    assert any(item.code == "ANSWER_OUTLET_MISSING" for item in issues)


def test_parallel_terminals_contribute_distinct_required_fields() -> None:
    """All activated arms complete, even when END itself is their common boundary."""
    defn = flow(
        [node("split"), node("left", "first"), node("right", "second")],
        [edge("split", "left"), edge("split", "right")],
        "first",
        "second",
    )
    assert gate(defn) == []
    defn.edges = [edge("split", "left", True), edge("split", "right", True)]
    assert [item.code for item in gate(defn)] == ["PUBLISH_OUTPUTS_INCOMPLETE"] * 2


def test_parallel_join_requires_an_answer_in_every_alternative_of_one_active_arm() -> None:
    """A proven join waits for every active arm but cannot invent skipped producers."""
    defn = flow(
        [node("split"), node("choose"), node("reply", answer=True), node("skip"), node("right"), node("done")],
        [
            edge("split", "choose"),
            edge("split", "right"),
            edge("choose", "reply", True),
            edge("choose", "skip", True),
            edge("reply", "done"),
            edge("skip", "done"),
            edge("right", "done"),
        ],
        kind="chat",
    )
    assert [item.code for item in gate(defn)] == ["ANSWER_OUTLET_MISSING"]
    defn.nodes[4].is_answer = True
    assert gate(defn) == []


@pytest.mark.parametrize(
    "config",
    [
        {"items": [], "body": ["reply"]},
        {
            "while": {"op": "truthy", "left": False},
            "max_iterations": 3,
            "check_before_first": True,
            "body": ["reply"],
        },
    ],
)
def test_loop_body_answer_is_not_guaranteed_on_zero_round_exit(config: dict[str, object]) -> None:
    """Zero iterations cannot be credited as completing a body Answer."""
    defn = flow(
        [Node(key="batch", type="loop", config=config), node("reply", answer=True), node("done")],
        [edge("batch", "done")],
        kind="chat",
    )
    assert [item.code for item in gate(defn)] == ["ANSWER_OUTLET_MISSING"]
    defn.nodes[2].is_answer = True
    assert gate(defn) == []


def test_dispatch_cycle_cannot_assume_a_previous_round_produced_answer() -> None:
    """The first successful exit may occur before the Answer-bearing back edge."""
    defn = flow(
        [node("dispatch"), node("reply", answer=True), node("done")],
        [edge("dispatch", "reply", True), edge("dispatch", "done", True), edge("reply", "dispatch")],
        kind="chat",
    )
    assert [item.code for item in gate(defn)] == ["ANSWER_OUTLET_MISSING"]
    defn.nodes[0].is_answer = True
    assert gate(defn) == []


def test_unreachable_providers_do_not_count_and_issue_projection_is_located() -> None:
    """Disconnected declarations are editable drafts, not guaranteed producers."""
    defn = flow(
        [
            node("start"),
            Node(
                key="unused",
                type="python",
                config={"code": 'def main():\n    return {"value": "ok"}'},
                outputs=[FieldDef(key="value")],
            ),
        ],
        [],
        "value",
    )
    assert validate_definition(defn, ValidationContext()).ok
    report = validate_definition(defn, ValidationContext(phase=Phase.publish))
    assert not report.ok
    assert report.to_http_422()[0]["field"] == "outputs/0"


def test_optional_or_ambiguous_provider_does_not_prove_required_output() -> None:
    """Completion alone cannot guarantee an optional producer field or invalid V-23 mapping."""
    defn = flow([node("emit", "value")], [], "value")
    defn.nodes[0].outputs[0].required = False
    # Formal bindings are always resolved; required=false does not skip a binding.
    assert gate(defn) == []
    defn.nodes[0].type = "python"
    assert [item.code for item in gate(defn)] == ["PUBLISH_OUTPUTS_INCOMPLETE"]


@pytest.mark.parametrize("published", [False, True])
def test_dependency_checks_selected_snapshot_not_current_status(published: bool) -> None:
    """An old published pin survives newer drafts; a draft pin never inherits current status."""
    child = leaf()
    child.status = "published" if published else "draft"
    latest = leaf(version=2)
    latest.status = "draft" if published else "published"
    ctx = ValidationContext(
        phase=Phase.publish,
        known_workflows={
            "child": WorkflowMeta(workflow_id="child", kind="task", versions=[1, 2], status=latest.status)
        },
        workflow_versions={"child": {1: child, 2: latest}},
    )
    parent = caller()
    parent.nodes[0].outputs = []  # normalization must use the selected immutable contract
    before, ctx_before = parent.model_dump(), ctx.model_dump()
    report = validate_definition(parent, ctx)
    assert report.ok is published
    if not published:
        assert [(item.code, item.path) for item in report.issues] == [
            ("PUBLISH_DEP_NOT_PUBLISHED", ("nodes", "0", "config", "version"))
        ]
    assert parent.model_dump() == before and ctx.model_dump() == ctx_before


def test_recursive_draft_pin_is_reported_at_owning_root_dependency() -> None:
    """Published direct snapshots cannot hide draft descendants in supplied facts."""
    child, grandchild = caller("child", child_id="grandchild"), leaf("grandchild")
    child.status = "published"
    ctx = ValidationContext(
        phase=Phase.publish,
        known_workflows={
            key: WorkflowMeta(workflow_id=key, kind="task", versions=[1]) for key in ("child", "grandchild")
        },
        workflow_versions={"child": {1: child}, "grandchild": {1: grandchild}},
    )
    issues = check_publish_gate(caller(), ctx)
    assert len(issues) == 1 and issues[0].code == "PUBLISH_DEP_NOT_PUBLISHED"
    assert issues[0].path == ("nodes", "0", "config", "version")
    assert "grandchild" in issues[0].message


def test_cycle_with_mandatory_successful_exit_producer_passes() -> None:
    """Every successful cycle exit produces value; termination itself need not be proved."""
    defn = flow(
        [node("dispatch"), node("again"), node("emit", "value")],
        [edge("dispatch", "again", True), edge("dispatch", "emit", True), edge("again", "dispatch")],
        "value",
    )
    assert gate(defn) == []


def test_explicit_end_parallel_arms_and_declaration_order_preserve_proof() -> None:
    """END contributions and guarantees do not depend on node declaration order."""
    defn = flow(
        [node("split"), node("left", "first"), node("right", "second")],
        [edge("split", "left"), edge("split", "right"), edge("left", "END"), edge("right", "END")],
        "first",
        "second",
    )
    defn.nodes.reverse()
    assert gate(defn) == []


@pytest.mark.parametrize("missing", ["config", "snapshot", "current"])
def test_missing_dependency_facts_fail_closed(missing: str) -> None:
    """Malformed or incomplete pins cannot be treated as published dependencies."""
    parent, child = caller(), leaf()
    child.status = "published"
    ctx = ValidationContext(
        phase=Phase.publish,
        known_workflows={"child": WorkflowMeta(workflow_id="child", kind="task", versions=[1])},
        workflow_versions={"child": {1: child}},
    )
    if missing == "config":
        parent.nodes[0].config = {"secret": "never-echo-this"}
    elif missing == "snapshot":
        ctx.workflow_versions.clear()
    else:
        ctx.known_workflows.clear()
    issues = check_publish_gate(parent, ctx)
    assert any(item.code == "PUBLISH_DEP_NOT_PUBLISHED" for item in issues)
    assert "never-echo-this" not in str(issues)


def test_invalid_topology_cannot_manufacture_a_completion_guarantee() -> None:
    """A malformed mixed-edge draft is not evidence of a successful producer."""
    defn = flow(
        [node("split", answer=True), node("done")],
        [edge("split", "done"), edge("split", "END", True)],
        kind="chat",
    )
    assert [item.code for item in gate(defn)] == ["ANSWER_OUTLET_MISSING"]


def test_declared_answer_is_complete_but_extra_citation_is_not() -> None:
    """An explicit Answer field does not discharge a separate required citation."""
    defn = flow(
        [node("reply", "answer"), node("cite", "citation")],
        [edge("reply", "END", True), edge("reply", "cite", True)],
        "answer",
        "citation",
        kind="chat",
    )
    assert [(item.code, item.path) for item in gate(defn)] == [("PUBLISH_OUTPUTS_INCOMPLETE", ("outputs", "1"))]


@pytest.mark.parametrize("first_matches", [False, True])
def test_ordered_literal_routes_prune_impossible_missing_output_exit(first_matches: bool) -> None:
    """False edges are skipped; a first true edge makes every later alternative dead."""
    defn = flow(
        [node("choose"), node("emit", "value"), node("skip")],
        [
            Edge(
                source="choose",
                target="emit" if first_matches else "skip",
                condition=ConditionTree(op="truthy", left=first_matches),
            ),
            Edge(source="choose", target="emit", condition=ConditionTree(op="truthy", left=True)),
            edge("choose", "skip", True),
        ],
        "value",
    )
    assert gate(defn) == []


def test_unknown_route_before_literal_fallback_still_requires_both_outputs() -> None:
    """A final true fallback cannot erase an earlier feasible missing-output path."""
    defn = flow(
        [node("choose"), node("skip"), node("emit", "value")],
        [
            edge("choose", "skip", True),
            Edge(source="choose", target="emit", condition=ConditionTree(op="truthy", left=True)),
        ],
        "value",
    )
    assert [item.code for item in gate(defn)] == ["PUBLISH_OUTPUTS_INCOMPLETE"]


def test_cycle_with_early_end_cannot_invent_provider_from_recursive_successor() -> None:
    """A successful initial END route defeats guarantees from later cycle rounds."""
    defn = flow(
        [node("dispatch"), node("emit", "value")],
        [
            edge("dispatch", "emit", True),
            edge("dispatch", "END", True),
            edge("emit", "dispatch", True),
            edge("emit", "END", True),
        ],
        "value",
    )
    assert [item.code for item in gate(defn)] == ["PUBLISH_OUTPUTS_INCOMPLETE"]


def test_all_false_routes_do_not_become_implicit_successful_terminal() -> None:
    """A node with outgoing routers that never match fails instead of ending normally."""
    defn = flow(
        [node("choose", answer=True), node("done")],
        [Edge(source="choose", target="done", condition=ConditionTree(op="truthy", left=False))],
        kind="chat",
    )
    assert [item.code for item in gate(defn)] == ["ANSWER_OUTLET_MISSING"]


def test_nonterminating_cycle_alternative_is_not_a_successful_output_free_path() -> None:
    """Only the viable emit branch can complete; the closed recursive arm contributes no exit."""
    defn = flow(
        [node("choose"), node("dispatch"), node("emit", "value")],
        [
            edge("choose", "dispatch", True),
            edge("choose", "emit", True),
            Edge(source="dispatch", target="dispatch", condition=ConditionTree(op="truthy", left=True)),
            Edge(source="dispatch", target="END", condition=ConditionTree(op="truthy", left=False)),
        ],
        "value",
    )
    assert gate(defn) == []


def test_parallel_arm_that_cannot_finish_prevents_vacuous_guarantees() -> None:
    """A successful sibling cannot turn a nonterminating activated arm into successful completion."""
    defn = flow(
        [node("split"), node("dispatch"), node("reply", answer=True)],
        [
            edge("split", "dispatch"),
            edge("split", "reply"),
            Edge(source="dispatch", target="dispatch", condition=ConditionTree(op="truthy", left=True)),
            Edge(source="dispatch", target="END", condition=ConditionTree(op="truthy", left=False)),
        ],
        kind="chat",
    )
    assert [item.code for item in gate(defn)] == ["ANSWER_OUTLET_MISSING"]


def test_cycle_exit_answer_candidates_cover_both_successful_exits() -> None:
    """An SCC's distinct Answer exits may jointly guarantee the chat outlet."""
    defn = flow(
        [node("dispatch"), node("again"), node("left", answer=True), node("right", answer=True)],
        [
            edge("dispatch", "again", True),
            edge("dispatch", "left", True),
            edge("dispatch", "right", True),
            edge("again", "dispatch"),
        ],
        kind="chat",
    )
    assert gate(defn) == []
    defn.nodes[3].is_answer = False
    assert [item.code for item in gate(defn)] == ["ANSWER_OUTLET_MISSING"]
