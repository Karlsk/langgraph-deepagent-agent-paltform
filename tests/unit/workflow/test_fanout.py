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

from app.workflow.dsl import Edge, FieldDef, FieldType, Node, WorkflowDefinition
from app.workflow.nodes.base import BaseNode
from app.workflow.nodes.factory import register_node_type
from app.workflow.nodes.python_node import PythonNode
from app.workflow.validation import ValidationContext, ValidationIssue, check_refs
from app.workflow.var_pool import VarPool
from tests.unit.workflow.test_graph_builder import compile_and_run, make_definition, make_node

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
