"""Unit tests for the serial loop node (spec-p2 TC-P2-09, CONTRACT V-08..V-11/V-16).

Covers: ``LoopConfig`` shape (frozen field set, ``extra="forbid"``, ``while``
alias), foreach compilation (cursor node + back edge = parent-graph cycle),
per-round ``sys.iteration_index`` / ``sys.iteration_item`` injection, the three
exit channels of §5.3 (cursor exhaustion / ``max_iterations`` safety valve with
the ``loop_max_iterations_hit`` warning / ``exit_when`` on body outputs),
do-while ``while`` semantics, ``collected`` aggregation (V-11) and its role as
the only loop product visible outside the body (V-08), direct nesting rejection and the
loop term of the frozen ``recursion_limit`` formula (§4.9).

Zero network / zero LLM: body nodes are local test doubles registered under
their own type names. EXP-LOOPCYCLE is the exploration record backing the
compile recipe asserted here.
"""

from __future__ import annotations

import threading
from collections import Counter
from pathlib import Path
from typing import Any, override

import pytest
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.memory import MemorySaver
from langgraph.errors import GraphRecursionError
from pydantic import ValidationError

from app.workflow.conditions import evaluate_condition
from app.workflow.dsl import (
    ConditionOp,
    ConditionTree,
    Edge,
    FieldDef,
    FieldType,
    Node,
    WorkflowDefinition,
    load_dsl_from_yaml,
)
from app.workflow.graph_builder import GraphBuilder, build_initial_state
from app.workflow.models import ContractMismatchError, LoopLimitExceededError, WorkflowValidationError
from app.workflow.nodes.base import BaseNode
from app.workflow.nodes.python_node import PythonNode
from app.workflow.nodes.factory import create_node, list_node_types, register_node_type
from app.workflow.nodes.loop_node import (
    DEFAULT_OUTPUTS,
    ROUTE_CONTINUE,
    ROUTE_EXIT,
    LoopConfig,
    LoopNode,
    cursor_channel_for,
)
from app.workflow.state import create_state
from app.workflow.validation import DEFAULT_NODE_OUTPUTS
from app.workflow.var_pool import VarPool
from app.workflow.value_resolver import rewrite_ref_paths
from tests.unit.workflow.test_graph_builder import ProbeNode, make_definition

pytestmark = pytest.mark.unit


class CounterNode(BaseNode):
    """Test double for while mode: derives the counter from the local cursor."""

    def __init__(
        self,
        key: str,
        config: dict[str, Any],
        inputs: dict[str, Any] | None = None,
        outputs: list[FieldDef] | None = None,
        deps: Any = None,
    ) -> None:
        """Declare the two-key contract (count/status)."""
        contract = (
            outputs
            if outputs is not None
            else [
                FieldDef(key="count", type=FieldType.int),
                FieldDef(key="status", type=FieldType.str),
            ]
        )
        super().__init__(key, "counter", config or {}, contract, deps)

    @override
    def validate_config(self) -> None:
        """No config surface."""

    @override
    def execute(self, pool: VarPool) -> dict[str, Any]:
        """Emit the current index and flip to DONE at 2."""
        count = int(pool.get(("sys", "iteration_index")))
        return {"count": count, "status": "RUNNING" if count < 2 else "DONE"}


register_node_type("counter", CounterNode)


class _LogRecorder:
    """Minimal structlog double: records ``("level:event", kwargs)`` per call."""

    def __init__(self) -> None:
        """Start with an empty record."""
        self.entries: list[tuple[str, dict[str, Any]]] = []

    def __getattr__(self, level: str) -> Any:
        """Every structlog level becomes a recorder method."""

        def _log(event: str, **kwargs: Any) -> None:
            self.entries.append((f"{level}:{event}", kwargs))

        return _log


def _echo(key: str, inputs: dict[str, Any]) -> Node:
    """One probe body node; json-typed outputs pass resolved values through untouched."""
    return Node(
        key=key,
        type="probe",
        inputs=inputs,
        outputs=[FieldDef(key=name, type=FieldType.json) for name in inputs],
    )


def _iteration_probe(key: str = "b") -> Node:
    """Body node mirroring the injected ``sys.iteration_*`` keys into its outputs."""
    return _echo(
        key,
        {
            "index": {"ref": ["sys", "iteration_index"]},
            "item": {"ref": ["sys", "iteration_item"]},
        },
    )


def _counter(key: str = "b") -> Node:
    return Node(
        key=key,
        type="counter",
        outputs=[
            FieldDef(key="count", type=FieldType.int),
            FieldDef(key="status", type=FieldType.str),
        ],
    )


def _loop(config: dict[str, Any], key: str = "loop1") -> Node:
    return Node(key=key, type="loop", config=config)


def _defn(
    loop_config: dict[str, Any],
    body: list[Node],
    *,
    body_edges: list[Edge] | None = None,
    seed: Node | None = None,
    tail: Node | None = None,
    inputs: list[FieldDef] | None = None,
    outputs: list[FieldDef] | None = None,
) -> WorkflowDefinition:
    """``seed -> loop1(body) -> tail|END``, the §5.1 shape."""
    nodes = [seed if seed is not None else _echo("seed", {"data": "seeded"}), _loop(loop_config), *body]
    if tail is not None:
        nodes.append(tail)
    edges = [
        Edge(source="seed", target="loop1"),
        *(body_edges or []),
        Edge(source="loop1", target=tail.key if tail is not None else "END"),
    ]
    return make_definition(
        entry_point="seed",
        nodes=nodes,
        edges=edges,
        inputs=inputs if inputs is not None else [],
        outputs=outputs if outputs is not None else [],
        result_bindings={
            (tail.key if tail is not None else "loop1"): {
                field.key: {"ref": ["nodes", (tail.key if tail is not None else "loop1"), "outputs", field.key]}
                for field in outputs or []
            }
        }
        if outputs
        else None,
    )


def _run(defn: WorkflowDefinition, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    """Compile and invoke with the builder's own recursion_limit (registry parity)."""
    builder = GraphBuilder()
    result = builder.build_graph(defn)
    initial = build_initial_state(defn, payload or {}, secrets_env={})
    return result.compiled_graph.invoke(initial, config={"recursion_limit": builder.recursion_limit(defn)})


def _collected(final: dict[str, Any], key: str = "loop1") -> list[dict[str, Any]]:
    return final[f"nodes__{key}__outputs"]["collected"]


# ---------------------------------------------------------------------------
# LoopConfig / LoopNode contract (§4.8)
# ---------------------------------------------------------------------------


class TestLoopConfig:
    def test_defaults_match_the_frozen_field_set(self) -> None:
        cfg = LoopConfig.model_validate({"body": ["b"]})
        assert cfg.items is None
        assert cfg.while_ is None
        assert cfg.body == ["b"]
        assert cfg.max_iterations == 100
        assert cfg.exit_when is None
        assert cfg.check_before_first is False
        assert cfg.parallel is False
        assert cfg.max_concurrency == 5
        assert cfg.raise_on_max is False

    def test_while_is_an_alias_for_a_condition_tree(self) -> None:
        cfg = LoopConfig.model_validate(
            {"body": ["b"], "while": {"op": "eq", "left": {"ref": ["input", "flag"]}, "right": True}}
        )
        assert cfg.while_ is not None
        assert cfg.while_.op.value == "eq"

    def test_unknown_config_key_rejected(self) -> None:
        with pytest.raises(ValidationError):
            LoopConfig.model_validate({"body": ["b"], "oops": 1})

    def test_body_must_be_non_empty_and_unique(self) -> None:
        with pytest.raises(ValidationError):
            LoopConfig.model_validate({"body": []})
        with pytest.raises(ValidationError):
            LoopConfig.model_validate({"body": ["b", "b"]})

    def test_iteration_and_concurrency_bounds(self) -> None:
        with pytest.raises(ValidationError):
            LoopConfig.model_validate({"body": ["b"], "max_iterations": 0})
        with pytest.raises(ValidationError):
            LoopConfig.model_validate({"body": ["b"], "max_concurrency": 0})

    def test_node_is_registered_and_declares_collected(self) -> None:
        assert "loop" in list_node_types()
        node = create_node(_loop({"items": [1], "body": ["b"]}))
        assert isinstance(node, LoopNode)
        assert [field.key for field in node.outputs] == ["collected"]
        assert [field.type for field in DEFAULT_OUTPUTS] == [FieldType.list]
        # drift gate: validation's duplicated defaults table must agree (CONTRACT §3)
        assert [field.key for field in DEFAULT_NODE_OUTPUTS["loop"]] == ["collected"]

    def test_items_or_while_is_required(self) -> None:
        node = create_node(_loop({"body": ["b"]}))
        with pytest.raises(WorkflowValidationError, match="items"):
            node.validate_config()

    def test_items_and_while_are_mutually_exclusive(self) -> None:
        node = create_node(
            _loop({"items": [1], "body": ["b"], "while": {"op": "truthy", "left": {"ref": ["input", "x"]}}})
        )
        with pytest.raises(WorkflowValidationError, match="mutually exclusive"):
            node.validate_config()


# ---------------------------------------------------------------------------
# foreach: cycle compilation and per-round injection (§5.2 / §5.4)
# ---------------------------------------------------------------------------


class TestSerialForeach:
    def test_three_items_run_the_body_three_times(self) -> None:
        final = _run(_defn({"items": ["x", "y", "z"], "body": ["b"]}, [_iteration_probe()]))
        collected = _collected(final)
        assert [entry["iteration_index"] for entry in collected] == [0, 1, 2]
        assert [entry["outputs"]["b"]["item"] for entry in collected] == ["x", "y", "z"]
        assert [entry["outputs"]["b"]["index"] for entry in collected] == [0, 1, 2]

    def test_collected_entries_carry_every_body_member(self) -> None:
        """V-11: one entry per round, outputs keyed by body node key, in body order."""
        final = _run(
            _defn(
                {"items": [1, 2], "body": ["b0", "b1"]},
                [
                    _iteration_probe("b0"),
                    _echo("b1", {"doubled": {"ref": ["nodes", "b0", "outputs", "item"]}}),
                ],
                body_edges=[Edge(source="b0", target="b1")],
            )
        )
        collected = _collected(final)
        assert len(collected) == 2
        assert list(collected[0]["outputs"]) == ["b0", "b1"]
        assert collected[1]["outputs"]["b1"] == {"doubled": 2}

    def test_body_outputs_channel_holds_only_the_last_round(self) -> None:
        """V-21: body nodes re-run every round, their LastValue channel is overwritten."""
        final = _run(_defn({"items": ["x", "y", "z"], "body": ["b"]}, [_iteration_probe()]))
        assert final["nodes__b__outputs"] == {"index": 2, "item": "z"}
        assert "iteration_index" not in final["sys"]

    def test_empty_items_runs_zero_rounds(self) -> None:
        final = _run(_defn({"items": [], "body": ["b"]}, [_iteration_probe()]))
        assert _collected(final) == []
        assert final["nodes__b__outputs"] == {}

    def test_items_may_be_a_ref_resolved_against_the_pool(self) -> None:
        seed = Node(
            key="seed",
            type="probe",
            inputs={"data": ["p", "q"]},
            outputs=[FieldDef(key="data", type=FieldType.list)],
        )
        defn = _defn(
            {"items": {"ref": ["nodes", "seed", "outputs", "data"]}, "body": ["b"]},
            [_iteration_probe()],
            seed=seed,
        )
        final = _run(defn)
        assert [entry["outputs"]["b"]["item"] for entry in _collected(final)] == ["p", "q"]

    def test_items_must_resolve_to_a_list(self) -> None:
        defn = _defn({"items": {"ref": ["nodes", "seed", "outputs", "data"]}, "body": ["b"]}, [_iteration_probe()])
        with pytest.raises(WorkflowValidationError, match="list"):
            _run(defn)

    def test_downstream_reads_collected_and_only_collected(self) -> None:
        """V-08: outside the body the sole loop product is nodes.<loop>.outputs.collected."""
        tail = _echo("tail", {"seen": {"ref": ["nodes", "loop1", "outputs", "collected"]}})
        final = _run(_defn({"items": ["x", "y"], "body": ["b"]}, [_iteration_probe()], tail=tail))
        assert [entry["outputs"]["b"]["item"] for entry in final["nodes__tail__outputs"]["seen"]] == ["x", "y"]

    def test_loop_cursors_maps_the_loop_key_to_its_cursor_node(self) -> None:
        result = GraphBuilder().build_graph(_defn({"items": [1], "body": ["b"]}, [_iteration_probe()]))
        assert result.loop_cursors == {"loop1": "loop1.__cursor__"}

    def test_loop_key_is_not_a_graph_node(self) -> None:
        """The cursor replaces the loop node; the declared key never becomes executable."""
        result = GraphBuilder().build_graph(_defn({"items": [1], "body": ["b"]}, [_iteration_probe()]))
        graph_nodes = set(result.compiled_graph.get_graph().nodes)
        assert "loop1" not in graph_nodes
        assert "loop1.__cursor__" in graph_nodes
        assert "loop1" in result.nodes_map


# ---------------------------------------------------------------------------
# §5.3 three exit channels
# ---------------------------------------------------------------------------


class TestExitChannels:
    def test_cursor_exhaustion_exits_without_warning(self, monkeypatch: pytest.MonkeyPatch) -> None:
        recorder = _LogRecorder()
        monkeypatch.setattr("app.workflow.nodes.loop_node.logger", recorder)
        final = _run(_defn({"items": ["x", "y"], "body": ["b"]}, [_iteration_probe()]))
        assert len(_collected(final)) == 2
        assert [event for event, _ in recorder.entries if "loop_max_iterations_hit" in event] == []

    def test_max_iterations_hit_logs_warning_then_exits(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """② safety valve: the while condition still holds, so only max_iterations stops it."""
        recorder = _LogRecorder()
        monkeypatch.setattr("app.workflow.nodes.loop_node.logger", recorder)
        final = _run(
            _defn(
                {
                    "while": {"op": "eq", "left": {"ref": ["nodes", "b", "outputs", "status"]}, "right": "RUNNING"},
                    "body": ["b"],
                    "max_iterations": 2,
                },
                [_counter()],
            )
        )
        assert [entry["outputs"]["b"]["count"] for entry in _collected(final)] == [0, 1]
        hits = [kwargs for event, kwargs in recorder.entries if event == "warning:loop_max_iterations_hit"]
        assert len(hits) == 1
        assert hits[0]["node"] == "loop1"
        assert hits[0]["max_iterations"] == 2

    def test_raise_on_max_raises_loop_limit_exceeded(self) -> None:
        defn = _defn(
            {
                "while": {"op": "eq", "left": {"ref": ["nodes", "b", "outputs", "status"]}, "right": "RUNNING"},
                "body": ["b"],
                "max_iterations": 2,
                "raise_on_max": True,
            },
            [_counter()],
        )
        with pytest.raises(LoopLimitExceededError, match="loop1"):
            _run(defn)

    def test_exit_when_on_body_outputs_exits_before_exhaustion(self) -> None:
        """③ business exit: evaluated after each round, referencing body outputs (§5.3)."""
        final = _run(
            _defn(
                {
                    "items": [5, 4, 0, 3, 2],
                    "body": ["b"],
                    "exit_when": {
                        "op": "le",
                        "left": {"ref": ["nodes", "b", "outputs", "remaining"]},
                        "right": 0,
                    },
                },
                [_echo("b", {"remaining": {"ref": ["sys", "iteration_item"]}})],
            )
        )
        assert [entry["outputs"]["b"]["remaining"] for entry in _collected(final)] == [5, 4, 0]


# ---------------------------------------------------------------------------
# while mode (do-while, §5.3 ③ / V-09)
# ---------------------------------------------------------------------------


class TestWhileMode:
    @staticmethod
    def _while_defn(right: Any, **extra: Any) -> WorkflowDefinition:
        return _defn(
            {
                "while": {"op": "eq", "left": {"ref": ["nodes", "b", "outputs", "status"]}, "right": right},
                "body": ["b"],
                "max_iterations": 10,
                **extra,
            },
            [_counter()],
        )

    def test_first_round_runs_even_when_the_condition_is_already_false(self) -> None:
        """V-09 do-while: the condition is evaluated only after the first body round."""
        final = _run(self._while_defn("NEVER"))
        assert [entry["iteration_index"] for entry in _collected(final)] == [0]

    def test_condition_negation_exits_the_cycle(self) -> None:
        # count 0 -> RUNNING, 1 -> RUNNING, 2 -> DONE: three rounds then exit
        final = _run(self._while_defn("RUNNING"))
        assert [entry["outputs"]["b"]["count"] for entry in _collected(final)] == [0, 1, 2]

    def test_check_before_first_allows_a_zero_round_exit(self) -> None:
        """V-09 opt-in: the condition is evaluated before the body, so zero rounds is legal."""
        defn = _defn(
            {
                "while": {"op": "eq", "left": {"ref": ["input", "keep_going"]}, "right": True},
                "body": ["b"],
                "max_iterations": 5,
                "check_before_first": True,
            },
            [_counter()],
            inputs=[FieldDef(key="keep_going", type=FieldType.bool, required=False, default=False)],
        )
        final = _run(defn)
        assert _collected(final) == []
        assert final["nodes__b__outputs"] == {}


# ---------------------------------------------------------------------------
# nesting and recursion_limit (§5.4 / §4.9)
# ---------------------------------------------------------------------------


class TestNestedLoop:
    def test_inner_loop_is_rejected_inside_the_outer_body(self) -> None:
        defn = make_definition(
            entry_point="seed",
            nodes=[
                _echo("seed", {"data": "seeded"}),
                _loop({"items": ["o0", "o1"], "body": ["inner", "after"]}, key="loop1"),
                _loop({"items": ["i0", "i1"], "body": ["inner_b"]}, key="inner"),
                _iteration_probe("inner_b"),
                _echo("after", {"done": "yes"}),
            ],
            edges=[
                Edge(source="seed", target="loop1"),
                Edge(source="inner", target="after"),
                Edge(source="loop1", target="END"),
            ],
        )
        with pytest.raises(WorkflowValidationError, match="LOOP_NESTING_FORBIDDEN"):
            _run(defn)


class TestRecursionLimit:
    def test_loop_term_uses_max_iterations_and_body_size(self) -> None:
        defn = _defn(
            {"items": [1, 2, 3], "body": ["b0", "b1"], "max_iterations": 7},
            [_iteration_probe("b0"), _echo("b1", {"x": "y"})],
            body_edges=[Edge(source="b0", target="b1")],
        )
        # §4.9: seed + initial cursor + seven (body2 + return cursor) + termination
        assert GraphBuilder().recursion_limit(defn) == 1 + 1 + 7 * 3 + 1

    def test_definition_without_loops_counts_one_node_and_termination(self) -> None:
        defn = make_definition(nodes=[_echo("a", {"v": "1"})], edges=[Edge(source="a", target="END")])
        assert GraphBuilder().recursion_limit(defn) == 2


# ---------------------------------------------------------------------------
# cursor channel wiring and compile-time scope guards (V-08 / V-16)
# ---------------------------------------------------------------------------


class TestCursorChannel:
    def test_state_model_declares_the_channel_the_cursor_writes(self) -> None:
        """Drift gate: ``create_state`` and ``LoopNode.cursor_channel`` must agree."""
        defn = _defn({"items": [1], "body": ["b"]}, [_iteration_probe()])
        node = create_node(_loop({"items": [1], "body": ["b"]}))
        assert isinstance(node, LoopNode)
        assert node.cursor_channel == cursor_channel_for("loop1") == "loop__loop1__cursor"
        assert node.cursor_channel in create_state(defn).model_fields
        assert build_initial_state(defn, {}, secrets_env={})[node.cursor_channel] == {}


class TestCompileGuards:
    """V-16 requires an explicit conditional DAG and rejects invalid scope crossings."""

    @staticmethod
    def _build(defn: WorkflowDefinition) -> None:
        GraphBuilder().build_graph(defn)

    def test_body_member_must_be_a_declared_node(self) -> None:
        defn = _defn({"items": [1], "body": ["ghost"]}, [_iteration_probe()])
        with pytest.raises(WorkflowValidationError, match="ghost"):
            self._build(defn)

    def test_back_edge_into_the_loop_itself_is_rejected(self) -> None:
        defn = _defn(
            {"items": [1], "body": ["b"]},
            [_iteration_probe()],
            body_edges=[Edge(source="b", target="loop1")],
        )
        with pytest.raises(WorkflowValidationError, match="LOOP_EDGE_BACK_TO_LOOP"):
            self._build(defn)

    def test_body_edge_order_overrides_member_declaration_order(self) -> None:
        defn = _defn(
            {"items": [1], "body": ["b0", "b1"]},
            [_iteration_probe("b0"), _echo("b1", {"x": "y"})],
            body_edges=[Edge(source="b1", target="b0")],
        )
        final = _run(defn)
        assert final["nodes__b0__outputs"]["index"] == 0
        assert final["nodes__b1__outputs"] == {"x": "y"}

    def test_edge_out_of_the_body_is_rejected(self) -> None:
        defn = _defn(
            {"items": [1], "body": ["b"]},
            [_iteration_probe()],
            body_edges=[Edge(source="b", target="tail")],
            tail=_echo("tail", {"x": "y"}),
        )
        with pytest.raises(WorkflowValidationError, match="LOOP_BODY_INVALID"):
            self._build(defn)

    def test_body_member_cannot_be_entered_from_outside(self) -> None:
        defn = _defn(
            {"items": [1], "body": ["b"]},
            [_iteration_probe()],
            body_edges=[Edge(source="seed", target="b")],
        )
        with pytest.raises(WorkflowValidationError, match="LOOP_BODY_INVALID"):
            self._build(defn)

    def test_loop_must_have_a_single_downstream(self) -> None:
        defn = _defn(
            {"items": [1], "body": ["b"]},
            [_iteration_probe()],
            tail=_echo("tail", {"x": "y"}),
        )
        defn.edges.append(Edge(source="loop1", target="END"))
        with pytest.raises(WorkflowValidationError, match="LOOP_BODY_FANOUT"):
            self._build(defn)

    def test_conditional_out_edge_of_a_loop_is_rejected(self) -> None:
        defn = _defn(
            {"items": [1], "body": ["b"]},
            [_iteration_probe()],
            tail=_echo("tail", {"x": "y"}),
        )
        defn.edges = [
            Edge(source="seed", target="loop1"),
            Edge(
                source="loop1",
                target="tail",
                condition=ConditionTree(op=ConditionOp.truthy, left={"ref": ["input", "x"]}),
            ),
        ]
        with pytest.raises(WorkflowValidationError, match="LOOP_BODY_FANOUT"):
            self._build(defn)

    def test_a_node_cannot_sit_in_two_bodies(self) -> None:
        defn = make_definition(
            entry_point="seed",
            nodes=[
                _echo("seed", {"data": "seeded"}),
                _loop({"items": [1], "body": ["b"]}, key="loop1"),
                _loop({"items": [1], "body": ["b"]}, key="loop2"),
                _iteration_probe(),
            ],
            edges=[
                Edge(source="seed", target="loop1"),
                Edge(source="loop1", target="loop2"),
                Edge(source="loop2", target="END"),
            ],
        )
        with pytest.raises(WorkflowValidationError, match="LOOP_NESTED_CROSS"):
            self._build(defn)


class TestCursorContract:
    """Guards the §4.8 LoopNode contract paths that no happy-path run reaches."""

    @staticmethod
    def _node(config: dict[str, Any] | None = None) -> LoopNode:
        node = create_node(_loop(config if config is not None else {"items": [1], "body": ["b"]}))
        assert isinstance(node, LoopNode)
        return node

    def test_max_iterations_feeds_the_recursion_limit_term(self) -> None:
        assert self._node({"items": [1], "body": ["b"], "max_iterations": 7}).max_iterations == 7

    def test_execute_has_no_path_because_the_cursor_is_the_unit(self) -> None:
        with pytest.raises(WorkflowValidationError, match="no execute path"):
            self._node().execute(VarPool({}))

    def test_router_passes_through_the_route_the_cursor_wrote(self) -> None:
        router = self._node().build_router()
        assert router({"loop__loop1__cursor": {"route": ROUTE_CONTINUE}}) == ROUTE_CONTINUE
        assert router({"loop__loop1__cursor": {"route": ROUTE_EXIT}}) == ROUTE_EXIT

    def test_router_rejects_a_cursor_channel_without_a_decision(self) -> None:
        router = self._node().build_router()
        with pytest.raises(ContractMismatchError, match="no route decision"):
            router({"loop__loop1__cursor": {}})


def conditional_loop_definition(*, parallel: bool = False) -> WorkflowDefinition:
    """Load the deliberately reordered, tracked conditional body regression."""
    definition = load_dsl_from_yaml(Path(__file__).parents[2] / "fixtures/workflow/fix01/conditional_loop.yaml")
    definition.nodes[0].config["parallel"] = parallel
    return definition


@pytest.mark.parametrize("parallel", [False, True])
def test_alternating_body_paths_do_not_leak_previous_outputs(parallel: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    """Selection must reset current refs and collect only actual completed members."""
    definition = conditional_loop_definition(parallel=parallel)
    execute = PythonNode.execute
    calls: Counter[str] = Counter()

    def checked(node: PythonNode, pool: VarPool) -> dict[str, Any]:
        calls[node.key] += 1
        if node.key == "choose":
            assert not pool.has(("nodes", "left", "outputs", "value"))
            assert not pool.has(("nodes", "right", "outputs", "value"))
            assert not pool.has(("nodes", "finish", "meta", "finished_at"))
        if node.key == "right":
            assert not pool.has(("nodes", "left", "outputs", "value"))
        return execute(node, pool)

    monkeypatch.setattr(PythonNode, "execute", checked)
    final = _run(definition)
    collected = _collected(final, "batch")
    assert [item["iteration_index"] for item in collected] == [0, 1]
    assert set(collected[0]["outputs"]) == {"choose", "left", "finish"}
    assert set(collected[1]["outputs"]) == {"choose", "right", "finish"}
    assert calls == {"choose": 2, "left": 1, "right": 1, "finish": 2}
    assert "iteration_index" not in final["sys"]
    assert "iteration_item" not in final["sys"]


def test_independent_serial_loops_keep_separate_cursors(monkeypatch: pytest.MonkeyPatch) -> None:
    """Concurrent cursors must not write global sys or leak items between loops."""
    barrier = threading.Barrier(2, timeout=5)
    original = ProbeNode.execute

    def checked(node: ProbeNode, pool: VarPool) -> dict[str, Any]:
        if node.key in {"a", "b"}:
            barrier.wait()
        if node.key == "tail":
            assert not pool.has(("sys", "iteration_index"))
            assert not pool.has(("sys", "iteration_item"))
        return original(node, pool)

    monkeypatch.setattr(ProbeNode, "execute", checked)
    definition = make_definition(
        entry_point="seed",
        nodes=[
            _echo("seed", {}),
            _loop({"body": ["a"], "items": ["a0", "a1"]}, "la"),
            _loop({"body": ["b"], "items": ["b0", "b1"]}, "lb"),
            _iteration_probe("a"),
            _iteration_probe("b"),
            _echo("tail", {}),
        ],
        edges=[
            Edge(source="seed", target="la"),
            Edge(source="seed", target="lb"),
            Edge(source="la", target="tail"),
            Edge(source="lb", target="tail"),
        ],
    )
    final = _run(definition)
    for key, body in [("la", "a"), ("lb", "b")]:
        assert [entry["outputs"][body] for entry in _collected(final, key)] == [
            {"index": 0, "item": f"{body}0"},
            {"index": 1, "item": f"{body}1"},
        ]


@pytest.mark.parametrize("precheck", [False, True])
def test_loop_business_conditions_run_once_at_the_correct_boundary(
    precheck: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Boundary conditions see external-only precheck or current terminal/cursor once."""
    definition = conditional_loop_definition()
    config = definition.nodes[0].config
    config["items"] = [{"nested": []}] * 4
    config["max_iterations"] = 5
    config["check_before_first"] = precheck
    config["exit_when"] = (
        {"op": "truthy", "left": True}
        if precheck
        else {"op": "truthy", "left": {"ref": ["nodes", "finish", "outputs", "done"]}}
    )
    seen: list[int | None] = []
    original = evaluate_condition

    def checked(condition: ConditionTree, pool: VarPool) -> bool:
        index = pool.get_or(("sys", "iteration_index"))
        seen.append(index)
        if precheck:
            assert not pool.has(("nodes", "finish", "outputs", "done"))
            assert not pool.has(("sys", "iteration_item"))
        else:
            assert pool.get(("nodes", "finish", "outputs", "done")) is (index == 1)
        return original(condition, pool)

    monkeypatch.setattr("app.workflow.nodes.loop_node.evaluate_condition", checked)
    final = _run(definition)
    assert seen == ([None] if precheck else [0, 1])
    assert len(_collected(final, "batch")) == (0 if precheck else 2)


@pytest.mark.parametrize("parallel", [False, True])
def test_empty_loop_calls_its_successor_once(parallel: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    """Empty dispatch/preflight must still publish outputs and follow completion edges."""
    original = ProbeNode.execute
    calls: Counter[str] = Counter()

    def checked(node: ProbeNode, pool: VarPool) -> dict[str, Any]:
        calls[node.key] += 1
        return original(node, pool)

    monkeypatch.setattr(ProbeNode, "execute", checked)
    final = _run(
        _defn(
            {"items": [], "body": ["b"], "parallel": parallel},
            [_iteration_probe()],
            tail=_echo("tail", {"seen": {"ref": ["nodes", "loop1", "outputs", "collected"]}}),
        )
    )
    assert _collected(final) == []
    assert final["nodes__tail__outputs"] == {"seen": []}
    assert calls == {"seed": 1, "tail": 1}


@pytest.mark.parametrize("parallel", [False, True])
def test_successful_empty_body_output_is_collected(parallel: bool) -> None:
    """Executed {} is a completed node, while an unselected node is absent."""
    final = _run(_defn({"items": [1, 2], "body": ["b"], "parallel": parallel}, [_echo("b", {})]))
    assert _collected(final) == [
        {"iteration_index": 0, "outputs": {"b": {}}},
        {"iteration_index": 1, "outputs": {"b": {}}},
    ]


def test_failed_round_does_not_append_success_and_cleanup_is_checkpointed(monkeypatch: pytest.MonkeyPatch) -> None:
    """A second-round failure must retain only the completed first round."""
    definition = conditional_loop_definition()
    execute = PythonNode.execute

    def checked(node: PythonNode, pool: VarPool) -> dict[str, Any]:
        if node.key == "right":
            raise ValueError("body_failed")
        return execute(node, pool)

    monkeypatch.setattr(PythonNode, "execute", checked)
    graph = GraphBuilder().build_graph(definition).compiled_graph
    graph.checkpointer = MemorySaver()
    config: RunnableConfig = {"configurable": {"thread_id": "task9-failed-round"}, "recursion_limit": 10}
    with pytest.raises(ValueError, match="body_failed"):
        graph.invoke(build_initial_state(definition, {}, secrets_env={}), config)
    saved = graph.get_state(config).values
    assert [entry["iteration_index"] for entry in _collected(saved, "batch")] == [0]
    assert saved["nodes__left__outputs"] == {}
    assert saved["nodes__left__meta"] == {}
    assert saved["nodes__finish__outputs"] == {}
    assert saved["nodes__choose__outputs"] == {"use_left": False}


def test_while_view_has_no_item_from_bootstrap_or_previous_loop(monkeypatch: pytest.MonkeyPatch) -> None:
    """While cursors must not retain a foreign iteration_item in their local sys."""
    original = ProbeNode.execute

    def checked(node: ProbeNode, pool: VarPool) -> dict[str, Any]:
        if node.key == "b":
            assert not pool.has(("sys", "iteration_item"))
        return original(node, pool)

    monkeypatch.setattr(ProbeNode, "execute", checked)
    definition = _defn(
        {"while": {"op": "truthy", "left": False}, "max_iterations": 2, "body": ["b"]},
        [_echo("b", {"index": {"ref": ["sys", "iteration_index"]}})],
    )
    initial = build_initial_state(definition, {}, secrets_env={})
    initial["sys"]["iteration_item"] = "foreign"
    final = GraphBuilder().build_graph(definition).compiled_graph.invoke(initial, {"recursion_limit": 7})
    assert _collected(final) == [{"iteration_index": 0, "outputs": {"b": {"index": 0}}}]


@pytest.mark.parametrize("rounds,steps,limit", [(0, 3, 8), (1, 7, 8), (2, 11, 12), (5, 23, 24)])
def test_actual_serial_conditional_budget(rounds: int, steps: int, limit: int) -> None:
    """Actual parent cursor/body/successor nodes satisfy the strict S < L fencepost."""
    definition = conditional_loop_definition()
    definition.nodes[0].config.update(items=[{"nested": []}] * rounds, max_iterations=max(1, rounds))
    definition.nodes.append(_echo("tail", {}))
    next(edge for edge in definition.edges if edge.source == "batch").target = "tail"
    definition.edges.append(Edge(source="tail", target="result"))
    builder = GraphBuilder()
    graph = builder.build_graph(definition).compiled_graph
    assert builder.recursion_limit(definition) == limit
    initial = build_initial_state(definition, {}, secrets_env={})
    chunks = list(graph.stream(initial, {"recursion_limit": limit}, stream_mode="debug"))
    assert max(chunk["step"] for chunk in chunks if chunk["type"] == "task") == steps
    with pytest.raises(GraphRecursionError):
        graph.invoke(initial, {"recursion_limit": steps})


@pytest.mark.parametrize("concurrent,steps,limit", [(False, 24, 25), (True, 17, 28)])
def test_actual_two_conditional_loops_budget(concurrent: bool, steps: int, limit: int) -> None:
    """Both independent serial regions contribute their own finite longest-path budget."""
    first = conditional_loop_definition()
    second = conditional_loop_definition()
    for current in (first, second):
        current.nodes = [node for node in current.nodes if node.type != "output"]
        current.edges = [edge for edge in current.edges if edge.source != "result" and edge.target != "result"]
    mapping = {node.key: f"second_{node.key}" for node in second.nodes}
    for node in second.nodes:
        node.key = mapping[node.key]
        node.inputs = rewrite_ref_paths(node.inputs, mapping)
        if node.type == "loop":
            node.config["body"] = [mapping[key] for key in node.config["body"]]
            node.config.update(items=[{"nested": []}] * 3, max_iterations=3)
    for edge in second.edges:
        edge.source, edge.target = mapping[edge.source], mapping.get(edge.target, edge.target)
        if edge.condition:
            edge.condition.left = rewrite_ref_paths(edge.condition.left, mapping)
    first.nodes.extend(second.nodes)
    first.edges.extend(second.edges)
    first.nodes.append(_echo("tail", {}))
    if concurrent:
        first.nodes.append(_echo("start", {}))
        first.entry_point = "start"
        first.edges.extend(
            [
                Edge(source="start", target="batch"),
                Edge(source="start", target="second_batch"),
                Edge(source="batch", target="tail"),
                Edge(source="second_batch", target="tail"),
            ]
        )
    else:
        first.edges.extend([Edge(source="batch", target="second_batch"), Edge(source="second_batch", target="tail")])
    first.outputs = [FieldDef(key="first", type=FieldType.list), FieldDef(key="second", type=FieldType.list)]
    first.nodes.append(
        Node(
            key="result",
            type="output",
            inputs={
                "first": {"ref": ["nodes", "batch", "outputs", "collected"]},
                "second": {"ref": ["nodes", "second_batch", "outputs", "collected"]},
            },
            outputs=first.outputs,
        )
    )
    first.edges.append(Edge(source="tail", target="result"))
    builder = GraphBuilder()
    graph = builder.build_graph(first).compiled_graph
    assert builder.recursion_limit(first) == limit
    chunks = list(
        graph.stream(build_initial_state(first, {}, secrets_env={}), {"recursion_limit": limit}, stream_mode="debug")
    )
    assert max(chunk["step"] for chunk in chunks if chunk["type"] == "task") == steps
