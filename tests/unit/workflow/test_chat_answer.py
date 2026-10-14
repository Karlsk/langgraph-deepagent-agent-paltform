"""Deterministic chat Answer contracts with local nodes and real graph scheduling."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from typing import Any

import pytest

from app.workflow import graph_builder, outputs_contract
from app.workflow.dsl import Edge, FieldDef, Node, WorkflowDefinition
from app.workflow.models import NestedWorkflowError
from app.workflow.node_descriptors import DEFAULT_NODE_OUTPUTS
from app.workflow.nodes.base import BaseNode
from app.workflow.nodes.factory import register_node_type
from app.workflow.nodes.subworkflow_node import SubWorkflowNode
from app.workflow.registry import WorkflowRegistry
from app.workflow.validation import ValidationContext, validate_definition
from app.workflow.var_pool import VarPool
from tests.unit.workflow.test_registry import _RecordingRecorder

pytestmark = pytest.mark.unit


class _AnswerNode(BaseNode):
    def validate_config(self) -> None:
        pass

    def execute(self, pool: VarPool) -> dict[str, Any]:
        index = pool.get_or(("sys", "iteration_index"), None)
        if self.config.get("barrier"):
            _BARRIER.wait(timeout=5)
        value = self.config.get("value", pool.get_or(("input", "query")))
        if index is not None:
            value = self.config.get("values", ["first", "second", "third"])[index]
        result = {self.config.get("field", "response"): value}
        if self.node_type == "llm":
            result.update(model="offline", tokens={"in": 0, "out": 0, "total": 0})
        return result


_BARRIER = Barrier(2)


@pytest.fixture(autouse=True)
def local_nodes(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use real BaseNode runnables without external services."""
    # The fake constructor has open fixture configuration, so register its semantics too.
    register_node_type("llm", _AnswerNode)
    register_node_type("react", _AnswerNode)
    register_node_type("answer_fixture", _AnswerNode)
    real = graph_builder.create_node

    def factory(node: Node, **kwargs: Any) -> BaseNode:
        if "fixture" in node.config.get("extra_params", {}):
            return _AnswerNode(
                node.key, node.type, node.config["extra_params"]["fixture"], node.outputs, kwargs.get("deps")
            )
        return real(node, **kwargs)

    monkeypatch.setattr(graph_builder, "create_node", factory)


def _order_completions(monkeypatch: pytest.MonkeyPatch, order: list[tuple[str, int | None]]) -> None:
    """Release each real node only after the preceding real collector write."""
    gates = {identity: Event() for identity in order}
    gates[order[0]].set()
    execute = _AnswerNode.execute
    record = outputs_contract._AnswerCollector.record
    recorded = 0

    def gated_execute(self: _AnswerNode, pool: VarPool) -> dict[str, Any]:
        identity = (self.key, pool.get_or(("sys", "iteration_index"), None))
        if identity in gates:
            assert gates[identity].wait(timeout=5), f"completion gate timed out: {identity}"
        return execute(self, pool)

    def observed_record(self: outputs_contract._AnswerCollector, node_key: str, value: Any) -> None:
        nonlocal recorded
        record(self, node_key, value)
        if node_key not in {key for key, _ in order}:
            return
        assert node_key == order[recorded][0]
        recorded += 1
        if recorded < len(order):
            gates[order[recorded]].set()

    monkeypatch.setattr(_AnswerNode, "execute", gated_execute)
    monkeypatch.setattr(outputs_contract._AnswerCollector, "record", observed_record)


def node(key: str = "reply", *, kind: str = "llm", marked: bool = True, **config: Any) -> Node:
    """Declare a local LLM or react output with optional Answer marking."""
    field = config.get("field", "result" if kind == "react" else "response")
    if kind == "llm" and field != "response":
        kind = "react" if marked else "answer_fixture"
    return Node(
        key=key,
        type=kind,
        is_answer=marked,
        config={"extra_params": {"fixture": {"field": field, **config}}},
        inputs={"user_prompt": "fixture"} if kind in {"llm", "react"} else {},
        outputs=DEFAULT_NODE_OUTPUTS["llm"] if kind == "llm" else [FieldDef(key=field, type="json")],
    )


def definition(
    nodes: list[Node], *, edges: list[Edge] | None = None, outputs: list[FieldDef] | None = None
) -> WorkflowDefinition:
    """Build a chat graph with explicit declaration order."""
    return WorkflowDefinition(
        workflow_id="chat_answer",
        kind="chat",
        name="Answer",
        nodes=nodes,
        entry_point=nodes[0].key,
        edges=edges or [],
        outputs=outputs or [],
    )


def run(defn: WorkflowDefinition, query: str = "question") -> Any:
    """Execute a fresh real registry graph."""
    registry = WorkflowRegistry()
    registry.register_workflow(defn)
    return registry.execute_workflow(defn.workflow_id, {"query": query, "history": []})


@pytest.mark.parametrize(
    "nodes,outputs,code,path",
    [
        ([node(marked=False)], [], "ANSWER_OUTLET_MISSING", ["outputs"]),
        ([Node(key="bad", type="http", is_answer=True)], [], "ANSWER_OUTLET_INVALID", ["nodes", "0", "is_answer"]),
        ([node()], [FieldDef(key="answer", type="int")], "ANSWER_OUTLET_INVALID", ["outputs", "0"]),
        ([node()], [FieldDef(key="answer", type="str", required=False)], "ANSWER_OUTLET_INVALID", ["outputs", "0"]),
    ],
)
def test_save_answer_diagnostics(nodes: list[Node], outputs: list[FieldDef], code: str, path: list[str]) -> None:
    """Locate missing and invalid Answer declarations at save time."""
    issues = validate_definition(definition(nodes, outputs=outputs), ValidationContext()).issues
    assert any(issue.code == code and issue.path == tuple(path) for issue in issues)


@pytest.mark.parametrize("kind", ["llm", "react"])
def test_marked_text_is_returned_verbatim(kind: str) -> None:
    """Both supported node kinds retain whitespace around valid text."""
    result = run(definition([node(kind=kind, value="  original text\n")]))
    assert result.status == "success"
    assert result.output == {"answer": "  original text\n"}


@pytest.mark.parametrize("value", [None, 123, "", " \n"])
def test_invalid_field_answer_never_falls_back(value: Any) -> None:
    """Invalid declared fields fail despite an earlier valid marked node."""
    defn = definition(
        [node(value="fallback"), node("terminal", marked=False, field="answer", value=value)],
        edges=[Edge(source="reply", target="terminal")],
        outputs=[FieldDef(key="answer", type="str")],
    )
    result = run(defn)
    assert result.status == "failed"


def test_field_answer_has_priority() -> None:
    """The declared field overrides an otherwise valid marked result."""
    defn = definition(
        [node(value="fallback"), node("terminal", marked=False, field="answer", value="field")],
        edges=[Edge(source="reply", target="terminal")],
        outputs=[FieldDef(key="answer", type="str")],
    )
    assert run(defn).output == {"answer": "field"}


def test_missing_field_answer_never_falls_back() -> None:
    """Missing projected fields cannot fall back to completion records."""
    defn = definition([node()], outputs=[FieldDef(key="answer", type="str")])
    with pytest.raises(ValueError):
        outputs_contract.extract_answer(defn, {"output": {}, "answer_completions": [(1, "reply", "fallback")]})


@pytest.mark.parametrize("last", ["last", " ", None, 12])
def test_parallel_completion_order_and_failed_audit(last: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """Completion timing wins over declaration order and fails audit on invalid text."""
    _order_completions(monkeypatch, [("fast", None), ("slow", None)])
    defn = definition(
        [node("start", marked=False), node("slow", value=last), node("fast", value="first")],
        edges=[Edge(source="start", target="slow"), Edge(source="start", target="fast")],
    )
    recorder = _RecordingRecorder()
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(defn)
    result = registry.execute_workflow(defn.workflow_id, {"query": "q", "history": []})
    assert result.status == ("success" if last == "last" else "failed")
    assert recorder.finished[-1][1].status == result.status
    if result.status == "success":
        assert result.output == {"answer": "last"}


@pytest.mark.parametrize(
    "parallel,values,expected",
    [
        (False, ["one", "two", "three"], "three"),
        (True, ["one", "two", "three"], "one"),
        (False, ["one", "two", " "], None),
    ],
)
def test_loop_reentry_tracks_completion(
    parallel: bool, values: list[str], expected: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Serial and parallel loop instances share completion order within one run."""
    order = [2, 1, 0] if parallel else [0, 1, 2]
    _order_completions(monkeypatch, [("reply", index) for index in order])
    loop = Node(key="loop", type="loop", config={"body": ["reply"], "items": [1, 2, 3], "parallel": parallel})
    result = run(definition([loop, node(values=values)]))
    assert result.status == ("success" if expected else "failed")
    if expected:
        assert result.output == {"answer": expected}


def test_concurrent_and_sequential_runs_do_not_leak() -> None:
    """Concurrent contexts and subsequent empty loops have isolated candidates."""
    registry = WorkflowRegistry()
    defn = definition([node(barrier=True)])
    registry.register_workflow(defn)

    def execute(query: str) -> Any:
        return registry.execute_workflow(defn.workflow_id, {"query": query, "history": []})

    with ThreadPoolExecutor(max_workers=2) as workers:
        results = list(workers.map(execute, ["left", "right"]))
    assert [result.output for result in results] == [{"answer": "left"}, {"answer": "right"}]
    empty = definition([Node(key="loop", type="loop", config={"body": ["reply"], "items": []}), node()])
    registry.register_workflow(empty)
    assert execute("empty").status == "failed"


def test_conditional_branch_uses_only_executed_candidate() -> None:
    """Unchosen branches never supply a candidate."""
    defn = definition(
        [node("start", marked=False), node("chosen", value="chosen"), node("skipped", value="skipped")],
        edges=[
            Edge(source="start", target="chosen", condition={"op": "eq", "left": 1, "right": 1}),
            Edge(source="start", target="skipped", condition={"op": "eq", "left": 1, "right": 2}),
        ],
    )
    assert run(defn).output == {"answer": "chosen"}


def test_collector_is_reset_after_success_and_failure() -> None:
    """Finally restores the caller context even when Answer extraction fails."""
    for value in ("ok", " "):
        run(definition([node(value=value)]))
        assert outputs_contract._ANSWER_COLLECTOR.get() is None


def test_missing_marked_result_does_not_fall_back() -> None:
    """A successful node lacking its designated text invalidates earlier text."""
    defn = definition(
        [node(), node("last", field="other", value="not a response")], edges=[Edge(source="reply", target="last")]
    )
    assert run(defn).status == "failed"


def test_other_declared_chat_outputs_are_checked_before_answer() -> None:
    """A marked reply does not exempt additional required output fields."""
    defn = definition([node()], outputs=[FieldDef(key="required_extra", type="str")])
    assert run(defn).status == "failed"


@pytest.mark.parametrize("child_fails", [False, True])
def test_nested_task_restores_parent_collector(child_fails: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    """A real child run restores the chat collector before the next parent reply."""
    child = WorkflowDefinition(
        workflow_id="child_task",
        kind="task",
        entry_point="child",
        nodes=[
            node("child", value="child text"),
            Node(key="result", type="output", inputs={"response": {"ref": ["nodes", "child", "outputs", "response"]}}),
        ],
        edges=[Edge(source="child", target="result"), Edge(source="result", target="END")],
        outputs=[FieldDef(key="response", type="str")],
    )
    bridge = Node(
        key="bridge",
        type="subworkflow",
        config={"workflow_id": child.workflow_id, "version": 1, "inputs_mapping": {}},
        outputs=child.outputs,
    )
    parent = definition(
        [node("before", value="before"), bridge, node("after", value="after")],
        edges=[Edge(source="before", target="bridge"), Edge(source="bridge", target="after")],
    )
    seen: dict[str, Any] = {}
    execute = _AnswerNode.execute
    nested_execute = SubWorkflowNode.execute

    def observe_node(self: _AnswerNode, pool: VarPool) -> dict[str, Any]:
        seen[self.key] = outputs_contract._ANSWER_COLLECTOR.get()
        if self.key == "child" and child_fails:
            raise ValueError("deliberate child failure")
        return execute(self, pool)

    def observe_nested(self: SubWorkflowNode, pool: VarPool) -> dict[str, Any]:
        collector = outputs_contract._ANSWER_COLLECTOR.get()
        assert collector is seen["before"]
        assert collector is not None
        assert collector.snapshot({})["answer_completions"] == [(1, "before", "before")]
        try:
            return nested_execute(self, pool)
        except NestedWorkflowError:
            assert child_fails
            # Test-only recovery permits a later parent completion after failed child cleanup.
            return {"response": "recovered"}
        finally:
            seen["restored"] = outputs_contract._ANSWER_COLLECTOR.get()
            assert seen["restored"] is collector
            assert collector.snapshot({})["answer_completions"] == [(1, "before", "before")]

    monkeypatch.setattr(_AnswerNode, "execute", observe_node)
    monkeypatch.setattr(SubWorkflowNode, "execute", observe_nested)
    recorder = _RecordingRecorder()
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(child)
    registry.register_workflow(parent)
    result = registry.execute_workflow(parent.workflow_id, {"query": "question", "history": []})
    assert result.status == "success"
    assert result.output == {"answer": "after"}
    assert seen["child"] is not None and seen["child"] is not seen["before"]
    assert seen["after"] is seen["restored"] is seen["before"]
    assert seen["after"].snapshot({})["answer_completions"] == [(2, "after", "after")]
    assert [(result.workflow_id, result.status) for _, result in recorder.finished] == [
        (child.workflow_id, "failed" if child_fails else "success"),
        (parent.workflow_id, "success"),
    ]
    assert outputs_contract._ANSWER_COLLECTOR.get() is None
