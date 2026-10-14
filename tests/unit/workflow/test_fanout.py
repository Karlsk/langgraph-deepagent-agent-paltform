"""Fan-out 分支并行与兄弟分支作用域（spec-p2 §6.1 / §4 规则 3，TC-P2-10）.

多出边即原生并发：同一 source 的多条无条件出边落在同一个 super-step 内并发执行，
每节点写自己的私有 ``nodes__{key}__outputs`` channel，因此天然无写冲突；汇合节点
等全部分支完成后才能同时读到双方。兄弟分支之间没有拓扑序关系，保存期即判
``REF_SIBLING_INVISIBLE`` —— fan-out 的唯一新增成本就是这条校验规则。

Zero network / zero LLM / zero external services.
"""

from __future__ import annotations

import threading
from typing import Any, override

import pytest
from langgraph.errors import GraphRecursionError

from app.workflow.dsl import ConditionTree, Edge, FieldDef, FieldType, Node, WorkflowDefinition
from app.workflow.graph_builder import GraphBuilder, build_initial_state
from app.workflow.nodes.loop_node import LoopNode
from app.workflow.nodes.base import BaseNode
from app.workflow.nodes.factory import register_node_type
from app.workflow.nodes.python_node import PythonNode
from app.workflow.validation import ValidationContext, ValidationIssue, check_contracts, check_refs
from app.workflow.var_pool import VarPool
from tests.unit.workflow.test_graph_builder import ProbeNode, compile_and_run, make_definition, make_node

pytestmark = pytest.mark.unit

_CTX = ValidationContext()
_RENDEZVOUS: dict[str, threading.Barrier] = {}


class RendezvousNode(BaseNode):
    """Branch double that only returns once every sibling branch is inside ``execute``.

    A serialized fan-out never satisfies the barrier, so ``wait`` times out and the
    run fails loudly — the overlap assertion is timing-free and therefore stable.
    """

    def __init__(
        self,
        key: str,
        config: dict[str, Any],
        inputs: dict[str, Any] | None = None,
        outputs: list[FieldDef] | None = None,
        deps: Any = None,
    ) -> None:
        """Declare the single-key ``branch`` contract."""
        contract = outputs if outputs is not None else [FieldDef(key="branch", type=FieldType.str)]
        super().__init__(key, "rendezvous", config or {}, contract, deps)

    @override
    def validate_config(self) -> None:
        """No config surface beyond the barrier name."""

    @override
    def execute(self, pool: VarPool) -> dict[str, Any]:  # noqa: ARG002 — 契约签名冻结
        """Rendezvous with the sibling branches, then report which branch ran."""
        _RENDEZVOUS[self.config["barrier"]].wait(timeout=5)
        return {"branch": self.key}


register_node_type("rendezvous", RendezvousNode)


def _branch(key: str, barrier: str) -> Node:
    return Node(key=key, type="rendezvous", config={"barrier": barrier})


def _probe(key: str, inputs: dict[str, Any]) -> Node:
    return Node(
        key=key,
        type="probe",
        inputs=inputs,
        outputs=[FieldDef(key=name, type=FieldType.str) for name in inputs],
    )


def _codes(issues: list[ValidationIssue]) -> list[str]:
    return [issue.code for issue in issues]


# ---------------------------------------------------------------------------
# §6.1 多出边 = 原生并发
# ---------------------------------------------------------------------------


class TestFanOutConcurrency:
    def test_siblings_mutate_only_their_own_upstream_copies(self, monkeypatch: pytest.MonkeyPatch) -> None:
        barrier = threading.Barrier(2)
        execute = PythonNode.execute

        def execute_together(node: PythonNode, pool: VarPool) -> dict[str, Any]:
            result = execute(node, pool)
            barrier.wait(timeout=5)
            return result

        monkeypatch.setattr(PythonNode, "execute", execute_together)
        branches = [
            Node(
                key=key,
                type="python",
                inputs={"value": {"ref": ["nodes", "a", "outputs", "value"]}, "tag": key},
                config={
                    "code": "def main(value, tag):\n    value['items'].append(tag)\n    return {'value': value}\n"
                },
                outputs=[FieldDef(key="value", type=FieldType.json)],
            )
            for key in ("b", "c")
        ]
        defn = make_definition(
            nodes=[make_node("a", {"value": {"items": []}}, [FieldDef(key="value", type=FieldType.json)]), *branches],
            edges=[Edge(source="a", target="b"), Edge(source="a", target="c")],
        )
        for _ in range(2):
            final = compile_and_run(defn)
            assert final["nodes__a__outputs"] == {"value": {"items": []}}
            assert final["nodes__b__outputs"] == {"value": {"items": ["b"]}}
            assert final["nodes__c__outputs"] == {"value": {"items": ["c"]}}

    def test_two_branches_execute_in_the_same_super_step(self) -> None:
        _RENDEZVOUS["two"] = threading.Barrier(2)
        defn = make_definition(
            entry_point="a",
            nodes=[make_node("a"), _branch("b", "two"), _branch("c", "two")],
            edges=[
                Edge(source="a", target="b"),
                Edge(source="a", target="c"),
                Edge(source="b", target="END"),
                Edge(source="c", target="END"),
            ],
        )
        final = compile_and_run(defn)
        assert final["nodes__b__outputs"] == {"branch": "b"}
        assert final["nodes__c__outputs"] == {"branch": "c"}

    def test_three_branches_execute_in_the_same_super_step(self) -> None:
        _RENDEZVOUS["three"] = threading.Barrier(3)
        defn = make_definition(
            entry_point="a",
            nodes=[make_node("a"), _branch("b", "three"), _branch("c", "three"), _branch("d", "three")],
            edges=[
                Edge(source="a", target="b"),
                Edge(source="a", target="c"),
                Edge(source="a", target="d"),
                Edge(source="b", target="END"),
                Edge(source="c", target="END"),
                Edge(source="d", target="END"),
            ],
        )
        final = compile_and_run(defn)
        assert [final[f"nodes__{key}__outputs"]["branch"] for key in ("b", "c", "d")] == ["b", "c", "d"]

    def test_join_runs_only_after_both_branches_finished(self) -> None:
        """汇合节点是原生 join：它同时读到双方，说明两支都已写盘."""
        _RENDEZVOUS["join"] = threading.Barrier(2)
        defn = make_definition(
            entry_point="a",
            nodes=[
                make_node("a"),
                _branch("b", "join"),
                _branch("c", "join"),
                _probe(
                    "merge",
                    {
                        "left": {"ref": ["nodes", "b", "outputs", "branch"]},
                        "right": {"ref": ["nodes", "c", "outputs", "branch"]},
                    },
                ),
            ],
            edges=[
                Edge(source="a", target="b"),
                Edge(source="a", target="c"),
                Edge(source="b", target="merge"),
                Edge(source="c", target="merge"),
                Edge(source="merge", target="END"),
            ],
        )
        final = compile_and_run(defn)
        assert final["nodes__merge__outputs"] == {"left": "b", "right": "c"}


# ---------------------------------------------------------------------------
# §4 规则 3 兄弟分支互不可见
# ---------------------------------------------------------------------------


def _diamond(c_inputs: dict[str, Any], tail_inputs: dict[str, Any]) -> WorkflowDefinition:
    """``a -> {b, c} -> d``：§6.1 的 fan-out + 原生 join 形状."""
    return make_definition(
        entry_point="a",
        nodes=[
            make_node("a"),
            _probe("b", {"value": "from_b"}),
            _probe("c", c_inputs),
            _probe("d", tail_inputs),
        ],
        edges=[
            Edge(source="a", target="b"),
            Edge(source="a", target="c"),
            Edge(source="b", target="d"),
            Edge(source="c", target="d"),
            Edge(source="d", target="END"),
        ],
    )


class TestSiblingScope:
    def test_a_branch_cannot_read_its_sibling(self) -> None:
        defn = _diamond(
            c_inputs={"value": {"ref": ["nodes", "b", "outputs", "value"]}},
            tail_inputs={"value": "from_d"},
        )
        issues = [issue for issue in check_refs(defn, _CTX) if issue.code == "REF_SIBLING_INVISIBLE"]
        assert len(issues) == 1
        assert issues[0].path == ("nodes", "2", "inputs", "value")
        assert "规则3" in issues[0].message
        assert "'c'" in issues[0].message and "nodes.b.outputs.value" in issues[0].message

    def test_the_join_node_reads_both_branches(self) -> None:
        defn = _diamond(
            c_inputs={"value": "from_c"},
            tail_inputs={
                "left": {"ref": ["nodes", "b", "outputs", "value"]},
                "right": {"ref": ["nodes", "c", "outputs", "value"]},
            },
        )
        assert not [code for code in _codes(check_refs(defn, _CTX)) if code.startswith("REF_")]


@pytest.mark.parametrize("selected", ["left", "right"])
@pytest.mark.parametrize("reverse", [False, True])
def test_unequal_fanout_with_inner_condition_joins_once(
    monkeypatch: pytest.MonkeyPatch, selected: str, reverse: bool
) -> None:
    """Direct incoming edges release join before the selected long arm completes."""
    barrier = threading.Barrier(2)
    trace: list[str] = []
    execute = ProbeNode.execute

    def observed(node: ProbeNode, pool: VarPool) -> dict[str, Any]:
        if node.key in {"short", "choose"}:
            barrier.wait(timeout=5)
        trace.append(node.key)
        return execute(node, pool)

    monkeypatch.setattr(ProbeNode, "execute", observed)
    nodes = [make_node(key) for key in ("start", "short", "choose", "left", "right", "long_tail")]
    nodes += [
        make_node(
            "join",
            {
                "left": {"ref": ["nodes", "short", "outputs", "value"]},
                "right": {"ref": ["nodes", "long_tail", "outputs", "value"]},
            },
        )
    ]
    defn = make_definition(
        entry_point="start",
        nodes=list(reversed(nodes)) if reverse else nodes,
        edges=[
            Edge(source="start", target="short"),
            Edge(source="start", target="choose"),
            Edge(source="choose", target="left", condition=ConditionTree(op="eq", left=selected, right="left")),
            Edge(source="choose", target="right", condition=ConditionTree(op="eq", left=selected, right="right")),
            Edge(source="left", target="long_tail"),
            Edge(source="right", target="long_tail"),
            Edge(source="short", target="join"),
            Edge(source="long_tail", target="join"),
            Edge(source="join", target="END"),
        ],
    )
    final = compile_and_run(defn)
    assert trace.count("join") == 1
    assert trace.count(selected) == 1
    assert trace.count("right" if selected == "left" else "left") == 0
    assert final["nodes__join__outputs"] == {"left": "from_short", "right": "from_long_tail"}
    assert trace.index("long_tail") < trace.index("join")


@pytest.mark.parametrize(
    "selection,rounds,steps",
    [("left", 1, 9), ("right1", 1, 10), ("left", 3, 27), ("right1", 3, 30), ("alternate", 3, 28)],
)
def test_nested_completion_tokens_reset_each_ordinary_round(
    monkeypatch: pytest.MonkeyPatch, selection: str, rounds: int, steps: int
) -> None:
    """Native AND tokens reset after each alternating conditional round."""
    trace: list[str] = []
    barrier = threading.Barrier(2)
    execute = ProbeNode.execute

    def observed(node: ProbeNode, pool: VarPool) -> dict[str, Any]:
        if node.key in {"short", "inner_split"}:
            barrier.wait(timeout=5)
        trace.append(node.key)
        if node.key == "split":
            return {"round": trace.count("split")}
        if node.key == "choose":
            current = pool.get(("nodes", "split", "outputs", "round"))
            return {"path": ("left" if current % 2 else "right1") if selection == "alternate" else selection}
        return execute(node, pool)

    monkeypatch.setattr(ProbeNode, "execute", observed)
    keys = ("short", "inner_split", "a", "left", "right1", "right2", "finish", "inner_join", "join")
    defn = make_definition(
        entry_point="split",
        max_cycles=rounds,
        nodes=[
            make_node("split", {}, [FieldDef(key="round", type=FieldType.int)]),
            make_node("choose", {"path": "left"}),
            *(make_node(key) for key in keys),
        ],
        edges=[
            Edge(source="split", target="short"),
            Edge(source="split", target="inner_split"),
            Edge(source="inner_split", target="a"),
            Edge(source="inner_split", target="choose"),
            Edge(
                source="choose",
                target="left",
                condition=ConditionTree(op="eq", left={"ref": ["nodes", "choose", "outputs", "path"]}, right="left"),
            ),
            Edge(
                source="choose",
                target="right1",
                condition=ConditionTree(op="eq", left={"ref": ["nodes", "choose", "outputs", "path"]}, right="right1"),
            ),
            Edge(source="left", target="finish"),
            Edge(source="right1", target="right2"),
            Edge(source="right2", target="finish"),
            Edge(source="a", target="inner_join"),
            Edge(source="finish", target="inner_join"),
            Edge(source="short", target="join"),
            Edge(source="inner_join", target="join"),
            Edge(
                source="join",
                target="split",
                condition=ConditionTree(op="lt", left={"ref": ["nodes", "split", "outputs", "round"]}, right=rounds),
            ),
            Edge(
                source="join",
                target="END",
                condition=ConditionTree(op="ge", left={"ref": ["nodes", "split", "outputs", "round"]}, right=rounds),
            ),
        ],
    )
    builder = GraphBuilder()
    build = builder.build_graph(defn)
    assert builder.recursion_limit(defn) == 15 * rounds + 1
    assert {item.name for item in build.compiled_graph._workflow_cost_ledger.nodes} == set(
        build.compiled_graph.get_graph().nodes
    ) - {"__start__", "__end__"}
    initial = build_initial_state(defn, {}, secrets_env={})
    events = list(
        build.compiled_graph.stream(
            initial, config={"recursion_limit": builder.recursion_limit(defn)}, stream_mode="debug"
        )
    )
    tasks = [event for event in events if event["type"] == "task"]
    assert max(event["step"] for event in tasks) == steps
    assert trace.count("join") == trace.count("inner_join") == rounds
    join_steps = [event["step"] for event in tasks if event["payload"]["name"] == "join"]
    if selection == "alternate":
        assert join_steps == [9, 19, 28]
    else:
        assert trace.count("right1" if selection == "left" else "left") == 0
    for limit, succeeds in [(steps, False), (steps + 1, True)]:
        trace.clear()
        if succeeds:
            build.compiled_graph.invoke(initial, config={"recursion_limit": limit})
            assert trace.count("join") == rounds
        else:
            with pytest.raises(GraphRecursionError):
                build.compiled_graph.invoke(initial, config={"recursion_limit": limit})


def test_nested_regions_sharing_join_wait_for_all_leaves(monkeypatch: pytest.MonkeyPatch) -> None:
    """The shared business join executes once after both nested barriers."""
    trace: list[str] = []
    execute = ProbeNode.execute

    def observed(node: ProbeNode, pool: VarPool) -> dict[str, Any]:
        trace.append(node.key)
        return execute(node, pool)

    monkeypatch.setattr(ProbeNode, "execute", observed)
    defn = make_definition(
        nodes=[
            *(make_node(key) for key in ("a", "b", "c", "d", "e", "tail")),
            make_node("join", {key: {"ref": ["nodes", key, "outputs", "value"]} for key in ("b", "d", "tail")}),
        ],
        edges=[
            Edge(source="a", target="b"),
            Edge(source="a", target="c"),
            Edge(source="c", target="d"),
            Edge(source="c", target="e"),
            Edge(source="e", target="tail"),
            *(Edge(source=key, target="join") for key in ("b", "d", "tail")),
            Edge(source="join", target="END"),
        ],
    )
    final = compile_and_run(defn)
    assert trace.count("join") == 1
    assert final["nodes__join__outputs"] == {"b": "from_b", "d": "from_d", "tail": "from_tail"}


@pytest.mark.parametrize("rounds", [0, 1, 2, 5])
def test_loop_branch_completes_only_after_cursor_exit(monkeypatch: pytest.MonkeyPatch, rounds: int) -> None:
    """A concurrent short sibling cannot release the join during loop iteration."""
    trace: list[str] = []
    barrier = threading.Barrier(2)
    execute = ProbeNode.execute
    cursor = LoopNode._cursor_step

    def observed(node: ProbeNode, pool: VarPool) -> dict[str, Any]:
        if node.key == "short":
            barrier.wait(timeout=5)
        trace.append(node.key)
        return execute(node, pool)

    def observed_cursor(node: LoopNode, data: dict[str, Any]) -> dict[str, Any]:
        if not data.get(node.cursor_channel):
            barrier.wait(timeout=5)
        return cursor(node, data)

    monkeypatch.setattr(ProbeNode, "execute", observed)
    monkeypatch.setattr(LoopNode, "_cursor_step", observed_cursor)
    defn = make_definition(
        nodes=[
            make_node("a"),
            make_node("short"),
            Node(
                key="loop",
                type="loop",
                config={
                    "items": list(range(rounds)),
                    "body": ["finish", "right", "choose", "left"],
                    "max_iterations": max(1, rounds),
                },
            ),
            *(make_node(key) for key in ("choose", "left", "right", "finish")),
            make_node(
                "join",
                {"items": {"ref": ["nodes", "loop", "outputs", "collected"]}},
                [FieldDef(key="items", type=FieldType.list)],
            ),
        ],
        edges=[
            Edge(source="a", target="short"),
            Edge(source="a", target="loop"),
            Edge(source="choose", target="left", condition=ConditionTree(op="truthy", left=True)),
            Edge(source="choose", target="right", condition=ConditionTree(op="truthy", left=False)),
            Edge(source="left", target="finish"),
            Edge(source="right", target="finish"),
            Edge(source="short", target="join"),
            Edge(source="loop", target="join"),
            Edge(source="join", target="END"),
        ],
    )
    builder = GraphBuilder()
    build = builder.build_graph(defn)
    assert builder.recursion_limit(defn) == 7 + 4 * max(1, rounds)
    events = list(
        build.compiled_graph.stream(
            build_initial_state(defn, {}, secrets_env={}),
            config={"recursion_limit": builder.recursion_limit(defn)},
            stream_mode="debug",
        )
    )
    assert max(event["step"] for event in events if event["type"] == "task") == 4 + 4 * rounds
    assert trace.count("join") == 1
    assert trace.count("finish") == rounds
    assert "right" not in trace
    assert trace[-1] == "join"


def test_parallel_terminal_fields_merge_and_duplicate_providers_reject() -> None:
    """Distinct terminal fields survive simultaneous writes; duplicate providers fail save."""
    defn = make_definition(
        nodes=[make_node("a"), make_node("left", {"one": "1"}), make_node("right", {"two": "2"})],
        edges=[Edge(source="a", target="left"), Edge(source="a", target="right")],
        outputs=[FieldDef(key="one"), FieldDef(key="two")],
        result_bindings={
            "left": {"one": {"ref": ["nodes", "left", "outputs", "one"]}},
            "right": {"two": {"ref": ["nodes", "right", "outputs", "two"]}},
        },
    )
    assert not check_contracts(defn, _CTX)
    assert compile_and_run(defn)["output"] == {"one": "1", "two": "2"}
    defn.nodes[-1].inputs["one"] = "duplicate"
    defn.nodes[-1].outputs.append(FieldDef(key="one"))
    assert "OUTPUT_WRITER_CONFLICT" in _codes(check_contracts(defn, _CTX))


@pytest.mark.parametrize("default_target", ["left", "join"])
def test_effective_default_completion_does_not_index_raw_edges(
    default_target: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Undeclared fallback exits normalize into the activated arm completion."""
    trace: list[str] = []
    execute = ProbeNode.execute

    def observed(node: ProbeNode, pool: VarPool) -> dict[str, Any]:
        trace.append(node.key)
        return execute(node, pool)

    monkeypatch.setattr(ProbeNode, "execute", observed)
    defn = make_definition(
        nodes=[make_node(key) for key in ("a", "short", "choose", "left", "join")],
        edges=[
            Edge(source="a", target="short"),
            Edge(source="a", target="choose"),
            Edge(source="choose", target="left", condition=ConditionTree(op="truthy", left=False)),
            Edge(source="left", target="join"),
            Edge(source="short", target="join"),
            Edge(source="join", target="END"),
        ],
    )
    before = defn.model_dump()
    final = compile_and_run(defn, no_match_policy="default", default_edges={"choose": default_target})
    assert trace.count("join") == 1
    assert trace.count("left") == (1 if default_target == "left" else 0)
    assert final["nodes__join__outputs"] == {"value": "from_join"}
    assert defn.model_dump() == before


def test_ordinary_round_supports_exclusive_early_and_later_return(monkeypatch: pytest.MonkeyPatch) -> None:
    """Exclusive return sources after a completed join safely reactivate the round."""
    trace: list[str] = []
    execute = ProbeNode.execute

    def observed(node: ProbeNode, pool: VarPool) -> dict[str, Any]:
        trace.append(node.key)
        if node.key == "a":
            return {"round": trace.count("a")}
        return execute(node, pool)

    monkeypatch.setattr(ProbeNode, "execute", observed)
    ref = {"ref": ["nodes", "a", "outputs", "round"]}
    defn = make_definition(
        max_cycles=3,
        nodes=[
            make_node("a", {}, [FieldDef(key="round", type=FieldType.int)]),
            *(make_node(key) for key in ("left", "right", "join", "later", "finish")),
        ],
        edges=[
            Edge(source="a", target="left"),
            Edge(source="a", target="right"),
            Edge(source="left", target="join"),
            Edge(source="right", target="join"),
            Edge(source="join", target="a", condition=ConditionTree(op="eq", left=ref, right=1)),
            Edge(source="join", target="later", condition=ConditionTree(op="truthy", left=True)),
            Edge(source="later", target="a", condition=ConditionTree(op="lt", left=ref, right=3)),
            Edge(source="later", target="finish", condition=ConditionTree(op="ge", left=ref, right=3)),
        ],
    )
    builder = GraphBuilder()
    build = builder.build_graph(defn)
    assert builder.recursion_limit(defn) == 23
    final = build.compiled_graph.invoke(build_initial_state(defn, {}, secrets_env={}), config={"recursion_limit": 23})
    assert trace.count("join") == trace.count("a") == 3
    assert trace.count("later") == 2
    assert final["nodes__finish__outputs"] == {"value": "from_finish"}
