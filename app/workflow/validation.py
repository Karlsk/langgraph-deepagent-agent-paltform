"""Save/publish-time validation for workflow DSL definitions (CONTRACT v2 §4.5).

Single entry point is `validate_definition`: it runs the sub-checkers in a
frozen order and aggregates issues into a structured `ValidationReport`.
Any error-severity issue must surface as a hard 422 at the API layer via
`ValidationReport.to_http_422` (AD-V2-16).

Rules landed so far: `check_structure` (spec-p1) and `check_contracts` (spec-p2
python code contract + inputs registry + V-23 output projection) plus
`check_refs` (spec-p2 §4 eight reference rules) and selected-version subworkflow
contracts (spec-p4), and conservative completion/pinned-status publish proof (spec-p5).
"""

from __future__ import annotations

import ast
import math
import re
from copy import deepcopy
from dataclasses import dataclass, replace
from collections.abc import Callable, Iterator, Mapping, Sequence
from enum import StrEnum
from typing import Annotated, Any, Literal, NamedTuple

from pydantic import BaseModel, Field, TypeAdapter, ValidationError
from pydantic_core import to_json

from app.workflow.dsl import (
    NODE_KEY_RE,
    FieldDef,
    FieldType,
    Node,
    WorkflowDefinition,
)
from app.workflow.node_descriptors import (
    DEFAULT_NODE_OUTPUTS as DEFAULT_NODE_OUTPUTS,
    INPUT_PARAM_TYPES as INPUT_PARAM_TYPES,
)
from app.workflow.node_output_contracts import effective_node_outputs
from app.workflow.output_bindings import _output_location_issues, check_output_writers, normalize_output_definition
from app.workflow.node_types import check_node_static, get_node_descriptor
from app.workflow.models import InvalidRefError, WorkflowRuleError, WorkflowValidationError
from app.workflow.rules import SubWorkflowNodeConfig, check_nesting_kind, validate_inputs_mapping
from app.workflow.loop_config import LoopConfig, _parsed_loop_configs
from app.workflow.topology import TopologyAnalysis, _analyze_topology, analyze_topology, guaranteed_completion_groups
from app.workflow.outputs_contract import (
    _check_value,
    _normalize_chat_payload,
    _render_history_text,
    _state_var_default,
)
from app.workflow.value_resolver import extract_ref_paths
from app.workflow.snippet_models import (
    JsonObject,
    SnippetBinding,
    SnippetDependency,
    SnippetFieldShape,
    SnippetPatch,
    SnippetVariable,
)
from app.workflow.var_pool import RESERVED_ROOTS, RefPath, VarPool, channel_name_for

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


ISSUE_CODES: frozenset[str] = frozenset(
    {
        # Structure codes defined by spec-p1.
        "NODE_KEY_INVALID",
        "NODE_KEY_DUP",
        "ENTRY_MISSING",
        "KIND_INPUTS_FORBIDDEN",
        "KIND_OUTPUTS_REQUIRED",
        # Kind immutability (CONTRACT v2 §12-10): only a rebuild may re-choose it.
        "KIND_IMMUTABLE",
        "SECRET_PLAINTEXT",
        "SECRET_REF_AMBIGUOUS",
        "MEMORY_WINDOW_INVALID",
        "MEMORY_ON_TASK",
        "FIELDS_DEPTH_INVALID",
        "JSON_FIELDS_FORBIDDEN",
        "DSL_SHAPE_INVALID",
        "VARIABLE_CONSUMER_INVALID",
        "NODE_POLICY_INVALID",
        "NODE_TYPE_UNKNOWN",
        "NODE_CONFIG_INVALID",
        "NODE_PARAMETER_CONFLICT",
        "NODE_PARAMETER_UNSUPPORTED",
        "NODE_INPUT_REQUIRED",
        "DEBUG_NODE_UNSUPPORTED",
        "DEBUG_INPUT_MISSING",
        "DEBUG_INPUT_INVALID",
        "DEBUG_BINDING_CONFLICT",
        "DEBUG_DEFINITION_MISMATCH",
        "SNIPPET_FORMAT_UNSUPPORTED",
        "SNIPPET_SELECTION_INVALID",
        "SNIPPET_BINDING_MISSING",
        "SNIPPET_BINDING_INVALID",
        "SNIPPET_DEFINITION_MISMATCH",
        "SNIPPET_LIMIT_EXCEEDED",
        # Reference rules defined by spec-p2 section 4.
        "REF_INVALID",
        "GRAPH_TOPOLOGY_INVALID",
        "GRAPH_JOIN_AMBIGUOUS",
        "LOOP_NESTING_FORBIDDEN",
        "LOOP_BODY_INVALID",
        "LOOP_CONFIG_INVALID",
        "CYCLE_ENTRY_AMBIGUOUS",
        "REF_NOT_GUARANTEED",
        "REF_NOT_FOUND",
        "REF_DEPTH_EXCEEDED",
        "REF_TYPE_INCOMPATIBLE",
        "REF_DOWNSTREAM",
        "REF_SIBLING_INVISIBLE",
        "REF_LOOP_SCOPE",
        "JSON_BLACKBOX_PATH",
        "WHILE_MAX_ITERATIONS_REQUIRED",
        "CHECK_BEFORE_FIRST_SCOPE",
        "LOOP_MEMBER_MISSING",
        "LOOP_NESTED_CROSS",
        "LOOP_EDGE_BACK_TO_LOOP",
        "LOOP_BODY_FANOUT",
        # Node contract codes defined by spec-p2 section 3.5 and section 4.8.
        "PYTHON_MAIN_MISSING",
        "PYTHON_PARAMS_MISMATCH",
        "PYTHON_RETURN_KEYS",
        "NODE_INPUTS_UNKNOWN_KEY",
        # Output projection code (CONTRACT v2.2.1, V-23).
        "OUTPUT_KEY_UNPROJECTED",
        "OUTPUT_BINDING_INVALID",
        "OUTPUT_BINDING_TYPE_MISMATCH",
        "OUTPUT_SCHEMA_CONFLICT",
        "OUTPUT_WRITER_CONFLICT",
        # Nesting rules defined by spec-p4.
        "NEST_CHAT_FORBIDDEN",
        "NEST_CYCLE",
        "NEST_DEPTH",
        "SUBWORKFLOW_NOT_FOUND",
        "MAPPING_MISSING_FIELD",
        "MAPPING_EXTRA_KEY",
        "SUBWORKFLOW_CONFIG_INVALID",
        "SUBWORKFLOW_VERSION_PINNED",
        # Publish gate codes defined by spec-p5.
        "PUBLISH_OUTPUTS_INCOMPLETE",
        "PUBLISH_DEP_NOT_PUBLISHED",
        "ANSWER_OUTLET_MISSING",
        "ANSWER_OUTLET_INVALID",
        # Neo4j node codes defined by spec-p7.
        "NEO4J_FUNCTION_UNKNOWN",
        "NEO4J_GRAPH_DB_INVALID",
        "NEO4J_INPUTS_MISSING",
        "NEO4J_OUTPUTS_SHAPE",
        # State, assign, merge and dispatch-cycle codes defined by spec-p8.
        "STATE_UNDECLARED_WRITE",
        "STATE_REDUCER_TYPE_MISMATCH",
        "STATE_WRITE_OUTSIDE_ASSIGN",
        "STATE_PARALLEL_LAST",
        "CYCLE_NO_CONDITIONAL_EXIT",
        "CYCLE_UNCONDITIONAL_EXIT",
        "CYCLE_MEMBER_INVISIBLE",
        "MAX_CYCLES_RANGE",
        "MERGE_STRATEGY_UNKNOWN",
        "MERGE_OUTPUTS_SHAPE",
    }
)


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
    workflow_versions: dict[str, dict[int, WorkflowDefinition]] = Field(default_factory=dict)
    max_nesting_depth: int = Field(default=3, ge=1)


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
    prepared, preparation_issues = _prepare_definition(defn, ctx)
    return _validate_prepared_definition(prepared, ctx, preparation_issues)


def _prepare_definition(
    defn: WorkflowDefinition, ctx: ValidationContext
) -> tuple[WorkflowDefinition, list[ValidationIssue]]:
    """Resolve exact pins, then infer current output contracts in one detached view."""
    prepared, issues = _prepare_subworkflows(defn, ctx)
    normalized, output_issues = normalize_output_definition(prepared)
    unavailable = {
        node.key
        for node in prepared.nodes
        if node.type == "subworkflow"
        and ((config := _subworkflow_config(node)) is None or _selected_child(config, ctx) is None)
    }
    dependent_fields: set[str] = set()
    for issue in output_issues:
        if len(issue.path) >= 4 and issue.path[0] == "nodes" and issue.path[2] == "inputs":
            node = prepared.nodes[int(issue.path[1])]
            key = issue.path[3]
            if any(
                ref[:2] in {("nodes", key) for key in unavailable} for ref in extract_ref_paths(node.inputs.get(key))
            ):
                dependent_fields.add(key)
                continue
        if (
            len(issue.path) >= 2
            and issue.path[0] == "outputs"
            and prepared.outputs[int(issue.path[1])].key in dependent_fields
        ):
            continue
        # The registered config checker gives the precise offending config field.
        if issue.code != "NODE_CONFIG_INVALID" or issue.path[-1:] != ("config",):
            issues.append(ValidationIssue(code=issue.code, path=issue.path, message=issue.message, phase=ctx.phase))
    return normalized, issues


def _validate_prepared_definition(
    prepared: WorkflowDefinition, ctx: ValidationContext, preparation_issues: list[ValidationIssue]
) -> ValidationReport:
    """Share the same checker order and prepared candidate with host preview/save."""
    issues = list(preparation_issues)
    for checker in (check_structure, check_contracts, check_refs, check_nesting):
        issues.extend(checker(prepared, ctx))
    if ctx.phase is Phase.publish:
        issues.extend(check_publish_gate(prepared, ctx))
    unique: dict[tuple[Any, ...], ValidationIssue] = {}
    for issue in issues:
        unique.setdefault((issue.code, issue.path, issue.phase, issue.severity), issue)
    return ValidationReport(issues=list(unique.values()))


def _structure_rules() -> list[Callable[[WorkflowDefinition], list[ValidationIssue]]]:
    return [
        _check_node_keys,
        _check_kind_contracts,
        _check_answer_outlets,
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
    ctx: ValidationContext,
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
        issues.extend(_node_static_issues(node, i, ctx))
        issues.extend(_check_inputs_registry(node, i))
    invalid_children = {
        node.key
        for node in defn.nodes
        if node.type == "subworkflow"
        and ((config := _subworkflow_config(node)) is None or _selected_child(config, ctx) is None)
    }
    if defn.kind == "task":
        normalized, output_issues = normalize_output_definition(defn)
        # Missing selected child facts already have a precise dependency issue.
        if not invalid_children:
            issues.extend(
                ValidationIssue(code=i.code, path=i.path, message=i.message, phase=ctx.phase) for i in output_issues
            )
        issues.extend(
            ValidationIssue(code=i.code, path=i.path, message=i.message, phase=ctx.phase)
            for i in check_output_writers(normalized, analyze_topology(normalized))
        )
    elif not any(node.key in invalid_children for node in _terminal_nodes(defn)):
        issues.extend(_check_output_projection(defn))
    return issues


def check_refs(
    defn: WorkflowDefinition,
    ctx: ValidationContext,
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
    unavailable = {
        node.key
        for node in defn.nodes
        if node.type == "subworkflow"
        and ((config := _subworkflow_config(node)) is None or _selected_child(config, ctx) is None)
    }
    for site in _iter_ref_sites(defn, ctx):
        if isinstance(site, ValidationIssue):
            issues.append(site)
        elif not (len(site.ref) >= 2 and site.ref[0] == "nodes" and site.ref[1] in unavailable):
            issues.extend(_check_ref_site(defn, scope, site))
    return issues


def _subworkflow_config(node: Node, *, source_only: bool = False) -> SubWorkflowNodeConfig | None:
    """Parse shared data config without importing or constructing executable nodes."""
    raw = node.config
    if source_only:
        raw = {key: node.config[key] for key in ("workflow_id", "version") if key in node.config}
        raw["inputs_mapping"] = {}
    try:
        config = SubWorkflowNodeConfig.model_validate(raw)
    except ValidationError:
        return None
    return config


def _selected_child(config: SubWorkflowNodeConfig, ctx: ValidationContext) -> WorkflowDefinition | None:
    if config.workflow_id not in ctx.known_workflows or config.version is None:
        return None
    child = ctx.workflow_versions.get(config.workflow_id, {}).get(config.version)
    if child is None or (child.workflow_id, child.version) != (config.workflow_id, config.version):
        return None
    return _selected_contract_view(child, ctx, frozenset())


def _selected_contract_view(
    child: WorkflowDefinition, ctx: ValidationContext, seen: frozenset[tuple[str, int]]
) -> WorkflowDefinition:
    """Derive exact descendant contracts while retaining the original immutable facts."""
    identity = (child.workflow_id, child.version)
    try:
        view = child.model_copy(deep=True)
    except (ValueError, RecursionError):
        # Debug's existing preflight reports copy failures in the actual selected scope.
        return child
    seen = seen | {identity}
    if len(seen) <= ctx.max_nesting_depth:
        for node in view.nodes:
            cfg = _subworkflow_config(node)
            if node.type != "subworkflow" or cfg is None or cfg.version is None:
                continue
            nested = ctx.workflow_versions.get(cfg.workflow_id, {}).get(cfg.version)
            if (
                nested is not None
                and (nested.workflow_id, nested.version) == (cfg.workflow_id, cfg.version)
                and (nested.workflow_id, nested.version) not in seen
            ):
                node.outputs = _selected_contract_view(nested, ctx, seen).outputs
    normalized, issues = normalize_output_definition(view)
    return view if issues else normalized


def _subworkflow_issue(code: str, node: Node, path: tuple[str, ...], detail: str) -> ValidationIssue:
    return ValidationIssue(
        code=code, message=f"节点 {node.key!r}（{'/'.join(path)}，P4 子流契约）：{detail}", path=path
    )


def _prepare_subworkflows(
    defn: WorkflowDefinition,
    ctx: ValidationContext,
    *,
    node_keys: frozenset[str] | None = None,
    allow_pin: bool = True,
    source_only: frozenset[str] = frozenset(),
    debug_preflight: bool = False,
) -> tuple[WorkflowDefinition, list[ValidationIssue]]:
    """Select direct pins and replace outputs on a deep copy using only supplied facts."""
    prepared = defn.model_copy(deep=True)
    issues: list[ValidationIssue] = []
    for index, node in enumerate(prepared.nodes):
        if node.type != "subworkflow" or (node_keys is not None and node.key not in node_keys):
            continue
        path = ("nodes", str(index), "config")
        # An unrun source contributes only its selected output declaration.
        config = _subworkflow_config(node, source_only=node.key in source_only)
        if config is None:
            issues.append(_subworkflow_issue("SUBWORKFLOW_CONFIG_INVALID", node, path, "子流配置字段或类型非法"))
            continue
        automatic = config.version is None
        if automatic and not allow_pin:
            issues.append(
                _subworkflow_issue("SUBWORKFLOW_CONFIG_INVALID", node, (*path, "version"), "调试执行需要明确版本")
            )
            continue
        if automatic:
            meta = ctx.known_workflows.get(config.workflow_id)
            config.version = max(meta.versions, default=None) if meta is not None else None
        child = _selected_child(config, ctx)
        if child is None:
            issues.append(
                _subworkflow_issue("SUBWORKFLOW_NOT_FOUND", node, path, "当前子流或所选版本快照缺失或不一致")
            )
            continue
        if debug_preflight:
            invalid = _debug_snapshot_issues(child, ctx, source_only=node.key in source_only)
            if invalid:
                issues.extend(
                    issue.model_copy(update={"path": (*path, "version", *(issue.path or ()))}) for issue in invalid
                )
                continue
        if node.key in source_only:
            node.config["version"] = config.version
        else:
            node.config = config.model_dump()
        node.outputs = [field.model_copy(deep=True) for field in child.outputs]
        if automatic:
            issue = _subworkflow_issue("SUBWORKFLOW_VERSION_PINNED", node, (*path, "version"), "已选择最新子流版本")
            issue.severity = Severity.warning
            issues.append(issue)
    return prepared, issues


def _mapping_issues(
    config: SubWorkflowNodeConfig, child: WorkflowDefinition, node: Node, path: tuple[str, ...]
) -> list[ValidationIssue]:
    """Adapt pure key/type rules without parsing human-readable error messages."""
    declared = {field.key: field for field in child.inputs}
    errors: list[tuple[str, str]] = []
    for key, field in declared.items():
        if key not in config.inputs_mapping and validate_inputs_mapping({}, [field]):
            errors.append((key, "MAPPING_MISSING_FIELD"))
    for key, value in config.inputs_mapping.items():
        if key not in declared:
            errors.append((key, "MAPPING_EXTRA_KEY"))
        elif validate_inputs_mapping({key: value}, [declared[key]]):
            errors.append((key, "REF_TYPE_INCOMPATIBLE"))
    return [
        _subworkflow_issue(code, node, (*path, "inputs_mapping", key), "映射键或静态值类型不符合所选子流输入契约")
        for key, code in errors
    ]


def check_nesting(defn: WorkflowDefinition, ctx: ValidationContext) -> list[ValidationIssue]:
    """Validate each actual pinned path; historical edges must already be pinned."""
    issues: list[ValidationIssue] = []

    def visit(parent: WorkflowDefinition, path_ids: tuple[str, ...], locator: tuple[str, ...], origin: Node) -> None:
        if len(path_ids) > 1:
            # Historical facts stay immutable and every edge must already have
            # a pin. Resolve only outputs in an isolated validation view before
            # refs/contracts can trust a stale stored subworkflow declaration.
            parent = parent.model_copy(deep=True)
            for node in parent.nodes:
                if node.type != "subworkflow":
                    continue
                config = _subworkflow_config(node)
                child = _selected_child(config, ctx) if config is not None else None
                if child is not None:
                    node.outputs = [field.model_copy(deep=True) for field in child.outputs]
            for checker in (check_structure, check_contracts, check_refs):
                for issue in checker(parent, ctx):
                    issues.append(_subworkflow_issue(issue.code, origin, locator, "钉选历史依赖的内容不符合契约"))
        for node in parent.nodes:
            if node.type != "subworkflow":
                continue
            config = _subworkflow_config(node)
            if config is None or config.version is None:
                issues.append(
                    _subworkflow_issue("SUBWORKFLOW_CONFIG_INVALID", origin, locator, "历史依赖配置非法或缺少明确版本")
                )
                continue
            child = _selected_child(config, ctx)
            if child is None:
                issues.append(
                    _subworkflow_issue(
                        "SUBWORKFLOW_NOT_FOUND", origin, locator, "依赖链中当前定义或所选快照缺失或不一致"
                    )
                )
                continue
            mapping_issues = _mapping_issues(config, child, origin, locator)
            if len(path_ids) > 1:
                mapping_issues = [
                    _subworkflow_issue(issue.code, origin, locator, "钉选历史依赖的映射不符合契约")
                    for issue in mapping_issues
                ]
            issues.extend(mapping_issues)
            try:
                check_nesting_kind(parent.kind, child.kind)
            except WorkflowRuleError:
                issues.append(_subworkflow_issue("NEST_CHAT_FORBIDDEN", origin, locator, "子工作流必须为 task"))
            if child.workflow_id in path_ids:
                issues.append(_subworkflow_issue("NEST_CYCLE", origin, locator, "钉选路径不可重复 workflow_id"))
                continue
            if len(path_ids) >= ctx.max_nesting_depth:
                issues.append(
                    _subworkflow_issue("NEST_DEPTH", origin, locator, "钉选路径超过程序级嵌套深度上限（根计一层）")
                )
                continue
            visit(child, (*path_ids, child.workflow_id), locator, origin)

    for index, node in enumerate(defn.nodes):
        if node.type != "subworkflow":
            continue
        config = _subworkflow_config(node)
        # Preparation owns direct config/fact errors. Never duplicate them here.
        if config is None:
            continue
        child = _selected_child(config, ctx)
        if child is None:
            continue
        single = defn.model_copy(update={"nodes": [node]})
        visit(single, (defn.workflow_id,), ("nodes", str(index), "config"), node)
    return issues


def check_publish_gate(
    defn: WorkflowDefinition,
    ctx: ValidationContext,
) -> list[ValidationIssue]:
    """Prove all required outputs, the chat outlet, and selected dependency status."""
    prepared, _ = _prepare_subworkflows(defn, ctx)
    prepared, _ = normalize_output_definition(prepared)
    facts = analyze_topology(prepared)
    cycles = set().union(*facts.cycle_entries) if facts.cycle_entries else set()
    terminals = [
        node
        for node in prepared.nodes
        if node.key in facts.terminals
        and (
            prepared.kind == "chat"
            or (node.type == "output" and node.key not in cycles and node.key not in facts.body_owner)
        )
    ]
    groups: dict[str, frozenset[str]] = {}
    for index, field in enumerate(prepared.outputs):
        providers = [
            (node, output)
            for node in terminals
            for output in effective_outputs(node)
            if output.key == field.key and (prepared.kind == "chat" or field.key in node.inputs)
        ]
        # Formal bindings always resolve. Chat projection still needs one required provider.
        groups[str(index)] = (
            frozenset(node.key for node, _ in providers)
            if prepared.kind == "task"
            else frozenset({providers[0][0].key})
            if len(providers) == 1 and providers[0][1].required
            else frozenset()
        )
    answer_index = next((i for i, field in enumerate(prepared.outputs) if field.key == "answer"), None)
    marked = [(i, node) for i, node in enumerate(prepared.nodes) if node.is_answer and node.type in {"llm", "react"}]
    groups["answer"] = (
        groups[str(answer_index)] if answer_index is not None else frozenset(node.key for _, node in marked)
    )
    proven = guaranteed_completion_groups(prepared, facts, groups)
    issues: list[ValidationIssue] = []
    for index, field in enumerate(prepared.outputs):
        if not field.required or str(index) in proven:
            continue
        path = ("outputs", str(index))
        provider_keys = sorted(groups[str(index)])
        issues.append(
            ValidationIssue(
                code="PUBLISH_OUTPUTS_INCOMPLETE",
                path=path,
                phase=Phase.publish,
                message=(
                    f"输出 {field.key!r}（{'/'.join(path)}），终端提供节点 {provider_keys}："
                    "无法证明每条成功到 END 的执行都产生该必填字段（V-23/P5）"
                ),
            )
        )
    if prepared.kind == "chat" and "answer" not in proven:
        path = (
            ("outputs", str(answer_index))
            if answer_index is not None
            else ("nodes", str(marked[0][0]), "is_answer")
            if marked
            else ("nodes",)
        )
        issues.append(
            ValidationIssue(
                code="ANSWER_OUTLET_MISSING",
                path=path,
                phase=Phase.publish,
                message=(
                    f"Answer 出口（{'/'.join(path)}），候选节点 {sorted(groups['answer'])}："
                    "无法证明每条成功到 END 的执行都有回复；loop 零轮和未证明回边不能计入（P5）"
                ),
            )
        )
    issues.extend(_publish_dependency_issues(prepared, ctx))
    return issues


def _publish_dependency_issues(defn: WorkflowDefinition, ctx: ValidationContext) -> list[ValidationIssue]:
    """Check immutable pins recursively, locating nested failures at the root call."""
    issues: list[ValidationIssue] = []

    def visit(node: Node, path: tuple[str, ...], ancestors: frozenset[str]) -> None:
        config = _subworkflow_config(node)
        child = _selected_child(config, ctx) if config is not None else None
        if child is None or child.status != "published":
            selected = f"{config.workflow_id}@{config.version}" if config is not None else "无有效 pin"
            issues.append(
                ValidationIssue(
                    code="PUBLISH_DEP_NOT_PUBLISHED",
                    path=path,
                    phase=Phase.publish,
                    message=f"节点 {node.key!r}（{'/'.join(path)}）：所钉依赖 {selected} 不是可用的 published 快照（P5）",
                )
            )
        if child is None or child.workflow_id in ancestors:
            return
        for nested in child.nodes:
            if nested.type == "subworkflow":
                visit(nested, path, ancestors | {child.workflow_id})

    for index, node in enumerate(defn.nodes):
        if node.type == "subworkflow":
            visit(node, ("nodes", str(index), "config", "version"), frozenset({defn.workflow_id}))
    return issues


def _check_node_keys(defn: WorkflowDefinition, *, node_keys: frozenset[str] | None = None) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    seen: set[str] = set()
    for i, node in enumerate(defn.nodes):
        if node_keys is not None and node.key not in node_keys:
            continue
        if not NODE_KEY_RE.fullmatch(node.key):
            issues.append(
                ValidationIssue(
                    code="NODE_KEY_INVALID",
                    message=(f"节点 key {node.key!r} 非法（nodes/{i}）：必须匹配 {NODE_KEY_RE.pattern}"),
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


def _check_answer_outlets(defn: WorkflowDefinition) -> list[ValidationIssue]:
    """Save-time chat outlet presence and declaration checks (P5)."""
    if defn.kind != "chat":
        return []
    issues: list[ValidationIssue] = []
    declared = [(index, field) for index, field in enumerate(defn.outputs) if field.key == "answer"]
    marked = [(index, node) for index, node in enumerate(defn.nodes) if node.is_answer]
    if not declared and not marked:
        issues.append(
            ValidationIssue(code="ANSWER_OUTLET_MISSING", path=("outputs",), message="chat requires an Answer outlet")
        )
    for index, field in declared:
        if field.type != FieldType.str or not field.required:
            issues.append(
                ValidationIssue(
                    code="ANSWER_OUTLET_INVALID",
                    path=("outputs", str(index)),
                    message="answer must be a required str field",
                )
            )
    for index, node in marked:
        if node.type not in {"llm", "react"}:
            issues.append(
                ValidationIssue(
                    code="ANSWER_OUTLET_INVALID",
                    path=("nodes", str(index), "is_answer"),
                    message="is_answer requires an llm or react node",
                )
            )
    return issues


def _check_kind_contracts(defn: WorkflowDefinition) -> list[ValidationIssue]:
    issues: list[ValidationIssue] = []
    if defn.kind == "chat" and defn.inputs:
        issues.append(
            ValidationIssue(
                code="KIND_INPUTS_FORBIDDEN",
                message=(f"kind=chat 不允许声明 inputs（{len(defn.inputs)} 个，inputs/0），chat 仅经会话 query 入参"),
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
    if memory.enabled and memory.strategy == "window" and (memory.window is None or memory.window < 1):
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
                    message=(f"字段 {field.key!r} 嵌套深度 {depth} 超过上限 {MAX_FIELDS_DEPTH}（{'/'.join(path)}）"),
                    path=path,
                ),
            )
    return issues


def _check_loop_structure(defn: WorkflowDefinition) -> list[ValidationIssue]:
    """Project shared pure topology issues into the frozen validation report."""
    return [
        ValidationIssue(code=issue.code, message=issue.message, path=issue.path)
        for issue in analyze_topology(defn).issues
    ]


def raw_loop_bodies(defn: WorkflowDefinition) -> dict[str, list[str]]:
    """Compatibility projection of shared declared ownership."""
    analysis = analyze_topology(defn)
    return {
        node.key: sorted(member for member, owner in analysis.body_owner.items() if owner == node.key)
        for node in defn.nodes
        if node.type == "loop"
    }


def _iter_scope_returns(node: ast.AST) -> Iterator[ast.Return]:
    """Yield ``return`` statements of one scope, skipping nested scopes."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Lambda):
            continue
        if isinstance(child, ast.Return):
            yield child
        yield from _iter_scope_returns(child)


def _declares_global_main(node: ast.AST) -> bool:
    """Detect a global declaration in this scope, including nested control flow."""
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Lambda):
        return False
    if isinstance(node, ast.Global):
        return "main" in node.names
    return any(_declares_global_main(child) for child in ast.iter_child_nodes(node))


def _writes_main(node: ast.AST, *, module_scope: bool = True) -> bool:
    """Find static module writes, respecting executed class and uncalled function scopes."""
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
        if module_scope and node.name == "main":
            return True
        # Definitions evaluate their defaults/decorators/bases in the enclosing scope.
        expressions: list[ast.AST] = list(node.decorator_list)
        if isinstance(node, ast.ClassDef):
            expressions.extend(node.bases)
            expressions.extend(node.keywords)
            class_global = any(_declares_global_main(statement) for statement in node.body)
            if any(_writes_main(statement, module_scope=class_global) for statement in node.body):
                return True
        else:
            expressions.extend(node.args.defaults)
            expressions.extend(value for value in node.args.kw_defaults if value is not None)
        return any(_writes_main(value, module_scope=module_scope) for value in expressions)
    if isinstance(node, ast.Lambda):
        return any(
            _writes_main(value, module_scope=module_scope)
            for value in [*node.args.defaults, *node.args.kw_defaults]
            if value is not None
        )
    if isinstance(node, ast.AnnAssign):
        return node.value is not None and (
            _writes_main(node.target, module_scope=module_scope) or _writes_main(node.value, module_scope=module_scope)
        )
    if isinstance(node, ast.Import | ast.ImportFrom):
        return module_scope and any((alias.asname or alias.name.split(".")[0]) == "main" for alias in node.names)
    if module_scope:
        if isinstance(node, ast.ExceptHandler) and node.name == "main":
            return True
        if isinstance(node, ast.MatchAs | ast.MatchStar) and node.name == "main":
            return True
        if isinstance(node, ast.MatchMapping) and node.rest == "main":
            return True
    if isinstance(node, ast.Name):
        return module_scope and node.id == "main" and isinstance(node.ctx, ast.Store | ast.Del)
    if isinstance(node, ast.comprehension):
        # Comprehension targets are local, but walrus expressions bind outside it.
        return any(_writes_main(value, module_scope=module_scope) for value in [node.iter, *node.ifs])
    return any(_writes_main(child, module_scope=module_scope) for child in ast.iter_child_nodes(node))


def _check_python_contract(node: Node, index: int) -> list[ValidationIssue]:
    """Python code contract (spec-p2 TC-P2-07): main / params / literal return keys."""
    path = ("nodes", str(index), "config", "code")
    locator = "/".join(path)
    code = node.config.get("code")
    if not isinstance(code, str):
        return [
            ValidationIssue(
                code="PYTHON_MAIN_MISSING",
                message=(f"节点 {node.key!r} 的 config.code 缺失或非字符串（{locator}），无法确认 def main 定义"),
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
    mains = [item for item in tree.body if isinstance(item, ast.FunctionDef) and item.name == "main"]
    main_fn = mains[0] if len(mains) == 1 else None
    if main_fn is None or any(_writes_main(item) for item in tree.body if item is not main_fn):
        return [
            ValidationIssue(
                code="PYTHON_MAIN_MISSING",
                message=(
                    f"节点 {node.key!r} 缺少唯一且未被覆盖的模块顶层同步 def main（{locator}）："
                    "python 节点入口须满足 §4.8 调用规则"
                ),
                path=path,
            ),
        ]
    issues: list[ValidationIssue] = []
    args = main_fn.args
    param_names = [arg.arg for arg in [*args.posonlyargs, *args.args, *args.kwonlyargs]]
    expected, actual = set(node.inputs), set(param_names)
    if expected != actual or args.posonlyargs or args.vararg is not None or args.kwarg is not None:
        parts: list[str] = []
        if args.posonlyargs or args.vararg is not None or args.kwarg is not None:
            parts.append("§4.8 禁止 positional-only、*args、**kwargs；入口须支持 main(**inputs)")
        if expected - actual:
            parts.append(f"缺少形参: {sorted(expected - actual)}")
        if actual - expected:
            parts.append(f"多余形参: {sorted(actual - expected)}")
        issues.append(
            ValidationIssue(
                code="PYTHON_PARAMS_MISMATCH",
                message=(f"节点 {node.key!r} 的 main() 形参与 inputs key 不一致（{locator}）：{'；'.join(parts)}"),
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


# Compatibility exports reference the frozen pure v2 tables. Runtime lookups use
# detached registered descriptors, so plugins share their admitted semantics.
def _node_static_issues(node: Node, index: int, ctx: ValidationContext) -> list[ValidationIssue]:
    return [
        ValidationIssue(
            code=issue.code, path=("nodes", str(index), *issue.path), message=issue.message, phase=ctx.phase
        )
        for issue in check_node_static(node)
    ]


def effective_outputs(node: Node) -> list[FieldDef]:
    """The outputs contract actually in force for ``node`` (§4.8).

    A non-empty declared list wins; an empty one falls back to the node type's
    frozen defaults, mirroring the factory's ``outputs=node.outputs or None`` —
    an *undeclared* contract must not disable the defaults. Unknown (plugin)
    types have no defaults.
    """
    descriptor = get_node_descriptor(node.type)
    defaults = descriptor.default_outputs if descriptor is not None else []
    try:
        return effective_node_outputs(node, defaults=defaults)
    except ValueError:
        # The config/contract checker reports malformed nodes; refs remain diagnosable.
        return deepcopy(node.outputs or defaults)


def _ref_type_compatible(accepted: frozenset[FieldType], actual: FieldType) -> bool:
    """Rule-2 matrix cell: membership, with int -> float widening as the only relaxation."""
    return actual in accepted or (FieldType.float in accepted and actual is FieldType.int)


def _check_inputs_registry(node: Node, index: int) -> list[ValidationIssue]:
    """§3.5: closed inputs key set for llm/http/react (other types are unconstrained)."""
    descriptor = get_node_descriptor(node.type)
    known = descriptor.input_slots if descriptor is not None and not descriptor.inputs_open else None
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
    """Project the shared V-23 outer terminal candidates."""
    terminals = analyze_topology(defn).terminals
    return [node for node in defn.nodes if node.key in terminals]


def _check_output_projection(defn: WorkflowDefinition) -> list[ValidationIssue]:
    """V-23: every flow-level outputs key hits exactly one terminal node's contract."""
    terminals = _terminal_nodes(defn)
    issues: list[ValidationIssue] = []
    for i, declared in enumerate(defn.outputs):
        hits = [node.key for node in terminals if any(item.key == declared.key for item in effective_outputs(node))]
        if len(hits) == 1:
            continue
        reason = "未在任一终端节点的 outputs 契约中出现" if not hits else f"在多个终端节点中重复出现：{hits}"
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

SYS_BOOTSTRAP_KEYS: frozenset[str] = frozenset({"trace_id", "run_id", "started_at"})
SYS_CHAT_KEYS: frozenset[str] = frozenset({"history", "history_text"})  # V-12
SYS_LOOP_KEYS: frozenset[str] = frozenset({"iteration_index", "iteration_item"})
_LOOP_REF_CONFIG_KEYS: tuple[str, ...] = ("items", "exit_when", "while")
# do-while 语义（§5.3）：这两个通道在每轮 body 之后求值，故可见 body outputs。
_LOOP_LATE_CONFIG_KEYS: frozenset[str] = frozenset({"exit_when", "while"})


class _RefPhase(StrEnum):
    before_node = "before_node"
    after_node = "after_node"
    loop_boundary = "loop_boundary"


class _RefSite(NamedTuple):
    """A reference's precise value locator and evaluation phase."""

    path: tuple[str, ...]
    ref: RefPath
    owner: str
    param: str | None
    direct: bool
    phase: _RefPhase
    field: FieldDef | None = None

    @property
    def late(self) -> bool:
        return self.phase is _RefPhase.loop_boundary


def _iter_ref_sites(defn: WorkflowDefinition, ctx: ValidationContext) -> Iterator[_RefSite | ValidationIssue]:
    """Visit only runtime value sites, never static code/configuration strings."""
    for i, node in enumerate(defn.nodes):
        yield from _node_ref_sites(node, i, ctx)
    for i, edge in enumerate(defn.edges):
        if edge.condition is None:
            continue
        for side, value in (("left", edge.condition.left), ("right", edge.condition.right)):
            yield from _sites_in(
                value, ("edges", str(i), "condition", side), edge.source, None, phase=_RefPhase.after_node
            )


def _node_ref_sites(
    node: Node, i: int, ctx: ValidationContext, *, mapping_without_child: bool = False
) -> Iterator[_RefSite | ValidationIssue]:
    """The same runtime input sites for full validation and isolated targets."""
    for key, value in node.inputs.items():
        for site in _sites_in(value, ("nodes", str(i), "inputs", key), node.key, key):
            yield site
    config_keys = _LOOP_REF_CONFIG_KEYS if node.type == "loop" else ()
    if node.type == "subworkflow":
        config = _subworkflow_config(node)
        child = _selected_child(config, ctx) if config is not None else None
        mapping = (
            node.config.get("inputs_mapping") if mapping_without_child else (config.inputs_mapping if config else None)
        )
        if isinstance(mapping, dict) and (child is not None or mapping_without_child):
            fields = {field.key: field for field in child.inputs} if child else {}
            for key, value in mapping.items():
                yield from _sites_in(
                    value, ("nodes", str(i), "config", "inputs_mapping", key), node.key, key, field=fields.get(key)
                )
    for key in config_keys:
        if key in node.config:
            phase = (
                _RefPhase.loop_boundary
                if node.type == "loop" and key in _LOOP_LATE_CONFIG_KEYS
                else _RefPhase.before_node
            )
            yield from _sites_in(node.config[key], ("nodes", str(i), "config", key), node.key, None, phase=phase)


def _sites_in(
    value: Any,
    path: tuple[str, ...],
    owner: str,
    param: str | None,
    *,
    phase: _RefPhase = _RefPhase.before_node,
    field: FieldDef | None = None,
) -> Iterator[_RefSite | ValidationIssue]:
    direct = isinstance(value, dict) and set(value) == {"ref"}
    if not direct and isinstance(value, dict | list):
        entries = value.items() if isinstance(value, dict) else enumerate(value)
        for key, item in entries:
            child_field = (
                next((item for item in (field.fields or []) if item.key == key), None)
                if field is not None and isinstance(value, dict)
                else None
            )
            yield from _sites_in(item, (*path, str(key)), owner, None, phase=phase, field=child_field)
        return
    try:
        refs = extract_ref_paths(value)
    except InvalidRefError:
        # Exception text contains the submitted value, which can contain secrets.
        yield ValidationIssue(
            code="REF_INVALID",
            message=f"节点 {owner!r} 的引用形态非法（{'/'.join(path)}，规则7/V-03）：ref 必须是非空字符串段列表，模板路径不得含空段",
            path=path,
        )
        return
    for ref in refs:
        yield _RefSite(path, ref, owner, param, direct, phase, field)


class _RefScope(NamedTuple):
    """Precomputed visibility facts of one definition (topology + loop + cycles)."""

    positions: Mapping[str, int]  # node key -> position in defn.nodes
    ancestors: Mapping[str, frozenset[str]]
    descendants: Mapping[str, frozenset[str]]
    body_of: Mapping[str, str]  # loop body member -> loop key
    cycle_of: Mapping[str, frozenset[str]]
    guaranteed_before: Mapping[str, frozenset[str]]
    round_descendants: Mapping[str, frozenset[str]]
    cycle_exits: Mapping[frozenset[str], frozenset[str]]
    pre_body: frozenset[str]
    body_completed: Mapping[str, frozenset[str]]

    @classmethod
    def build(cls, defn: WorkflowDefinition, *, facts: TopologyAnalysis | None = None) -> _RefScope:
        facts = facts if facts is not None else analyze_topology(defn)
        index = {node.key: i for i, node in enumerate(defn.nodes)}
        pre_body = frozenset(key for key, config in _parsed_loop_configs(defn).items() if config.check_before_first)
        cycle_of = {key: members for members in facts.cycle_entries for key in members}
        ancestors = {
            key: frozenset(other for other in index if key in facts.descendants.get(other, frozenset()))
            for key in index
        }
        return cls(
            index,
            ancestors,
            facts.descendants,
            facts.body_owner,
            cycle_of,
            facts.guaranteed_before,
            facts.round_descendants,
            facts.cycle_exits,
            pre_body,
            {
                key: facts.guaranteed_before.get(body.terminal, frozenset()) | {body.terminal}
                for key, body in facts.bodies.items()
            },
        )


def _check_loop_configs(defn: WorkflowDefinition, *, node_keys: frozenset[str] | None = None) -> list[ValidationIssue]:
    """Save-phase shape/driver checks; runtime LoopNode guards remain independent."""
    issues: list[ValidationIssue] = []
    for i, node in enumerate(defn.nodes):
        if node.type != "loop" or (node_keys is not None and node.key not in node_keys):
            continue
        path = ("nodes", str(i), "config")
        missing_max = node.config.get("while") is not None and node.config.get("max_iterations") is None
        if missing_max:
            issues.append(
                ValidationIssue(
                    code="WHILE_MAX_ITERATIONS_REQUIRED",
                    message=f"loop 节点 {node.key!r} 使用 while 模式必须显式配置 max_iterations（{'/'.join(path)}/while，规则6）",
                    path=(*path, "while"),
                )
            )
        try:
            config = LoopConfig.model_validate(node.config)
        except ValidationError as exc:
            for error in exc.errors(include_input=False, include_context=False):
                location = tuple(str(segment) for segment in error["loc"])
                # Ownership/body diagnostics come from topology, and rule 6 wins.
                if location[:1] == ("body",) or (missing_max and location[:1] == ("max_iterations",)):
                    continue
                issue_path = (*path, *location)
                issues.append(
                    ValidationIssue(
                        code="LOOP_CONFIG_INVALID",
                        message=f"loop 节点 {node.key!r} 的配置形态非法（{'/'.join(issue_path)}，§4.8/V-16）",
                        path=issue_path,
                    )
                )
            continue
        detail: str | None = None
        if (config.items is None) == (config.while_ is None):
            detail = "items 与 while 必须且只能配置一项"
        elif config.parallel and (
            config.while_ is not None or config.exit_when is not None or config.check_before_first
        ):
            detail = "parallel 仅允许 foreach，不支持 while、exit_when 或 check_before_first"
        if detail is not None:
            issues.append(
                ValidationIssue(
                    code="LOOP_CONFIG_INVALID",
                    message=f"loop 节点 {node.key!r} {detail}（{'/'.join(path)}，§4.8/V-16）",
                    path=path,
                )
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


def _ref_shape_issue(site: _RefSite, *, root_only: bool = False) -> ValidationIssue | None:
    """Declaration-independent formal path shape, shared with untrusted snippets."""
    ref, root = site.ref, site.ref[0]
    if root not in RESERVED_ROOTS:
        return _issue("REF_NOT_FOUND", site, "的引用根非法（保留根见 RESERVED_ROOTS）", "规则1")
    if root_only:
        return None
    if root == "sys":
        if len(ref) != 2:
            return _issue("REF_DEPTH_EXCEEDED", site, "sys 只暴露一层键", "规则1")
        if ref[1] not in SYS_BOOTSTRAP_KEYS | SYS_CHAT_KEYS | SYS_LOOP_KEYS:
            allowed = sorted(SYS_BOOTSTRAP_KEYS | SYS_CHAT_KEYS | SYS_LOOP_KEYS)
            return _issue("REF_NOT_FOUND", site, f"不是 sys 的合法键（封闭集：{allowed}）", "规则1")
    if root == "state" and len(ref) != 2:
        return _issue("REF_DEPTH_EXCEEDED", site, "只支持 state.<var> 一层（受限全局变量无子字段契约）", "规则1")
    if root in {"input", "output"} and len(ref) < 2:
        return _issue("REF_NOT_FOUND", site, "路径不完整（需 <root>.<key>）", "规则1")
    if root in {"config", "secrets"} and len(ref) < 2:
        return _issue("REF_NOT_FOUND", site, f"不是已声明的 {root} 键", "规则1")
    if root == "nodes":
        if len(ref) < 3:
            return _issue("REF_NOT_FOUND", site, "路径不完整（需 nodes.<key>.<outputs|meta>.<field>）", "规则1")
        if ref[2] not in {"outputs", "meta"}:
            return _issue("REF_NOT_FOUND", site, f"第三段必须是 outputs|meta，实际为 {ref[2]!r}", "规则1")
    return None


def _check_ref_site(
    defn: WorkflowDefinition,
    scope: _RefScope,
    site: _RefSite,
    *,
    check_visibility: bool = True,
) -> list[ValidationIssue]:
    root = site.ref[0]
    invalid = _ref_shape_issue(site, root_only=True)
    if invalid is not None:
        return [invalid]
    if root == "nodes":
        return _check_node_ref(defn, scope, site, check_visibility=check_visibility)
    if root == "sys":
        return _check_sys_ref(defn, scope, site)
    if root in {"input", "output"}:
        if root == "input" and defn.kind == "chat":
            if tuple(site.ref) == ("input", "query"):
                return _check_param_type(defn, scope, site, FieldType.str)
            code = "REF_DEPTH_EXCEEDED" if tuple(site.ref[:2]) == ("input", "query") else "REF_NOT_FOUND"
            detail, rule = _WALK_DETAIL[code]
            return [_issue(code, site, detail, rule)]
        contract = defn.inputs if root == "input" else defn.outputs
        return _check_typed_root(defn, scope, site, contract, check_visibility=check_visibility)
    if root == "state":
        return _check_state_ref(defn, scope, site)
    return _check_flat_root(defn, site, root)


def _check_typed_root(
    defn: WorkflowDefinition,
    scope: _RefScope,
    site: _RefSite,
    contract: list[FieldDef],
    *,
    check_visibility: bool = True,
) -> list[ValidationIssue]:
    invalid = _ref_shape_issue(site)
    if invalid is not None:
        return [invalid]
    leaf, code = _walk_fields(contract, site.ref[1:])
    if code is not None:
        detail, rule = _WALK_DETAIL[code]
        return [_issue(code, site, detail, rule)]
    issues = _check_param_type(defn, scope, site, leaf.type if leaf is not None else None)
    if issues or site.ref[0] != "output" or not check_visibility:
        return issues
    providers = [
        node.key
        for node in _terminal_nodes(defn)
        if (defn.kind == "chat" or node.type == "output")
        and any(field.key == site.ref[1] for field in effective_outputs(node))
    ]
    if defn.kind == "task" and providers:
        if site.owner in providers and site.phase is _RefPhase.after_node:
            return _check_visibility(scope, site, site.owner)
        failures = [_check_visibility(scope, site, provider) for provider in providers]
        return next((failure for failure in failures if failure), [])
    # Chat's V-23 reports missing/ambiguous providers once at the declaration.
    return _check_visibility(scope, site, providers[0]) if len(providers) == 1 else []


def _check_state_ref(
    defn: WorkflowDefinition,
    scope: _RefScope,
    site: _RefSite,
) -> list[ValidationIssue]:
    invalid = _ref_shape_issue(site)
    if invalid is not None:
        return [invalid]
    var = defn.state.get(site.ref[1])
    if var is None:
        return [_issue("REF_NOT_FOUND", site, "不是已声明的 state 变量", "规则1")]
    return _check_param_type(defn, scope, site, var.type)


def _check_flat_root(defn: WorkflowDefinition, site: _RefSite, root: str) -> list[ValidationIssue]:
    """Config / secrets: only the top-level key is a contract (values are host-owned)."""
    declared: Mapping[str, Any] = defn.config if root == "config" else defn.secrets
    invalid = _ref_shape_issue(site)
    if invalid is not None:
        return [invalid]
    if site.ref[1] not in declared:
        return [_issue("REF_NOT_FOUND", site, f"不是已声明的 {root} 键", "规则1")]
    return []


def _check_sys_ref(
    defn: WorkflowDefinition,
    scope: _RefScope,
    site: _RefSite,
) -> list[ValidationIssue]:
    """Closed key set: bootstrap keys, chat history (V-12), loop cursor keys."""
    invalid = _ref_shape_issue(site)
    if invalid is not None:
        return [invalid]
    key = site.ref[1]
    if key in SYS_BOOTSTRAP_KEYS:
        return []
    if key in SYS_CHAT_KEYS:
        if defn.kind == "chat":
            return []
        return [_issue("REF_NOT_FOUND", site, "仅 kind=chat 暴露 sys.history / sys.history_text（V-12）", "规则1")]
    if key in SYS_LOOP_KEYS:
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
        if site.late or scope.body_of.get(site.owner) is not None:
            return []
        return [_issue("REF_LOOP_SCOPE", site, "仅在 loop body 作用域内可见（iteration_overlay 注入）", "规则4")]
    return []  # The shared shape guard already rejected unknown closed keys.


def _check_node_ref(
    defn: WorkflowDefinition,
    scope: _RefScope,
    site: _RefSite,
    *,
    check_visibility: bool = True,
) -> list[ValidationIssue]:
    ref = site.ref
    if len(ref) < 3:
        invalid = _ref_shape_issue(site)
        return [invalid] if invalid is not None else []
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
        invalid = _ref_shape_issue(site)
        return [invalid] if invalid is not None else []
    issues = _check_param_type(defn, scope, site, leaf_type)
    return issues or (_check_visibility(scope, site, key) if check_visibility else [])


def _accepted_input_types(kind: str, param: str) -> frozenset[FieldType] | None:
    descriptor = get_node_descriptor(kind)
    slot = descriptor.input_slots.get(param) if descriptor is not None else None
    return frozenset(slot.accepted_types) if slot is not None and slot.accepted_types else None


def _check_param_type(
    defn: WorkflowDefinition,
    scope: _RefScope,
    site: _RefSite,
    leaf_type: FieldType | None,
) -> list[ValidationIssue]:
    """Rule 2: only a bare ``{ref}`` leaf feeding a registered param is type-checked."""
    if leaf_type is None or not site.direct or (site.param is None and site.field is None):
        return []
    owner_index = scope.positions.get(site.owner)
    if owner_index is None:
        return []
    accepted = (
        frozenset({site.field.type})
        if site.field is not None
        else _accepted_input_types(defn.nodes[owner_index].type, site.param or "")
    )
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
            if target in scope.body_completed.get(loop_key, frozenset()):
                return []
            return [_issue("REF_NOT_GUARANTEED", site, "本轮条件路径不保证该 body 节点已执行（V-09）", "规则4")]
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
    if owner == target:
        if site.phase is _RefPhase.after_node:
            return []
        return [_issue("REF_NOT_GUARANTEED", site, "求值时当前节点尚未完成；跨轮数据须走 state（V-05）", "规则3")]
    if scope.body_of.get(owner) == target:
        return [_issue("REF_NOT_GUARANTEED", site, "所属 loop 尚未完成，collected 只在完成后可见（V-08）", "规则4")]
    cycle = scope.cycle_of.get(target)
    if cycle is not None:
        if scope.cycle_of.get(owner) == cycle:
            if target in scope.round_descendants.get(owner, frozenset()) and owner != target:
                return [
                    _issue(
                        "REF_DOWNSTREAM",
                        site,
                        "是同一 dispatch 环内单轮展开序在后的成员：跨轮上下文必须走 state + assign（V-22 ①②）",
                        "规则8",
                    )
                ]
            if target in scope.guaranteed_before.get(owner, frozenset()):
                return []
            if owner in scope.round_descendants.get(target, frozenset()):
                return [_issue("REF_NOT_GUARANTEED", site, "同轮条件路径不保证该节点已执行（V-22）", "规则8")]
            return [_issue("REF_SIBLING_INVISIBLE", site, "同轮并行兄弟分支互不可见（V-22）", "规则8")]
        exits = scope.cycle_exits.get(cycle, frozenset())
        if target in exits and owner in scope.descendants.get(target, frozenset()):
            if target in scope.guaranteed_before.get(owner, frozenset()):
                return []
            return [_issue("REF_NOT_GUARANTEED", site, "所选退出路径不保证该 exit 节点已执行（V-22）", "规则8")]
        return [
            _issue(
                "CYCLE_MEMBER_INVISIBLE",
                site,
                "是 dispatch 环成员：环外只能引用离环条件出边的 source（exit 节点）末轮 outputs 与 state（V-22 ③）",
                "规则8",
            )
        ]
    if target in scope.guaranteed_before.get(owner, frozenset()):
        return []
    if target in scope.ancestors.get(owner, frozenset()):
        return [_issue("REF_NOT_GUARANTEED", site, "到达该节点时不保证引用目标已产生输出", "规则3")]
    if target in scope.descendants.get(owner, frozenset()):
        return [_issue("REF_DOWNSTREAM", site, "指向下游节点：只能引用拓扑序在前的节点", "规则3")]
    return [_issue("REF_SIBLING_INVISIBLE", site, "指向并行兄弟分支：无拓扑序关系即互不可见", "规则3")]


@dataclass(frozen=True)
class _DebugRequirement:
    """Pure description of one original reference, independent of HTTP models."""

    path: RefPath
    binding_path: RefPath | None
    type: str
    fields: list[FieldDef] | None
    required: bool
    source: Literal["binding", "definition", "host", "generated", "context"]
    uses: tuple[tuple[str, ...], ...]
    has_default: bool
    default: Any


@dataclass(frozen=True)
class _DebugLoopContext:
    loop_key: str
    mode: Literal["foreach", "while"]
    index_default: Literal[0] = 0
    item_required: bool = False


@dataclass(frozen=True)
class _DebugTarget:
    definition: WorkflowDefinition
    node: Node
    requirements: tuple[_DebugRequirement, ...]
    loop_context: _DebugLoopContext | None


def _is_finite_json(value: Any) -> bool:
    """Check JSON data without coercion, repr, expression evaluation or recursion."""
    active: set[int] = set()
    pending: list[tuple[Any, bool]] = [(value, False)]
    while pending:
        item, leaving = pending.pop()
        if leaving:
            active.remove(id(item))
            continue
        if item is None or type(item) in (str, bool, int):
            continue
        if type(item) is float:
            if not math.isfinite(item):
                return False
            continue
        if type(item) not in (list, dict) or id(item) in active:
            return False
        if isinstance(item, dict) and any(type(key) is not str for key in item):
            return False
        active.add(id(item))
        pending.append((item, True))
        pending.extend((child, False) for child in (item.values() if isinstance(item, dict) else item))
    return True


def _debug_json_safe(value: Any) -> bool:
    """Probe actual JSON/copy capabilities without imposing a separate depth policy."""
    if not _is_finite_json(value):
        return False
    try:
        to_json(value)
        deepcopy(value)
    except (ValueError, RecursionError):
        return False
    return True


def _debug_definition_issues(definition: WorkflowDefinition) -> list[ValidationIssue]:
    """Preflight Any-valued DSL locations before serialization and recursive copies."""
    candidates: list[tuple[tuple[str, ...], Any]] = []
    for path, field, _ in _iter_declared_fields(definition):
        candidates.append(((*path, "default"), field.default))
    candidates.extend((("state", key, "default"), var.default) for key, var in definition.state.items())
    for name in ("config", "ui_layout"):
        candidates.extend(((name, key), value) for key, value in getattr(definition, name).items())
    for index, node in enumerate(definition.nodes):
        for name in ("inputs", "config"):
            candidates.extend((("nodes", str(index), name, key), value) for key, value in getattr(node, name).items())
    for index, edge in enumerate(definition.edges):
        if edge.condition is not None:
            for name in ("left", "right"):
                candidates.append((("edges", str(index), "condition", name), getattr(edge.condition, name)))
    issues = [
        _debug_issue("DEBUG_INPUT_INVALID", ("definition", *path))
        for path, value in candidates
        if not _debug_json_safe(value)
    ]
    if issues:
        return issues
    try:
        # Include the enclosing DSL containers in the actual serializer/copy
        # probe: a leaf fitting alone need not fit inside the complete document.
        definition.model_dump_json()
        definition.model_copy(deep=True)
    except (ValueError, RecursionError):
        return [_debug_issue("DEBUG_INPUT_INVALID", ("definition",))]
    return []


def _debug_snapshot_issues(
    child: WorkflowDefinition, ctx: ValidationContext, *, source_only: bool
) -> list[ValidationIssue]:
    """Check only copied declarations or the selected real child's full call tree."""
    if source_only:
        issues: list[ValidationIssue] = []
        pending: list[tuple[tuple[str, ...], FieldDef]] = [
            (("outputs", str(index)), field) for index, field in enumerate(child.outputs)
        ]
        while pending:
            path, field = pending.pop()
            if not _debug_json_safe(field.default):
                issues.append(_debug_issue("DEBUG_INPUT_INVALID", (*path, "default")))
            pending.extend(((*path, "fields", str(index)), nested) for index, nested in enumerate(field.fields or []))
        if not issues:
            try:
                to_json(child.outputs)
                deepcopy(child.outputs)
            except (ValueError, RecursionError):
                issues.append(_debug_issue("DEBUG_INPUT_INVALID", ("outputs",)))
        return issues
    issues = []
    selected: list[tuple[tuple[str, ...], WorkflowDefinition]] = [((), child)]
    seen: set[tuple[str, int]] = set()
    while selected:
        path, current = selected.pop()
        identity = (current.workflow_id, current.version)
        if identity in seen:
            continue
        seen.add(identity)
        current_issues = _debug_definition_issues(current)
        issues.extend(issue.model_copy(update={"path": (*path, *(issue.path or ()))}) for issue in current_issues)
        if current_issues:
            continue
        for index, node in enumerate(current.nodes):
            if node.type != "subworkflow":
                continue
            config = _subworkflow_config(node)
            nested = _selected_child(config, ctx) if config is not None else None
            if nested is not None:
                selected.append(((*path, "nodes", str(index), "config", "version"), nested))
    return issues


def _debug_issue(code: str, path: tuple[str, ...]) -> ValidationIssue:
    """Do not echo arbitrary binding keys, payloads, or exception text."""
    messages = {
        "DEBUG_NODE_UNSUPPORTED": "所选节点不支持临时单节点调试",
        "DEBUG_INPUT_MISSING": "实际引用所需的样例数据缺失",
        "DEBUG_INPUT_INVALID": "调试值或上下文不符合有限 JSON 与声明契约",
        "DEBUG_BINDING_CONFLICT": "绑定路径重复、父子冲突或不是允许的实际引用",
    }
    return ValidationIssue(code=code, path=path, message=messages[code])


def _debug_components(definition: WorkflowDefinition, seeds: set[str]) -> frozenset[str]:
    """Close reverse dependencies and loop ownership over the unchanged draft.

    Every path returning to a proof node belongs to this cone, including all
    relevant SCC members and alternative entrances. Outgoing edges stay in the
    topology facts as opaque proof boundaries; their successors cannot return.
    """
    related = set(seeds)
    bodies = [
        {node.key, *(key for key in node.config["body"] if isinstance(key, str))}
        for node in definition.nodes
        if node.type == "loop" and isinstance(node.config.get("body"), list)
    ]
    changed = True
    while changed:
        previous = set(related)
        related.update(edge.source for edge in definition.edges if edge.target in related)
        for group in bodies:
            if group & related:
                related.update(group)
        changed = previous != related
    return frozenset(related)


def _debug_terminal_keys(definition: WorkflowDefinition) -> frozenset[str]:
    """Discover possible output providers from raw terminal/ownership facts only."""
    members = {
        key
        for node in definition.nodes
        if node.type == "loop" and isinstance(node.config.get("body"), list)
        for key in node.config["body"]
        if isinstance(key, str)
    }
    outgoing = {edge.source for edge in definition.edges}
    explicit = {edge.source for edge in definition.edges if edge.target == "END"}
    return frozenset(
        node.key
        for node in definition.nodes
        if node.key not in members and (node.key not in outgoing or node.key in explicit)
    )


def _debug_field(definition: WorkflowDefinition, ref: RefPath) -> FieldDef:
    """Describe already validated refs using the original declaration, never samples."""
    root = ref[0]
    if root in {"input", "output"}:
        if root == "input" and definition.kind == "chat":
            return FieldDef(key="query")
        fields = definition.inputs if root == "input" else definition.outputs
        field, _ = _walk_fields(fields, ref[1:])
        if field is not None:
            return field.model_copy(deep=True)
    if root == "nodes":
        node = next(node for node in definition.nodes if node.key == ref[1])
        if ref[2] == "outputs":
            if len(ref) == 3:
                return FieldDef(key="outputs", type=FieldType.object, fields=deepcopy(effective_outputs(node)))
            field, _ = _walk_fields(effective_outputs(node), ref[3:])
            if field is not None:
                return field.model_copy(deep=True)
        if ref[2:] == ("meta", "finished_at"):
            return FieldDef(key="finished_at", type=FieldType.str)
    if root == "state":
        var = definition.state[ref[1]]
        return FieldDef(key="value", type=var.type, required=False, default=_state_var_default(var))
    if root == "sys":
        kind = (
            FieldType.int
            if ref[1] == "iteration_index"
            else FieldType.list
            if ref[1] == "history"
            else (FieldType.json if ref[1] == "iteration_item" else FieldType.str)
        )
        return FieldDef(key=ref[1], type=kind)
    return FieldDef(key="value", type=FieldType.json)


def _debug_default(definition: WorkflowDefinition, ref: RefPath) -> tuple[bool, Any, bool]:
    """Describe defaults separately from whether formal bootstrap may supply them."""
    field = _debug_field(definition, ref)
    declared = "default" in field.model_fields_set
    if ref[0] == "state":
        return True, field.default, True
    if ref[0] != "input" or definition.kind == "chat":
        return declared, field.default, False
    level = definition.inputs
    inherited = False
    value: Any = None
    for segment in ref[1:]:
        current = next(item for item in level if item.key == segment)
        if inherited and isinstance(value, dict) and segment in value:
            value = value[segment]
        else:
            inherited = not current.required and current.default is not None
            value = deepcopy(current.default) if inherited else None
        level = current.fields or []
    return (True, value, True) if inherited else (declared, field.default, False)


def _debug_requirements(definition: WorkflowDefinition, sites: Sequence[_RefSite]) -> tuple[_DebugRequirement, ...]:
    grouped: dict[RefPath, list[tuple[str, ...]]] = {}
    for site in sites:
        use = ("definition", *site.path)
        uses = grouped.setdefault(site.ref, [])
        if use not in uses:
            uses.append(use)
    result: list[_DebugRequirement] = []
    for ref, uses in grouped.items():
        field = _debug_field(definition, ref)
        source: Literal["binding", "definition", "host", "generated", "context"] = "binding"
        if ref[0] == "config":
            source = "definition"
        elif ref[0] == "secrets":
            source = "host"
        elif ref[0] == "sys":
            source = "generated" if ref[1] in SYS_BOOTSTRAP_KEYS else "context"
        declared_default, default, _ = _debug_default(definition, ref)
        has_default = source == "binding" and declared_default
        result.append(
            _DebugRequirement(
                path=ref,
                binding_path=ref if source == "binding" else None,
                type=field.type.value,
                fields=deepcopy(field.fields),
                required=field.required,
                source=source,
                uses=tuple(uses),
                has_default=has_default,
                default=deepcopy(default) if has_default else None,
            )
        )
    return tuple(
        replace(
            item,
            binding_path=min(
                (
                    other.path
                    for other in result
                    if other.source == "binding" and item.path[: len(other.path)] == other.path
                ),
                key=len,
            ),
        )
        if item.source == "binding"
        else item
        for item in result
    )


def _debug_related_node_keys(definition: WorkflowDefinition, *, node_key: str) -> tuple[list[RefPath], frozenset[str]]:
    """Discover exact selected/source declarations using the original ref-site visitor."""
    index = next((i for i, node in enumerate(definition.nodes) if node.key == node_key), None)
    if index is None:
        return [], frozenset()
    node = definition.nodes[index]
    # Collect references without requiring selected child facts yet. The same
    # site visitor revisits mapping values with their child's type contract below.
    preliminary: list[_RefSite | ValidationIssue] = []
    for key, value in node.inputs.items():
        preliminary.extend(_sites_in(value, ("nodes", str(index), "inputs", key), node.key, key))
    if node.type == "subworkflow":
        mapping = node.config.get("inputs_mapping")
        if isinstance(mapping, dict):
            for key, value in mapping.items():
                preliminary.extend(
                    _sites_in(value, ("nodes", str(index), "config", "inputs_mapping", key), node.key, key)
                )
    refs = [site.ref for site in preliminary if isinstance(site, _RefSite)]
    needed = {node_key} | {ref[1] for ref in refs if len(ref) > 1 and ref[0] == "nodes"}
    output_keys = {ref[1] for ref in refs if len(ref) > 1 and ref[0] == "output"}
    if output_keys:
        terminals = _debug_terminal_keys(definition)
        needed.update(
            item.key
            for item in definition.nodes
            if item.key in terminals
            and (item.type == "subworkflow" or any(field.key in output_keys for field in effective_outputs(item)))
        )
    return refs, frozenset(needed)


def _normalize_scoped_outputs(
    definition: WorkflowDefinition, selected: frozenset[str], needed: frozenset[str]
) -> tuple[WorkflowDefinition, list[ValidationIssue]]:
    """Infer selected contracts from related declarations without running unrelated rules."""
    scoped = definition.model_copy(deep=True)
    scoped.outputs = []
    for node in scoped.nodes:
        if node.key not in needed and node.type == "llm":
            node.type = "unexecuted_declaration"
        if node.key not in selected and node.type == "output":
            node.type = "unexecuted_declaration"
    normalized, raw_issues = normalize_output_definition(scoped)
    result = definition.model_copy(deep=True)
    for index, node in enumerate(result.nodes):
        if node.key in needed:
            node.outputs = normalized.nodes[index].outputs
    issues = [
        ValidationIssue(code=i.code, path=i.path, message=i.message)
        for i in raw_issues
        if i.path[0] == "nodes"
        and definition.nodes[int(i.path[1])].key in selected
        and (i.code != "NODE_CONFIG_INVALID" or i.path[-1:] != ("config",))
    ]
    return result, issues


def _analyze_debug_target(
    definition: WorkflowDefinition,
    *,
    node_key: str,
    ctx: ValidationContext,
    allow_pin: bool,
) -> tuple[_DebugTarget | None, ValidationReport]:
    """Validate just target values against unchanged original declaration/scope facts."""
    preflight = _debug_definition_issues(definition)
    if preflight:
        return None, ValidationReport(issues=preflight)
    index = next((i for i, node in enumerate(definition.nodes) if node.key == node_key), None)
    if index is None:
        return None, ValidationReport(
            issues=[ValidationIssue(code="REF_NOT_FOUND", path=("definition", "nodes"), message="所选节点不存在")]
        )
    node = definition.nodes[index]
    descriptor = get_node_descriptor(node.type)
    if descriptor is None or not descriptor.capabilities.debug_supported:
        return None, ValidationReport(
            issues=[_debug_issue("DEBUG_NODE_UNSUPPORTED", ("definition", "nodes", str(index), "type"))]
        )
    refs, needed = _debug_related_node_keys(definition, node_key=node_key)
    prepared, issues = _prepare_subworkflows(
        definition,
        ctx,
        node_keys=frozenset(needed),
        allow_pin=allow_pin,
        source_only=frozenset(needed - {node_key}),
        debug_preflight=True,
    )
    if any(issue.code == "DEBUG_INPUT_INVALID" for issue in issues):
        return None, ValidationReport(
            issues=[issue.model_copy(update={"path": ("definition", *(issue.path or ()))}) for issue in issues]
        )
    prepared, output_issues = _normalize_scoped_outputs(prepared, frozenset({node_key}), frozenset(needed))
    issues.extend(output_issues)
    issues.extend(_check_node_keys(prepared, node_keys=frozenset({node_key})))
    node = prepared.nodes[index]
    has_body = any(
        item.type == "loop" and isinstance(item.config.get("body"), list) and node_key in item.config["body"]
        for item in prepared.nodes
    )
    needs_topology = (
        node.type == "output"
        or has_body
        or any(
            ref[0] in {"nodes", "output"} or ref[:2] in {("sys", "iteration_index"), ("sys", "iteration_item")}
            for ref in refs
        )
    )
    facts = _analyze_topology(prepared, _debug_components(prepared, set(needed))) if needs_topology else None
    if facts is not None:
        issues.extend(ValidationIssue(code=item.code, message=item.message, path=item.path) for item in facts.issues)
        scope = _RefScope.build(prepared, facts=facts)
        issues.extend(
            ValidationIssue(code=i.code, path=i.path, message=i.message)
            for i in _output_location_issues(prepared, facts)
            if i.path[0] == "nodes"
            and prepared.nodes[int(i.path[1])].key == node_key
            or i.path[0] == "edges"
            and prepared.edges[int(i.path[1])].source == node_key
        )
    else:
        scope = _RefScope(
            positions={item.key: i for i, item in enumerate(prepared.nodes)},
            ancestors={},
            descendants={},
            body_of={},
            cycle_of={},
            guaranteed_before={},
            round_descendants={},
            cycle_exits={},
            pre_body=frozenset(),
            body_completed={},
        )
    sites: list[_RefSite] = []
    for site in _node_ref_sites(node, index, ctx):
        if isinstance(site, ValidationIssue):
            issues.append(site)
            continue
        sites.append(site)
        issues.extend(_check_ref_site(prepared, scope, site))
        if site.ref[0] == "output" and len(site.ref) > 1 and facts is not None:
            providers = [
                item
                for item in prepared.nodes
                if item.key in facts.terminals and any(field.key == site.ref[1] for field in effective_outputs(item))
            ]
            if len(providers) != 1:
                issues.append(_issue("OUTPUT_KEY_UNPROJECTED", site, "无唯一终端提供者", "V-23"))
    issues.extend(_node_static_issues(node, index, ctx))
    issues.extend(_check_inputs_registry(node, index))
    if node.type == "python":
        issues.extend(_check_python_contract(node, index))
    if node.type == "subworkflow":
        # check_nesting only traverses actual selected calls. It already uses a
        # one-node traversal root; no topology is analyzed on that traversal root.
        single = prepared.model_copy(update={"nodes": [node]})
        for issue in check_nesting(single, ctx):
            path = issue.path
            if path is not None and path[:2] == ("nodes", "0"):
                issue = issue.model_copy(update={"path": ("nodes", str(index), *path[2:])})
            issues.append(issue)
    # Check only declaration trees consumed by the target and its sources.
    for path, _field, depth in _iter_declared_fields(prepared):
        selected = path[:2] == ("nodes", str(index))
        if path[0] == "nodes" and int(path[1]) != index:
            selected = prepared.nodes[int(path[1])].key in needed
        if path[0] in {"inputs", "outputs"}:
            selected = any(
                ref[0] == ("input" if path[0] == "inputs" else "output")
                and len(ref) > 1
                and ref[1] == (prepared.inputs if path[0] == "inputs" else prepared.outputs)[int(path[1])].key
                for ref in refs
            )
        if selected and depth > MAX_FIELDS_DEPTH:
            issues.append(ValidationIssue(code="FIELDS_DEPTH_INVALID", path=path, message="相关声明超过字段深度上限"))
    loop_key = scope.body_of.get(node_key)
    loop_context = None
    if loop_key is not None:
        loop_node = next(item for item in prepared.nodes if item.key == loop_key)
        loop_index = prepared.nodes.index(loop_node)
        loop_only = prepared.model_copy(update={"nodes": [loop_node]})
        for issue in _check_loop_configs(loop_only):
            path = issue.path
            issues.append(issue.model_copy(update={"path": ("nodes", str(loop_index), *path[2:]) if path else path}))
        mode = "while" if loop_node.config.get("while") is not None else "foreach"
        item_required = ("sys", "iteration_item") in refs
        if mode == "while" and item_required:
            site = next(site for site in sites if site.ref == ("sys", "iteration_item"))
            issues.append(_issue("REF_LOOP_SCOPE", site, "while body 没有 iteration_item", "V-16"))
        loop_context = _DebugLoopContext(loop_key=loop_key, mode=mode, item_required=item_required)
    if any(ref[:2] in {("sys", "history"), ("sys", "history_text")} for ref in refs):
        issues.extend(_check_memory(prepared))
    report = ValidationReport(
        issues=[
            item.model_copy(update={"path": ("definition", *item.path) if item.path else ("definition",)})
            for item in issues
        ]
    )
    if not report.ok:
        return None, report
    requirements = _debug_requirements(prepared, sites)
    for requirement in requirements:
        if requirement.has_default and not _debug_json_safe(requirement.default):
            report.issues.append(_debug_issue("DEBUG_INPUT_INVALID", requirement.uses[0]))
    if not report.ok:
        return None, report
    return _DebugTarget(prepared, node, requirements, loop_context), report


def _put_debug_value(state: dict[str, Any], path: RefPath, value: Any) -> None:
    channel, rest = channel_name_for(path)
    if not rest:
        state[channel] = deepcopy(value)
        return
    cursor = state.setdefault(channel, {})
    for segment in rest[:-1]:
        cursor = cursor.setdefault(segment, {})
    cursor[rest[-1]] = deepcopy(value)


def _debug_context_state(
    target: _DebugTarget, context: Mapping[str, Any]
) -> tuple[dict[str, Any], list[ValidationIssue]]:
    system: dict[str, Any] = {}
    issues: list[ValidationIssue] = []
    loop = target.loop_context
    history_needed = any(
        item.path[:2] in {("sys", "history"), ("sys", "history_text")} for item in target.requirements
    )
    allowed = ({"iteration_index"} if loop else set()) | ({"history"} if history_needed else set())
    if loop is not None and loop.item_required and loop.mode == "foreach":
        allowed.add("iteration_item")
    if set(context) - allowed:
        issues.append(_debug_issue("DEBUG_INPUT_INVALID", ("context",)))
    if loop is not None:
        index = context.get("iteration_index", loop.index_default)
        if type(index) is not int or index < 0:
            issues.append(_debug_issue("DEBUG_INPUT_INVALID", ("context", "iteration_index")))
        else:
            system["iteration_index"] = index
        if loop.item_required:
            if "iteration_item" not in context:
                issues.append(_debug_issue("DEBUG_INPUT_MISSING", ("context", "iteration_item")))
            elif not _debug_json_safe(context["iteration_item"]):
                issues.append(_debug_issue("DEBUG_INPUT_INVALID", ("context", "iteration_item")))
            else:
                system["iteration_item"] = deepcopy(context["iteration_item"])
    if history_needed:
        raw_history = context.get("history", [])
        try:
            _, history = _normalize_chat_payload(target.definition, {"query": "debug", "history": raw_history})
        except WorkflowValidationError:
            issues.append(_debug_issue("DEBUG_INPUT_INVALID", ("context", "history")))
        else:
            memory = target.definition.features.memory
            if memory is None or not memory.enabled:
                history = []
            elif memory.strategy == "window" and memory.window is not None:
                history = history[-memory.window :]
            system["history"] = history
            system["history_text"] = _render_history_text(history)
    return system, issues


def _validate_debug_values(
    target: _DebugTarget,
    bindings: Sequence[tuple[RefPath, Any]],
    context: Mapping[str, Any],
) -> tuple[dict[str, Any], ValidationReport]:
    """Build detached business channels; samples never enter the DSL resolver."""
    issues = _debug_definition_issues(target.definition)
    if issues:
        return {}, ValidationReport(issues=issues)
    system, issues = _debug_context_state(target, context)
    state: dict[str, Any] = {"input": {}, "output": {}, "config": deepcopy(target.definition.config), "sys": system}
    allowed = {
        item.path: item for item in target.requirements if item.source == "binding" and item.binding_path == item.path
    }
    supplied: dict[RefPath, Any] = {}
    for index, (path, value) in enumerate(bindings):
        location = ("bindings", str(index))
        if path not in allowed or any(path[: len(other)] == other or other[: len(path)] == path for other in supplied):
            issues.append(_debug_issue("DEBUG_BINDING_CONFLICT", (*location, "path")))
            continue
        supplied[path] = value
        if not _debug_json_safe(value):
            issues.append(_debug_issue("DEBUG_INPUT_INVALID", (*location, "value")))
            continue
        field = _debug_field(target.definition, path)
        normalized, errors = _check_value(field, value, "", fill_defaults=path[0] == "input")
        if errors or not _debug_json_safe(normalized):
            issues.append(_debug_issue("DEBUG_INPUT_INVALID", (*location, "value")))
            continue
        if path == ("input", "query") and (not isinstance(value, str) or not value.strip()):
            issues.append(_debug_issue("DEBUG_INPUT_INVALID", (*location, "value")))
            continue
        _put_debug_value(state, path, normalized)
    for path, requirement in allowed.items():
        if path in supplied:
            continue
        field = _debug_field(target.definition, path)
        # Only workflow inputs and state receive formal bootstrap defaults.
        _, default, has_value = _debug_default(target.definition, path)
        if not has_value:
            issues.append(_debug_issue("DEBUG_INPUT_MISSING", requirement.uses[0]))
            continue
        normalized, errors = _check_value(field, default, "", fill_defaults=path[0] == "input")
        if errors or not _debug_json_safe(normalized):
            issues.append(_debug_issue("DEBUG_INPUT_INVALID", requirement.uses[0]))
        else:
            _put_debug_value(state, path, normalized)
    # A whole-object binding may still omit an actually referenced optional child.
    pool = VarPool(state)
    for requirement in target.requirements:
        if requirement.source in {"binding", "definition"} and not pool.has(requirement.path):
            if not any(issue.path in requirement.uses for issue in issues):
                issues.append(_debug_issue("DEBUG_INPUT_MISSING", requirement.uses[0]))
    return state, ValidationReport(issues=issues)


@dataclass(frozen=True)
class _SnippetRefUse:
    """A proved actual full reference and its snippet-relative use position."""

    path: RefPath
    location: tuple[str, ...]


@dataclass(frozen=True)
class _SnippetSourceScope:
    """Original-scope proof; the parsed view never substitutes for raw export bytes."""

    definition: WorkflowDefinition | None
    selected_keys: tuple[str, ...]
    expanded_keys: tuple[str, ...]
    ref_uses: tuple[_SnippetRefUse, ...]
    report: ValidationReport


def _snippet_issue(code: str, path: tuple[str, ...]) -> ValidationIssue:
    messages = {
        "DSL_SHAPE_INVALID": "源草稿不符合正式 DSL 组件结构或有限 JSON 约束",
        "SNIPPET_SELECTION_INVALID": "选区必须包含唯一实际节点，不能选择 END 或未知节点",
        "SNIPPET_LIMIT_EXCEEDED": "片段转换输入或必要闭包超过容量限制",
        "NODE_KEY_INVALID": "源节点 key 不符合正式格式或超过 128 字符",
    }
    return ValidationIssue(code=code, path=path, message=messages[code])


def _snippet_parse_source(definition: JsonObject) -> tuple[WorkflowDefinition | None, ValidationReport]:
    if not _debug_json_safe(definition):
        return None, ValidationReport(issues=[_snippet_issue("DSL_SHAPE_INVALID", ("definition",))])
    try:
        parsed = WorkflowDefinition.model_validate(definition)
    except ValidationError:
        return None, ValidationReport(issues=[_snippet_issue("DSL_SHAPE_INVALID", ("definition",))])
    if re.fullmatch(r"[A-Za-z0-9_-]{1,64}", parsed.workflow_id) is None:
        return None, ValidationReport(issues=[_snippet_issue("DSL_SHAPE_INVALID", ("definition", "workflow_id"))])
    return parsed, ValidationReport()


def _snippet_expand_keys(
    definition: WorkflowDefinition, selected_keys: tuple[str, ...], *, max_nodes: int | None = None
) -> tuple[tuple[str, ...], tuple[str, ...], ValidationReport]:
    """Close ownership and prove original structural facts without child facts or repairs."""
    keys = {node.key for node in definition.nodes}
    if (
        not selected_keys
        or len(set(selected_keys)) != len(selected_keys)
        or not set(selected_keys) <= keys
        or "END" in selected_keys
    ):
        return (), (), ValidationReport(issues=[_snippet_issue("SNIPPET_SELECTION_INVALID", ("node_keys",))])
    selected = tuple(node.key for node in definition.nodes if node.key in selected_keys)
    expanded = set(selected)
    if max_nodes is not None and len(expanded) > max_nodes:
        return selected, (), ValidationReport(issues=[_snippet_issue("SNIPPET_LIMIT_EXCEEDED", ("node_keys",))])
    groups = [
        {node.key, *(key for key in node.config.get("body", []) if isinstance(key, str))}
        for node in definition.nodes
        if node.type == "loop" and isinstance(node.config.get("body"), list)
    ]
    changed = True
    while changed:
        previous = set(expanded)
        for group in groups:
            if group & expanded:
                expanded.update(group)
                if max_nodes is not None and len(expanded) > max_nodes:
                    return (
                        selected,
                        (),
                        ValidationReport(issues=[_snippet_issue("SNIPPET_LIMIT_EXCEEDED", ("node_keys",))]),
                    )
        changed = expanded != previous
    # The original body analyzer owns missing/shared/nested/body-edge rules.
    # Its incident boundaries are preserved, including crossing external edges.
    relevant = frozenset(expanded)
    facts = _analyze_topology(definition, _debug_components(definition, expanded))
    report = ValidationReport(
        issues=[ValidationIssue(code=item.code, message=item.message, path=item.path) for item in facts.issues]
    )
    report.issues.extend(_check_loop_configs(definition, node_keys=relevant))
    return selected, tuple(node.key for node in definition.nodes if node.key in expanded), report


def _snippet_ref_sites(
    definition: WorkflowDefinition, selected: frozenset[str], ctx: ValidationContext, *, preliminary: bool = False
) -> Iterator[_RefSite | ValidationIssue]:
    for index, node in enumerate(definition.nodes):
        if node.key in selected:
            yield from _node_ref_sites(node, index, ctx, mapping_without_child=preliminary)
    for index, edge in enumerate(definition.edges):
        if edge.source not in selected or edge.target not in selected or edge.condition is None:
            continue
        for side in ("left", "right"):
            yield from _sites_in(
                getattr(edge.condition, side),
                ("edges", str(index), "condition", side),
                edge.source,
                None,
                phase=_RefPhase.after_node,
            )


def _snippet_needed_keys(
    definition: WorkflowDefinition, sites: Sequence[_RefSite], selected: frozenset[str]
) -> frozenset[str]:
    needed = set(selected)
    needed.update(site.ref[1] for site in sites if len(site.ref) > 1 and site.ref[0] == "nodes")
    output_keys = {site.ref[1] for site in sites if len(site.ref) > 1 and site.ref[0] == "output"}
    if output_keys:
        terminals = _debug_terminal_keys(definition)
        needed.update(
            node.key
            for node in definition.nodes
            if node.key in terminals
            and (node.type == "subworkflow" or any(field.key in output_keys for field in effective_outputs(node)))
        )
    return frozenset(needed)


def _validate_snippet_source(
    definition: JsonObject, *, selected_keys: tuple[str, ...], ctx: ValidationContext
) -> _SnippetSourceScope:
    """Select rules before running them and prove values against the unchanged graph."""
    parsed, report = _snippet_parse_source(definition)
    if parsed is None:
        return _SnippetSourceScope(None, (), (), (), report)
    selected, expanded, report = _snippet_expand_keys(parsed, selected_keys)
    if not report.ok:
        return _SnippetSourceScope(None, selected, expanded, (), report)
    selected_set = frozenset(expanded)
    preliminary = list(_snippet_ref_sites(parsed, selected_set, ctx, preliminary=True))
    sites = [site for site in preliminary if isinstance(site, _RefSite)]
    needed = _snippet_needed_keys(parsed, sites, selected_set)
    # Output providers contribute only selected declarations; their unrelated
    # node configuration and child call tree do not become execution scope.
    prepared, issues = _prepare_subworkflows(parsed, ctx, node_keys=needed, source_only=needed - selected_set)
    prepared, output_issues = _normalize_scoped_outputs(prepared, selected_set, needed)
    issues.extend(output_issues)
    issues = [
        issue.model_copy(
            update={"message": f"{issue.message}（version={prepared.nodes[int(issue.path[1])].config['version']}）"}
        )
        if issue.code == "SUBWORKFLOW_VERSION_PINNED" and issue.path is not None
        else issue
        for issue in issues
    ]
    related = _debug_components(prepared, set(needed))
    facts = _analyze_topology(prepared, related)
    issues.extend(
        ValidationIssue(code=i.code, path=i.path, message=i.message)
        for i in _output_location_issues(prepared, facts)
        if i.path[0] == "nodes"
        and prepared.nodes[int(i.path[1])].key in selected_set
        or i.path[0] == "edges"
        and prepared.edges[int(i.path[1])].source in selected_set
    )
    issues.extend(ValidationIssue(code=item.code, message=item.message, path=item.path) for item in facts.issues)
    issues.extend(_check_loop_configs(prepared, node_keys=related))
    scope = _RefScope.build(prepared, facts=facts)
    for index, node in enumerate(prepared.nodes):
        if node.key in needed and (not NODE_KEY_RE.fullmatch(node.key) or len(node.key) > 128):
            issues.append(_snippet_issue("NODE_KEY_INVALID", ("nodes", str(index), "key")))
        if node.key in selected_set:
            issues.extend(_node_static_issues(node, index, ctx))
            issues.extend(_check_inputs_registry(node, index))
            if node.type == "python":
                issues.extend(_check_python_contract(node, index))
    sites = []
    for site in _snippet_ref_sites(prepared, selected_set, ctx):
        if isinstance(site, ValidationIssue):
            issues.append(site)
            continue
        sites.append(site)
        issues.extend(_check_ref_site(prepared, scope, site))
        if site.ref[0] == "output" and len(site.ref) > 1:
            providers = [
                node
                for node in prepared.nodes
                if node.key in facts.terminals and any(field.key == site.ref[1] for field in effective_outputs(node))
            ]
            if len(providers) != 1:
                issues.append(_issue("OUTPUT_KEY_UNPROJECTED", site, "无唯一终端提供者", "V-23"))
        if site.ref == ("sys", "iteration_item"):
            owner = scope.body_of.get(site.owner, site.owner if site.late else None)
            loop = next((node for node in prepared.nodes if node.key == owner), None)
            if loop is not None and loop.config.get("while") is not None:
                issues.append(_issue("REF_LOOP_SCOPE", site, "while body 没有 iteration_item", "V-16"))
    refs = [site.ref for site in sites]
    for path, _field, depth in _iter_declared_fields(prepared):
        used = path[0] == "nodes" and prepared.nodes[int(path[1])].key in needed
        if path[0] in {"inputs", "outputs"}:
            root = "input" if path[0] == "inputs" else "output"
            used = any(
                ref[:2] == (root, (prepared.inputs if root == "input" else prepared.outputs)[int(path[1])].key)
                for ref in refs
            )
        if used and depth > MAX_FIELDS_DEPTH:
            issues.append(ValidationIssue(code="FIELDS_DEPTH_INVALID", path=path, message="相关声明超过字段深度上限"))
    if any(ref[:2] in {("sys", "history"), ("sys", "history_text")} for ref in refs):
        issues.extend(_check_memory(prepared))
    # Nesting already chooses a single-node traversal root without graph proof;
    # all topology/ref proof above continues to consume the original definition.
    for index, node in enumerate(prepared.nodes):
        if node.key in selected_set and node.type == "subworkflow":
            for issue in check_nesting(prepared.model_copy(update={"nodes": [node]}), ctx):
                path = issue.path
                issues.append(issue.model_copy(update={"path": ("nodes", str(index), *path[2:]) if path else path}))
    report = ValidationReport(issues=issues)
    if not report.ok:
        return _SnippetSourceScope(None, selected, expanded, (), report)
    node_positions = {key: str(index) for index, key in enumerate(expanded)}
    edge_positions = {
        str(index): str(new)
        for new, (index, _edge) in enumerate(
            (index, edge)
            for index, edge in enumerate(prepared.edges)
            if edge.source in selected_set and edge.target in selected_set
        )
    }
    uses = tuple(
        _SnippetRefUse(
            site.ref,
            (
                site.path[0],
                node_positions[prepared.nodes[int(site.path[1])].key]
                if site.path[0] == "nodes"
                else edge_positions[site.path[1]],
                *site.path[2:],
            ),
        )
        for site in sites
    )
    return _SnippetSourceScope(prepared, selected, expanded, uses, report)


@dataclass(frozen=True)
class _SnippetImportScope:
    """Application blockers, separate real-draft diagnostics, and one metadata list."""

    report: ValidationReport
    draft_report: ValidationReport
    variables: list[SnippetVariable]


def _snippet_target_components(definition: JsonObject) -> tuple[dict[str, Any] | None, ValidationReport]:
    """Parse actual DSL field annotations, allowing only the ordinary empty edit state."""
    if not _debug_json_safe(definition):
        return None, ValidationReport(issues=[_snippet_issue("DSL_SHAPE_INVALID", ("definition",))])
    if any(field.is_required() and name not in definition for name, field in WorkflowDefinition.model_fields.items()):
        return None, ValidationReport(issues=[_snippet_issue("DSL_SHAPE_INVALID", ("definition",))])
    try:
        components = {
            name: TypeAdapter(Annotated[field.annotation, field]).validate_python(definition[name])
            if name in definition
            else field.get_default(call_default_factory=True)
            for name, field in WorkflowDefinition.model_fields.items()
        }
    except ValidationError:
        return None, ValidationReport(issues=[_snippet_issue("DSL_SHAPE_INVALID", ("definition",))])
    if (
        not isinstance(components["workflow_id"], str)
        or re.fullmatch(r"[A-Za-z0-9_-]{1,64}", components["workflow_id"]) is None
    ):
        return None, ValidationReport(issues=[_snippet_issue("DSL_SHAPE_INVALID", ("definition", "workflow_id"))])
    keys = [node.key for node in components["nodes"]]
    if len(keys) != len(set(keys)):
        return None, ValidationReport(
            issues=[
                ValidationIssue(code="NODE_KEY_DUP", path=("definition", "nodes"), message="目标节点 key 必须唯一")
            ]
        )
    return components, ValidationReport()


def _snippet_shape(field: FieldDef, *, depth: int = 1) -> SnippetFieldShape:
    """Pure declaration metadata, excluding every value and default."""
    return SnippetFieldShape(
        key=field.key,
        type=field.type,
        required=field.required,
        description=field.description,
        fields=[_snippet_shape(child, depth=depth + 1) for child in field.fields]
        if field.fields is not None and depth < MAX_FIELDS_DEPTH
        else None,
    )


def _snippet_variables(definition: WorkflowDefinition, scope: _RefScope) -> list[SnippetVariable]:
    """Collect declared target candidates once using the formal field traversal."""
    variables: list[SnippetVariable] = []

    def add(path: RefPath, field: FieldDef | None, loop: str | None = None, *, depth: int = 1) -> None:
        variables.append(
            SnippetVariable(
                path=list(path),
                type=field.type if field else None,
                fields=[_snippet_shape(child, depth=depth + 1) for child in field.fields]
                if field is not None and field.fields and depth < MAX_FIELDS_DEPTH
                else None,
                scope="loop_body" if loop else "global",
                loop_key=loop,
            )
        )

    def fields(items: list[FieldDef], prefix: RefPath, loop: str | None = None) -> None:
        for root in items:
            paths: dict[tuple[str, ...], RefPath] = {}
            for locator, field, depth in _walk_field_defs(root, (), 1):
                if depth > MAX_FIELDS_DEPTH:
                    continue
                parent = paths.get(locator[:-2], prefix) if locator else prefix
                path = (*parent, field.key)
                paths[locator] = path
                add(path, field, loop, depth=depth)

    for key in sorted(SYS_BOOTSTRAP_KEYS | (SYS_CHAT_KEYS if definition.kind == "chat" else set())):
        path = ("sys", key)
        add(path, _debug_field(definition, path))
    for loop in (node for node in definition.nodes if node.type == "loop"):
        for key in sorted(SYS_LOOP_KEYS):
            if key == "iteration_item" and loop.config.get("while") is not None:
                continue
            path = ("sys", key)
            add(path, _debug_field(definition, path), loop.key)
    if definition.kind == "chat":
        add(("input", "query"), FieldDef(key="query"))
    else:
        fields(definition.inputs, ("input",))
    for key in definition.config:
        add(("config", key), None)
    for key in definition.secrets:
        add(("secrets", key), None)
    for key, var in definition.state.items():
        add(("state", key), FieldDef(key=key, type=var.type))
    for node in definition.nodes:
        loop = scope.body_of.get(node.key)
        fields(effective_outputs(node), ("nodes", node.key, "outputs"), loop)
        add(("nodes", node.key, "meta", "finished_at"), FieldDef(key="finished_at"), loop)
    return variables


def _snippet_cursor_owners(
    definition: WorkflowDefinition,
    scope: _RefScope,
    uses: dict[RefPath, list[_RefSite]],
) -> dict[str, set[str]]:
    """A current cursor can be redirected only if every actual use can read it."""
    owners: dict[str, set[str]] = {key: set() for key in SYS_LOOP_KEYS}
    loops = {node.key: node for node in definition.nodes if node.type == "loop"}
    for sites in uses.values():
        for key in SYS_LOOP_KEYS:
            readable: set[str] = set()
            for site in sites:
                loop_key = scope.body_of.get(site.owner, site.owner if site.late else None)
                loop = loops.get(loop_key or "")
                if (
                    loop is None
                    or _check_sys_ref(definition, scope, site._replace(ref=("sys", key)))
                    or (key == "iteration_item" and loop.config.get("while") is not None)
                ):
                    break
                readable.add(loop.key)
            else:
                owners[key].update(readable)
    return owners


def _snippet_import_ref_sites(
    candidate: WorkflowDefinition,
    keys: frozenset[str],
    requirements: tuple[SnippetDependency, ...],
    bindings: tuple[SnippetBinding, ...],
    ctx: ValidationContext,
    *,
    node_offset: int,
    edge_offset: int,
    preliminary: bool = False,
) -> Iterator[_RefSite | ValidationIssue]:
    """Only explicitly bound external reads may contribute target proof facts."""
    redirects = {tuple(binding.source): tuple(binding.target) for binding in bindings}
    missing = {
        (tuple(location), tuple(requirement.path))
        for requirement in requirements
        if tuple(requirement.path) not in redirects
        for location in requirement.uses
    }
    filled = {
        (tuple(location), redirects[tuple(requirement.path)])
        for requirement in requirements
        if tuple(requirement.path) in redirects
        for location in requirement.uses
    }
    for site in _snippet_ref_sites(candidate, keys, ctx, preliminary=preliminary):
        if isinstance(site, _RefSite):
            offset = node_offset if site.path[0] == "nodes" else edge_offset
            location = (site.path[0], str(int(site.path[1]) - offset), *site.path[2:])
            if (location, site.ref) in missing and (location, site.ref) not in filled:
                continue
        yield site


def _validate_snippet_import(
    definition: JsonObject,
    *,
    patch: SnippetPatch,
    requirements: tuple[SnippetDependency, ...],
    bindings: tuple[SnippetBinding, ...],
    ctx: ValidationContext,
) -> _SnippetImportScope:
    """Prove copied components, explicit reads, and actual target draft separately."""
    components, report = _snippet_target_components(definition)
    draft = ValidationReport()
    if components is None:
        return _SnippetImportScope(report, draft, [])
    original_count, original_edges = len(components["nodes"]), len(components["edges"])
    keys = frozenset(node.key for node in patch.nodes)
    # Both views contain actual components only. No entry/edge/node is invented.
    candidate = WorkflowDefinition.model_validate(
        {**components, "nodes": [*components["nodes"], *patch.nodes], "edges": [*components["edges"], *patch.edges]}
    )
    local = WorkflowDefinition.model_validate({**components, "nodes": patch.nodes, "edges": patch.edges})
    bound = {tuple(binding.source) for binding in bindings}
    redirects = {tuple(binding.source): tuple(binding.target) for binding in bindings}
    # A redirected path is not an original-read identity: several originals
    # at the same value site may converge, including a still-missing read.
    uses: dict[tuple[tuple[str, ...], RefPath], list[RefPath]] = {}
    for requirement in requirements:
        original = tuple(requirement.path)
        for location in requirement.uses:
            identity = (tuple(location), redirects.get(original, original))
            uses.setdefault(identity, []).append(original)
    preliminary = [
        site
        for site in _snippet_import_ref_sites(
            candidate,
            keys,
            requirements,
            bindings,
            ctx,
            node_offset=original_count,
            edge_offset=original_edges,
            preliminary=True,
        )
        if isinstance(site, _RefSite)
    ]
    needed = _snippet_needed_keys(candidate, preliminary, keys)
    candidate, child_issues = _prepare_subworkflows(
        candidate, ctx, node_keys=needed, source_only=needed - keys, allow_pin=False
    )
    report.issues.extend(child_issues)
    local, local_children = _prepare_subworkflows(local, ctx, node_keys=keys, allow_pin=False)
    report.issues.extend(issue for issue in local_children if issue not in report.issues)
    candidate, output_issues = _normalize_scoped_outputs(candidate, keys, needed)
    report.issues.extend(output_issues)
    local.nodes = [node.model_copy(deep=True) for node in candidate.nodes if node.key in keys]
    facts = _analyze_topology(candidate)
    scope = _RefScope.build(candidate, facts=facts)
    local_facts = _analyze_topology(local, component_sources=True)
    local_scope = _RefScope.build(local, facts=local_facts)
    report.issues.extend(
        ValidationIssue(
            code=i.code,
            path=("nodes", str(original_count + int(i.path[1])), *i.path[2:])
            if i.path[0] == "nodes"
            else ("edges", str(original_edges + int(i.path[1])), *i.path[2:]),
            message=i.message,
        )
        for i in _output_location_issues(local, local_facts)
    )
    # Component proof has no root-entry obligation; every other structural
    # diagnosis arises from actual copied endpoints/body/round/join facts.
    for issue in local_facts.issues:
        if issue.path == ("entry_point",):
            continue
        path = issue.path
        if path and path[0] in {"nodes", "edges"}:
            offset = original_count if path[0] == "nodes" else original_edges
            path = (path[0], str(int(path[1]) + offset), *path[2:])
        report.issues.append(ValidationIssue(code=issue.code, message=issue.message, path=path))
    for issue in facts.issues:
        # Actual endpoint invalidity is a structural blocker regardless of
        # which diagnostic code the topology analyzer uses.
        endpoint = issue.path and issue.path[0] == "edges" and issue.path[-1] in {"source", "target"}
        (report if endpoint else draft).issues.append(
            ValidationIssue(code=issue.code, message=issue.message, path=issue.path)
        )
    related = _debug_components(candidate, set(needed))
    relevant_facts = _analyze_topology(candidate, related)
    report.issues.extend(
        ValidationIssue(code=issue.code, message=issue.message, path=issue.path)
        for issue in relevant_facts.issues
        if issue.path != ("entry_point",)
    )
    report.issues.extend(_check_loop_configs(candidate, node_keys=related))
    report.issues.extend(_check_node_keys(candidate, node_keys=needed))
    draft.issues.extend(_check_kind_contracts(candidate))
    for issue in _check_answer_outlets(candidate):
        path = issue.path
        copied_marker = (
            path is not None
            and path[:1] == ("nodes",)
            and path[-1] == "is_answer"
            and candidate.nodes[int(path[1])].key in keys
        )
        (report if copied_marker else draft).issues.append(issue)
    (
        report if any(site.ref[:2] in {("sys", "history"), ("sys", "history_text")} for site in preliminary) else draft
    ).issues.extend(_check_memory(candidate))
    report.issues.extend(_check_secrets(candidate))
    if candidate.kind == "task":
        normalized_draft, output_issues = normalize_output_definition(candidate)
        draft.issues.extend(ValidationIssue(code=i.code, path=i.path, message=i.message) for i in output_issues)
        draft.issues.extend(
            ValidationIssue(code=i.code, path=i.path, message=i.message)
            for i in check_output_writers(normalized_draft, facts)
        )
    else:
        draft.issues.extend(_check_output_projection(candidate))
    for index, node in enumerate(candidate.nodes):
        destination = report if node.key in keys else draft
        if node.key in keys:
            report.issues.extend(_node_static_issues(node, index, ctx))
        destination.issues.extend(_check_inputs_registry(node, index))
        if node.type == "python":
            destination.issues.extend(_check_python_contract(node, index))
    for path, _field, depth in _iter_declared_fields(candidate):
        if depth > MAX_FIELDS_DEPTH:
            used = path[0] == "nodes" and candidate.nodes[int(path[1])].key in needed
            if path[0] in {"inputs", "outputs"}:
                root = "input" if path[0] == "inputs" else "output"
                declared = candidate.inputs if root == "input" else candidate.outputs
                used = any(site.ref[:2] == (root, declared[int(path[1])].key) for site in preliminary)
            destination = report if used else draft
            destination.issues.append(
                ValidationIssue(code="FIELDS_DEPTH_INVALID", message="相关声明超过字段深度上限", path=path)
            )
    external_sites: dict[RefPath, list[_RefSite]] = {}
    for site in _snippet_ref_sites(candidate, keys, ctx):
        if isinstance(site, ValidationIssue):
            report.issues.append(site)
            continue
        offset = original_count if site.path[0] == "nodes" else original_edges
        location = (site.path[0], str(int(site.path[1]) - offset), *site.path[2:])
        external = uses.get((location, site.ref))
        for original in external or []:
            external_sites.setdefault(original, []).append(site)
        if external is not None and not any(original in bound for original in external):
            continue  # Missing reads have no target and cannot fall back by name.
        if external is None:
            local_site = site._replace(path=location)
            report.issues.extend(
                issue.model_copy(update={"path": site.path})
                for issue in _check_ref_site(local, local_scope, local_site)
            )
        else:
            report.issues.extend(_check_ref_site(candidate, scope, site, check_visibility=False))
        if site.ref[0] in {"nodes", "output"}:
            targets = (
                [site.ref[1]]
                if site.ref[0] == "nodes" and len(site.ref) > 1
                else [
                    node.key
                    for node in _terminal_nodes(candidate)
                    if len(site.ref) > 1 and any(field.key == site.ref[1] for field in effective_outputs(node))
                ]
            )
            for target in targets:
                visibility = _check_visibility(scope, site, target)
                if external is None:
                    draft.issues.extend(visibility)
                    continue
                body = scope.body_of.get(target)
                cycle = scope.cycle_of.get(target)
                hard_scope = (
                    (body is not None and scope.body_of.get(site.owner) != body)
                    or target == site.owner
                    or scope.body_of.get(site.owner) == target
                    or (cycle is not None and target not in scope.cycle_exits.get(cycle, frozenset()))
                )
                (report if hard_scope else draft).issues.extend(visibility)
        if site.ref == ("sys", "iteration_item"):
            owner = scope.body_of.get(site.owner, site.owner if site.late else None)
            loop = next((node for node in candidate.nodes if node.key == owner), None)
            if loop is not None and loop.config.get("while") is not None:
                report.issues.append(_issue("REF_LOOP_SCOPE", site, "while body 没有 iteration_item", "V-16"))
    # Existing target semantics are draft diagnostics, selected before checks;
    # they never authorize copied refs or contribute to local guarantees.
    for index, node in enumerate(candidate.nodes[:original_count]):
        for site in _node_ref_sites(node, index, ctx, mapping_without_child=True):
            draft.issues.extend(
                [site] if isinstance(site, ValidationIssue) else _check_ref_site(candidate, scope, site)
            )
    for index, edge in enumerate(candidate.edges[:original_edges]):
        if edge.condition is not None:
            for side in ("left", "right"):
                for site in _sites_in(
                    getattr(edge.condition, side),
                    ("edges", str(index), "condition", side),
                    edge.source,
                    None,
                    phase=_RefPhase.after_node,
                ):
                    draft.issues.extend(
                        [site] if isinstance(site, ValidationIssue) else _check_ref_site(candidate, scope, site)
                    )
    for index, node in enumerate(candidate.nodes):
        if node.type != "subworkflow":
            continue
        destination = report if node.key in keys else draft
        if node.key not in needed:
            _unused, issues = _prepare_subworkflows(candidate, ctx, node_keys=frozenset({node.key}), allow_pin=False)
            destination.issues.extend(issues)
        if node.key not in keys:
            continue
        for issue in check_nesting(candidate.model_copy(update={"nodes": [node]}), ctx):
            path = issue.path
            destination.issues.append(
                issue.model_copy(update={"path": ("nodes", str(index), *path[2:]) if path else path})
            )
    cursor_owners = _snippet_cursor_owners(candidate, scope, external_sites)
    variables = [
        variable
        for variable in _snippet_variables(candidate, scope)
        if (variable.path[0] != "nodes" or variable.path[1] not in keys)
        and (
            variable.scope == "global"
            or (
                variable.path[0] == "sys"
                and variable.loop_key in keys
                and variable.loop_key in cursor_owners.get(variable.path[1], set())
            )
        )
    ]
    return _SnippetImportScope(report, draft, variables)
