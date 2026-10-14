"""Cooperative deadlines stop publication and scheduling, never running threads."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from typing import Any

import pytest
from langchain_core.runnables import RunnableLambda

from app.workflow import rules
from app.workflow import registry as registry_module
from app.workflow.dsl import Edge, Node, WorkflowDefinition
from app.workflow.models import NestedWorkflowError
from app.workflow.nodes import base
from app.workflow.nodes.loop_node import LoopNode
from app.workflow.nodes.python_node import PythonNode
from app.workflow.registry import WorkflowRegistry
from app.workflow.var_pool import VarPool
from tests.unit.workflow.p4_fixtures import caller, leaf
from tests.unit.workflow.test_graph_builder import ProbeNode
from tests.unit.workflow.test_p3_loop_audit import loop_definition
from tests.unit.workflow.test_registry_recorder import Recorder

pytestmark = pytest.mark.unit


@pytest.fixture()
def clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Replace only the engine deadline clock; synchronization uses real Events."""
    now = [10.0]
    monkeypatch.setattr(rules, "_monotonic", lambda: now[0], raising=False)
    return now


def test_nested_deadline_cannot_extend_parent(clock: list[float]) -> None:
    """Equality is expired and an inner timeout cannot renew its ancestor."""
    with pytest.raises(NestedWorkflowError, match="deadline exceeded"):
        with rules._deadline_scope(5):
            with rules._deadline_scope(100):
                clock[0] = 15
                rules._check_deadline()
    rules._check_deadline()
    assert rules._DEADLINE.get() is None


def test_shorter_scope_restores_parent_after_error(clock: list[float]) -> None:
    """A shorter sibling cannot contaminate the next call or the outer scope."""
    with rules._deadline_scope(100):
        with pytest.raises(NestedWorkflowError):
            with rules._deadline_scope(1):
                clock[0] = 11
        rules._check_deadline()
        with rules._deadline_scope(5):
            rules._check_deadline()
    assert rules._DEADLINE.get() is None


def _registry(child: WorkflowDefinition, recorder: Recorder | None = None) -> WorkflowRegistry:
    registry = WorkflowRegistry(recorder=recorder)
    parent = caller(child_id=child.workflow_id, timeout=5)
    parent.outputs = child.outputs
    parent.nodes[1].outputs = [field.model_copy(deep=True) for field in child.outputs]
    parent.nodes[1].inputs = {
        field.key: {"ref": ["nodes", "call_child", "outputs", field.key]} for field in child.outputs
    }
    for definition in (child, parent):
        registry.register_uncompiled(definition)
    return registry


@pytest.mark.parametrize("phase", ["resolve", "compile", "start"])
def test_expiry_before_first_child_node(monkeypatch: pytest.MonkeyPatch, clock: list[float], phase: str) -> None:
    """The deadline includes definition resolution and cold compilation."""
    recorder = Recorder()
    registry = _registry(leaf(), recorder)
    original_resolve = registry._definition_for
    original_build = registry._builder.build_graph
    original_start = recorder.start_run

    def resolve(workflow_id: str, version: int | None) -> Any:
        result = original_resolve(workflow_id, version)
        if workflow_id == "child" and phase == "resolve" and recorder.started:
            clock[0] = 15
        return result

    def build(definition: WorkflowDefinition, **kwargs: Any) -> Any:
        result = original_build(definition, **kwargs)
        if definition.workflow_id == "child" and phase == "compile":
            clock[0] = 15
        return result

    def start(ctx: Any) -> None:
        original_start(ctx)
        if ctx.workflow_id == "child" and phase == "start":
            clock[0] = 15

    monkeypatch.setattr(registry, "_definition_for", resolve)
    monkeypatch.setattr(registry._builder, "build_graph", build)
    monkeypatch.setattr(recorder, "start_run", start)
    result = registry.execute_workflow("parent", {})
    assert result.status == "failed"
    assert "deadline exceeded" in str(result.error_message)
    assert not any(log.node_name == "emit" for item in recorder.finished for log in item.execution_logs)
    assert result.output == {}


@pytest.mark.parametrize("phase", ["execute", "validate", "publish"])
def test_last_node_expired_output_is_not_published(
    monkeypatch: pytest.MonkeyPatch, clock: list[float], phase: str
) -> None:
    """Returning a value or finishing validation does not bypass the deadline."""
    recorder = Recorder()
    registry = _registry(leaf(), recorder)
    execute, validate, drain = PythonNode.execute, base._validate_outputs_contract, VarPool.drain

    def run(node: PythonNode, pool: VarPool) -> dict[str, Any]:
        output = execute(node, pool)
        if phase == "execute":
            clock[0] = 15
        return output

    def check(node: Any, output: dict) -> None:
        validate(node, output)
        if node.key == "emit" and phase == "validate":
            clock[0] = 15

    def publish(pool: VarPool) -> dict:
        updates = drain(pool)
        if phase == "publish":
            clock[0] = 15
        return updates

    monkeypatch.setattr(PythonNode, "execute", run)
    monkeypatch.setattr(base, "_validate_outputs_contract", check)
    monkeypatch.setattr(VarPool, "drain", publish)
    result = registry.execute_workflow("parent", {})
    assert result.status == "failed" and result.output == {}
    child = next(item for item in recorder.finished if item.workflow_id == "child")
    assert child.status == "failed" and child.output == {}
    end = next(item for item in recorder.ends if item[1] == "emit")
    assert "deadline exceeded" in str(end[3])


def test_registry_checks_return_after_completed_node(monkeypatch: pytest.MonkeyPatch, clock: list[float]) -> None:
    """A deadline crossed after graph completion fails the run, preserving node success."""
    recorder = Recorder()
    registry = _registry(leaf(), recorder)
    original = registry._builder.build_graph

    def build(definition: WorkflowDefinition, **kwargs: Any) -> Any:
        result = original(definition, **kwargs)
        if definition.workflow_id == "child":
            invoke = result.compiled_graph.invoke

            def late(*args: Any, **kw: Any) -> Any:
                final = invoke(*args, **kw)
                clock[0] = 15
                return final

            monkeypatch.setattr(result.compiled_graph, "invoke", late)
        return result

    monkeypatch.setattr(registry._builder, "build_graph", build)
    result = registry.execute_workflow("parent", {})
    assert result.status == "failed" and result.output == {}
    assert all(item.status == "failed" for item in recorder.finished)
    assert next(item for item in recorder.ends if item[1] == "emit")[3] is None


@pytest.mark.parametrize(
    "parallel,boundary",
    [(False, "cursor"), (True, "cursor"), (False, "router"), (True, "router"), (True, "body"), (True, "finalize")],
)
def test_loop_scheduling_boundaries(
    monkeypatch: pytest.MonkeyPatch, clock: list[float], parallel: bool, boundary: str
) -> None:
    """Loop scheduling and synthetic publication honor inherited deadlines."""
    recorder = Recorder()
    child = loop_definition(parallel=parallel)
    registry = _registry(child, recorder)
    method = {
        "cursor": "build_runnable",
        "router": "build_router",
        "body": "build_body_runnable",
        "finalize": "build_finalize_runnable",
    }[boundary]
    original = getattr(LoopNode, method)

    def expire(value: Any) -> Any:
        clock[0] = 15
        return value

    def built(node: LoopNode) -> Any:
        runnable = original(node)
        if boundary == "router":
            return lambda state: expire(runnable(state))
        return runnable | RunnableLambda(expire)

    monkeypatch.setattr(LoopNode, method, built)
    result = registry.execute_workflow("parent", {})
    assert result.status == "failed" and result.output == {}
    assert "deadline exceeded" in str(result.error_message)
    if boundary in {"cursor", "router"}:
        assert not any(item[1] == "body_task" for item in recorder.nodes)


def test_top_level_features_timeout_is_not_enabled(monkeypatch: pytest.MonkeyPatch, clock: list[float]) -> None:
    """An independent root has no deadline even when its features timeout elapses."""
    definition = leaf()
    definition.features.timeout = 1
    registry = WorkflowRegistry()
    registry.register_uncompiled(definition)
    original = PythonNode.execute

    def execute(node: PythonNode, pool: VarPool) -> dict:
        clock[0] = 10000
        return original(node, pool)

    monkeypatch.setattr(PythonNode, "execute", execute)
    assert registry.execute_workflow("child", {}).status == "success"


def test_parallel_failure_waits_for_actual_return_and_does_not_poison_other_root(
    monkeypatch: pytest.MonkeyPatch, clock: list[float]
) -> None:
    """Native graph teardown waits for an already-running sibling after timeout."""
    entered, fail_entered, release, failed = Event(), Event(), Event(), Event()
    child = leaf()
    child.nodes = [leaf().nodes[0].model_copy(update={"key": key}) for key in ("start", "blocked", "expire", "next")]
    child.entry_point = "start"
    child.edges = [
        Edge(source="start", target="blocked"),
        Edge(source="start", target="expire"),
        Edge(source="blocked", target="next"),
        Edge(source="expire", target="next"),
    ]
    child.nodes.append(
        Node(
            key="result",
            type="output",
            inputs={"value": {"ref": ["nodes", "next", "outputs", "value"]}},
            outputs=child.outputs,
        )
    )
    child.edges.append(Edge(source="next", target="result"))
    recorder = Recorder()
    registry = _registry(child, recorder)
    registry.register_uncompiled(leaf("independent"))
    original, finish = PythonNode.execute, recorder.finish_node
    successors: list[str] = []

    def execute(node: PythonNode, pool: VarPool) -> dict:
        if node.key == "blocked":
            entered.set()
            assert release.wait(10)
        elif node.key == "expire":
            fail_entered.set()
            assert entered.wait(10)
            clock[0] = 15
        elif node.key == "next":
            successors.append(node.key)
        return original(node, pool)

    def end(*args: Any) -> None:
        finish(*args)
        if args[1] == "expire":
            failed.set()

    monkeypatch.setattr(PythonNode, "execute", execute)
    monkeypatch.setattr(recorder, "finish_node", end)
    with ThreadPoolExecutor() as executor:
        future = executor.submit(registry.execute_workflow, "parent", {})
        try:
            assert fail_entered.wait(10) and failed.wait(10)
            assert not future.done()
            assert recorder.finished == []
            assert not any(item[1] == "blocked" for item in recorder.ends)
            assert executor.submit(registry.execute_workflow, "independent", {}).result(10).status == "success"
        finally:
            release.set()
        result = future.result(10)
    assert result.status == "failed" and result.output == {}
    assert successors == []
    assert next(item for item in recorder.ends if item[1] == "start")[3] is None
    assert all(item[3] is not None for item in recorder.ends if item[1] in {"blocked", "expire"})


@pytest.mark.parametrize("parallel", [False, True])
def test_loop_stops_later_business_iterations_after_return(
    monkeypatch: pytest.MonkeyPatch, clock: list[float], parallel: bool
) -> None:
    """Queued Send instances and the serial cursor cannot run a second business item."""
    child = loop_definition(parallel=parallel)
    child.nodes[0].config["max_concurrency"] = 1
    recorder = Recorder()
    registry = _registry(child, recorder)
    original = ProbeNode.execute
    business: list[str] = []

    def execute(node: ProbeNode, pool: VarPool) -> dict:
        business.append(node.key)
        result = original(node, pool)
        clock[0] = 15
        return result

    monkeypatch.setattr(ProbeNode, "execute", execute)
    result = registry.execute_workflow("parent", {})
    assert result.status == "failed" and result.output == {}
    assert business == ["body_task"]
    loop_end = next(item for item in recorder.ends if item[1] == "bounded_loop")
    assert loop_end[3] is not None


@pytest.mark.parametrize("parallel", [False, True])
def test_loop_audit_does_not_finish_success_after_expired_aggregation(
    monkeypatch: pytest.MonkeyPatch, clock: list[float], parallel: bool
) -> None:
    """Cursor/finalizer output preparation must be checked before logical audit finish."""
    recorder = Recorder()
    registry = _registry(loop_definition(parallel=parallel, empty=True), recorder)
    original = VarPool.drain

    def drain(pool: VarPool) -> dict:
        updates = original(pool)
        if "nodes__bounded_loop__outputs" in updates and (
            not parallel or pool.has(("nodes", "bounded_loop", "outputs", "collected"))
        ):
            clock[0] = 15
        return updates

    monkeypatch.setattr(VarPool, "drain", drain)
    result = registry.execute_workflow("parent", {})
    assert result.status == "failed"
    loop_end = next(item for item in recorder.ends if item[1] == "bounded_loop")
    assert "deadline exceeded" in str(loop_end[3])
    assert loop_end[2] is None


def test_real_grandchild_cannot_renew_ancestor_deadline(monkeypatch: pytest.MonkeyPatch, clock: list[float]) -> None:
    """Context propagation through two compiled graphs keeps the earliest deadline."""
    child = caller("child", child_id="grandchild", timeout=100)
    recorder = Recorder()
    registry = _registry(child, recorder)
    registry.register_uncompiled(leaf("grandchild"))
    original = PythonNode.execute

    def execute(node: PythonNode, pool: VarPool) -> dict:
        clock[0] = 15
        return original(node, pool)

    monkeypatch.setattr(PythonNode, "execute", execute)
    result = registry.execute_workflow("parent", {})
    assert result.status == "failed" and len(recorder.finished) == 3
    assert all(item.status == "failed" and item.output == {} for item in recorder.finished)
    assert rules._DEADLINE.get() is None


def test_parallel_sibling_calls_have_independent_deadlines(
    monkeypatch: pytest.MonkeyPatch, clock: list[float]
) -> None:
    """One child's timeout cannot expire a concurrently running longer-lived sibling."""
    long_entered, short_finished = Event(), Event()
    recorder = Recorder()
    registry = WorkflowRegistry(recorder=recorder)
    parent = leaf("parent")
    first = caller(child_id="short_child", timeout=1).nodes[0].model_copy(update={"key": "short_call"})
    second = caller(child_id="long_child", timeout=100).nodes[0].model_copy(update={"key": "long_call"})
    parent.nodes = [
        parent.nodes[0].model_copy(update={"key": "start"}),
        first,
        second,
        parent.nodes[0].model_copy(update={"key": "finish"}),
    ]
    parent.entry_point = "start"
    parent.edges = [
        Edge(source="start", target="short_call"),
        Edge(source="start", target="long_call"),
        Edge(source="short_call", target="finish"),
        Edge(source="long_call", target="finish"),
    ]
    parent.nodes.append(
        Node(
            key="result",
            type="output",
            inputs={"value": {"ref": ["nodes", "finish", "outputs", "value"]}},
            outputs=parent.outputs,
        )
    )
    parent.edges.append(Edge(source="finish", target="result"))
    for name in ("short_child", "long_child"):
        child = leaf(name)
        child.nodes[0].key = name
        child.entry_point = name
        child.nodes[1].inputs = {"value": {"ref": ["nodes", name, "outputs", "value"]}}
        child.edges = [Edge(source=name, target="result"), Edge(source="result", target="END")]
        registry.register_uncompiled(child)
    registry.register_uncompiled(parent)
    original, finish = PythonNode.execute, recorder.finish_run

    def execute(node: PythonNode, pool: VarPool) -> dict:
        if node.key == "short_child":
            assert long_entered.wait(10)
            clock[0] = 11
        elif node.key == "long_child":
            long_entered.set()
            assert short_finished.wait(10)
        return original(node, pool)

    def finish_run(run_id: str, result: Any) -> None:
        finish(run_id, result)
        if result.workflow_id == "short_child":
            short_finished.set()

    monkeypatch.setattr(PythonNode, "execute", execute)
    monkeypatch.setattr(recorder, "finish_run", finish_run)
    result = registry.execute_workflow("parent", {})
    assert result.status == "failed"
    by_id = {item.workflow_id: item for item in recorder.finished}
    assert by_id["short_child"].status == "failed"
    assert by_id["long_child"].status == "success" and by_id["long_child"].output == {"value": "v1"}
    assert rules._DEADLINE.get() is None


def test_expired_envelope_copy_fails_parent_but_preserves_completed_child(
    monkeypatch: pytest.MonkeyPatch, clock: list[float]
) -> None:
    """The child call's deadline includes preparing its returned output envelope."""
    recorder = Recorder()
    registry = _registry(leaf(), recorder)
    parent = caller(timeout=5)
    parent.nodes.append(leaf().nodes[0].model_copy(update={"key": "after"}))
    parent.edges = [Edge(source="call_child", target="after"), Edge(source="after", target="END")]
    registry.register_uncompiled(parent)
    original_copy, execute = registry_module.deepcopy, PythonNode.execute
    deadlines: list[float | None] = []
    successors: list[str] = []

    def slow_envelope(value: Any) -> Any:
        copied = original_copy(value)
        if value == "v1":
            deadlines.append(rules._DEADLINE.get())
            clock[0] = 15
        return copied

    def business(node: PythonNode, pool: VarPool) -> dict:
        if node.key == "after":
            successors.append(node.key)
        return execute(node, pool)

    monkeypatch.setattr(registry_module, "deepcopy", slow_envelope)
    monkeypatch.setattr(PythonNode, "execute", business)
    result = registry.execute_workflow("parent", {})
    assert result.status == "failed" and result.output == {}
    assert "deadline exceeded" in str(result.error_message)
    assert deadlines == [15] and successors == []
    assert rules._DEADLINE.get() is None
    assert [(item.workflow_id, item.status) for item in recorder.finished] == [
        ("child", "success"),
        ("parent", "failed"),
    ]
    child_end = next(item for item in recorder.ends if item[1] == "emit")
    caller_end = next(item for item in recorder.ends if item[1] == "call_child")
    assert child_end[2] == {"value": "v1"} and child_end[3] is None
    assert caller_end[2] is None and "deadline exceeded" in str(caller_end[3])
