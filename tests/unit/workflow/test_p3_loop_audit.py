"""Logical loop lifecycle and invocation-local iteration audit regressions."""

from typing import Any

import pytest

from app.workflow import dsl
from app.workflow._audit import _LOOP_ACTIVATION, _LOOP_AUDIT
from app.workflow.registry import WorkflowRegistry
from tests.unit.workflow.test_graph_builder import make_definition, make_node
from tests.unit.workflow.test_registry_recorder import Recorder

pytestmark = pytest.mark.unit


def loop_definition(
    *,
    parallel: bool = False,
    driver: str = "items",
    fail: bool = False,
    raise_on_max: bool = False,
    bounded: bool = False,
    empty: bool = False,
) -> dsl.WorkflowDefinition:
    """One real loop with distinguishable body inputs and an optional bound."""
    config: dict[str, Any] = {
        "body": ["body_task"],
        "parallel": parallel,
        "max_iterations": 3,
        "raise_on_max": raise_on_max,
    }
    if driver == "while":
        config["while"] = {"op": "eq", "left": 1, "right": 1}
    else:
        config["items"] = [] if empty else ([10, 20, 30, 40] if bounded else [10, 20, 30])
    body = make_node(
        "body_task",
        {"value": {"ref": ["sys", "iteration_index"]}},
        [dsl.FieldDef(key="value", type=dsl.FieldType.str if fail else dsl.FieldType.int)],
    )
    return make_definition(
        entry_point="bounded_loop",
        nodes=[dsl.Node(key="bounded_loop", type="loop", config=config), body],
        edges=[dsl.Edge(source="bounded_loop", target="END")],
        outputs=[dsl.FieldDef(key="collected", type=dsl.FieldType.list)],
        result_bindings={"bounded_loop": {"collected": {"ref": ["nodes", "bounded_loop", "outputs", "collected"]}}},
    )


@pytest.mark.parametrize(
    "parallel,driver,bounded,warning",
    [
        (False, "items", False, {}),
        (False, "items", True, {"warnings": ["loop_max_iterations_hit"]}),
        (False, "while", True, {"warnings": ["loop_max_iterations_hit"]}),
        (True, "items", True, {"warnings": ["loop_max_iterations_hit"]}),
        (True, "items", False, {}),
    ],
)
def test_one_logical_loop_and_per_body_index(parallel: bool, driver: str, bounded: bool, warning: dict) -> None:
    """A cursor tick must not become another loop row or lose the body index."""
    recorder = Recorder()
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(loop_definition(parallel=parallel, driver=driver, bounded=bounded))
    result = registry.execute_workflow("wf_test", {})
    assert result.status == "success"
    loops = [end for end in recorder.ends if end[1] == "bounded_loop"]
    bodies = [end for end in recorder.ends if end[1] == "body_task"]
    assert len(loops) == 1
    assert loops[0][4].meta == warning
    assert loops[0][2] == result.output
    assert sorted(end[4].iteration_index for end in bodies) == [0, 1, 2]
    assert len([start for start in recorder.nodes if start[1] == "bounded_loop"]) == 1


@pytest.mark.parametrize("parallel", [False, True])
@pytest.mark.parametrize("failure", ["body", "bound"])
def test_failed_loop_drains_before_finish_run_and_next_run_is_clean(parallel: bool, failure: str) -> None:
    """Body and cursor failures close their pending logical loop before the run."""
    closed_before_run: list[bool] = []

    class OrderedRecorder(Recorder):
        def finish_run(self, run_id: str, result: Any) -> None:
            closed_before_run.append(any(end[0] == run_id and end[1] == "bounded_loop" for end in self.ends))
            super().finish_run(run_id, result)

    recorder = OrderedRecorder()
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(
        loop_definition(parallel=parallel, fail=failure == "body", bounded=True, raise_on_max=failure == "bound")
    )
    result = registry.execute_workflow("wf_test", {})
    assert result.status == "failed"
    loops = [end for end in recorder.ends if end[1] == "bounded_loop"]
    assert len(loops) == 1 and loops[0][3] is not None
    registry.register_workflow(loop_definition(parallel=parallel, empty=True))
    again = registry.execute_workflow("wf_test", {})
    assert again.status == "success"
    assert len([end for end in recorder.ends if end[0] == again.run_id]) == 2
    assert closed_before_run == [True, True]


def test_parallel_bound_warning_survives_body_failure() -> None:
    """A dispatch bound decision remains attached when a later body fails."""
    recorder = Recorder()
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(loop_definition(parallel=True, bounded=True, fail=True))
    result = registry.execute_workflow("wf_test", {})
    assert result.status == "failed"
    loop = next(end for end in recorder.ends if end[1] == "bounded_loop")
    assert loop[4].meta == {"warnings": ["loop_max_iterations_hit"]}


@pytest.mark.parametrize("failure", ["start_node", "finish_node"])
def test_loop_recorder_outage_does_not_change_result_or_leak_scope(failure: str) -> None:
    """Best-effort logical-loop audit must preserve output through DB outages."""
    recorder = Recorder(failure)
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(loop_definition())
    for _ in range(2):
        result = registry.execute_workflow("wf_test", {})
        assert result.status == "success"
        assert len(result.output["collected"]) == 3
        assert _LOOP_AUDIT.get() is None and _LOOP_ACTIVATION.get() is None
    assert len([end for end in recorder.ends if end[1] == "bounded_loop"]) == 2


@pytest.mark.parametrize("before_first,expected", [(False, 1), (True, 0)])
def test_ordinary_while_exit_has_no_bound_warning(before_first: bool, expected: int) -> None:
    """A false while condition exits with clean metadata, including zero rounds."""
    definition = loop_definition(driver="while")
    definition.nodes[0].config["while"] = {"op": "eq", "left": 1, "right": 2}
    definition.nodes[0].config["check_before_first"] = before_first
    recorder = Recorder()
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(definition)
    result = registry.execute_workflow("wf_test", {})
    assert result.status == "success" and len(result.output["collected"]) == expected
    loops = [end for end in recorder.ends if end[1] == "bounded_loop"]
    assert len(loops) == 1 and loops[0][4].meta == {}
    assert len([end for end in recorder.ends if end[1] == "body_task"]) == expected
