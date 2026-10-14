"""Unit tests for nested execution guards and RunContext transparency (S23, CONTRACT §4.11).

v2 shape: ``_run_nested`` satisfies the frozen §4.12 ``WorkflowRunner``
callable, derives the child ``RunContext`` from the active run context
(trigger/parent_run_id/parent_node_key/root_run_id 透传) and returns the
three-key envelope ``{output, run_id, inner_log_count}``. The v1
``_merge_inner_logs`` prefix flattening is gone: the outer trace carries only
the subworkflow node's own summary entry (P3's recorder owns inner rows).

Zero network / LLM / external services; the probe node type comes from
``test_graph_builder``.
"""

from __future__ import annotations

from typing import Any

import pytest

from app.workflow import dsl
from app.workflow.ports import NodeDeps, RunContext, RunRecorder
from app.workflow.graph_builder import GraphBuilder, build_initial_state
from app.workflow.registry import _RUN_STACK, WorkflowRegistry  # noqa: SLF001 — asserting ContextVar hygiene per S23
from tests.unit.workflow.test_graph_builder import make_definition, make_node

pytestmark = pytest.mark.unit


class _RecordingRecorder(RunRecorder):
    """RunRecorder double capturing the start_run contexts of every nested level."""

    def __init__(self) -> None:
        self.started: list[RunContext] = []

    def start_run(self, ctx: RunContext) -> None:
        self.started.append(ctx)

    def finish_run(self, run_id: str, result: Any) -> None:
        pass

    def start_node(self, run_id: str, node_key: str, node_type: str, inputs: dict) -> None:
        pass

    def finish_node(self, run_id: str, node_key: str, outputs: dict | None, error: str | None, meta: Any) -> None:
        pass


def _inner_def(workflow_id: str = "wf_inner") -> dsl.WorkflowDefinition:
    """One probe node emitting a single ``value`` output."""
    return make_definition(
        workflow_id=workflow_id,
        entry_point="i1",
        nodes=[make_node("i1", inputs={"value": "inner-value"})],
        edges=[dsl.Edge(source="i1", target="END")],
        outputs=[dsl.FieldDef(key="value", type=dsl.FieldType.str)],
        result_bindings={"i1": {"value": {"ref": ["nodes", "i1", "outputs", "value"]}}},
    )


def _outer_def(workflow_id: str, inner_id: str, *, sub_node: str = "sub_1") -> dsl.WorkflowDefinition:
    """A one-node workflow whose only node is a subworkflow call with a literal mapping."""
    return dsl.WorkflowDefinition(
        workflow_id=workflow_id,
        entry_point=sub_node,
        outputs=[dsl.FieldDef(key="value", type=dsl.FieldType.str)],
        nodes=[
            dsl.Node(
                key=sub_node,
                type="subworkflow",
                config={"workflow_id": inner_id, "version": 1, "inputs_mapping": {}},
                outputs=[dsl.FieldDef(key="value", type=dsl.FieldType.str)],
            ),
            dsl.Node(
                key="result",
                type="output",
                inputs={"value": {"ref": ["nodes", sub_node, "outputs", "value"]}},
                outputs=[dsl.FieldDef(key="value")],
            ),
        ],
        edges=[dsl.Edge(source=sub_node, target="result"), dsl.Edge(source="result", target="END")],
    )


def _registry_with(*definitions: dsl.WorkflowDefinition, **kwargs: Any) -> WorkflowRegistry:
    registry = WorkflowRegistry(**kwargs)
    for definition in definitions:
        registry.register_workflow(definition)
    return registry


class TestNestedExecution:
    def test_inner_output_reaches_the_subworkflow_node_and_outer_run(self) -> None:
        """The node's outputs equal the child's projected outputs; the outer run projects them onward."""
        registry = _registry_with(_inner_def(), _outer_def("wf_outer", "wf_inner"))
        result = registry.execute_workflow("wf_outer", {})
        assert result.status == "success"
        assert result.output == {"value": "inner-value"}

    def test_inner_run_has_its_own_run_id_and_root_transparency(self) -> None:
        """The child gets an independent run_id; parent/root/trigger fields are threaded through."""
        recorder = _RecordingRecorder()
        registry = _registry_with(_inner_def(), _outer_def("wf_outer", "wf_inner"), recorder=recorder)
        outer = registry.execute_workflow("wf_outer", {})

        contexts = {ctx.workflow_id: ctx for ctx in recorder.started}
        assert set(contexts) == {"wf_outer", "wf_inner"}
        inner_ctx = contexts["wf_inner"]
        assert inner_ctx.run_id != outer.run_id
        assert inner_ctx.trigger == "subworkflow"
        assert inner_ctx.parent_run_id == outer.run_id
        assert inner_ctx.parent_node_key == "sub_1"
        assert inner_ctx.root_run_id == outer.run_id == outer.root_run_id

    def test_root_transparency_composes_across_three_layers(self) -> None:
        """A -> b -> c: every level's root_run_id is the outermost run's id."""
        recorder = _RecordingRecorder()
        registry = _registry_with(
            _inner_def("wf_c"),
            _outer_def("wf_b", "wf_c", sub_node="sub_c"),
            _outer_def("wf_a", "wf_b", sub_node="sub_b"),
            recorder=recorder,
        )
        outer = registry.execute_workflow("wf_a", {})
        for ctx in recorder.started:
            assert ctx.root_run_id == outer.run_id

    def test_outer_trace_keeps_only_the_subworkflow_summary_entry(self) -> None:
        """No prefix flattening: inner node logs stay on the inner run (P3 recorder owns them)."""
        registry = _registry_with(_inner_def(), _outer_def("wf_outer", "wf_inner"))
        result = registry.execute_workflow("wf_outer", {})
        assert [log.node_name for log in result.execution_logs] == ["sub_1"]
        own = result.execution_logs[0]
        assert sorted(own.output_data) == ["inner_log_count", "output_keys", "run_id"]
        assert own.execution_time_ms >= 0
        assert own.output_data["inner_log_count"] == 1
        assert own.output_data["run_id"] != result.run_id


class TestCycleDetection:
    def test_indirect_cycle_is_rejected_with_the_full_stack(self) -> None:
        """An indirect cycle reports the whole path in the failed result's error_message."""
        registry = _registry_with(
            _outer_def("wf_a", "wf_b", sub_node="sub_b"),
            _outer_def("wf_b", "wf_a", sub_node="sub_a"),
        )
        result = registry.execute_workflow("wf_a", {})
        assert result.status == "failed"
        assert "wf_a -> wf_b -> wf_a" in (result.error_message or "")

    def test_self_reference_is_rejected(self) -> None:
        registry = _registry_with(_outer_def("wf_self", "wf_self"))
        result = registry.execute_workflow("wf_self", {})
        assert result.status == "failed"
        assert "wf_self -> wf_self" in (result.error_message or "")


class TestDepthLimit:
    def test_three_layer_chain_runs_at_the_default_depth(self) -> None:
        """Default 3 means a -> b -> c exactly fills the budget and succeeds."""
        registry = _registry_with(
            _inner_def("wf_c"),
            _outer_def("wf_b", "wf_c", sub_node="sub_c"),
            _outer_def("wf_a", "wf_b", sub_node="sub_b"),
        )
        result = registry.execute_workflow("wf_a", {})
        assert result.status == "success"
        assert result.output == {"value": "inner-value"}

    def test_fourth_layer_is_rejected_at_the_default_depth(self) -> None:
        """The rejection lands on the fourth workflow, not the third (frozen off-by-one)."""
        registry = _registry_with(
            _inner_def("wf_d"),
            _outer_def("wf_c", "wf_d", sub_node="sub_d"),
            _outer_def("wf_b", "wf_c", sub_node="sub_c"),
            _outer_def("wf_a", "wf_b", sub_node="sub_b"),
        )
        result = registry.execute_workflow("wf_a", {})
        assert result.status == "failed"
        assert "wf_a -> wf_b -> wf_c -> wf_d" in (result.error_message or "")

    def test_depth_one_forbids_any_nesting(self) -> None:
        registry = _registry_with(_inner_def(), _outer_def("wf_outer", "wf_inner"), max_nesting_depth=1)
        result = registry.execute_workflow("wf_outer", {})
        assert result.status == "failed"


class TestInnerFailure:
    def test_failed_inner_run_fails_the_outer_run(self) -> None:
        """A failed child raises NestedWorkflowError inside the node, surfacing as a failed outer run."""
        registry = _registry_with(
            make_definition(
                workflow_id="wf_boom",
                entry_point="bad",
                nodes=[make_node("bad", inputs={"value": {"ref": ["nodes", "nope", "outputs", "x"]}})],
                edges=[dsl.Edge(source="bad", target="END")],
            ),
            _outer_def("wf_outer", "wf_boom"),
        )
        result = registry.execute_workflow("wf_outer", {})
        assert result.status == "failed"
        assert "nested workflow 'wf_boom' failed" in (result.error_message or "")


class TestRunStackHygiene:
    def test_stack_is_empty_before_any_run(self) -> None:
        assert _RUN_STACK.get() == ()

    def test_stack_is_reset_after_a_successful_run(self) -> None:
        registry = _registry_with(_inner_def(), _outer_def("wf_outer", "wf_inner"))
        registry.execute_workflow("wf_outer", {})
        assert _RUN_STACK.get() == ()

    def test_stack_is_reset_after_a_failed_run(self) -> None:
        registry = _registry_with(_outer_def("wf_self", "wf_self"))
        assert registry.execute_workflow("wf_self", {}).status == "failed"
        assert _RUN_STACK.get() == ()

    def test_a_clean_run_succeeds_after_a_failed_one(self) -> None:
        registry = _registry_with(
            _outer_def("wf_self", "wf_self"),
            _inner_def(),
            _outer_def("wf_outer", "wf_inner"),
        )
        assert registry.execute_workflow("wf_self", {}).status == "failed"
        assert registry.execute_workflow("wf_outer", {}).status == "success"


class TestDanglingReference:
    def test_unregistered_inner_returns_failed_result(self) -> None:
        """Saving a dangling reference is allowed; executing it records the unknown id (S18)."""
        registry = _registry_with(_outer_def("wf_outer", "wf_missing"))
        result = registry.execute_workflow("wf_outer", {})
        assert result.status == "failed"
        assert "wf_missing" in (result.error_message or "")
        assert "WorkflowNotFoundError" in (result.error_message or "")


@pytest.mark.parametrize("parent_parallel", [False, True])
@pytest.mark.parametrize("child_parallel", [False, True])
def test_loop_task_boundary_has_independent_cursor_outputs_and_budget(
    parent_parallel: bool, child_parallel: bool
) -> None:
    """The frozen runner envelope composes separate loop graphs without overlay inheritance."""
    child = make_definition(
        workflow_id="child_loop",
        entry_point="batch",
        inputs=[dsl.FieldDef(key="parent_item", type=dsl.FieldType.str)],
        outputs=[dsl.FieldDef(key="collected", type=dsl.FieldType.list)],
        nodes=[
            dsl.Node(
                key="batch",
                type="loop",
                config={
                    "items": ["c0", "c1", "c2"],
                    "body": ["after"],
                    "max_iterations": 3,
                    "parallel": child_parallel,
                },
            ),
            make_node(
                "after",
                inputs={
                    "index": {"ref": ["sys", "iteration_index"]},
                    "item": {"ref": ["sys", "iteration_item"]},
                    "parent": {"ref": ["input", "parent_item"]},
                },
            ),
        ],
        edges=[],
        result_bindings={"batch": {"collected": {"ref": ["nodes", "batch", "outputs", "collected"]}}},
    )
    child.nodes[1].outputs = [dsl.FieldDef(key=key, type=dsl.FieldType.json) for key in ("index", "item", "parent")]
    child_builder = GraphBuilder()
    child_graph = child_builder.build_graph(child).compiled_graph
    children: list[dict[str, Any]] = []

    def runner(workflow_id: str, payload: dict[str, Any], node_key: str) -> dict[str, Any]:
        assert workflow_id == "child_loop"
        assert node_key == "sub"
        assert payload["parent_item"] in {"p0", "p1"}
        initial = build_initial_state(child, payload, secrets_env={})
        assert "iteration_index" not in initial["sys"]
        assert "iteration_item" not in initial["sys"]
        final = child_graph.invoke(initial, {"recursion_limit": child_builder.recursion_limit(child)})
        children.append(final)
        return {"output": final["output"], "run_id": f"child-{payload['parent_item']}", "inner_log_count": 3}

    parent = make_definition(
        workflow_id="parent_loop",
        entry_point="batch",
        outputs=[dsl.FieldDef(key="collected", type=dsl.FieldType.list)],
        nodes=[
            dsl.Node(
                key="batch",
                type="loop",
                config={
                    "items": ["p0", "p1"],
                    "body": ["after", "sub"],
                    "max_iterations": 2,
                    "parallel": parent_parallel,
                },
            ),
            dsl.Node(
                key="sub",
                type="subworkflow",
                config={
                    "workflow_id": "child_loop",
                    "version": 1,
                    "inputs_mapping": {"parent_item": {"ref": ["sys", "iteration_item"]}},
                },
                outputs=[dsl.FieldDef(key="collected", type=dsl.FieldType.list)],
            ),
            make_node(
                "after",
                inputs={
                    "index": {"ref": ["sys", "iteration_index"]},
                    "item": {"ref": ["sys", "iteration_item"]},
                    "child": {"ref": ["nodes", "sub", "outputs", "collected"]},
                },
            ),
        ],
        edges=[dsl.Edge(source="sub", target="after")],
        result_bindings={"batch": {"collected": {"ref": ["nodes", "batch", "outputs", "collected"]}}},
    )
    parent.nodes[2].outputs = [dsl.FieldDef(key=key, type=dsl.FieldType.json) for key in ("index", "item", "child")]
    builder = GraphBuilder(deps=NodeDeps(workflow_runner=runner))
    graph = builder.build_graph(parent).compiled_graph
    final = graph.invoke(
        build_initial_state(parent, {}, secrets_env={}), {"recursion_limit": builder.recursion_limit(parent)}
    )
    assert len(children) == 2
    assert child_builder.recursion_limit(child) == (5 if child_parallel else 9)
    assert builder.recursion_limit(parent) == (5 if parent_parallel else 9)
    for index, entry in enumerate(final["output"]["collected"]):
        after = entry["outputs"]["after"]
        assert (after["index"], after["item"]) == (index, f"p{index}")
        assert [value["outputs"]["after"] for value in after["child"]] == [
            {"index": n, "item": f"c{n}", "parent": f"p{index}"} for n in range(3)
        ]
    assert "iteration_index" not in final["sys"]
