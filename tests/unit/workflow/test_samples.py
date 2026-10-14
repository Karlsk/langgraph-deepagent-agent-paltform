"""Shipped example YAMLs must be schema-2 DSL documents (spec-p1 §6 DoD).

The migrator was deleted by adjudication, so every tracked sample under
``app/workflow/config/examples`` is hand-written in the new DSL and must pass
save-phase validation with zero error-severity issues. These tests also lock the
samples' identity (workflow_id / kind / entry_point) and the R5 red line (no
plaintext credentials in a committed sample).

``config/user/*.yaml`` is gitignored runtime state (designer saves), so it is
deliberately not asserted on here — with one exception: the SDN inspection
template under ``app/sdn/config`` is the canonical spec-p8 dispatch-loop
reference. It is a tracked template (credentials are placeholders + env refs,
R5), never a live user sample: its assign/dispatch nodes stay unexecutable
until spec-p8 lands, server startup only loads DB definitions; this template does not claim P8 runtime support.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from app.workflow.cli import build_registry
from app.workflow.dsl import ConditionOp, WorkflowDefinition, load_dsl_from_yaml
from app.workflow.graph_builder import GraphBuilder, build_initial_state
from app.workflow.ports import NodeDeps
from app.workflow.sandbox import validate_code_ast
from app.workflow.validation import (
    Phase,
    WorkflowMeta,
    ValidationContext,
    check_structure,
    validate_definition,
)

pytestmark = pytest.mark.unit

_ROOT = Path(__file__).resolve().parents[3]
EXAMPLES_DIR = _ROOT / "app" / "workflow" / "config" / "examples"
SDN_TEMPLATE = _ROOT / "app" / "sdn" / "config" / "sdn_alert_inspection.template.yaml"

# workflow_id -> (kind, entry_point)；样例身份冻结，改名须同步本表。
EXPECTED_SHAPES: dict[str, tuple[str, str]] = {
    "demo_minimal": ("task", "greet"),
    "fix01_conditional_loop": ("task", "batch"),
    "fix01_unequal_fanout": ("task", "seed"),
    "demo_http": ("task", "fetch"),
    "condition_branch_demo": ("task", "check"),
}

# 命中「凭据键 = 字面量值」，同行与块式两种 YAML 写法都要覆盖；值为
# {ref:} / {env:} / {provider:} 引用时放行。冒号后只吃水平空白，否则 `\s*`
# 会越过换行把下一行的 `ref:` 当成字面量（safe_dump 的块式输出正是这种形态）。
_PLAINTEXT_CREDENTIAL_RE = re.compile(
    r"^(?P<indent>[ \t]*)(api_key|password|passwd|secret|token|access_key)[ \t]*:"
    r"(?:[ \t]*(?!\{\s*(ref|env|provider)\s*:)[^\s#].*$"
    r"|\n(?P=indent)[ \t]+(?!(?:ref|env|provider)\s*:)[^\s#])",
    re.MULTILINE,
)


def _sample_paths() -> list[Path]:
    return sorted(EXAMPLES_DIR.glob("*.yaml"))


def _load(path: Path) -> WorkflowDefinition:
    return load_dsl_from_yaml(path)


def test_sample_set_is_complete() -> None:
    """Guard against a glob typo silently emptying the parametrized cases."""
    assert [path.name for path in _sample_paths()] == [
        "condition_branch.yaml",
        "conditional_loop.yaml",
        "http_demo.yaml",
        "minimal.yaml",
        "unequal_fanout.yaml",
    ]


@pytest.mark.parametrize("path", _sample_paths(), ids=lambda p: p.name)
def test_sample_loads_as_dsl(path: Path) -> None:
    """Every sample declares schema_version "2" and parses into the DSL model."""
    definition = _load(path)
    assert definition.schema_version == "2"
    assert definition.workflow_id


@pytest.mark.parametrize("path", _sample_paths(), ids=lambda p: p.name)
def test_sample_passes_save_phase_validation(path: Path) -> None:
    """Zero error-severity issues from the save-phase validation chain."""
    definition = _load(path)
    ctx = ValidationContext(
        phase=Phase.save,
    )
    assert check_structure(definition, ctx) == []
    report = validate_definition(definition, ctx)
    assert report.ok, [(issue.code, issue.message) for issue in report.issues]


@pytest.mark.parametrize("path", _sample_paths(), ids=lambda p: p.name)
def test_sample_shape_is_frozen(path: Path) -> None:
    """Samples keep their documented identity: workflow_id / kind / entry_point."""
    definition = _load(path)
    assert definition.workflow_id in EXPECTED_SHAPES
    expected = EXPECTED_SHAPES[definition.workflow_id]
    assert (definition.kind, definition.entry_point) == expected
    assert definition.outputs, "kind=task requires a typed output contract"


@pytest.mark.parametrize("path", _sample_paths(), ids=lambda p: p.name)
def test_sample_declares_no_plaintext_credentials(path: Path) -> None:
    """R5: committed samples reference credentials via env/provider only."""
    text = path.read_text(encoding="utf-8")
    assert not _PLAINTEXT_CREDENTIAL_RE.search(text)
    for name, secret in _load(path).secrets.items():
        assert (secret.env is None) != (secret.provider is None), name


def test_plaintext_credential_regex_is_not_vacuous() -> None:
    """Positive control: the R5 regex fires on a literal in both YAML styles."""
    assert _PLAINTEXT_CREDENTIAL_RE.search('password: "hunter2"')
    assert _PLAINTEXT_CREDENTIAL_RE.search("api_key: sk-live-abc")
    assert _PLAINTEXT_CREDENTIAL_RE.search("body:\n      password:\n        hunter2\n")
    assert not _PLAINTEXT_CREDENTIAL_RE.search("password: {ref: [secrets, sdn_password]}")
    assert not _PLAINTEXT_CREDENTIAL_RE.search("      password:\n        ref:\n        - secrets\n")
    assert not _PLAINTEXT_CREDENTIAL_RE.search("      password:\n        env: SDN_PASSWORD\n")
    assert not _PLAINTEXT_CREDENTIAL_RE.search("sdn_password:\n    env: SDN_PASSWORD")


def test_samples_register_and_compile_eagerly() -> None:
    """Schema-2 samples register eagerly: compiled and resolvable in the unified container."""
    registry = build_registry(EXAMPLES_DIR, user_dir=EXAMPLES_DIR / "absent")

    assert set(registry.list_workflows()) == set(EXPECTED_SHAPES)
    # 统一容器下 list_uncompiled 是同一存储的别名视图
    assert set(registry.list_uncompiled()) == set(EXPECTED_SHAPES)
    for workflow_id, (_, entry_point) in EXPECTED_SHAPES.items():
        assert registry.has_workflow(workflow_id) is True
        assert registry.get_uncompiled(workflow_id) is not None
        assert registry.get_node_by_name(workflow_id, entry_point) is not None


# --- SDN inspection sample: spec-p8 dispatch-loop reference -----------------


def _sdn_definition() -> WorkflowDefinition:
    return _load(SDN_TEMPLATE)


def test_sdn_template_loads_and_reports_unimplemented_assign_dependency() -> None:
    """The template needs an assign plugin; current admission must report that dependency."""
    definition = _sdn_definition()
    assert definition.schema_version == "2"
    assert definition.workflow_id == "sdn_alert_inspection"
    assert (definition.kind, definition.entry_point) == ("task", "get_token")
    assert [field.key for field in definition.outputs] == ["report"]

    ctx = ValidationContext(
        phase=Phase.save,
    )
    assert check_structure(definition, ctx) == []
    report = validate_definition(definition, ctx)
    assert [(i.code, i.path) for i in report.issues] == [("NODE_TYPE_UNKNOWN", ("nodes", "8", "type"))]


def test_sdn_sample_declares_loop_state_and_secrets() -> None:
    """Loop state uses the restricted globals; the password is an env ref only."""
    definition = _sdn_definition()
    assert definition.max_cycles == 25

    accumulated = definition.state["accumulated_checks"]
    assert (accumulated.type.value, accumulated.reducer) == ("list", "add")
    remaining = definition.state["remaining_alerts"]
    assert (remaining.type.value, remaining.reducer) == ("list", "last")

    password = definition.secrets["sdn_password"]
    assert password.env == "SDN_PASSWORD"
    assert password.provider is None
    assert not _PLAINTEXT_CREDENTIAL_RE.search(SDN_TEMPLATE.read_text(encoding="utf-8")), (
        "R5: no plaintext credential may be written into the sdn sample"
    )


def test_sdn_sample_writes_state_only_through_assign() -> None:
    """spec-p8: the assign node is the sole state write port inside the cycle."""
    definition = _sdn_definition()
    assign_nodes = [node for node in definition.nodes if node.type == "assign"]
    assert [node.key for node in assign_nodes] == ["assign_round"]
    assert set(assign_nodes[0].config["values"]) == {
        "accumulated_checks",
        "remaining_alerts",
    }


def test_sdn_sample_cycle_edges_are_conditional() -> None:
    """The dispatch back-edge and the exit edge are ConditionTree comparisons."""
    definition = _sdn_definition()
    by_pair = {(edge.source, edge.target): edge for edge in definition.edges}
    has_next = {"ref": ["nodes", "parse_result", "outputs", "has_next"]}

    back = by_pair[("assign_round", "prepare_check")]
    assert back.condition is not None
    assert back.condition.op is ConditionOp.eq
    assert back.condition.left == has_next
    assert back.condition.right == "true"

    exit_edge = by_pair[("assign_round", "prep")]
    assert exit_edge.condition is not None
    assert exit_edge.condition.op is ConditionOp.eq
    assert exit_edge.condition.left == has_next
    assert exit_edge.condition.right == "false"

    # 裁决③（spec-p8）：环内节点只能经条件边离开。
    cycle_members = {"prepare_check", "pe_info", "pick_vendor", "command_exec", "parse_result", "assign_round"}
    for source, target in by_pair:
        if source in cycle_members and target not in cycle_members:
            assert by_pair[(source, target)].condition is not None, f"{source} -> {target}"


def test_sdn_sample_python_code_passes_sandbox_ast_check() -> None:
    """Every python node body must survive the sandbox AST gate (S22 rules 1-4)."""
    definition = _sdn_definition()
    python_nodes = [node for node in definition.nodes if node.type == "python"]
    assert len(python_nodes) >= 5
    for node in python_nodes:
        validate_code_ast(node.config["code"])


def test_sdn_sample_tail_is_report_chain() -> None:
    """Zero-alert short-circuit and the normal exit both join prep -> llm -> report."""
    definition = _sdn_definition()
    tail = {
        (edge.source, edge.target): edge.condition is not None
        for edge in definition.edges
        if edge.source in {"prep", "llm_summary", "report", "prepare_check"}
    }
    assert tail == {
        ("prepare_check", "pe_info"): True,
        ("prepare_check", "prep"): True,
        ("prep", "llm_summary"): False,
        ("llm_summary", "report"): False,
        ("report", "result"): False,
    }


@pytest.mark.parametrize("parent_parallel", [False, True])
@pytest.mark.parametrize("child_parallel", [False, True])
def test_tracked_task_child_loop_composes_independent_graphs(parent_parallel: bool, child_parallel: bool) -> None:
    """The existing runner port composes real child loops with explicit inputs only.

    This is compiler/runner compatibility, not P4 mapping/pinning/depth delivery.
    """
    fixtures = _ROOT / "tests/fixtures/workflow/fix01"
    parent = _load(fixtures / "task_parent_loop.yaml")
    child = _load(fixtures / "task_child_loop.yaml")
    parent.nodes[0].config["parallel"] = parent_parallel
    child.nodes[0].config["parallel"] = child_parallel
    ctx = ValidationContext(
        known_workflows={
            child.workflow_id: WorkflowMeta(workflow_id=child.workflow_id, kind=child.kind, versions=[child.version])
        },
        workflow_versions={child.workflow_id: {child.version: child}},
    )
    for definition in (parent, child):
        report = validate_definition(definition, ctx)
        assert report.ok, report.issues
    child_builder = GraphBuilder()
    child_graph = child_builder.build_graph(child).compiled_graph

    def runner(workflow_id: str, payload: dict[str, Any], node_key: str) -> dict[str, Any]:
        assert workflow_id == "fix01_child_loop" and node_key == "sub"
        assert set(payload) == {"parent_item"}
        initial = build_initial_state(child, payload, secrets_env={})
        assert "iteration_index" not in initial["sys"] and "iteration_item" not in initial["sys"]
        final = child_graph.invoke(initial, {"recursion_limit": child_builder.recursion_limit(child)})
        return {"output": final["output"], "run_id": "fixture-child", "inner_log_count": 3}

    builder = GraphBuilder(deps=NodeDeps(workflow_runner=runner))
    graph = builder.build_graph(parent).compiled_graph
    final = graph.invoke(
        build_initial_state(parent, {}, secrets_env={}), {"recursion_limit": builder.recursion_limit(parent)}
    )
    collected = final["output"]["collected"]
    assert len(collected) == 2
    for index, entry in enumerate(collected):
        assert entry["iteration_index"] == index
        after = entry["outputs"]["after"]
        assert (after["index"], after["item"]) == (index, f"p{index}")
        assert after["child"] == [
            {"iteration_index": n, "outputs": {"after": {"index": n, "item": f"c{n}", "parent": f"p{index}"}}}
            for n in range(3)
        ]
    assert "iteration_index" not in final["sys"] and "iteration_item" not in final["sys"]
