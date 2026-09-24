"""Unit tests for the parallel for-each loop (spec-p2 TC-P2-12, CONTRACT §4.10/V-11/V-16).

Covers the ``Send``-based compilation of ``loop.parallel: true``: one instance
per item running concurrently, ``collected`` sorted by ``iteration_index``
regardless of completion order, the per-loop ``max_concurrency`` cap, per
instance isolation of a multi-member body chain, the empty-items edge, the
downstream/projected visibility of ``collected`` (V-08/V-23) and the config
guards that keep round-boundary semantics out of the parallel form.

Zero network / zero LLM: body nodes are local doubles whose timing is driven by
``threading`` primitives. EXP-SEND-1..9 is the exploration record backing the
compile recipe asserted here.
"""

from __future__ import annotations

import operator
import threading
import time
from typing import Any, override

import pytest

from app.workflow.dsl import Edge, FieldDef, FieldType, Node, WorkflowDefinition
from app.workflow.graph_builder import GraphBuilder, build_initial_state
from app.workflow.models import ContractMismatchError, WorkflowValidationError
from app.workflow.nodes.base import BaseNode
from app.workflow.nodes.factory import create_node, register_node_type
from app.workflow.nodes.loop_node import LoopNode
from app.workflow.nodes.python_node import PythonNode
from app.workflow.state import create_state
from app.workflow.value_resolver import resolve_value
from app.workflow.var_pool import VarPool
from tests.unit.workflow.test_graph_builder import make_definition

pytestmark = pytest.mark.unit


class _Gauge:
    """Records live-instance peak and completion order across parallel instances."""

    def __init__(self) -> None:
        """Start at zero with an empty completion log."""
        self._lock = threading.Lock()
        self.active = 0
        self.peak = 0
        self.completed: list[Any] = []

    def enter(self) -> None:
        with self._lock:
            self.active += 1
            self.peak = max(self.peak, self.active)

    def leave(self, index: Any) -> None:
        with self._lock:
            self.active -= 1
            self.completed.append(index)


_GAUGES: dict[str, _Gauge] = {}
_BARRIERS: dict[str, threading.Barrier] = {}
_DEFAULT_ITEMS: list[Any] = [10, 20, 30, 40]


class ParallelProbeNode(BaseNode):
    """Body double: resolves inputs, optionally rendezvouses, throttles and records."""

    def __init__(
        self,
        key: str,
        config: dict[str, Any],
        inputs: dict[str, Any] | None = None,
        outputs: list[FieldDef] | None = None,
        deps: Any = None,
    ) -> None:
        """Store the inputs to resolve per instance."""
        super().__init__(key, "parallel_probe", config or {}, outputs, deps)
        self._inputs = inputs or {}

    @override
    def validate_config(self) -> None:
        """No config surface beyond the test knobs."""

    @override
    def execute(self, pool: VarPool) -> dict[str, Any]:
        """Read the injected iteration keys, apply the timing knobs, resolve inputs."""
        config = self.config
        index = pool.get_or(("sys", "iteration_index"))
        gauge = _GAUGES.get(str(config.get("gauge", "")))
        if gauge is not None:
            gauge.enter()
        try:
            barrier = _BARRIERS.get(str(config.get("barrier", "")))
            if barrier is not None:
                barrier.wait(timeout=5)  # 串行调度必然超时 → BrokenBarrierError
            scale = float(config.get("delay_scale", 0.0))
            if scale:
                # index 越小睡得越久 → 完成序与 index 序相反
                time.sleep(scale * (float(config.get("spread", 5)) - float(index or 0)))
            resolved = {name: resolve_value(value, pool) for name, value in self._inputs.items()}
            return resolved
        finally:
            if gauge is not None:
                gauge.leave(index)


register_node_type("parallel_probe", ParallelProbeNode)


def _body(key: str, inputs: dict[str, Any], config: dict[str, Any] | None = None) -> Node:
    """One parallel body member; json outputs pass resolved values through untouched."""
    return Node(
        key=key,
        type="parallel_probe",
        config=config or {},
        inputs=inputs,
        outputs=[FieldDef(key=name, type=FieldType.json) for name in inputs],
    )


def _seed(items: list[Any]) -> Node:
    """Upstream node publishing the iteration list the loop dispatches over."""
    return Node(
        key="seed",
        type="parallel_probe",
        inputs={"data": items},
        outputs=[FieldDef(key="data", type=FieldType.json)],
    )


def _loop(config: dict[str, Any], key: str = "loop1") -> Node:
    return Node(key=key, type="loop", config={"items": {"ref": ["nodes", "seed", "outputs", "data"]}, **config})


def _defn(
    loop_config: dict[str, Any],
    body: list[Node],
    *,
    items: list[Any] | None = None,
    body_edges: list[Edge] | None = None,
    tail: Node | None = None,
    outputs: list[FieldDef] | None = None,
) -> WorkflowDefinition:
    """``seed -> loop1(body) -> tail|END``, the §6.2 shape with ``parallel: true``."""
    nodes = [_seed(items if items is not None else _DEFAULT_ITEMS), _loop(loop_config), *body]
    if tail is not None:
        nodes.append(tail)
    return make_definition(
        entry_point="seed",
        nodes=nodes,
        edges=[
            Edge(source="seed", target="loop1"),
            *(body_edges or []),
            Edge(source="loop1", target=tail.key if tail is not None else "END"),
        ],
        outputs=outputs if outputs is not None else [],
    )


def _run(defn: WorkflowDefinition) -> dict[str, Any]:
    """Compile and invoke with the builder's own recursion_limit (registry parity)."""
    builder = GraphBuilder()
    result = builder.build_graph(defn)
    initial = build_initial_state(defn, {}, secrets_env={})
    return result.compiled_graph.invoke(initial, config={"recursion_limit": builder.recursion_limit(defn)})


def _collected(final: dict[str, Any], key: str = "loop1") -> list[dict[str, Any]]:
    return final[f"nodes__{key}__outputs"]["collected"]


# ---------------------------------------------------------------------------
# 编译期：channel 形态与 loop 侧编译产物（CONTRACT §4.10 / V-16）
# ---------------------------------------------------------------------------


class TestParallelCompilation:
    def test_parallel_body_channels_are_add_reducers(self) -> None:
        """EXP-SEND-2: N instances writing one LastValue channel would conflict."""
        defn = _defn({"body": ["b"], "parallel": True}, [_body("b", {"tag": "x"})])
        fields = create_state(defn).model_fields
        for channel in ("nodes__b__outputs", "nodes__b__meta"):
            assert fields[channel].annotation is list
            assert operator.add in (fields[channel].metadata or [])
        # loop 自身的 outputs 仍是 LastValue dict（唯一写者 = finalize）
        loop_outputs = fields["nodes__loop1__outputs"]
        assert loop_outputs.annotation == dict[str, Any]
        assert operator.add not in (loop_outputs.metadata or [])

    def test_serial_loop_body_channels_stay_last_value(self) -> None:
        """The override is scoped to parallel loops only (V-21 overwrite semantics)."""
        defn = _defn({"body": ["b"]}, [_body("b", {"tag": "x"})])
        fields = create_state(defn).model_fields
        assert fields["nodes__b__outputs"].annotation == dict[str, Any]
        assert operator.add not in (fields["nodes__b__outputs"].metadata or [])

    def test_initial_state_seeds_parallel_body_channels_as_lists(self) -> None:
        defn = _defn({"body": ["b"], "parallel": True}, [_body("b", {"tag": "x"})])
        initial = build_initial_state(defn, {}, secrets_env={})
        assert initial["nodes__b__outputs"] == []
        assert initial["nodes__b__meta"] == []
        assert initial["nodes__seed__outputs"] == {}

    def test_loop_node_exposes_the_parallel_knobs(self) -> None:
        node = create_node(_loop({"body": ["b"], "parallel": True, "max_concurrency": 3}))
        assert isinstance(node, LoopNode)
        assert node.parallel is True
        assert node.max_concurrency == 3
        assert node.body_name == "loop1.__body__"
        assert node.finalize_name == "loop1.__finalize__"
        assert create_node(_loop({"body": ["b"]})).parallel is False


# ---------------------------------------------------------------------------
# 运行期：并发、排序、限流、隔离（TC-P2-12 RED 清单）
# ---------------------------------------------------------------------------


class TestParallelExecution:
    def test_parallel_iterations_mutate_private_input_config_and_item_copies(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        barrier = threading.Barrier(3)
        execute = PythonNode.execute

        def execute_together(node: PythonNode, pool: VarPool) -> dict[str, Any]:
            result = execute(node, pool)
            barrier.wait(timeout=5)
            return result

        monkeypatch.setattr(PythonNode, "execute", execute_together)
        body = Node(
            key="mutate",
            type="python",
            inputs={
                "data": {"ref": ["input", "data"]},
                "config": {"ref": ["config", "data"]},
                "item": {"ref": ["sys", "iteration_item"]},
                "index": {"ref": ["sys", "iteration_index"]},
            },
            config={
                "code": (
                    "def main(data, config, item, index):\n"
                    "    data['items'].append(index)\n"
                    "    config['items'].append(index)\n"
                    "    item['items'].append(index)\n"
                    "    return {'data': data, 'config': config, 'item': item}\n"
                )
            },
            outputs=[FieldDef(key=key, type=FieldType.json) for key in ("data", "config", "item")],
        )
        shared = {"items": []}
        payload = {"data": shared}
        defn = _defn({"body": ["mutate"], "parallel": True, "max_concurrency": 3}, [body], items=[shared] * 3)
        defn.inputs = [FieldDef(key="data", type=FieldType.json)]
        defn.config = {"data": shared}
        graph = GraphBuilder().build_graph(defn).compiled_graph
        for _ in range(2):
            initial = build_initial_state(defn, payload, secrets_env={})
            final = graph.invoke(initial)
            assert _collected(final) == [
                {
                    "iteration_index": i,
                    "outputs": {
                        "mutate": {
                            "data": {"items": [i]},
                            "config": {"items": [i]},
                            "item": {"items": [i]},
                        }
                    },
                }
                for i in range(3)
            ]
            assert final["nodes__seed__outputs"] == {"data": [{"items": []}] * 3}
            assert initial["input"] == {"data": {"items": []}}
            assert initial["config"] == {"data": {"items": []}}
            assert shared == {"items": []}

    def test_every_item_runs_in_its_own_concurrent_instance(self) -> None:
        """Four items rendezvous on a Barrier(4): a serialized schedule cannot pass."""
        _BARRIERS["four"] = threading.Barrier(4, timeout=5)
        try:
            defn = _defn(
                {"body": ["b"], "parallel": True, "max_concurrency": 4},
                [_body("b", {"item": {"ref": ["sys", "iteration_item"]}}, {"barrier": "four"})],
                items=[1, 2, 3, 4],
            )
            final = _run(defn)
        finally:
            _BARRIERS.pop("four", None)
        assert [entry["iteration_index"] for entry in _collected(final)] == [0, 1, 2, 3]
        assert [entry["outputs"]["b"]["item"] for entry in _collected(final)] == [1, 2, 3, 4]

    def test_collected_is_index_sorted_when_instances_finish_in_reverse(self) -> None:
        """Sleep shrinks with the index, so completion order is 3,2,1,0 (V-11)."""
        gauge = _GAUGES["reverse"] = _Gauge()
        try:
            defn = _defn(
                {"body": ["b"], "parallel": True, "max_concurrency": 4},
                [
                    _body(
                        "b",
                        {"item": {"ref": ["sys", "iteration_item"]}},
                        {"gauge": "reverse", "delay_scale": 0.04, "spread": 4},
                    )
                ],
                items=["a", "b", "c", "d"],
            )
            final = _run(defn)
        finally:
            _GAUGES.pop("reverse", None)
        assert gauge.completed[0] == 3  # 完成序确实与 index 序相反
        assert [entry["iteration_index"] for entry in _collected(final)] == [0, 1, 2, 3]
        assert [entry["outputs"]["b"]["item"] for entry in _collected(final)] == ["a", "b", "c", "d"]

    def test_max_concurrency_caps_the_live_instances(self) -> None:
        """Five items with ``max_concurrency: 2`` never exceed two live bodies."""
        gauge = _GAUGES["capped"] = _Gauge()
        try:
            defn = _defn(
                {"body": ["b"], "parallel": True, "max_concurrency": 2},
                [_body("b", {"item": {"ref": ["sys", "iteration_item"]}}, {"gauge": "capped", "delay_scale": 0.02, "spread": 6})],
                items=[1, 2, 3, 4, 5],
            )
            final = _run(defn)
        finally:
            _GAUGES.pop("capped", None)
        assert gauge.peak == 2
        assert [entry["iteration_index"] for entry in _collected(final)] == [0, 1, 2, 3, 4]

    def test_instances_of_a_body_chain_stay_isolated(self) -> None:
        """``b2`` reads ``b1`` of *its own* instance — no cross-instance bleed."""
        defn = _defn(
            {"body": ["b1", "b2"], "parallel": True, "max_concurrency": 3},
            [
                _body("b1", {"tag": {"ref": ["sys", "iteration_item"]}}),
                _body(
                    "b2",
                    {
                        "from_b1": {"ref": ["nodes", "b1", "outputs", "tag"]},
                        "index": {"ref": ["sys", "iteration_index"]},
                    },
                ),
            ],
            items=["x", "y", "z"],
            body_edges=[Edge(source="b1", target="b2")],
        )
        collected = _collected(_run(defn))
        assert [entry["iteration_index"] for entry in collected] == [0, 1, 2]
        assert [entry["outputs"]["b1"]["tag"] for entry in collected] == ["x", "y", "z"]
        assert [entry["outputs"]["b2"]["from_b1"] for entry in collected] == ["x", "y", "z"]
        assert [entry["outputs"]["b2"]["index"] for entry in collected] == [0, 1, 2]

    def test_empty_items_yields_an_empty_collected(self) -> None:
        """EXP-SEND-5: zero Sends skip the branch, so dispatch/finalize must still publish []."""
        defn = _defn({"body": ["b"], "parallel": True}, [_body("b", {"tag": "x"})], items=[])
        assert _collected(_run(defn)) == []

    def test_downstream_node_reads_collected_after_the_loop(self) -> None:
        """V-08: ``nodes.<loop>.outputs.collected`` is the only product leaving the body."""
        tail = Node(
            key="tail",
            type="parallel_probe",
            inputs={"count": {"ref": ["nodes", "loop1", "outputs", "collected"]}},
            outputs=[FieldDef(key="count", type=FieldType.json)],
        )
        defn = _defn({"body": ["b"], "parallel": True}, [_body("b", {"tag": {"ref": ["sys", "iteration_item"]}})], tail=tail)
        final = _run(defn)
        assert final["nodes__tail__outputs"]["count"] == [
            {"iteration_index": index, "outputs": {"b": {"tag": item}}}
            for index, item in enumerate(_DEFAULT_ITEMS)
        ]

    def test_workflow_output_projects_the_parallel_collected(self) -> None:
        """V-23 same-name projection works through the parallel finalize writer."""
        defn = _defn(
            {"body": ["b"], "parallel": True},
            [_body("b", {"tag": {"ref": ["sys", "iteration_item"]}})],
            outputs=[FieldDef(key="collected", type=FieldType.list)],
        )
        final = _run(defn)
        assert [entry["outputs"]["b"]["tag"] for entry in final["output"]["collected"]] == _DEFAULT_ITEMS

    def test_body_contract_mismatch_still_raises(self) -> None:
        """The §4.7 single-point outputs gate is not bypassed by the Send wrapper."""
        defn = _defn(
            {"body": ["b"], "parallel": True},
            [
                Node(
                    key="b",
                    type="parallel_probe",
                    inputs={"tag": "x"},
                    outputs=[FieldDef(key="other", type=FieldType.json)],
                )
            ],
        )
        with pytest.raises(ContractMismatchError):
            _run(defn)

    def test_per_instance_meta_carries_the_iteration_index(self) -> None:
        """Recorder hook (P3): every instance stamps its own index into the meta channel."""
        defn = _defn({"body": ["b"], "parallel": True}, [_body("b", {"tag": "x"})], items=[1, 2, 3])
        meta = _run(defn)["nodes__b__meta"]
        assert sorted(entry["iteration_index"] for entry in meta) == [0, 1, 2]
        assert all(entry["finished_at"] for entry in meta)


# ---------------------------------------------------------------------------
# 配置守卫：并行形态没有「轮次边界」
# ---------------------------------------------------------------------------


class TestParallelConfigGuards:
    @staticmethod
    def _node(config: dict[str, Any]) -> LoopNode:
        node = create_node(Node(key="loop1", type="loop", config={"body": ["b"], **config}))
        assert isinstance(node, LoopNode)
        return node

    def test_parallel_requires_foreach_items(self) -> None:
        node = self._node(
            {
                "parallel": True,
                "while": {"op": "eq", "left": {"ref": ["input", "flag"]}, "right": True},
            }
        )
        with pytest.raises(WorkflowValidationError, match="parallel"):
            node.validate_config()

    def test_parallel_rejects_round_boundary_exits(self) -> None:
        condition = {"op": "eq", "left": {"ref": ["input", "flag"]}, "right": True}
        for extra in ({"exit_when": condition}, {"check_before_first": True}):
            node = self._node({"parallel": True, "items": [1], **extra})
            with pytest.raises(WorkflowValidationError, match="parallel"):
                node.validate_config()

    def test_parallel_over_a_nested_loop_is_rejected_at_build_time(self) -> None:
        """A nested loop compiles to a graph cycle, which cannot live inside one Send instance."""
        inner = Node(key="inner", type="loop", config={"items": [1], "body": ["leaf"]})
        defn = _defn(
            {"body": ["inner"], "parallel": True},
            [inner, _body("leaf", {"tag": "x"})],
        )
        with pytest.raises(WorkflowValidationError, match="LOOP_NESTING_FORBIDDEN"):
            _run(defn)
