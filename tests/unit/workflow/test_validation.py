"""Unit tests for app/workflow/validation.py (spec-p1 TC-P1-01b).

Covers the save-time validation entry point: ValidationReport semantics,
check_structure issue codes, and the pass-through skeleton for the
P2/P4/P5 sub-checkers. Zero network / zero LLM / zero external services.
"""

import pytest
from pydantic import BaseModel

from app.workflow.dsl import (
    ConditionOp,
    ConditionTree,
    Edge,
    FieldDef,
    FieldType,
    FeaturesConfig,
    MemoryConfig,
    Node,
    WorkflowDefinition,
)
from app.workflow.validation import (
    ISSUE_CODES,
    Phase,
    Severity,
    ValidationContext,
    ValidationIssue,
    ValidationReport,
    WorkflowMeta,
    check_contracts,
    check_nesting,
    check_publish_gate,
    check_refs,
    check_structure,
    validate_definition,
)

pytestmark = pytest.mark.unit


def _task_definition() -> WorkflowDefinition:
    return WorkflowDefinition(
        workflow_id="demo",
        kind="task",
        entry_point="greet",
        nodes=[Node(key="greet", type="llm")],
        outputs=[FieldDef(key="response", type=FieldType.str)],
    )


def _make_issue(**kwargs: object) -> ValidationIssue:
    return ValidationIssue(code="ENTRY_MISSING", message="x", **kwargs)  # type: ignore[arg-type]


class TestValidationIssue:
    def test_defaults(self) -> None:
        issue = _make_issue()
        assert issue.path is None
        assert issue.severity is Severity.error
        assert issue.phase is Phase.save


class TestValidationReport:
    def test_ok_with_no_issues(self) -> None:
        assert ValidationReport().ok is True

    def test_ok_false_with_error(self) -> None:
        report = ValidationReport(issues=[_make_issue()])
        assert report.ok is False

    def test_ok_true_with_warning_only(self) -> None:
        report = ValidationReport(
            issues=[_make_issue(severity=Severity.warning)],
        )
        assert report.ok is True

    def test_by_severity(self) -> None:
        report = ValidationReport(
            issues=[
                _make_issue(),
                _make_issue(severity=Severity.warning),
            ],
        )
        assert len(report.by_severity(Severity.error)) == 1
        assert len(report.by_severity(Severity.warning)) == 1

    def test_to_http_422_error_only(self) -> None:
        report = ValidationReport(
            issues=[
                _make_issue(path=("nodes", "3", "key")),
                _make_issue(severity=Severity.warning, path=("entry_point",)),
            ],
        )
        payload = report.to_http_422()
        assert len(payload) == 1
        assert payload[0] == {
            "field": "nodes/3/key",
            "message": "x",
            "code": "ENTRY_MISSING",
        }

    def test_to_http_422_without_path(self) -> None:
        report = ValidationReport(issues=[_make_issue()])
        assert report.to_http_422()[0]["field"] == ""


class TestIssueCodes:
    def test_p1_structure_codes_present(self) -> None:
        for code in (
            "NODE_KEY_INVALID",
            "NODE_KEY_DUP",
            "ENTRY_MISSING",
            "KIND_INPUTS_FORBIDDEN",
            "KIND_OUTPUTS_REQUIRED",
            "SECRET_PLAINTEXT",
            "SECRET_REF_AMBIGUOUS",
            "MEMORY_WINDOW_INVALID",
            "MEMORY_ON_TASK",
            "FIELDS_DEPTH_INVALID",
            "JSON_FIELDS_FORBIDDEN",
        ):
            assert code in ISSUE_CODES

    def test_migration_codes_removed(self) -> None:
        for code in (
            "MIGRATION_MANUAL_LOOP",
            "MIGRATION_INHERIT_INPUT",
            "MIGRATION_PLAINTEXT_SECRET",
        ):
            assert code not in ISSUE_CODES

    def test_p2_loop_codes_present(self) -> None:
        for code in (
            "WHILE_MAX_ITERATIONS_REQUIRED",
            "CHECK_BEFORE_FIRST_SCOPE",
            "LOOP_MEMBER_MISSING",
            "LOOP_NESTED_CROSS",
            "LOOP_EDGE_BACK_TO_LOOP",
            "LOOP_BODY_FANOUT",
        ):
            assert code in ISSUE_CODES


class TestContextModels:
    def test_workflow_meta_defaults(self) -> None:
        meta = WorkflowMeta(workflow_id="wf", kind="task")
        assert meta.inputs == []
        assert meta.versions == []
        assert meta.status == "draft"

    def test_validation_context_defaults(self) -> None:
        ctx = ValidationContext()
        assert ctx.phase is Phase.save
        assert ctx.known_workflows == {}
        assert ctx.chat_workflow_ids == set()


class TestCheckStructure:
    def test_valid_definition_no_issues(self) -> None:
        report = validate_definition(_task_definition(), ValidationContext())
        assert report.issues == []
        assert report.ok is True

    def test_node_key_invalid(self) -> None:
        defn = _task_definition()
        defn.nodes[0].key = "Bad-Key"
        report = validate_definition(defn, ValidationContext())
        codes = [issue.code for issue in report.issues]
        assert "NODE_KEY_INVALID" in codes
        assert report.ok is False

    def test_entry_missing(self) -> None:
        defn = _task_definition()
        object.__setattr__(defn, "entry_point", "nowhere")
        report = validate_definition(defn, ValidationContext())
        codes = [issue.code for issue in report.issues]
        assert "ENTRY_MISSING" in codes

    def test_chat_with_inputs_forbidden(self) -> None:
        defn = WorkflowDefinition(
            workflow_id="demo",
            kind="chat",
            entry_point="greet",
            nodes=[Node(key="greet", type="llm")],
            inputs=[FieldDef(key="q", type=FieldType.str)],
        )
        report = validate_definition(defn, ValidationContext())
        codes = [issue.code for issue in report.issues]
        assert "KIND_INPUTS_FORBIDDEN" in codes

    def test_task_requires_outputs(self) -> None:
        defn = WorkflowDefinition(
            workflow_id="demo",
            kind="task",
            entry_point="greet",
            nodes=[Node(key="greet", type="llm")],
            outputs=[],
        )
        report = validate_definition(defn, ValidationContext())
        codes = [issue.code for issue in report.issues]
        assert "KIND_OUTPUTS_REQUIRED" in codes

    @pytest.mark.parametrize("window", [None, 0, -1])
    def test_memory_window_invalid(self, window: int | None) -> None:
        defn = WorkflowDefinition(
            workflow_id="demo",
            kind="chat",
            entry_point="greet",
            nodes=[Node(key="greet", type="llm")],
            features=FeaturesConfig(
                memory=MemoryConfig(enabled=True, strategy="window", window=window),
            ),
        )
        report = validate_definition(defn, ValidationContext())
        codes = [issue.code for issue in report.issues]
        assert "MEMORY_WINDOW_INVALID" in codes

    def test_memory_on_task_forbidden(self) -> None:
        defn = WorkflowDefinition(
            workflow_id="demo",
            kind="task",
            entry_point="greet",
            nodes=[Node(key="greet", type="llm")],
            outputs=[FieldDef(key="response", type=FieldType.str)],
            features=FeaturesConfig(memory=MemoryConfig(enabled=True)),
        )
        report = validate_definition(defn, ValidationContext())
        codes = [issue.code for issue in report.issues]
        assert "MEMORY_ON_TASK" in codes

    def test_memory_on_chat_allowed(self) -> None:
        defn = WorkflowDefinition(
            workflow_id="demo",
            kind="chat",
            entry_point="greet",
            nodes=[Node(key="greet", type="llm")],
            features=FeaturesConfig(
                memory=MemoryConfig(enabled=True, strategy="window", window=6),
            ),
        )
        report = validate_definition(defn, ValidationContext())
        assert report.ok is True

    def test_fields_depth_invalid(self) -> None:
        leaf = FieldDef(key="leaf", type=FieldType.str)
        depth4 = FieldDef(
            key="l4",
            type=FieldType.object,
            fields=[leaf],
        )
        for _ in range(3):
            depth4 = FieldDef(key="l_up", type=FieldType.object, fields=[depth4])
        defn = WorkflowDefinition(
            workflow_id="demo",
            kind="task",
            entry_point="greet",
            nodes=[Node(key="greet", type="llm")],
            outputs=[depth4],
        )
        report = validate_definition(defn, ValidationContext())
        codes = [issue.code for issue in report.issues]
        assert "FIELDS_DEPTH_INVALID" in codes

    def test_fields_depth_at_limit_ok(self) -> None:
        nested = FieldDef(
            key="level3",
            type=FieldType.object,
            fields=[
                FieldDef(
                    key="inner",
                    type=FieldType.object,
                    fields=[FieldDef(key="leaf", type=FieldType.str)],
                ),
            ],
        )
        defn = WorkflowDefinition(
            workflow_id="demo",
            kind="task",
            entry_point="greet",
            # 终端节点声明同名 outputs，V-23 投影才能唯一命中
            nodes=[Node(key="greet", type="llm", outputs=[nested.model_copy(deep=True)])],
            outputs=[nested],
        )
        report = validate_definition(defn, ValidationContext())
        assert report.ok is True, [issue.message for issue in report.issues]

    def test_json_fields_forbidden(self) -> None:
        bad_field = FieldDef.model_construct(
            key="blob",
            type=FieldType.json,
            required=True,
            default=None,
            description="",
            fields=[FieldDef(key="inner", type=FieldType.str)],
        )
        node = Node.model_construct(
            key="fetch",
            type="http",
            name="",
            inputs={},
            config={},
            outputs=[bad_field],
            is_answer=False,
        )
        defn = WorkflowDefinition(
            workflow_id="demo",
            kind="task",
            entry_point="fetch",
            nodes=[node],
            outputs=[FieldDef(key="response", type=FieldType.str)],
        )
        report = validate_definition(defn, ValidationContext())
        codes = [issue.code for issue in report.issues]
        assert "JSON_FIELDS_FORBIDDEN" in codes

    def test_issue_message_contains_key_and_path(self) -> None:
        defn = _task_definition()
        defn.nodes[0].key = "Bad-Key"
        report = validate_definition(defn, ValidationContext())
        issue = next(i for i in report.issues if i.code == "NODE_KEY_INVALID")
        assert "Bad-Key" in issue.message
        assert issue.path is not None
        assert "nodes" in issue.path
        assert issue.severity is Severity.error


class TestStubCheckers:
    """P2/P4/P5 sub-checkers are pass-through stubs in this milestone."""

    def test_check_structure_valid_definition_returns_empty(self) -> None:
        ctx = ValidationContext()
        assert check_structure(_task_definition(), ctx) == []

    def test_stub_checkers_return_empty(self) -> None:
        defn = _task_definition()
        ctx = ValidationContext()
        assert check_contracts(defn, ctx) == []
        assert check_refs(defn, ctx) == []
        assert check_nesting(defn, ctx) == []
        assert check_publish_gate(defn, ctx) == []

    def test_validate_definition_aggregates_structure_issues(self) -> None:
        defn = _task_definition()
        object.__setattr__(defn, "entry_point", "nowhere")
        object.__setattr__(defn, "outputs", [])
        report = validate_definition(defn, ValidationContext())
        codes = {issue.code for issue in report.issues}
        assert "ENTRY_MISSING" in codes
        assert "KIND_OUTPUTS_REQUIRED" in codes
        assert len(report.to_http_422()) == 2


class TestBaseModelConformance:
    def test_report_is_pydantic_model(self) -> None:
        assert issubclass(ValidationReport, BaseModel)


# --- spec-p2 §5.4：loop 结构规则（保存期，check_structure） --------------------


def _loop_node(key: str = "loop1", config: dict[str, object] | None = None) -> Node:
    return Node(
        key=key,
        type="loop",
        config=config if config is not None else {"items": ["a", "b"], "body": ["m0", "m1"]},
        outputs=[FieldDef(key="collected", type=FieldType.list)],
    )


def _member(key: str) -> Node:
    return Node(key=key, type="llm")


def _loop_definition(nodes: list[Node], edges: list[Edge]) -> WorkflowDefinition:
    return WorkflowDefinition(
        workflow_id="demo",
        kind="task",
        entry_point="seed",
        nodes=[Node(key="seed", type="llm"), *nodes],
        edges=[Edge(source="seed", target=nodes[0].key), *edges],
        outputs=[FieldDef(key="response", type=FieldType.str)],
    )


def _chain(body: list[str]) -> list[Edge]:
    return [Edge(source=body[i], target=body[i + 1]) for i in range(len(body) - 1)]


class TestLoopStructure:
    """Body containment tree + the linear body chain are save-time invariants (§5.4)."""

    @staticmethod
    def _codes(defn: WorkflowDefinition) -> list[str]:
        return [issue.code for issue in check_structure(defn, ValidationContext())]

    def test_declared_chain_is_green(self) -> None:
        defn = _loop_definition(
            [_loop_node(), _member("m0"), _member("m1")],
            [*_chain(["m0", "m1"]), Edge(source="loop1", target="END")],
        )
        assert self._codes(defn) == []

    def test_body_member_must_be_declared(self) -> None:
        defn = _loop_definition(
            [_loop_node(config={"items": [1], "body": ["ghost"]}), _member("m0")],
            [Edge(source="loop1", target="END")],
        )
        issues = check_structure(defn, ValidationContext())
        assert [issue.code for issue in issues] == ["LOOP_MEMBER_MISSING"]
        assert "ghost" in issues[0].message
        assert issues[0].path == ("nodes", "1", "config", "body")

    def test_a_node_cannot_sit_in_two_bodies(self) -> None:
        defn = _loop_definition(
            [
                _loop_node("loop1", {"items": [1], "body": ["m0"]}),
                _loop_node("loop2", {"items": [2], "body": ["m0"]}),
                _member("m0"),
            ],
            [Edge(source="loop1", target="loop2"), Edge(source="loop2", target="END")],
        )
        issues = check_structure(defn, ValidationContext())
        assert [issue.code for issue in issues] == ["LOOP_NESTED_CROSS"]
        assert issues[0].path == ("nodes", "2", "config", "body")

    def test_containment_must_be_a_tree_not_a_cycle(self) -> None:
        defn = _loop_definition(
            [
                _loop_node("loop1", {"items": [1], "body": ["loop2"]}),
                _loop_node("loop2", {"items": [2], "body": ["loop1"]}),
            ],
            [Edge(source="loop1", target="END")],
        )
        assert self._codes(defn).count("LOOP_NESTING_FORBIDDEN") == 2

    def test_self_containing_loop_rejected(self) -> None:
        defn = _loop_definition(
            [_loop_node("loop1", {"items": [1], "body": ["loop1"]})],
            [Edge(source="loop1", target="END")],
        )
        assert "LOOP_NESTING_FORBIDDEN" in self._codes(defn)

    def test_nested_loop_bodies_are_forbidden(self) -> None:
        defn = _loop_definition(
            [
                _loop_node("outer", {"items": [1], "body": ["inner", "after"]}),
                _loop_node("inner", {"items": [2], "body": ["b"]}),
                _member("b"),
                _member("after"),
            ],
            [Edge(source="inner", target="after"), Edge(source="outer", target="END")],
        )
        assert "LOOP_NESTING_FORBIDDEN" in self._codes(defn)

    def test_edge_back_into_the_loop_rejected(self) -> None:
        defn = _loop_definition(
            [_loop_node(), _member("m0"), _member("m1")],
            [*_chain(["m0", "m1"]), Edge(source="m1", target="loop1")],
        )
        issues = check_structure(defn, ValidationContext())
        assert [issue.code for issue in issues] == ["LOOP_EDGE_BACK_TO_LOOP"]
        assert issues[0].path == ("edges", "2")

    def test_edge_back_into_an_enclosing_loop_rejected(self) -> None:
        defn = _loop_definition(
            [
                _loop_node("outer", {"items": [1], "body": ["inner", "after"]}),
                _loop_node("inner", {"items": [2], "body": ["b"]}),
                _member("b"),
                _member("after"),
            ],
            [Edge(source="b", target="outer"), Edge(source="outer", target="END")],
        )
        assert "LOOP_NESTING_FORBIDDEN" in self._codes(defn)

    def test_body_fanout_rejected(self) -> None:
        defn = _loop_definition(
            [_loop_node(config={"items": [1], "body": ["m0", "m1", "m2"]}), _member("m0"), _member("m1"), _member("m2")],
            [*_chain(["m0", "m1"]), Edge(source="m0", target="m2"), Edge(source="loop1", target="END")],
        )
        issues = check_structure(defn, ValidationContext())
        assert [issue.code for issue in issues] == ["LOOP_BODY_FANOUT"]
        assert issues[0].path == ("edges", "2")

    def test_conditional_body_edge_is_supported(self) -> None:
        defn = _loop_definition(
            [_loop_node(), _member("m0"), _member("m1")],
            [
                Edge(
                    source="m0",
                    target="m1",
                    condition=ConditionTree(op=ConditionOp.truthy, left={"ref": ["input", "q"]}),
                ),
                Edge(source="loop1", target="END"),
            ],
        )
        assert self._codes(defn) == []

    def test_edge_leaving_the_body_rejected(self) -> None:
        defn = _loop_definition(
            [_loop_node(), _member("m0"), _member("m1"), _member("tail")],
            [Edge(source="m0", target="m1"), Edge(source="m1", target="tail"), Edge(source="loop1", target="tail")],
        )
        assert self._codes(defn) == ["LOOP_BODY_INVALID"]

    def test_loop_exit_must_be_single_and_unconditional(self) -> None:
        doubled = _loop_definition(
            [_loop_node(), _member("m0"), _member("m1"), _member("tail")],
            [
                *_chain(["m0", "m1"]),
                Edge(source="loop1", target="tail"),
                Edge(source="loop1", target="END"),
            ],
        )
        assert self._codes(doubled) == ["LOOP_BODY_FANOUT"]
        conditional = _loop_definition(
            [_loop_node(), _member("m0"), _member("m1"), _member("tail")],
            [
                *_chain(["m0", "m1"]),
                Edge(
                    source="loop1",
                    target="tail",
                    condition=ConditionTree(op=ConditionOp.truthy, left={"ref": ["input", "q"]}),
                ),
            ],
        )
        assert self._codes(conditional) == ["LOOP_BODY_FANOUT"]

    def test_nested_loop_exit_is_a_single_unconditional_edge(self) -> None:
        defn = _loop_definition(
            [
                _loop_node("outer", {"items": [1], "body": ["inner", "after"]}),
                _loop_node("inner", {"items": [2], "body": ["b"]}),
                _member("b"),
                _member("after"),
            ],
            [
                Edge(source="inner", target="after"),
                Edge(source="inner", target="END"),
                Edge(source="outer", target="END"),
            ],
        )
        assert "LOOP_NESTING_FORBIDDEN" in self._codes(defn)
        assert "LOOP_BODY_FANOUT" in self._codes(defn)

    def test_non_list_body_is_rejected_at_save(self) -> None:
        """Malformed body is a structured save error before node construction."""
        defn = _loop_definition(
            [_loop_node(config={"items": [1], "body": "m0"}), _member("m0")],
            [Edge(source="loop1", target="END")],
        )
        assert self._codes(defn) == ["LOOP_BODY_INVALID"]
