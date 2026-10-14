"""Unit tests for the v2 GraphBuilder (spec-p2 TC-P2-03, CONTRACT §4.9).

Covers the channel-shape switch: nodes read/write through VarPool-backed
``nodes__{key}__outputs`` channels (no ``{node}_result`` slots, no
``dual_write``/``state_keys``), ConditionTree routers via ``evaluate_condition``,
native fan-out on multiple unconditional out-edges, the frozen recursion_limit
formula and the ``build_initial_state`` bootstrap. Zero network / LLM / external
services; the probe node type is a local registration.
"""

from __future__ import annotations

import time
from typing import Any, Mapping, override

import pytest
from langchain_core.runnables import Runnable
from langgraph.errors import GraphRecursionError

import app.workflow.graph_builder as graph_builder
from app.workflow.conditions import evaluate_condition
from app.workflow.dsl import (
    ConditionTree,
    Edge,
    FieldDef,
    FieldType,
    FeaturesConfig,
    Node,
    SecretRef,
    StateVar,
    WorkflowDefinition,
)
from app.workflow.graph_builder import GraphBuilder, _output_projection, build_initial_state
from app.workflow.models import (
    ConditionNotMatchedError,
    ConfigError,
    ExecutionLog,
    WorkflowValidationError,
)
from app.workflow.nodes.base import BaseNode
from app.workflow.nodes.factory import register_node_type
from app.workflow.value_resolver import resolve_value
from app.workflow.var_pool import VarPool

pytestmark = pytest.mark.unit


class ProbeNode(BaseNode):
    """Test double: resolves its inputs through the pool and emits them verbatim."""

    def __init__(
        self,
        key: str,
        config: dict[str, Any],
        inputs: dict[str, Any] | None = None,
        outputs: list[FieldDef] | None = None,
        deps: Any = None,
    ) -> None:
        """Store the inputs to resolve at execute time."""
        super().__init__(key, "probe", config, outputs, deps)
        self._resolved_inputs = inputs or {}

    @override
    def validate_config(self) -> None:
        if not isinstance(self.config, dict):
            msg = f"probe node {self.key!r}: config must be a dict"
            raise WorkflowValidationError(msg)

    @override
    def execute(self, pool: VarPool) -> dict[str, Any]:
        started = time.perf_counter()
        resolved = {name: resolve_value(value, pool) for name, value in self._resolved_inputs.items()}
        self.log_execution(
            ExecutionLog(
                node_name=self.key,
                node_type="probe",
                input_data={"keys": sorted(self._resolved_inputs)},
                output_data={"keys": sorted(resolved)},
                execution_time_ms=(time.perf_counter() - started) * 1000,
            )
        )
        return resolved


register_node_type("probe", ProbeNode)


def make_node(key: str, inputs: dict[str, Any] | None = None, outputs: list[FieldDef] | None = None) -> Node:
    """One probe node declaration; the outputs contract mirrors the input keys."""
    resolved_inputs = inputs if inputs is not None else {"value": f"from_{key}"}
    return Node(
        key=key,
        type="probe",
        inputs=resolved_inputs,
        outputs=outputs
        if outputs is not None
        else [FieldDef(key=name, type=FieldType.str) for name in resolved_inputs],
    )


def make_definition(
    *,
    workflow_id: str = "wf_test",
    entry_point: str = "a",
    nodes: list[Node] | None = None,
    edges: list[Edge] | None = None,
    inputs: list[FieldDef] | None = None,
    outputs: list[FieldDef] | None = None,
    secrets: dict[str, SecretRef] | None = None,
    state: dict[str, StateVar] | None = None,
    max_cycles: int = 25,
    features: FeaturesConfig | None = None,
    result_bindings: dict[str, dict[str, Any]] | None = None,
) -> WorkflowDefinition:
    """Build a minimal v2 WorkflowDefinition."""
    declared_nodes = list(nodes) if nodes is not None else [make_node("a")]
    declared_edges = list(edges) if edges is not None else [Edge(source="a", target="END")]
    fields = outputs or []
    for index, (exit_key, bindings) in enumerate((result_bindings or {}).items()):
        result_key = f"formal_result_{index}"
        declared_nodes.append(
            Node(
                key=result_key,
                type="output",
                inputs=bindings,
                outputs=[field.model_copy(deep=True) for field in fields if field.key in bindings],
            )
        )
        exit_edges = [edge for edge in declared_edges if edge.source == exit_key]
        if any(edge.target == "END" for edge in exit_edges):
            declared_edges = [
                edge.model_copy(update={"target": result_key})
                if edge.source == exit_key and edge.target == "END"
                else edge
                for edge in declared_edges
            ]
        elif not exit_edges:
            declared_edges.append(Edge(source=exit_key, target=result_key))
        else:
            raise ValueError("fixture result binding needs an explicit or implicit successful exit")
        declared_edges.append(Edge(source=result_key, target="END"))
    return WorkflowDefinition(
        workflow_id=workflow_id,
        entry_point=entry_point,
        nodes=declared_nodes,
        edges=declared_edges,
        inputs=inputs if inputs is not None else [],
        outputs=outputs if outputs is not None else [],
        secrets=secrets if secrets is not None else {},
        state=state if state is not None else {},
        max_cycles=max_cycles,
        features=features if features is not None else FeaturesConfig(),
    )


def compile_and_run(
    defn: WorkflowDefinition,
    payload: dict[str, Any] | None = None,
    *,
    default_edges: dict[str, str] | None = None,
    **builder_kwargs: Any,
) -> dict[str, Any]:
    """Compile with default secrets and invoke through build_initial_state."""
    result = GraphBuilder(**builder_kwargs).build_graph(defn, default_edges=default_edges)
    initial = build_initial_state(defn, payload or {}, secrets_env={})
    return result.compiled_graph.invoke(initial)


# ---------------------------------------------------------------------------
# TC-P2-03: channel shape — VarPool read/write, v1 slot families gone
# ---------------------------------------------------------------------------


class TestChannelShape:
    def test_linear_workflow_reads_and_writes_through_var_pool(self) -> None:
        """A emits, b reads a's output via {ref: ...} — the only cross-node path."""
        defn = make_definition(
            nodes=[
                make_node("a", inputs={"value": "from_a"}),
                make_node("b", inputs={"value": {"ref": ["nodes", "a", "outputs", "value"]}}),
            ],
            edges=[Edge(source="a", target="b"), Edge(source="b", target="END")],
        )
        final = compile_and_run(defn)
        assert final["nodes__a__outputs"] == {"value": "from_a"}
        assert final["nodes__b__outputs"] == {"value": "from_a"}
        assert final["nodes__a__meta"]["finished_at"]
        assert final["nodes__b__meta"]["finished_at"]

    def test_state_model_has_no_v1_slot_families(self) -> None:
        """{node}_result, dual_write, state_keys and history/messages channels are gone."""
        from app.workflow.state import create_state

        model = create_state(make_definition(nodes=[make_node("a"), make_node("b")]))
        fields = set(model.model_fields)
        assert fields == {
            "sys",
            "input",
            "config",
            "secrets",
            "output",
            "nodes__a__outputs",
            "nodes__a__meta",
            "nodes__b__outputs",
            "nodes__b__meta",
        }

    def test_state_var_channels_come_from_declaration(self) -> None:
        from app.workflow.state import create_state

        model = create_state(
            make_definition(
                nodes=[make_node("a")],
                state={"counter": StateVar(type=FieldType.int, default=0, reducer="last")},
            )
        )
        assert "state__counter" in model.model_fields

    def test_unexecuted_branch_channel_stays_empty(self) -> None:
        defn = make_definition(
            nodes=[make_node("a"), make_node("skipped")],
            edges=[Edge(source="a", target="END")],
        )
        final = compile_and_run(defn)
        assert final["nodes__skipped__outputs"] == {}
        assert final["nodes__skipped__meta"] == {}


# ---------------------------------------------------------------------------
# Fan-out: multiple unconditional out-edges run concurrently
# ---------------------------------------------------------------------------


class TestFanOut:
    def test_multiple_unconditional_edges_execute_both_targets(self) -> None:
        """A -> b + a -> c is native fan-out: both branches run and write own channels."""
        defn = make_definition(
            nodes=[make_node("a"), make_node("b"), make_node("c")],
            edges=[
                Edge(source="a", target="b"),
                Edge(source="a", target="c"),
                Edge(source="b", target="END"),
                Edge(source="c", target="END"),
            ],
        )
        final = compile_and_run(defn)
        assert final["nodes__b__outputs"] == {"value": "from_b"}
        assert final["nodes__c__outputs"] == {"value": "from_c"}

    def test_join_node_reads_both_branches_after_fan_out(self) -> None:
        """After both branches finish, a join node sees both outputs."""
        defn = make_definition(
            nodes=[
                make_node("a"),
                make_node("b"),
                make_node("c"),
                make_node(
                    "join",
                    inputs={
                        "left": {"ref": ["nodes", "b", "outputs", "value"]},
                        "right": {"ref": ["nodes", "c", "outputs", "value"]},
                    },
                    outputs=[
                        FieldDef(key="left", type=FieldType.str),
                        FieldDef(key="right", type=FieldType.str),
                    ],
                ),
            ],
            edges=[
                Edge(source="a", target="b"),
                Edge(source="a", target="c"),
                Edge(source="b", target="join"),
                Edge(source="c", target="join"),
                Edge(source="join", target="END"),
            ],
        )
        final = compile_and_run(defn)
        assert final["nodes__join__outputs"] == {"left": "from_b", "right": "from_c"}


# ---------------------------------------------------------------------------
# ConditionTree routers (C3 no-match policy)
# ---------------------------------------------------------------------------


def make_branch_definition(status: str) -> WorkflowDefinition:
    """Check -> ok/fail with ConditionTree edges on the check node's output."""
    return make_definition(
        entry_point="check",
        nodes=[
            make_node("check", inputs={"status": status}),
            make_node("ok_node"),
            make_node("fail_node"),
        ],
        edges=[
            Edge(
                source="check",
                target="ok_node",
                condition=ConditionTree(
                    op="eq",
                    left={"ref": ["nodes", "check", "outputs", "status"]},
                    right="ok",
                ),
            ),
            Edge(
                source="check",
                target="fail_node",
                condition=ConditionTree(
                    op="eq",
                    left={"ref": ["nodes", "check", "outputs", "status"]},
                    right="fail",
                ),
            ),
        ],
    )


class TestConditionRouter:
    def test_condition_tree_routes_to_matching_branch(self) -> None:
        final = compile_and_run(make_branch_definition("ok"))
        assert final["nodes__ok_node__outputs"] == {"value": "from_ok_node"}
        assert final["nodes__fail_node__outputs"] == {}

    def test_first_matching_edge_wins_in_declaration_order(self) -> None:
        defn = make_definition(
            entry_point="check",
            nodes=[make_node("check", inputs={"status": "ok"}), make_node("first"), make_node("second")],
            edges=[
                Edge(source="check", target="first", condition=ConditionTree(op="truthy", left=1)),
                Edge(source="check", target="second", condition=ConditionTree(op="truthy", left=1)),
            ],
        )
        final = compile_and_run(defn)
        assert final["nodes__first__outputs"] == {"value": "from_first"}
        assert final["nodes__second__outputs"] == {}

    def test_missing_ref_in_condition_propagates(self) -> None:
        """A condition operand that misses raises MissingRefError, never silent False."""
        from app.workflow.models import MissingRefError

        defn = make_definition(
            entry_point="check",
            nodes=[make_node("check"), make_node("branch")],
            edges=[
                Edge(
                    source="check",
                    target="branch",
                    condition=ConditionTree(
                        op="eq",
                        left={"ref": ["nodes", "check", "outputs", "absent"]},
                        right="x",
                    ),
                ),
                Edge(source="branch", target="END"),
            ],
        )
        with pytest.raises(MissingRefError):
            compile_and_run(defn)

    def test_no_match_raises_condition_not_matched(self) -> None:
        defn = make_branch_definition("unknown")
        with pytest.raises(ConditionNotMatchedError, match="check"):
            compile_and_run(defn)

    def test_no_match_default_policy_routes_to_default_edge(self) -> None:
        defn = make_branch_definition("unknown")
        final = compile_and_run(
            defn,
            no_match_policy="default",
            default_edges={"check": "fail_node"},
        )
        assert final["nodes__fail_node__outputs"] == {"value": "from_fail_node"}
        assert final["nodes__ok_node__outputs"] == {}

    def test_default_policy_without_default_edge_fails_at_build(self) -> None:
        defn = make_branch_definition("unknown")
        with pytest.raises(ValueError, match="default_edges"):
            GraphBuilder(no_match_policy="default").build_graph(defn)

    def test_default_policy_with_dangling_default_target_fails_at_build(self) -> None:
        defn = make_branch_definition("unknown")
        with pytest.raises(ValueError, match="ghost"):
            GraphBuilder(no_match_policy="default").build_graph(defn, default_edges={"check": "ghost"})

    def test_mixed_conditional_and_normal_edges_rejected(self) -> None:
        defn = make_definition(
            nodes=[make_node("a"), make_node("b")],
            edges=[
                Edge(source="a", target="b"),
                Edge(source="a", target="b", condition=ConditionTree(op="truthy", left=1)),
            ],
        )
        with pytest.raises(ValueError, match="'a'"):
            GraphBuilder().build_graph(defn)


# ---------------------------------------------------------------------------
# Structural validation (C5 deep defense)
# ---------------------------------------------------------------------------


class TestStructuralValidation:
    def test_entry_point_not_in_nodes_fails(self) -> None:
        defn = make_definition(entry_point="ghost")
        with pytest.raises(ValueError, match="ghost"):
            GraphBuilder().build_graph(defn)

    @pytest.mark.parametrize(
        "edge",
        [Edge(source="ghost", target="a"), Edge(source="a", target="ghost")],
        ids=["dangling_source", "dangling_target"],
    )
    def test_dangling_edge_endpoint_fails(self, edge: Edge) -> None:
        defn = make_definition(edges=[edge])
        with pytest.raises(ValueError, match="ghost"):
            GraphBuilder().build_graph(defn)

    def test_end_literal_target_is_legal(self) -> None:
        GraphBuilder().build_graph(make_definition(edges=[Edge(source="a", target="END")]))

    def test_unknown_node_type_fails_loudly(self) -> None:
        defn = make_definition(nodes=[Node(key="a", type="no_such_type")])
        with pytest.raises(WorkflowValidationError, match="NODE_TYPE_UNKNOWN"):
            GraphBuilder().build_graph(defn)


# ---------------------------------------------------------------------------
# BuildResult shape and http SSRF threading
# ---------------------------------------------------------------------------


class TestBuildResult:
    def test_result_carries_compiled_graph_nodes_map_and_loop_cursors(self) -> None:
        from langgraph.pregel import Pregel

        defn = make_definition(nodes=[make_node("a"), make_node("b")])
        result = GraphBuilder().build_graph(defn)
        assert isinstance(result.compiled_graph, Pregel)
        assert set(result.nodes_map) == {"a", "b"}
        assert all(isinstance(node, ProbeNode) for node in result.nodes_map.values())
        assert all(isinstance(node.build_runnable(), Runnable) for node in result.nodes_map.values())
        assert result.loop_cursors == {}

    def test_http_node_receives_workflow_ssrf_switch(self) -> None:
        from app.workflow.nodes.http_node import HTTPNode

        defn = make_definition(
            entry_point="fetch",
            edges=[Edge(source="fetch", target="END")],
            nodes=[
                Node(key="fetch", type="http", inputs={"url": "https://api.example.com/v1"}),
            ],
            features=FeaturesConfig(allow_private_networks=False),
        )
        result = GraphBuilder().build_graph(defn)
        fetch = result.nodes_map["fetch"]
        assert isinstance(fetch, HTTPNode)
        assert fetch._allow_private_networks is False  # noqa: SLF001 — asserting the threaded switch

    def test_http_node_ssrf_switch_defaults_to_permissive(self) -> None:
        from app.workflow.nodes.http_node import HTTPNode

        defn = make_definition(
            entry_point="fetch",
            edges=[Edge(source="fetch", target="END")],
            nodes=[Node(key="fetch", type="http", inputs={"url": "https://api.example.com/v1"})],
        )
        result = GraphBuilder().build_graph(defn)
        fetch = result.nodes_map["fetch"]
        assert isinstance(fetch, HTTPNode)
        assert fetch._allow_private_networks is True  # noqa: SLF001


# ---------------------------------------------------------------------------
# recursion_limit (frozen formula, dispatch-cycle extension)
# ---------------------------------------------------------------------------


class TestRecursionLimit:
    def test_acyclic_workflow_counts_nodes_and_termination(self) -> None:
        defn = make_definition(
            nodes=[make_node("a"), make_node("b")],
            edges=[Edge(source="a", target="b"), Edge(source="b", target="END")],
        )
        assert GraphBuilder().recursion_limit(defn) == 3

    def test_dispatch_cycle_counts_whole_round_and_successor(self) -> None:
        """Two cycle members times 25, one successor, one termination fencepost."""
        defn = make_definition(
            nodes=[make_node("a"), make_node("b"), make_node("exit")],
            edges=[
                Edge(source="a", target="b", condition=ConditionTree(op="truthy", left=1)),
                Edge(source="b", target="a"),
                Edge(source="a", target="exit", condition=ConditionTree(op="truthy", left=0)),
                Edge(source="exit", target="END"),
            ],
        )
        assert GraphBuilder().recursion_limit(defn) == 52

    def test_dispatch_cycle_respects_custom_max_cycles(self) -> None:
        defn = make_definition(
            max_cycles=3,
            nodes=[make_node("a"), make_node("b"), make_node("exit")],
            edges=[
                Edge(source="a", target="b", condition=ConditionTree(op="truthy", left=1)),
                Edge(source="b", target="a"),
                Edge(source="a", target="exit", condition=ConditionTree(op="truthy", left=0)),
                Edge(source="exit", target="END"),
            ],
        )
        assert GraphBuilder().recursion_limit(defn) == 8

    def test_self_loop_counts_as_a_one_node_cycle(self) -> None:
        defn = make_definition(
            max_cycles=4,
            nodes=[make_node("a"), make_node("exit")],
            edges=[
                Edge(source="a", target="a", condition=ConditionTree(op="truthy", left=1)),
                Edge(source="a", target="exit", condition=ConditionTree(op="truthy", left=0)),
                Edge(source="exit", target="END"),
            ],
        )
        assert GraphBuilder().recursion_limit(defn) == 6


# ---------------------------------------------------------------------------
# build_initial_state (run bootstrap pure function)
# ---------------------------------------------------------------------------


class TestBuildInitialState:
    def make_defn(
        self,
        *,
        inputs: list[FieldDef] | None = None,
        secrets: dict[str, SecretRef] | None = None,
        state: dict[str, StateVar] | None = None,
    ) -> WorkflowDefinition:
        return make_definition(
            nodes=[make_node("a")],
            inputs=inputs,
            secrets=secrets,
            state=state,
        )

    def test_full_channel_set_is_bootstrapped(self) -> None:
        defn = self.make_defn(inputs=[FieldDef(key="q", type=FieldType.str)])
        initial = build_initial_state(defn, {"q": "hello"}, secrets_env={})
        assert set(initial) == {
            "sys",
            "input",
            "config",
            "secrets",
            "output",
            "nodes__a__outputs",
            "nodes__a__meta",
        }

    def test_sys_carries_trace_run_and_started_at(self) -> None:
        initial = build_initial_state(self.make_defn(), {}, secrets_env={})
        sys_channel: Mapping[str, Any] = initial["sys"]
        assert sys_channel["trace_id"]
        assert sys_channel["run_id"]
        assert sys_channel["started_at"]
        assert sys_channel["trace_id"] != sys_channel["run_id"]

    def test_input_contract_fills_defaults_and_validates(self) -> None:
        defn = self.make_defn(
            inputs=[
                FieldDef(key="q", type=FieldType.str),
                FieldDef(key="limit", type=FieldType.int, required=False, default=10),
            ]
        )
        initial = build_initial_state(defn, {"q": "hello"}, secrets_env={})
        assert initial["input"] == {"q": "hello", "limit": 10}

    def test_missing_required_input_key_is_rejected(self) -> None:
        defn = self.make_defn(inputs=[FieldDef(key="q", type=FieldType.str)])
        with pytest.raises(WorkflowValidationError, match="q"):
            build_initial_state(defn, {}, secrets_env={})

    def test_extra_input_key_is_rejected(self) -> None:
        defn = self.make_defn(inputs=[FieldDef(key="q", type=FieldType.str)])
        with pytest.raises(WorkflowValidationError, match="zz"):
            build_initial_state(defn, {"q": "x", "zz": 1}, secrets_env={})

    def test_input_type_mismatch_is_rejected(self) -> None:
        defn = self.make_defn(inputs=[FieldDef(key="n", type=FieldType.int)])
        with pytest.raises(WorkflowValidationError, match="n"):
            build_initial_state(defn, {"n": "not-an-int"}, secrets_env={})

    def test_nested_input_contract_and_required_default_use_task_rules(self) -> None:
        defn = self.make_defn(
            inputs=[
                FieldDef(key="required", default="still_required"),
                FieldDef(
                    key="profile",
                    type=FieldType.object,
                    fields=[FieldDef(key="age", type=FieldType.int)],
                ),
            ]
        )
        with pytest.raises(WorkflowValidationError, match="required"):
            build_initial_state(defn, {"profile": {"age": 1}}, secrets_env={})
        with pytest.raises(WorkflowValidationError, match="profile.age"):
            build_initial_state(defn, {"required": "yes", "profile": {"age": True}}, secrets_env={})

    def test_chat_bootstrap_does_not_call_task_normalizer(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """Chat payload uses its dedicated normalizer, leaving task rules alone."""
        defn = self.make_defn().model_copy(update={"kind": "chat"})

        def task_only(*args: Any, **kwargs: Any) -> dict[str, Any]:
            raise AssertionError("task normalizer called for chat")

        monkeypatch.setattr(graph_builder, "_normalize_task_inputs", task_only)
        assert build_initial_state(defn, {"query": "hello", "history": []}, secrets_env={})["input"] == {
            "query": "hello"
        }

    def test_chat_payload_rejects_extra_keys(self) -> None:
        """The private chat payload is closed to business input keys."""
        defn = self.make_defn().model_copy(update={"kind": "chat"})
        with pytest.raises(WorkflowValidationError, match="exactly query and history"):
            build_initial_state(defn, {"query": "hello", "history": [], "other": 1}, secrets_env={})

    def test_config_channel_is_the_workflow_config(self) -> None:
        defn = make_definition(nodes=[make_node("a")])
        defn.config["retries"] = 2
        initial = build_initial_state(defn, {}, secrets_env={})
        assert initial["config"] == {"retries": 2}

    def test_env_secret_resolves_from_secrets_env(self) -> None:
        defn = self.make_defn(secrets={"sdn_password": SecretRef(env="SDN_PASSWORD")})
        initial = build_initial_state(defn, {}, secrets_env={"SDN_PASSWORD": "s3cret"})
        assert initial["secrets"] == {"sdn_password": "s3cret"}

    def test_missing_env_secret_raises_config_error_without_echoing_values(self) -> None:
        defn = self.make_defn(secrets={"sdn_password": SecretRef(env="SDN_PASSWORD")})
        with pytest.raises(ConfigError, match="SDN_PASSWORD"):
            build_initial_state(defn, {}, secrets_env={"OTHER": "never-leak"})

    def test_provider_secret_resolves_through_secrets_env_key(self) -> None:
        defn = self.make_defn(secrets={"api_key": SecretRef(provider="vault")})
        initial = build_initial_state(defn, {}, secrets_env={"vault": "resolved"})
        assert initial["secrets"] == {"api_key": "resolved"}

    def test_state_vars_start_at_their_defaults(self) -> None:
        defn = self.make_defn(
            state={
                "counter": StateVar(type=FieldType.int, default=0, reducer="last"),
                "log": StateVar(type=FieldType.list, default=None, reducer="add"),
            }
        )
        initial = build_initial_state(defn, {}, secrets_env={})
        assert initial["state__counter"] == 0
        assert initial["state__log"] == []

    def test_output_and_node_channels_start_empty(self) -> None:
        initial = build_initial_state(self.make_defn(), {}, secrets_env={})
        assert initial["output"] == {}
        assert initial["nodes__a__outputs"] == {}
        assert initial["nodes__a__meta"] == {}


# ---------------------------------------------------------------------------
# Integration with the condition evaluator (router uses evaluate_condition)
# ---------------------------------------------------------------------------


def test_router_evaluates_through_the_shared_condition_evaluator(monkeypatch: pytest.MonkeyPatch) -> None:
    """The compiled router defers to conditions.evaluate_condition (single evaluation entry)."""
    calls: list[ConditionTree] = []
    original = evaluate_condition

    def spy(cond: ConditionTree, pool: VarPool) -> bool:
        calls.append(cond)
        return original(cond, pool)

    monkeypatch.setattr("app.workflow.graph_builder.evaluate_condition", spy)
    compile_and_run(make_branch_definition("ok"))
    assert len(calls) == 1
    assert calls[0].op.value == "eq"


# ---------------------------------------------------------------------------
# V-23 output projection: terminal node outputs.<key> -> output.<key>
# ---------------------------------------------------------------------------


class TestOutputProjection:
    def test_terminal_node_output_projects_into_output_channel(self) -> None:
        """同名投影: the terminal node's declared key lands in the output channel."""
        defn = make_definition(
            outputs=[FieldDef(key="value", type=FieldType.str)],
            result_bindings={"a": {"value": {"ref": ["nodes", "a", "outputs", "value"]}}},
        )
        final = compile_and_run(defn)
        assert final["output"] == {"value": "from_a"}

    def test_fanout_terminal_projections_merge(self) -> None:
        """Two terminal nodes each project their own key; the output channel merges both."""
        defn = make_definition(
            entry_point="classify",
            nodes=[
                make_node("classify", inputs={"status": "go"}),
                make_node("branch_a", inputs={"a_val": "A"}),
                make_node("branch_b", inputs={"b_val": "B"}),
            ],
            edges=[
                Edge(source="classify", target="branch_a"),
                Edge(source="classify", target="branch_b"),
                Edge(source="branch_a", target="END"),
                Edge(source="branch_b", target="END"),
            ],
            outputs=[
                FieldDef(key="a_val", type=FieldType.str),
                FieldDef(key="b_val", type=FieldType.str),
            ],
            result_bindings={
                "branch_a": {"a_val": {"ref": ["nodes", "branch_a", "outputs", "a_val"]}},
                "branch_b": {"b_val": {"ref": ["nodes", "branch_b", "outputs", "b_val"]}},
            },
        )
        final = compile_and_run(defn)
        assert final["output"] == {"a_val": "A", "b_val": "B"}

    def test_unexecuted_branch_leaves_its_key_unprojected(self) -> None:
        """A conditional branch that never runs contributes no output keys."""
        defn = make_definition(
            entry_point="classify",
            nodes=[
                make_node("classify", inputs={"status": "go"}),
                make_node("branch_a", inputs={"a_val": "A"}),
                make_node("branch_b", inputs={"b_val": "B"}),
            ],
            edges=[
                Edge(
                    source="classify",
                    target="branch_a",
                    condition=ConditionTree(
                        op="eq",
                        left={"ref": ["nodes", "classify", "outputs", "status"]},
                        right="go",
                    ),
                ),
                Edge(
                    source="classify",
                    target="branch_b",
                    condition=ConditionTree(
                        op="eq",
                        left={"ref": ["nodes", "classify", "outputs", "status"]},
                        right="never",
                    ),
                ),
            ],
            outputs=[
                FieldDef(key="a_val", type=FieldType.str),
                FieldDef(key="b_val", type=FieldType.str),
            ],
            result_bindings={
                "branch_a": {"a_val": {"ref": ["nodes", "branch_a", "outputs", "a_val"]}},
                "branch_b": {"b_val": {"ref": ["nodes", "branch_b", "outputs", "b_val"]}},
            },
        )
        final = compile_and_run(defn)
        assert final["output"] == {"a_val": "A"}

    def test_non_terminal_owner_is_not_projected(self) -> None:
        """An explicit final binding can read a guaranteed upstream business value."""
        defn = make_definition(
            nodes=[
                make_node("a", inputs={"value": "upstream"}),
                make_node("b", inputs={"other": "terminal"}),
            ],
            edges=[Edge(source="a", target="b"), Edge(source="b", target="END")],
            outputs=[FieldDef(key="value", type=FieldType.str)],
            result_bindings={"b": {"value": {"ref": ["nodes", "a", "outputs", "value"]}}},
        )
        final = compile_and_run(defn)
        assert final["output"] == {"value": "upstream"}

    def test_ambiguous_owner_is_skipped_until_save_time_rejects_it(self) -> None:
        """Two terminal owners of one key do not project; OUTPUT_KEY_UNPROJECTED lands in TC-P2-04."""
        defn = make_definition(
            entry_point="classify",
            nodes=[
                make_node("classify", inputs={"status": "go"}),
                make_node("branch_a", inputs={"value": "A"}),
                make_node("branch_b", inputs={"value": "B"}),
            ],
            edges=[
                Edge(
                    source="classify",
                    target="branch_a",
                    condition=ConditionTree(
                        op="eq",
                        left={"ref": ["nodes", "classify", "outputs", "status"]},
                        right="go",
                    ),
                ),
                Edge(
                    source="classify",
                    target="branch_b",
                    condition=ConditionTree(
                        op="eq",
                        left={"ref": ["nodes", "classify", "outputs", "status"]},
                        right="never",
                    ),
                ),
            ],
            outputs=[FieldDef(key="value", type=FieldType.str)],
        )
        with pytest.raises(WorkflowValidationError, match="OUTPUT_BINDING_INVALID"):
            compile_and_run(defn)


# ---------------------------------------------------------------------------
# TC-P2-04: V-23 投影与保存期校验同源 —— 读**有效**契约而非仅 declared
# ---------------------------------------------------------------------------


class TestOutputProjectionContract:
    def test_terminal_default_contract_projects(self) -> None:
        """Undeclared outputs on an llm terminal still project via the frozen defaults."""
        defn = make_definition(
            entry_point="ask",
            nodes=[Node(key="ask", type="llm", inputs={"user_prompt": "${input.query}"})],
            edges=[Edge(source="ask", target="END")],
            inputs=[FieldDef(key="query", type=FieldType.str)],
            outputs=[FieldDef(key="response", type=FieldType.str)],
        )
        assert _output_projection(defn) == {}
        with pytest.raises(WorkflowValidationError, match="OUTPUT_BINDING_INVALID"):
            GraphBuilder().build_graph(defn)

    def test_declared_outputs_replace_defaults(self) -> None:
        """Declared outputs replace the defaults wholesale, so response stops projecting."""
        defn = make_definition(
            entry_point="fetch",
            nodes=[
                Node(
                    key="fetch",
                    type="http",
                    inputs={"url": "https://example.com/api", "method": "GET"},
                    outputs=[FieldDef(key="status_code", type=FieldType.int)],
                )
            ],
            edges=[Edge(source="fetch", target="END")],
            outputs=[
                FieldDef(key="status_code", type=FieldType.int),
                FieldDef(key="response", type=FieldType.json),
            ],
        )
        assert _output_projection(defn) == {}
        with pytest.raises(WorkflowValidationError, match="OUTPUT_BINDING_INVALID"):
            GraphBuilder().build_graph(defn)

    def test_non_terminal_never_projects(self) -> None:
        defn = make_definition(
            nodes=[make_node("a"), make_node("b")],
            edges=[Edge(source="a", target="b"), Edge(source="b", target="END")],
            outputs=[FieldDef(key="value", type=FieldType.str)],
        )
        assert _output_projection(defn) == {}


@pytest.mark.parametrize("boundary", ["payload", "config", "input_default", "state_last", "state_add"])
def test_initial_states_isolate_nested_run_boundaries(boundary: str) -> None:
    """Run-local mutations cannot change payload, definitions or another run."""
    shared = {"items": [1]}
    defn = make_definition(
        inputs=[FieldDef(key="data", type=FieldType.json, required=False, default=shared)],
        state={
            "last": StateVar(type=FieldType.json, default=shared),
            "add": StateVar(type=FieldType.list, default=[shared], reducer="add"),
        },
        secrets={"credential": SecretRef(env="TEST_CREDENTIAL")},
    )
    defn.config = {"data": shared}
    payload = {"data": shared} if boundary == "payload" else {}
    env = {"TEST_CREDENTIAL": "resolved"}
    first = build_initial_state(defn, payload, secrets_env=env)
    second = build_initial_state(defn, payload, secrets_env=env)
    values = {
        "payload": first["input"]["data"],
        "input_default": first["input"]["data"],
        "config": first["config"]["data"],
        "state_last": first["state__last"],
        "state_add": first["state__add"][0],
    }
    assert type(values[boundary]) is dict and type(values[boundary]["items"]) is list
    values[boundary]["items"].append(2)
    first["secrets"]["credential"] = "changed"
    assert shared == {"items": [1]}
    assert second["input"] == {"data": {"items": [1]}}
    assert second["config"] == {"data": {"items": [1]}}
    assert second["state__last"] == {"items": [1]}
    assert second["state__add"] == [{"items": [1]}]
    assert second["secrets"] == {"credential": "resolved"}
    assert env == {"TEST_CREDENTIAL": "resolved"}
    third = build_initial_state(defn, payload, secrets_env=env)
    assert third["input"] == second["input"]
    assert third["config"] == second["config"]


def measure_compiled(defn: WorkflowDefinition, expected_steps: int, expected_limit: int) -> dict[str, Any]:
    """Check real generated tasks, measured steps and the strict termination fencepost."""
    builder = GraphBuilder()
    build = builder.build_graph(defn)
    assert builder.recursion_limit(defn) == expected_limit
    initial = build_initial_state(defn, {}, secrets_env={})
    events = list(
        build.compiled_graph.stream(initial, config={"recursion_limit": expected_limit}, stream_mode="debug")
    )
    tasks = [event for event in events if event["type"] == "task"]
    assert max(event["step"] for event in tasks) == expected_steps
    assert expected_steps < expected_limit
    with pytest.raises(GraphRecursionError):
        build.compiled_graph.invoke(initial, config={"recursion_limit": expected_steps})
    return build.compiled_graph.invoke(initial, config={"recursion_limit": expected_steps + 1})


@pytest.mark.parametrize("length", [1, 25, 26, 100])
def test_compiler_long_chain_has_finite_measured_budget(length: int) -> None:
    """Long acyclic paths execute with their measured finite bound."""
    keys = [f"n_{index}" for index in range(length)]
    defn = make_definition(
        entry_point=keys[0],
        nodes=[make_node(key) for key in keys],
        edges=[
            *(Edge(source=source, target=target) for source, target in zip(keys, keys[1:], strict=False)),
            Edge(source=keys[-1], target="END"),
        ],
    )
    final = measure_compiled(defn, length, length + 1)
    assert final[f"nodes__{keys[-1]}__outputs"] == {"value": f"from_{keys[-1]}"}


@pytest.mark.parametrize("size,rounds", [(1, 1), (2, 3), (3, 25)])
def test_compiler_ordinary_cycle_cost_counts_each_round(
    monkeypatch: pytest.MonkeyPatch, size: int, rounds: int
) -> None:
    """Every ordinary cycle member is billed once per supported round."""
    calls: list[str] = []
    execute = ProbeNode.execute

    def observed(node: ProbeNode, pool: VarPool) -> dict[str, Any]:
        calls.append(node.key)
        if node.key == "n_0":
            return {"round": calls.count("n_0")}
        return execute(node, pool)

    monkeypatch.setattr(ProbeNode, "execute", observed)
    keys = [f"n_{index}" for index in range(size)]
    defn = make_definition(
        entry_point="n_0",
        max_cycles=rounds,
        nodes=[
            make_node("n_0", {}, [FieldDef(key="round", type=FieldType.int)]),
            *(make_node(key) for key in keys[1:]),
            make_node("finish"),
        ],
        edges=[
            *(Edge(source=source, target=target) for source, target in zip(keys, keys[1:], strict=False)),
            Edge(
                source=keys[-1],
                target="n_0",
                condition=ConditionTree(op="lt", left={"ref": ["nodes", "n_0", "outputs", "round"]}, right=rounds),
            ),
            Edge(
                source=keys[-1],
                target="finish",
                condition=ConditionTree(op="ge", left={"ref": ["nodes", "n_0", "outputs", "round"]}, right=rounds),
            ),
            Edge(source="finish", target="END"),
        ],
    )
    # Each independent invoke starts a fresh double's round count.
    builder = GraphBuilder()
    build = builder.build_graph(defn)
    assert builder.recursion_limit(defn) == size * rounds + 2
    initial = build_initial_state(defn, {}, secrets_env={})
    for limit, succeeds in [(size * rounds + 2, True), (size * rounds + 1, False)]:
        calls.clear()
        if succeeds:
            final = build.compiled_graph.invoke(initial, config={"recursion_limit": limit})
            assert final["nodes__finish__outputs"] == {"value": "from_finish"}
            assert calls.count("n_0") == rounds
        else:
            with pytest.raises(GraphRecursionError):
                build.compiled_graph.invoke(initial, config={"recursion_limit": limit})


def test_compiler_unequal_arms_measured_budget() -> None:
    """The native six-unit recipe adds one actual DSL split node here: W=7."""
    defn = make_definition(
        nodes=[make_node(key) for key in ("a", "short", "long_a", "long_b", "join")],
        edges=[
            Edge(source="a", target="short"),
            Edge(source="a", target="long_a"),
            Edge(source="long_a", target="long_b"),
            Edge(source="short", target="join"),
            Edge(source="long_b", target="join"),
            Edge(source="join", target="END"),
        ],
    )
    assert measure_compiled(defn, 5, 8)["nodes__join__outputs"] == {"value": "from_join"}


@pytest.mark.parametrize("length", [1, 3])
@pytest.mark.parametrize("items", [[], [1, 2]])
def test_parallel_parent_budget_counts_wrapper_not_internal_calls(length: int, items: list[int]) -> None:
    """Legacy wrapper already costs one parent task; child graph upgrade is Task9."""
    keys = [f"b_{index}" for index in range(length)]
    defn = make_definition(
        entry_point="loop",
        nodes=[
            Node(
                key="loop",
                type="loop",
                config={
                    "items": items,
                    "body": keys,
                    "parallel": True,
                    "max_iterations": 2,
                },
            ),
            *(make_node(key) for key in keys),
        ],
        edges=[
            *(Edge(source=source, target=target) for source, target in zip(keys, keys[1:], strict=False)),
            Edge(source="loop", target="END"),
        ],
    )
    final = measure_compiled(defn, 3 if items else 2, 4)
    assert len(final["nodes__loop__outputs"]["collected"]) == len(items)


@pytest.mark.parametrize("selected", ["left", "right"])
def test_exclusive_merge_never_waits_for_unselected_source(selected: str) -> None:
    """Multiple static incoming edges alone do not make an AND barrier."""
    defn = make_definition(
        nodes=[make_node(key) for key in ("a", "left", "right", "join")],
        edges=[
            Edge(source="a", target="left", condition=ConditionTree(op="eq", left=selected, right="left")),
            Edge(source="a", target="right", condition=ConditionTree(op="eq", left=selected, right="right")),
            Edge(source="left", target="join"),
            Edge(source="right", target="join"),
            Edge(source="join", target="END"),
        ],
    )
    final = measure_compiled(defn, 3, 5)
    assert final["nodes__join__outputs"] == {"value": "from_join"}
    assert final[f"nodes__{'right' if selected == 'left' else 'left'}__outputs"] == {}
