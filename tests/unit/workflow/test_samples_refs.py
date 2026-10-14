"""Shipped samples declare canonical reference shapes (TC-P2-08).

The samples are hand-written schema-2 DSL, so their ref forms *are* the norm:
every collected path (``extract_ref_paths`` over node inputs / loop ref config /
edge conditions) starts at a reserved root, is at least two segments deep, and
never carries a legacy v1 mark (dot-in-segment, ``${`` leak, ``{node}_result``).
Rule 7 of check_refs (templates and ``{ref}`` share one pipeline) means the
collected set is exactly what gets validated — so freezing the set here freezes
"the sample validates green *and* nothing else hides in it".

Two negative controls prove the samples' green is earned, not vacuous: a
missing ``input`` key must surface REF_NOT_FOUND, and reaching into the http
``response`` json blackbox must surface JSON_BLACKBOX_PATH.

V-23 output projection is judged on **effective** contracts (declared outputs
win; otherwise the node type's frozen defaults, per factory's
``outputs=node.outputs or None``), so each sample output key must uniquely hit a
terminal node's effective contract.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from app.workflow.dsl import Node, WorkflowDefinition, load_dsl_from_yaml
from app.workflow.topology import analyze_topology
from app.workflow.validation import (
    ValidationContext,
    check_refs,
    effective_outputs,
    validate_definition,
)
from app.workflow.value_resolver import extract_ref_paths
from app.workflow.var_pool import RESERVED_ROOTS, RefPath

pytestmark = pytest.mark.unit

_ROOT = Path(__file__).resolve().parents[3]
EXAMPLES_DIR = _ROOT / "app" / "workflow" / "config" / "examples"
USER_DIR = _ROOT / "app" / "workflow" / "config" / "user"
SDN_TEMPLATE = _ROOT / "app" / "sdn" / "config" / "sdn_alert_inspection.template.yaml"

EXAMPLE_NAMES = [
    "condition_branch.yaml",
    "conditional_loop.yaml",
    "http_demo.yaml",
    "minimal.yaml",
    "unequal_fanout.yaml",
]
USER_NAMES = [
    "condition_branch_demo.yaml",
    "demo-trace.yaml",
    "demo_minimal.yaml",
    "sdn_alert_inspection.yaml",
]

# loop 节点 config 中走值语法的键（其余 config 为节点私有静态配置，不参与引用扫描）
_LOOP_REF_CONFIG_KEYS = ("items", "exit_when", "while")

# 样例引用集冻结：新增引用须同步本表（否则样例语义已变，需要显式确认）。
EXPECTED_EXAMPLE_PATHS: dict[str, set[RefPath]] = {
    "conditional_loop.yaml": {
        ("sys", "iteration_index"),
        ("sys", "iteration_item"),
        ("nodes", "choose", "outputs", "use_left"),
        ("nodes", "batch", "outputs", "collected"),
    },
    "unequal_fanout.yaml": {
        ("sys", "iteration_index"),
        ("sys", "iteration_item"),
        ("nodes", "choose", "outputs", "use_left"),
        ("nodes", "batch", "outputs", "collected"),
        ("nodes", "short", "outputs", "label"),
        ("nodes", "join", "outputs", "summary"),
    },
    "minimal.yaml": {("input", "query"), ("nodes", "greet", "outputs", "response")},
    "http_demo.yaml": {
        ("input", "query"),
        ("nodes", "fetch", "outputs", "response"),
        ("nodes", "fetch", "outputs", "status_code"),
    },
    "condition_branch.yaml": {
        ("input", "query"),
        ("nodes", "check", "outputs", "response"),
        ("nodes", "notify", "outputs", "response"),
        ("nodes", "summarize", "outputs", "response"),
        ("nodes", "pick_ticket", "outputs", "ticket"),
        ("nodes", "pick_summary", "outputs", "summary"),
    },
}

_CTX = ValidationContext()


def _load(path: Path) -> WorkflowDefinition:
    return load_dsl_from_yaml(path)


def _collected_paths(defn: WorkflowDefinition) -> set[RefPath]:
    """Collect every ref path check_refs will validate (rule 7: one pipeline)."""
    found: list[RefPath] = []
    for node in defn.nodes:
        found.extend(extract_ref_paths(node.inputs))
        if node.type == "loop":
            found.extend(extract_ref_paths({key: node.config.get(key) for key in _LOOP_REF_CONFIG_KEYS}))
    for edge in defn.edges:
        if edge.condition is not None:
            found.extend(extract_ref_paths(edge.condition.left))
            found.extend(extract_ref_paths(edge.condition.right))
    return set(found)


def _existing(paths: list[Path]) -> list[Path]:
    return [path for path in paths if path.exists()]


def _example_paths() -> list[Path]:
    return [EXAMPLES_DIR / name for name in EXAMPLE_NAMES]


def _user_paths() -> list[Path]:
    return [USER_DIR / name for name in USER_NAMES]


def _terminal_keys(defn: WorkflowDefinition) -> set[str]:
    return set(analyze_topology(defn).terminals)


# --- canonical shape --------------------------------------------------------


@pytest.mark.parametrize("path", _example_paths() + [SDN_TEMPLATE], ids=lambda p: p.name)
def test_sample_ref_shapes_are_canonical(path: Path) -> None:
    """Every collected path is a reserved-root path with declared segments only."""
    collected = _collected_paths(_load(path))
    assert collected, path.name
    for ref in collected:
        assert ref[0] in RESERVED_ROOTS, ref
        assert len(ref) >= 2, ref
        for segment in ref:
            assert "." not in segment, ref  # dot-path 形态（v1）
            assert "${" not in segment and "}" not in segment, ref  # 模板残留
        if ref[0] == "nodes":
            assert ref[2] in {"outputs", "meta"}, ref
            assert len(ref) >= 4, ref
        if ref[0] == "state":
            assert len(ref) == 2, ref
            assert not ref[1].endswith("_result"), ref  # v1 `{node}_result` state 通道


@pytest.mark.parametrize("name", EXAMPLE_NAMES)
def test_example_ref_set_is_frozen(name: str) -> None:
    """The collected set matches the frozen table: nothing extra hides in a sample."""
    assert _collected_paths(_load(EXAMPLES_DIR / name)) == EXPECTED_EXAMPLE_PATHS[name]


@pytest.mark.parametrize("path", _existing(_user_paths()), ids=lambda p: p.name)
def test_user_sample_ref_shapes_are_canonical(path: Path) -> None:
    """Designer-saved copies keep the same canonical shapes (gitignored runtime dir)."""
    for ref in _collected_paths(_load(path)):
        assert ref[0] in RESERVED_ROOTS, ref
        assert len(ref) >= 2, ref
        for segment in ref:
            assert "." not in segment, ref
        if ref[0] == "state":
            assert not ref[1].endswith("_result"), ref


# --- green under check_refs / validate_definition ---------------------------


@pytest.mark.parametrize("path", _example_paths() + [SDN_TEMPLATE], ids=lambda p: p.name)
def test_sample_passes_check_refs(path: Path) -> None:
    """All eight §4 rules accept the tracked samples (including the sdn dispatch cycle)."""
    assert check_refs(_load(path), _CTX) == []


@pytest.mark.parametrize("path", _example_paths() + [SDN_TEMPLATE], ids=lambda p: p.name)
def test_sample_validates_clean(path: Path) -> None:
    """The full save-time report stays clean for every tracked sample."""
    definition = _load(path)
    report = validate_definition(definition, ValidationContext())
    if path == SDN_TEMPLATE:
        assert [(i.code, i.path) for i in report.issues] == [("NODE_TYPE_UNKNOWN", ("nodes", "8", "type"))]
    else:
        assert report.ok, [(issue.code, issue.message) for issue in report.issues]


@pytest.mark.parametrize("path", _example_paths() + [SDN_TEMPLATE], ids=lambda p: p.name)
def test_sample_output_keys_project_uniquely(path: Path) -> None:
    """V-23: each output key hits exactly one terminal node's effective contract."""
    defn = _load(path)
    terminals = _terminal_keys(defn)
    for field in defn.outputs:
        hits = [
            node.key
            for node in defn.nodes
            if node.key in terminals and any(out.key == field.key for out in effective_outputs(node))
        ]
        assert len(hits) == 1, (field.key, hits, sorted(terminals))


# --- negative controls: green is earned ------------------------------------


def test_missing_input_key_surfaces_ref_not_found() -> None:
    """A template ref to an undeclared input key is reported, not silently dropped."""
    defn = _load(EXAMPLES_DIR / "minimal.yaml")
    defn.nodes[0].inputs["user_prompt"] = "${input.nope}"
    issues = check_refs(defn, _CTX)
    assert [issue.code for issue in issues] == ["REF_NOT_FOUND"]
    assert "input.nope" in issues[0].message
    assert issues[0].path == ("nodes", "0", "inputs", "user_prompt")


def test_http_response_blackbox_subpath_surfaces_json_blackbox_path() -> None:
    """A sub-path into the http json response is refused as a blackbox breach (rule 5)."""
    defn = _load(EXAMPLES_DIR / "http_demo.yaml")
    defn.nodes.append(
        Node(
            key="project",
            type="python",
            inputs={"data": {"ref": ["nodes", "fetch", "outputs", "response", "data"]}},
            config={"code": 'def main(data):\n    return {"items": data}'},
        )
    )
    issues = check_refs(defn, _CTX)
    assert [issue.code for issue in issues] == ["JSON_BLACKBOX_PATH"]
    assert "nodes.fetch.outputs.response.data" in issues[0].message
    assert issues[0].path == ("nodes", "2", "inputs", "data")


@pytest.mark.parametrize(
    "name,code",
    [
        ("malformed_body.yaml", "LOOP_BODY_INVALID"),
        ("malformed_ref.yaml", "REF_INVALID"),
        ("malformed_topology.yaml", "GRAPH_TOPOLOGY_INVALID"),
        ("same_graph_nested_loop.yaml", "LOOP_NESTING_FORBIDDEN"),
    ],
)
def test_tracked_malformed_companions_fail_save(name: str, code: str) -> None:
    """Negative companions must be rejected before any execution or persistence."""
    definition = _load(_ROOT / "tests/fixtures/workflow/fix01" / name)
    report = validate_definition(definition, _CTX)
    assert not report.ok
    matching = [issue for issue in report.issues if issue.code == code]
    assert matching and all(issue.path for issue in matching)
    assert code in {item["code"] for item in report.to_http_422()}
