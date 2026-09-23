"""Save/publish-time validation for workflow DSL definitions (CONTRACT v2 §4.5).

Single entry point is `validate_definition`: it runs the sub-checkers in a
frozen order and aggregates issues into a structured `ValidationReport`.
Any error-severity issue must surface as a hard 422 at the API layer via
`ValidationReport.to_http_422` (AD-V2-16).

Rules landed so far: `check_structure` (spec-p1) and `check_contracts` (spec-p2
python code contract + inputs registry + V-23 output projection) plus
`check_refs` (spec-p2 §4 eight reference rules). The remaining sub-checkers are
pass-through stubs landing with their owner specs (check_nesting -> spec-p4,
check_publish_gate -> spec-p5).
"""

from __future__ import annotations

import ast
from collections.abc import Callable, Iterator, Mapping, Sequence
from enum import StrEnum
from typing import Any, NamedTuple

from pydantic import BaseModel, Field

from app.workflow.dsl import (
    NODE_KEY_RE,
    Edge,
    FieldDef,
    FieldType,
    Node,
    WorkflowDefinition,
)
from app.workflow.value_resolver import extract_ref_paths
from app.workflow.var_pool import RESERVED_ROOTS, RefPath

MAX_FIELDS_DEPTH = 3  # nested FieldDef depth cap, aligned with ref MAX_DEPTH (§4.3)

END_LITERAL = "END"  # the only non-node edge target (dsl.Edge)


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
    # Output projection code (CONTRACT v2.2.1, V-23).
    "OUTPUT_KEY_UNPROJECTED",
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
        _check_loop_structure,
    ]


def check_structure(
    defn: WorkflowDefinition,
    ctx: ValidationContext,  # noqa: ARG001 (frozen signature)
) -> list[ValidationIssue]:
    """Structural rules of the DSL skeleton (spec-p1 + loop 编排 §5.4)."""
    issues: list[ValidationIssue] = []
    for rule in _structure_rules():
        issues.extend(rule(defn))
    return issues


def check_contracts(
    defn: WorkflowDefinition,
    ctx: ValidationContext,  # noqa: ARG001 (frozen signature)
) -> list[ValidationIssue]:
    """Node inputs/AST/outputs contract checks (spec-p2 §3.5/§4.8) + V-23 projection.

    Three parts: the python node's code contract (``def main`` presence,
    ``main`` params vs ``inputs`` keys, literal ``return`` keys outside the
    declared outputs), the §3.5 inputs registry (NODE_INPUTS_UNKNOWN_KEY,
    llm/http/react only) and the V-23 same-name output projection
    (OUTPUT_KEY_UNPROJECTED when a flow-level outputs key does not hit exactly
    one terminal node's effective contract).
    """
    issues: list[ValidationIssue] = []
    for i, node in enumerate(defn.nodes):
        if node.type == "python":
            issues.extend(_check_python_contract(node, i))
        issues.extend(_check_inputs_registry(node, i))
    issues.extend(_check_output_projection(defn))
    return issues


def check_refs(
    defn: WorkflowDefinition,
    ctx: ValidationContext,  # noqa: ARG001 (frozen signature)
) -> list[ValidationIssue]:
    """Reference visibility rules (spec-p2 §4, eight rules).

    1 existence (+ §3.4 depth half -> REF_DEPTH_EXCEEDED), 2 type matrix
    (REF_TYPE_INCOMPATIBLE), 3 topology (REF_DOWNSTREAM / REF_SIBLING_INVISIBLE),
    4 loop scope (REF_LOOP_SCOPE / CHECK_BEFORE_FIRST_SCOPE), 5 json blackbox
    (JSON_BLACKBOX_PATH),
    6 while needs max_iterations (WHILE_MAX_ITERATIONS_REQUIRED), 7 templates and
    ``{ref}`` share one collection pipeline (:func:`extract_ref_paths`),
    8 dispatch-cycle scope (CONTRACT V-22 codes: intra-cycle -> REF_DOWNSTREAM
    judged by the single-round expansion order, outside-cycle non-exit member ->
    CYCLE_MEMBER_INVISIBLE).
    """
    scope = _RefScope.build(defn)
    issues = _check_loop_configs(defn)
    for site in _iter_ref_sites(defn):
        issues.extend(_check_ref_site(defn, scope, site))
    return issues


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


def _check_loop_structure(defn: WorkflowDefinition) -> list[ValidationIssue]:
    """Loop 编排的保存期结构规则（spec-p2 §5.4 / CONTRACT §6 裁决 4）.

    三条不变量，与 graph_builder 的编译期守卫一一对应（编译期抛
    WorkflowValidationError，保存期必须以同样的口径拦成 422）：

    1. body 包含树：成员必须是已声明节点（LOOP_MEMBER_MISSING）；一个节点只能属于
       一个 body，包含关系不得成环（LOOP_NESTED_CROSS）；
    2. 回边由编译器合成：body 内不得声明指回自身或任意外层 loop 的边
       （LOOP_EDGE_BACK_TO_LOOP）；
    3. body 是线性链、loop 出口唯一且无条件：其余形态一律 LOOP_BODY_FANOUT。
    """
    index = {node.key: i for i, node in enumerate(defn.nodes)}
    bodies = _raw_loop_bodies(defn)
    owner: dict[str, str] = {}
    issues: list[ValidationIssue] = []
    for key, members in bodies.items():
        locator = ("nodes", str(index[key]), "config", "body")
        for member in members:
            if member not in index:
                issues.append(
                    ValidationIssue(
                        code="LOOP_MEMBER_MISSING",
                        message=f"loop 节点 {key!r} 的 body 成员 {member!r} 不是已声明的节点（{'/'.join(locator)}，§5.4）",
                        path=locator,
                    )
                )
                continue
            previous = owner.get(member)
            if previous is None:
                owner[member] = key
            elif previous != key:
                issues.append(
                    ValidationIssue(
                        code="LOOP_NESTED_CROSS",
                        message=(
                            f"节点 {member!r} 同时属于 loop {previous!r} 与 {key!r} 的 body："
                            f"嵌套必须是包含树，不允许交叉包含（{'/'.join(locator)}，§5.4）"
                        ),
                        path=locator,
                    )
                )
    issues.extend(_loop_nesting_cycles(defn, index, bodies))
    issues.extend(_loop_edge_issues(defn, bodies, owner))
    return issues


def _loop_nesting_cycles(
    defn: WorkflowDefinition,
    index: Mapping[str, int],
    bodies: Mapping[str, list[str]],
) -> list[ValidationIssue]:
    """One LOOP_NESTED_CROSS per loop sitting on a body-containment cycle (§5.4)."""
    parent = {member: key for key, members in bodies.items() for member in members if member in bodies}
    issues: list[ValidationIssue] = []
    for key in bodies:
        seen: set[str] = set()
        cursor = key
        chain = [cursor]
        while cursor in parent and cursor not in seen:
            seen.add(cursor)
            cursor = parent[cursor]
            chain.append(cursor)
        if cursor not in seen:
            continue
        locator = ("nodes", str(index[key]), "config", "body")
        issues.append(
            ValidationIssue(
                code="LOOP_NESTED_CROSS",
                message=(
                    f"loop 节点 {key!r} 处在 body 包含环上：{' -> '.join(chain)}"
                    f"（{'/'.join(locator)}，§5.4 嵌套必须是包含树）"
                ),
                path=locator,
            )
        )
    return issues


def _loop_edge_issues(
    defn: WorkflowDefinition,
    bodies: Mapping[str, list[str]],
    owner: Mapping[str, str],
) -> list[ValidationIssue]:
    """Rules 2/3 of :func:`_check_loop_structure`, judged per declared edge."""
    out_edges: dict[str, list[tuple[int, Edge]]] = {}
    for i, edge in enumerate(defn.edges):
        out_edges.setdefault(edge.source, []).append((i, edge))
    issues: list[ValidationIssue] = []
    for key, members in bodies.items():
        exits = out_edges.get(key, [])
        if exits:
            bad = next(
                ((i, edge) for i, edge in exits if edge.condition is not None or edge.target != exits[0][1].target),
                None,
            )
            if bad is not None:
                issues.append(
                    ValidationIssue(
                        code="LOOP_BODY_FANOUT",
                        message=(
                            f"loop 节点 {key!r} 的出口必须是单条无条件边（游标 router 独占分支），"
                            f"实际为 {bad[1].source} -> {bad[1].target}"
                            f"（edges/{bad[0]}，§5.2/§5.4）"
                        ),
                        path=("edges", str(bad[0])),
                    )
                )
        for position, member in enumerate(members):
            expected = members[position + 1] if position + 1 < len(members) else None
            enclosing = _enclosing_loops(member, owner)
            for i, edge in out_edges.get(member, []):
                if edge.target in enclosing:
                    issues.append(
                        ValidationIssue(
                            code="LOOP_EDGE_BACK_TO_LOOP",
                            message=(
                                f"边 {edge.source} -> {edge.target} 回流到 loop 自身：迭代回边由编译器合成，"
                                f"不得声明（edges/{i}，§5.4）"
                            ),
                            path=("edges", str(i)),
                        )
                    )
                    continue
                if member in bodies:
                    continue  # 嵌套 loop 的出边是它自己的出口，已在上面判定
                if edge.condition is not None or edge.target != expected:
                    issues.append(
                        ValidationIssue(
                            code="LOOP_BODY_FANOUT",
                            message=(
                                f"loop 节点 {key!r} 的 body 必须是线性链 {members}："
                                f"{member!r} 只能无条件流向 {expected!r}，实际为 {edge.target!r}"
                                f"（edges/{i}，§5.4；P2 保存期拒绝 body 内 fan-out）"
                            ),
                            path=("edges", str(i)),
                        )
                    )
    return issues


def _enclosing_loops(member: str, owner: Mapping[str, str]) -> set[str]:
    """Every loop whose body transitively contains ``member`` (self-cycles stop)."""
    enclosing: set[str] = set()
    cursor = owner.get(member)
    while cursor is not None and cursor not in enclosing:
        enclosing.add(cursor)
        cursor = owner.get(cursor)
    return enclosing


def _raw_loop_bodies(defn: WorkflowDefinition) -> dict[str, list[str]]:
    """Declared body members per loop node, unfiltered (§5.1: never edge-inferred).

    A malformed ``body`` (missing / not a list) is skipped on purpose: shape
    errors belong to ``LoopConfig``, this rule only judges declared membership.
    """
    bodies: dict[str, list[str]] = {}
    for node in defn.nodes:
        if node.type != "loop":
            continue
        body = node.config.get("body")
        if isinstance(body, list):
            bodies[node.key] = [member for member in body if isinstance(member, str)]
    return bodies


def _iter_scope_returns(node: ast.AST) -> Iterator[ast.Return]:
    """Yield ``return`` statements of one scope, skipping nested scopes."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Lambda):
            continue
        if isinstance(child, ast.Return):
            yield child
        yield from _iter_scope_returns(child)


def _check_python_contract(node: Node, index: int) -> list[ValidationIssue]:
    """Python code contract (spec-p2 TC-P2-07): main / params / literal return keys."""
    path = ("nodes", str(index), "config", "code")
    locator = "/".join(path)
    code = node.config.get("code")
    if not isinstance(code, str):
        return [
            ValidationIssue(
                code="PYTHON_MAIN_MISSING",
                message=(
                    f"节点 {node.key!r} 的 config.code 缺失或非字符串（{locator}），"
                    "无法确认 def main 定义"
                ),
                path=path,
            ),
        ]
    try:
        tree = ast.parse(code)
    except SyntaxError as exc:
        return [
            ValidationIssue(
                code="PYTHON_MAIN_MISSING",
                message=(
                    f"节点 {node.key!r} 的代码无法解析（{locator}，SyntaxError 第 {exc.lineno} 行："
                    f"{exc.msg}），无法确认 def main 定义"
                ),
                path=path,
            ),
        ]
    main_fn = next(
        (item for item in ast.walk(tree) if isinstance(item, ast.FunctionDef) and item.name == "main"),
        None,
    )
    if main_fn is None:
        return [
            ValidationIssue(
                code="PYTHON_MAIN_MISSING",
                message=(
                    f"节点 {node.key!r} 未定义 def main（{locator}）："
                    "python 节点代码必须定义 main(...)"
                ),
                path=path,
            ),
        ]
    issues: list[ValidationIssue] = []
    args = main_fn.args
    param_names = [arg.arg for arg in [*args.posonlyargs, *args.args, *args.kwonlyargs]]
    expected, actual = set(node.inputs), set(param_names)
    if expected != actual:
        parts: list[str] = []
        if expected - actual:
            parts.append(f"缺少形参: {sorted(expected - actual)}")
        if actual - expected:
            parts.append(f"多余形参: {sorted(actual - expected)}")
        issues.append(
            ValidationIssue(
                code="PYTHON_PARAMS_MISMATCH",
                message=(
                    f"节点 {node.key!r} 的 main() 形参与 inputs key 不一致（{locator}）："
                    f"{'；'.join(parts)}"
                ),
                path=path,
            ),
        )
    declared_keys = {field.key for field in node.outputs}
    stray: list[str] = []
    for stmt in _iter_scope_returns(main_fn):
        if not isinstance(stmt.value, ast.Dict):
            continue
        for key_node in stmt.value.keys:
            if isinstance(key_node, ast.Constant) and isinstance(key_node.value, str):
                if key_node.value not in declared_keys and key_node.value not in stray:
                    stray.append(key_node.value)
    if stray:
        issues.append(
            ValidationIssue(
                code="PYTHON_RETURN_KEYS",
                message=(
                    f"节点 {node.key!r} 的 return 字面量 key 超出声明 outputs（{locator}）："
                    f"{sorted(stray)}，动态拼装的 key 须经 outputs 显式声明"
                ),
                path=path,
            ),
        )
    return issues


# --- §3.5 inputs registry + V-23 output projection (check_contracts) --------

# §3.5 登记表：只有 llm/http/react 的 inputs 键集是封闭的（python 形参=键，
# loop 见 §5，subworkflow 见 spec-p4，插件类型不受限 R4）。同一张表充当规则 2
# 的类型矩阵：仅「直接 {ref} 叶子」参与类型校验（模板一律 str 化，§4.3）。
INPUT_PARAM_TYPES: dict[str, dict[str, frozenset[FieldType]]] = {
    "llm": {
        "system_prompt": frozenset({FieldType.str}),
        "user_prompt": frozenset({FieldType.str}),
        "messages": frozenset({FieldType.list, FieldType.json}),
    },
    "http": {
        "url": frozenset({FieldType.str}),
        "method": frozenset({FieldType.str}),
        "headers": frozenset({FieldType.object, FieldType.json}),
        "body": frozenset(FieldType),  # 请求体任意形状透传
        "params": frozenset({FieldType.object, FieldType.json}),
        "query": frozenset({FieldType.object, FieldType.json}),
    },
    "react": {
        "system_prompt": frozenset({FieldType.str}),
        "user_prompt": frozenset({FieldType.str}),
        "messages": frozenset({FieldType.list, FieldType.json}),
        "tools": frozenset({FieldType.list, FieldType.json}),
    },
}

# 各节点类型未声明 outputs 时的冻结默认契约（§3.5 / CONTRACT §11.3），与
# nodes/{llm,http,react,loop}_node.py 的 DEFAULT_OUTPUTS 同形。本表是保存期引用校验
# 与 V-23 投影的唯一依据（validation 不得 import nodes/*，CONTRACT §3 依赖
# 方向），两侧一致性由 test_validation_refs.py 的漂移用例锁住。
DEFAULT_NODE_OUTPUTS: dict[str, list[FieldDef]] = {
    "llm": [
        FieldDef(key="response", type=FieldType.str),
        FieldDef(key="model", type=FieldType.str),
        FieldDef(
            key="tokens",
            type=FieldType.object,
            fields=[
                FieldDef(key="in", type=FieldType.int),
                FieldDef(key="out", type=FieldType.int),
                FieldDef(key="total", type=FieldType.int),
            ],
        ),
    ],
    "http": [
        FieldDef(key="status_code", type=FieldType.int),
        FieldDef(key="url", type=FieldType.str),
        FieldDef(key="response", type=FieldType.json),
    ],
    "react": [
        FieldDef(key="result", type=FieldType.str),
        FieldDef(key="messages", type=FieldType.list),
    ],
    "loop": [FieldDef(key="collected", type=FieldType.list)],
}


def effective_outputs(node: Node) -> list[FieldDef]:
    """The outputs contract actually in force for ``node`` (§4.8).

    A non-empty declared list wins; an empty one falls back to the node type's
    frozen defaults, mirroring the factory's ``outputs=node.outputs or None`` —
    an *undeclared* contract must not disable the defaults. Unknown (plugin)
    types have no defaults.
    """
    return node.outputs or DEFAULT_NODE_OUTPUTS.get(node.type, [])


def _ref_type_compatible(accepted: frozenset[FieldType], actual: FieldType) -> bool:
    """Rule-2 matrix cell: membership, with int -> float widening as the only relaxation."""
    return actual in accepted or (FieldType.float in accepted and actual is FieldType.int)


def _check_inputs_registry(node: Node, index: int) -> list[ValidationIssue]:
    """§3.5: closed inputs key set for llm/http/react (other types are unconstrained)."""
    known = INPUT_PARAM_TYPES.get(node.type)
    if known is None:
        return []
    return [
        ValidationIssue(
            code="NODE_INPUTS_UNKNOWN_KEY",
            message=(
                f"节点 {node.key!r} 的 inputs 键 {key!r} 不在 {node.type} 的登记表内"
                f"（nodes/{index}/inputs/{key}，§3.5 可用键：{sorted(known)}）"
            ),
            path=("nodes", str(index), "inputs", key),
        )
        for key in node.inputs
        if key not in known
    ]


def _terminal_nodes(defn: WorkflowDefinition) -> list[Node]:
    """Nodes with no out-edge to another node (an END edge does not disqualify)."""
    non_terminal = {edge.source for edge in defn.edges if edge.target != END_LITERAL}
    return [node for node in defn.nodes if node.key not in non_terminal]


def _check_output_projection(defn: WorkflowDefinition) -> list[ValidationIssue]:
    """V-23: every flow-level outputs key hits exactly one terminal node's contract."""
    terminals = _terminal_nodes(defn)
    issues: list[ValidationIssue] = []
    for i, declared in enumerate(defn.outputs):
        hits = [
            node.key
            for node in terminals
            if any(item.key == declared.key for item in effective_outputs(node))
        ]
        if len(hits) == 1:
            continue
        reason = (
            "未在任一终端节点的 outputs 契约中出现"
            if not hits
            else f"在多个终端节点中重复出现：{hits}"
        )
        issues.append(
            ValidationIssue(
                code="OUTPUT_KEY_UNPROJECTED",
                message=(
                    f"流级 outputs 键 {declared.key!r} {reason}"
                    f"（outputs/{i}，V-23 同名投影要求唯一命中；终端节点："
                    f"{[node.key for node in terminals]}）"
                ),
                path=("outputs", str(i)),
            ),
        )
    return issues


# --- spec-p2 §4：引用收集与八条规则 -----------------------------------------

_SYS_BOOTSTRAP_KEYS: frozenset[str] = frozenset({"trace_id", "run_id", "started_at"})
_SYS_CHAT_KEYS: frozenset[str] = frozenset({"history", "history_text"})  # V-12
_SYS_LOOP_KEYS: frozenset[str] = frozenset({"iteration_index", "iteration_item"})
_LOOP_REF_CONFIG_KEYS: tuple[str, ...] = ("items", "exit_when", "while")
# do-while 语义（§5.3）：这两个通道在每轮 body 之后求值，故可见 body outputs。
_LOOP_LATE_CONFIG_KEYS: frozenset[str] = frozenset({"exit_when", "while"})


class _RefSite(NamedTuple):
    """One collected reference plus everything the eight rules need to judge it."""

    path: tuple[str, ...]  # DSL locator of the value holding the reference
    ref: RefPath
    owner: str  # node key holding the reference (an edge contributes its source)
    param: str | None  # top-level inputs key, when the site is a node input
    direct: bool  # True when the value is a bare ``{ref: [...]}`` leaf (rule 2)
    late: bool  # True for loop exit_when/while (evaluated after the body)


def _iter_ref_sites(defn: WorkflowDefinition) -> Iterator[_RefSite]:
    """Collect every save-time visible reference (rule 7: one pipeline, both syntaxes)."""
    for i, node in enumerate(defn.nodes):
        for key, value in node.inputs.items():
            yield from _sites_in(value, ("nodes", str(i), "inputs", key), node.key, key)
        if node.type == "loop":
            for cfg_key in _LOOP_REF_CONFIG_KEYS:
                if cfg_key in node.config:
                    yield from _sites_in(
                        node.config[cfg_key],
                        ("nodes", str(i), "config", cfg_key),
                        node.key,
                        None,
                        late=cfg_key in _LOOP_LATE_CONFIG_KEYS,
                    )
    for i, edge in enumerate(defn.edges):
        if edge.condition is None:
            continue
        for side, value in (("left", edge.condition.left), ("right", edge.condition.right)):
            yield from _sites_in(value, ("edges", str(i), "condition", side), edge.source, None)


def _sites_in(
    value: Any,
    path: tuple[str, ...],
    owner: str,
    param: str | None,
    *,
    late: bool = False,
) -> Iterator[_RefSite]:
    if isinstance(value, dict) and set(value) == {"ref"}:
        segments = value["ref"]
        # 非法 {ref} 形状由运行期 InvalidRefError 兜底（§4.3），保存期不重复报错
        if (
            isinstance(segments, list)
            and segments
            and all(isinstance(seg, str) and seg for seg in segments)
        ):
            yield _RefSite(path, tuple(segments), owner, param, True, late)
        return
    for ref in extract_ref_paths(value):
        yield _RefSite(path, ref, owner, param, False, late)


class _RefScope(NamedTuple):
    """Precomputed visibility facts of one definition (topology + loop + cycles)."""

    positions: Mapping[str, int]  # node key -> position in defn.nodes
    ancestors: Mapping[str, frozenset[str]]
    descendants: Mapping[str, frozenset[str]]
    body_of: Mapping[str, str]  # loop body member -> loop key
    cycle_of: Mapping[str, frozenset[str]]
    cycle_order: Mapping[str, int]  # 单轮展开序（V-22 ①）
    cycle_exits: Mapping[frozenset[str], frozenset[str]]
    pre_body: frozenset[str]  # check_before_first=true 的 loop（V-09 首轮前求值）

    @classmethod
    def build(cls, defn: WorkflowDefinition) -> _RefScope:
        index = {node.key: i for i, node in enumerate(defn.nodes)}
        declared = [edge for edge in defn.edges if edge.target != END_LITERAL]
        bodies = _loop_bodies(defn, index)
        body_of = {member: loop_key for loop_key, members in bodies.items() for member in members}
        pre_body = frozenset(
            node.key
            for node in defn.nodes
            if node.type == "loop" and bool(node.config.get("check_before_first"))
        )
        # 可达闭包按「声明边 + loop→body 隐式边」计算；环检测只看声明边。
        adjacency = _adjacency(declared, index)
        for loop_key, members in bodies.items():
            adjacency[loop_key].extend(members)
        descendants = {key: _reach(adjacency, key) for key in index}
        cycle_of: dict[str, frozenset[str]] = {}
        cycle_order: dict[str, int] = {}
        cycle_exits: dict[frozenset[str], frozenset[str]] = {}
        for members in _cycles(list(index), descendants):
            for key in members:
                cycle_of[key] = members
            cycle_order.update(_cycle_expansion_order(members, declared, index))
            cycle_exits[members] = frozenset(
                edge.source
                for edge in declared
                if edge.source in members
                and edge.target not in members
                and edge.condition is not None
            )
        ancestors = {
            key: frozenset(other for other in index if key in descendants.get(other, frozenset()))
            for key in index
        }
        return cls(index, ancestors, descendants, body_of, cycle_of, cycle_order, cycle_exits, pre_body)


def _loop_bodies(defn: WorkflowDefinition, index: Mapping[str, int]) -> dict[str, list[str]]:
    """Declared body members per loop node, restricted to declared nodes (§4 规则4)."""
    return {
        key: [member for member in members if member in index]
        for key, members in _raw_loop_bodies(defn).items()
    }


def _adjacency(edges: Sequence[Edge], index: Mapping[str, int]) -> dict[str, list[str]]:
    adjacency: dict[str, list[str]] = {key: [] for key in index}
    for edge in edges:
        if edge.source in adjacency and edge.target in index:
            adjacency[edge.source].append(edge.target)
    return adjacency


def _reach(adjacency: Mapping[str, list[str]], start: str) -> frozenset[str]:
    seen: set[str] = set()
    stack = list(adjacency.get(start, []))
    while stack:
        current = stack.pop()
        if current in seen:
            continue
        seen.add(current)
        stack.extend(adjacency.get(current, []))
    return frozenset(seen)


def _cycles(keys: list[str], descendants: Mapping[str, frozenset[str]]) -> list[frozenset[str]]:
    """Group mutually reachable nodes into dispatch cycles (V-22)."""
    found: list[frozenset[str]] = []
    assigned: set[str] = set()
    for key in keys:
        if key in assigned:
            continue
        peers = {
            other
            for other in keys
            if other != key and key in descendants.get(other, frozenset()) and other in descendants[key]
        }
        if not peers and key not in descendants[key]:
            assigned.add(key)
            continue
        members = frozenset({key, *peers})
        assigned.update(members)
        found.append(members)
    return found


def _cycle_expansion_order(
    members: frozenset[str],
    edges: Sequence[Edge],
    index: Mapping[str, int],
) -> dict[str, int]:
    """Single-round expansion order: depth-first from the cycle entry (V-22 ①).

    The entry is the member with an incoming edge from outside the cycle
    (declaration order breaks ties); members the walk cannot reach are appended
    in declaration order so every member still gets a position.
    """
    entries = [
        edge.target
        for edge in edges
        if edge.target in members and edge.source in index and edge.source not in members
    ]
    ordered = sorted(members, key=lambda key: index.get(key, 0))
    start = min(entries, key=lambda key: index.get(key, 0)) if entries else ordered[0]
    order: dict[str, int] = {}
    stack = [start]
    while stack:
        current = stack.pop()
        if current in order:
            continue
        order[current] = len(order)
        successors = [
            edge.target for edge in edges if edge.source == current and edge.target in members
        ]
        stack.extend(reversed(successors))
    for key in ordered:
        if key not in order:
            order[key] = len(order)
    return order


def _check_loop_configs(defn: WorkflowDefinition) -> list[ValidationIssue]:
    """Rule 6: while mode must declare max_iterations explicitly (§5.3)."""
    issues: list[ValidationIssue] = []
    for i, node in enumerate(defn.nodes):
        if node.type != "loop" or "while" not in node.config:
            continue
        if node.config.get("max_iterations") is not None:
            continue
        issues.append(
            ValidationIssue(
                code="WHILE_MAX_ITERATIONS_REQUIRED",
                message=(
                    f"loop 节点 {node.key!r} 使用 while 模式必须显式配置 max_iterations"
                    f"（nodes/{i}/config/while，规则6）"
                ),
                path=("nodes", str(i), "config", "while"),
            ),
        )
    return issues


def _issue(code: str, site: _RefSite, detail: str, rule: str) -> ValidationIssue:
    """Issue text contract: node key + full dotted ref + DSL locator + rule number."""
    dotted = ".".join(site.ref)
    return ValidationIssue(
        code=code,
        message=f"节点 {site.owner!r} 的引用 {dotted} {detail}（{'/'.join(site.path)}，{rule}）",
        path=site.path,
    )


def _walk_fields(
    fields: list[FieldDef],
    segments: tuple[str, ...],
) -> tuple[FieldDef | None, str | None]:
    """Resolve ``segments`` against a declared contract tree (§3.4).

    Returns ``(leaf, None)`` on success, otherwise ``(leaf_or_None, issue_code)``:
    descending past a leaf that declares no fields -> REF_DEPTH_EXCEEDED, an
    unknown key at a declared level -> REF_NOT_FOUND, a sub-path into a
    ``type=json`` field -> JSON_BLACKBOX_PATH.
    """
    level: list[FieldDef] | None = fields
    leaf: FieldDef | None = None
    for position, segment in enumerate(segments):
        if level is None:
            return leaf, "REF_DEPTH_EXCEEDED"
        match = next((item for item in level if item.key == segment), None)
        if match is None:
            return None, "REF_NOT_FOUND"
        leaf = match
        if match.type is FieldType.json:
            if position != len(segments) - 1:
                return match, "JSON_BLACKBOX_PATH"
            level = None
        else:
            level = match.fields
    return leaf, None


_WALK_DETAIL: dict[str, tuple[str, str]] = {
    "REF_NOT_FOUND": ("指向契约中不存在的字段", "规则1"),
    "REF_DEPTH_EXCEEDED": ("超出契约声明深度：未声明的层级不可引用（§3.4 硬规则1）", "规则1"),
    "JSON_BLACKBOX_PATH": ("为 type=json 黑盒，禁止子路径引用：拆字段须经 python 节点投影", "规则5"),
}


def _check_ref_site(
    defn: WorkflowDefinition,
    scope: _RefScope,
    site: _RefSite,
) -> list[ValidationIssue]:
    root = site.ref[0]
    if root not in RESERVED_ROOTS:
        return [_issue("REF_NOT_FOUND", site, "的引用根非法（保留根见 RESERVED_ROOTS）", "规则1")]
    if root == "nodes":
        return _check_node_ref(defn, scope, site)
    if root == "sys":
        return _check_sys_ref(defn, scope, site)
    if root in {"input", "output"}:
        contract = defn.inputs if root == "input" else defn.outputs
        return _check_typed_root(defn, scope, site, contract)
    if root == "state":
        return _check_state_ref(defn, scope, site)
    return _check_flat_root(defn, site, root)


def _check_typed_root(
    defn: WorkflowDefinition,
    scope: _RefScope,
    site: _RefSite,
    contract: list[FieldDef],
) -> list[ValidationIssue]:
    if len(site.ref) < 2:
        return [_issue("REF_NOT_FOUND", site, "路径不完整（需 <root>.<key>）", "规则1")]
    leaf, code = _walk_fields(contract, site.ref[1:])
    if code is not None:
        detail, rule = _WALK_DETAIL[code]
        return [_issue(code, site, detail, rule)]
    return _check_param_type(defn, scope, site, leaf.type if leaf is not None else None)


def _check_state_ref(
    defn: WorkflowDefinition,
    scope: _RefScope,
    site: _RefSite,
) -> list[ValidationIssue]:
    if len(site.ref) != 2:
        return [
            _issue("REF_DEPTH_EXCEEDED", site, "只支持 state.<var> 一层（受限全局变量无子字段契约）", "规则1")
        ]
    var = defn.state.get(site.ref[1])
    if var is None:
        return [_issue("REF_NOT_FOUND", site, "不是已声明的 state 变量", "规则1")]
    return _check_param_type(defn, scope, site, var.type)


def _check_flat_root(defn: WorkflowDefinition, site: _RefSite, root: str) -> list[ValidationIssue]:
    """Config / secrets: only the top-level key is a contract (values are host-owned)."""
    declared: Mapping[str, Any] = defn.config if root == "config" else defn.secrets
    if len(site.ref) < 2 or site.ref[1] not in declared:
        return [_issue("REF_NOT_FOUND", site, f"不是已声明的 {root} 键", "规则1")]
    return []


def _check_sys_ref(
    defn: WorkflowDefinition,
    scope: _RefScope,
    site: _RefSite,
) -> list[ValidationIssue]:
    """Closed key set: bootstrap keys, chat history (V-12), loop cursor keys."""
    if len(site.ref) != 2:
        return [_issue("REF_DEPTH_EXCEEDED", site, "sys 只暴露一层键", "规则1")]
    key = site.ref[1]
    if key in _SYS_BOOTSTRAP_KEYS:
        return []
    if key in _SYS_CHAT_KEYS:
        if defn.kind == "chat":
            return []
        return [
            _issue("REF_NOT_FOUND", site, "仅 kind=chat 暴露 sys.history / sys.history_text（V-12）", "规则1")
        ]
    if key in _SYS_LOOP_KEYS:
        if site.late and site.owner in scope.pre_body:
            return [
                _issue(
                    "CHECK_BEFORE_FIRST_SCOPE",
                    site,
                    (
                        "不可见：所属 loop 配了 check_before_first，条件在首轮 body 之前求值，"
                        "此时迭代游标尚未注入（§5.3/V-09）"
                    ),
                    "规则4",
                )
            ]
        if scope.body_of.get(site.owner) is not None:
            return []
        return [_issue("REF_LOOP_SCOPE", site, "仅在 loop body 作用域内可见（iteration_overlay 注入）", "规则4")]
    allowed = sorted(_SYS_BOOTSTRAP_KEYS | _SYS_CHAT_KEYS | _SYS_LOOP_KEYS)
    return [_issue("REF_NOT_FOUND", site, f"不是 sys 的合法键（封闭集：{allowed}）", "规则1")]


def _check_node_ref(
    defn: WorkflowDefinition,
    scope: _RefScope,
    site: _RefSite,
) -> list[ValidationIssue]:
    ref = site.ref
    if len(ref) < 3:
        return [_issue("REF_NOT_FOUND", site, "路径不完整（需 nodes.<key>.<outputs|meta>.<field>）", "规则1")]
    key = ref[1]
    if key not in scope.positions:
        return [_issue("REF_NOT_FOUND", site, "指向不存在的节点", "规则1")]
    leaf_type: FieldType | None = None
    if ref[2] == "meta":
        pass  # meta 是节点私有自由字典（VarPool.set_meta 接受任意键），不做存在性校验
    elif ref[2] == "outputs":
        rest = ref[3:]
        if rest:
            leaf, code = _walk_fields(effective_outputs(defn.nodes[scope.positions[key]]), rest)
            if code is not None:
                detail, rule = _WALK_DETAIL[code]
                return [_issue(code, site, detail, rule)]
            leaf_type = leaf.type if leaf is not None else None
    else:
        return [_issue("REF_NOT_FOUND", site, f"第三段必须是 outputs|meta，实际为 {ref[2]!r}", "规则1")]
    issues = _check_param_type(defn, scope, site, leaf_type)
    return issues or _check_visibility(scope, site, key)


def _check_param_type(
    defn: WorkflowDefinition,
    scope: _RefScope,
    site: _RefSite,
    leaf_type: FieldType | None,
) -> list[ValidationIssue]:
    """Rule 2: only a bare ``{ref}`` leaf feeding a registered param is type-checked."""
    if leaf_type is None or not site.direct or site.param is None:
        return []
    owner_index = scope.positions.get(site.owner)
    if owner_index is None:
        return []
    accepted = INPUT_PARAM_TYPES.get(defn.nodes[owner_index].type, {}).get(site.param)
    if accepted is None or _ref_type_compatible(accepted, leaf_type):
        return []
    return [
        _issue(
            "REF_TYPE_INCOMPATIBLE",
            site,
            (
                f"类型不兼容：inputs.{site.param} 要求 "
                f"{sorted(item.value for item in accepted)}，实际为 {leaf_type.value}；"
                "需要字符串化时改用 ${...} 模板插值"
            ),
            "规则2",
        )
    ]


def _check_visibility(scope: _RefScope, site: _RefSite, target: str) -> list[ValidationIssue]:
    """Rules 4/8/3: loop-body scope first, then dispatch cycles, then plain topology."""
    owner = site.owner
    if owner not in scope.positions:
        return []  # 边端点未知由 check_structure / 编译期兜底
    loop_key = scope.body_of.get(target)
    if loop_key is not None and scope.body_of.get(owner) != loop_key:
        if owner == loop_key and site.late:
            if loop_key in scope.pre_body:
                return [
                    _issue(
                        "CHECK_BEFORE_FIRST_SCOPE",
                        site,
                        (
                            f"不可见：loop {loop_key!r} 配了 check_before_first，exit_when/while "
                            "在首轮 body 之前求值，只能引用 body 外变量（§5.3/V-09）"
                        ),
                        "规则4",
                    )
                ]
            # do-while：exit_when/while 在每轮 body 之后求值，天然可读 body outputs（§5.3）
            return []
        return [
            _issue(
                "REF_LOOP_SCOPE",
                site,
                (
                    f"是 loop {loop_key!r} 的 body 成员：body outputs 只能在 body 内引用"
                    f"（body 外仅可见 nodes.{loop_key}.outputs.collected，§5.4）"
                ),
                "规则4",
            )
        ]
    cycle = scope.cycle_of.get(target)
    if cycle is not None:
        if scope.cycle_of.get(owner) == cycle:
            if scope.cycle_order.get(target, 0) > scope.cycle_order.get(owner, 0):
                return [
                    _issue(
                        "REF_DOWNSTREAM",
                        site,
                        "是同一 dispatch 环内单轮展开序在后的成员：跨轮上下文必须走 state + assign（V-22 ①②）",
                        "规则8",
                    )
                ]
            return []
        exits = scope.cycle_exits.get(cycle, frozenset())
        if target in exits and owner in scope.descendants.get(target, frozenset()):
            return []
        return [
            _issue(
                "CYCLE_MEMBER_INVISIBLE",
                site,
                "是 dispatch 环成员：环外只能引用离环条件出边的 source（exit 节点）末轮 outputs 与 state（V-22 ③）",
                "规则8",
            )
        ]
    if owner == target or target in scope.ancestors.get(owner, frozenset()):
        return []
    if target in scope.descendants.get(owner, frozenset()):
        return [_issue("REF_DOWNSTREAM", site, "指向下游节点：只能引用拓扑序在前的节点", "规则3")]
    return [_issue("REF_SIBLING_INVISIBLE", site, "指向并行兄弟分支：无拓扑序关系即互不可见", "规则3")]
