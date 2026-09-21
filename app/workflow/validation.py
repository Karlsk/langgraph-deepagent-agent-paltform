"""Save/publish-time validation for workflow DSL definitions (CONTRACT v2 §4.5).

Single entry point is `validate_definition`: it runs the sub-checkers in a
frozen order and aggregates issues into a structured `ValidationReport`.
Any error-severity issue must surface as a hard 422 at the API layer via
`ValidationReport.to_http_422` (AD-V2-16).

In this milestone (spec-p1) only `check_structure` carries rules; the other
sub-checkers are pass-through stubs landing with their owner specs
(check_contracts/check_refs -> spec-p2, check_nesting -> spec-p4,
check_publish_gate -> spec-p5).
"""

from collections.abc import Callable, Iterator
from enum import StrEnum

from pydantic import BaseModel, Field

from app.workflow.dsl import (
    NODE_KEY_RE,
    FieldDef,
    FieldType,
    WorkflowDefinition,
)

MAX_FIELDS_DEPTH = 3  # nested FieldDef depth cap, aligned with ref MAX_DEPTH (§4.3)


class Severity(StrEnum):
    """Issue severity: error blocks save/publish, warning requires review only."""

    error = "error"
    warning = "warning"


class Phase(StrEnum):
    """Validation phase the report was produced in."""

    save = "save"
    publish = "publish"
    migrate = "migrate"


class ValidationIssue(BaseModel):
    """A single rule violation located in the DSL document."""

    code: str  # ISSUE_CODES frozen enum
    message: str  # node key + full path + violated rule (Chinese per contract)
    path: tuple[str, ...] | None = None  # DSL locator, e.g. ("nodes", "3", "inputs", "url")
    severity: Severity = Severity.error
    phase: Phase = Phase.save


ISSUE_CODES: frozenset[str] = frozenset({
    # Structure codes defined by spec-p1.
    "NODE_KEY_INVALID", "NODE_KEY_DUP", "ENTRY_MISSING", "KIND_INPUTS_FORBIDDEN",
    "KIND_OUTPUTS_REQUIRED", "SECRET_PLAINTEXT", "SECRET_REF_AMBIGUOUS",
    "MEMORY_WINDOW_INVALID", "MEMORY_ON_TASK", "FIELDS_DEPTH_INVALID",
    "JSON_FIELDS_FORBIDDEN",
    # Reference rules defined by spec-p2 section 4.
    "REF_NOT_FOUND", "REF_DEPTH_EXCEEDED", "REF_TYPE_INCOMPATIBLE",
    "REF_DOWNSTREAM", "REF_SIBLING_INVISIBLE", "REF_LOOP_SCOPE",
    "JSON_BLACKBOX_PATH", "WHILE_MAX_ITERATIONS_REQUIRED",
    "CHECK_BEFORE_FIRST_SCOPE", "LOOP_MEMBER_MISSING", "LOOP_NESTED_CROSS",
    "LOOP_EDGE_BACK_TO_LOOP", "LOOP_BODY_FANOUT",
    # Node contract codes defined by spec-p2 section 3.5 and section 4.8.
    "PYTHON_MAIN_MISSING", "PYTHON_PARAMS_MISMATCH", "PYTHON_RETURN_KEYS",
    "NODE_INPUTS_UNKNOWN_KEY",
    # Nesting rules defined by spec-p4.
    "NEST_CHAT_FORBIDDEN", "NEST_CYCLE", "NEST_DEPTH", "SUBWORKFLOW_NOT_FOUND",
    "MAPPING_MISSING_FIELD", "MAPPING_EXTRA_KEY",
    # Publish gate codes defined by spec-p5.
    "PUBLISH_OUTPUTS_INCOMPLETE", "PUBLISH_DEP_NOT_PUBLISHED", "ANSWER_OUTLET_MISSING",
    # Neo4j node codes defined by spec-p7.
    "NEO4J_FUNCTION_UNKNOWN", "NEO4J_GRAPH_DB_INVALID", "NEO4J_INPUTS_MISSING",
    "NEO4J_OUTPUTS_SHAPE",
    # State, assign, merge and dispatch-cycle codes defined by spec-p8.
    "STATE_UNDECLARED_WRITE", "STATE_REDUCER_TYPE_MISMATCH", "STATE_WRITE_OUTSIDE_ASSIGN",
    "STATE_PARALLEL_LAST", "CYCLE_NO_CONDITIONAL_EXIT", "CYCLE_UNCONDITIONAL_EXIT",
    "CYCLE_MEMBER_INVISIBLE", "MAX_CYCLES_RANGE", "MERGE_STRATEGY_UNKNOWN",
    "MERGE_OUTPUTS_SHAPE",
})


class ValidationReport(BaseModel):
    """Aggregated validation outcome; errors map to a hard HTTP 422."""

    issues: list[ValidationIssue] = Field(default_factory=list)

    @property
    def ok(self) -> bool:
        """True when no error-severity issue was reported."""
        return not any(issue.severity is Severity.error for issue in self.issues)

    def by_severity(self, s: Severity) -> list[ValidationIssue]:
        """Return all issues with the given severity, in report order."""
        return [issue for issue in self.issues if issue.severity is s]

    def to_http_422(self) -> list[dict[str, str]]:
        """Serialize error-severity issues as FastAPI 422 detail payloads."""
        return [
            {
                "field": "/".join(issue.path) if issue.path else "",
                "message": issue.message,
                "code": issue.code,
            }
            for issue in self.issues
            if issue.severity is Severity.error
        ]


class WorkflowMeta(BaseModel):
    """Host-side facts about a referenced workflow (the engine never queries the DB)."""

    workflow_id: str
    kind: str
    inputs: list[FieldDef] = Field(default_factory=list)
    versions: list[int] = Field(default_factory=list)
    status: str = "draft"


class ValidationContext(BaseModel):
    """Validation run parameters supplied by the host (phase + cross-flow facts)."""

    phase: Phase = Phase.save
    known_workflows: dict[str, WorkflowMeta] = Field(default_factory=dict)
    chat_workflow_ids: set[str] = Field(default_factory=set)


def validate_definition(
    defn: WorkflowDefinition,
    ctx: ValidationContext,
) -> ValidationReport:
    """Save/publish-time validation entry point.

    Runs the sub-checkers in frozen order and aggregates their issues:
    1. check_structure (spec-p1)  2. check_contracts (node inputs/AST/outputs)
    3. check_refs (spec-p2 §4)  4. check_nesting (spec-p4 rules)
    5. check_publish_gate (phase=publish only).
    Any error-severity issue -> hard 422 at the API layer.
    """
    issues: list[ValidationIssue] = []
    for checker in (check_structure, check_contracts, check_refs, check_nesting):
        issues.extend(checker(defn, ctx))
    if ctx.phase is Phase.publish:
        issues.extend(check_publish_gate(defn, ctx))
    return ValidationReport(issues=issues)


def _structure_rules() -> list[Callable[[WorkflowDefinition], list[ValidationIssue]]]:
    return [
        _check_node_keys,
        _check_entry_point,
        _check_kind_contracts,
        _check_secrets,
        _check_memory,
        _check_field_defs,
    ]


def check_structure(
    defn: WorkflowDefinition,
    ctx: ValidationContext,  # noqa: ARG001 (frozen signature)
) -> list[ValidationIssue]:
    """Structural rules of the DSL skeleton (spec-p1)."""
    issues: list[ValidationIssue] = []
    for rule in _structure_rules():
        issues.extend(rule(defn))
    return issues


def check_contracts(
    defn: WorkflowDefinition,
    ctx: ValidationContext,  # noqa: ARG001 (frozen signature)
) -> list[ValidationIssue]:
    """Node inputs/AST/outputs contract checks. Landed with spec-p2."""
    return []


def check_refs(
    defn: WorkflowDefinition,
    ctx: ValidationContext,  # noqa: ARG001 (frozen signature)
) -> list[ValidationIssue]:
    """Reference visibility rules (spec-p2 §4). Landed with spec-p2."""
    return []


def check_nesting(
    defn: WorkflowDefinition,
    ctx: ValidationContext,  # noqa: ARG001 (frozen signature)
) -> list[ValidationIssue]:
    """Subworkflow nesting rules (spec-p4). Landed with spec-p4."""
    return []


def check_publish_gate(
    defn: WorkflowDefinition,
    ctx: ValidationContext,  # noqa: ARG001 (frozen signature)
) -> list[ValidationIssue]:
    """Publish gate checks (spec-p5). Landed with spec-p5."""
    return []


def _check_node_keys(defn: WorkflowDefinition) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    seen: set[str] = set()
    for i, node in enumerate(defn.nodes):
        if not NODE_KEY_RE.match(node.key):
            issues.append(
                ValidationIssue(
                    code="NODE_KEY_INVALID",
                    message=(
                        f"节点 key {node.key!r} 非法（nodes/{i}）："
                        f"必须匹配 {NODE_KEY_RE.pattern}"
                    ),
                    path=("nodes", str(i), "key"),
                ),
            )
        if node.key in seen:
            issues.append(
                ValidationIssue(
                    code="NODE_KEY_DUP",
                    message=f"节点 key {node.key!r} 重复（nodes/{i}），key 必须唯一",
                    path=("nodes", str(i), "key"),
                ),
            )
        seen.add(node.key)
    return issues


def _check_entry_point(defn: WorkflowDefinition) -> list[ValidationIssue]:
    if defn.entry_point in {node.key for node in defn.nodes}:
        return []
    return [
        ValidationIssue(
            code="ENTRY_MISSING",
            message=(
                f"入口节点 {defn.entry_point!r} 不存在（entry_point），"
                f"可用节点：{sorted(node.key for node in defn.nodes)}"
            ),
            path=("entry_point",),
        ),
    ]


def _check_kind_contracts(defn: WorkflowDefinition) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    if defn.kind == "chat" and defn.inputs:
        issues.append(
            ValidationIssue(
                code="KIND_INPUTS_FORBIDDEN",
                message=(
                    f"kind=chat 不允许声明 inputs（{len(defn.inputs)} 个，inputs/0），"
                    "chat 仅经会话 query 入参"
                ),
                path=("inputs", "0"),
            ),
        )
    if defn.kind == "task" and not defn.outputs:
        issues.append(
            ValidationIssue(
                code="KIND_OUTPUTS_REQUIRED",
                message="kind=task 必须声明非空 outputs（类型化输出契约）",
                path=("outputs",),
            ),
        )
    return issues


def _check_secrets(defn: WorkflowDefinition) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for name, secret in defn.secrets.items():
        # Defensive: pydantic (SecretRef extra="forbid" + exactly-one validator)
        # already rejects these shapes at parse time; kept so a future model
        # relaxation cannot silently admit plaintext secrets.
        extra = secret.model_extra or {}
        if "value" in extra:
            issues.append(
                ValidationIssue(
                    code="SECRET_PLAINTEXT",
                    message=f"密钥 {name!r} 含明文 value 字段，只允许 env/provider 引用",
                    path=("secrets", name),
                ),
            )
        if secret.env is not None and secret.provider is not None:
            issues.append(
                ValidationIssue(
                    code="SECRET_REF_AMBIGUOUS",
                    message=f"密钥 {name!r} 同时声明 env 与 provider，必须二选一",
                    path=("secrets", name),
                ),
            )
    return issues


def _check_memory(defn: WorkflowDefinition) -> list[ValidationIssue]:
    memory = defn.features.memory
    if memory is None:
        return []
    issues: list[ValidationIssue] = []
    if defn.kind == "task" and memory.enabled:
        issues.append(
            ValidationIssue(
                code="MEMORY_ON_TASK",
                message="features.memory 仅允许 kind=chat 使用，task 无会话记忆",
                path=("features", "memory"),
            ),
        )
    if memory.enabled and memory.strategy == "window" and (
        memory.window is None or memory.window < 1
    ):
        issues.append(
            ValidationIssue(
                code="MEMORY_WINDOW_INVALID",
                message="features.memory.strategy=window 时 window 必填且必须大于 0",
                path=("features", "memory", "window"),
            ),
        )
    return issues


def _walk_field_defs(
    field: FieldDef,
    path: tuple[str, ...],
    depth: int,
) -> Iterator[tuple[tuple[str, ...], FieldDef, int]]:
    yield path, field, depth
    for j, child in enumerate(field.fields or []):
        yield from _walk_field_defs(child, (*path, "fields", str(j)), depth + 1)


def _iter_declared_fields(
    defn: WorkflowDefinition,
) -> Iterator[tuple[tuple[str, ...], FieldDef, int]]:
    for i, field in enumerate(defn.inputs):
        yield from _walk_field_defs(field, ("inputs", str(i)), 1)
    for i, field in enumerate(defn.outputs):
        yield from _walk_field_defs(field, ("outputs", str(i)), 1)
    for ni, node in enumerate(defn.nodes):
        for fi, field in enumerate(node.outputs):
            yield from _walk_field_defs(field, ("nodes", str(ni), "outputs", str(fi)), 1)


def _check_field_defs(defn: WorkflowDefinition) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    for path, field, depth in _iter_declared_fields(defn):
        if field.type is FieldType.json and field.fields:
            issues.append(
                ValidationIssue(
                    code="JSON_FIELDS_FORBIDDEN",
                    message=(
                        f"type=json 的字段 {field.key!r} 为黑盒（{'/'.join(path)}），"
                        "禁止声明 fields；拆字段须经 python 节点投影"
                    ),
                    path=path,
                ),
            )
        if depth > MAX_FIELDS_DEPTH:
            issues.append(
                ValidationIssue(
                    code="FIELDS_DEPTH_INVALID",
                    message=(
                        f"字段 {field.key!r} 嵌套深度 {depth} 超过上限 "
                        f"{MAX_FIELDS_DEPTH}（{'/'.join(path)}）"
                    ),
                    path=path,
                ),
            )
    return issues
