"""Deterministic chat Answer contracts with local nodes and real graph scheduling."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import time
from typing import Any

import pytest

from app.workflow import graph_builder, outputs_contract
from app.workflow.dsl import Edge, FieldDef, Node, WorkflowDefinition
from app.workflow.nodes.base import BaseNode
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
        delay = self.config.get("delay", 0)
        time.sleep(delay * (3 - index) if index is not None else delay)
        value = self.config.get("value", pool.get_or(("input", "query")))
        if index is not None:
            value = self.config.get("values", ["first", "second", "third"])[index]
        return {self.config.get("field", "response"): value}


_BARRIER = Barrier(2)


@pytest.fixture(autouse=True)
def local_nodes(monkeypatch: pytest.MonkeyPatch) -> None:
    """Use real BaseNode runnables without external services."""
    real = graph_builder.create_node

    def factory(node: Node, **kwargs: Any) -> BaseNode:
        if node.type in {"llm", "react"}:
            return _AnswerNode(node.key, node.type, node.config, node.outputs, kwargs.get("deps"))
        return real(node, **kwargs)

    monkeypatch.setattr(graph_builder, "create_node", factory)


def node(key: str = "reply", *, kind: str = "llm", marked: bool = True, **config: Any) -> Node:
    """Declare a local LLM or react output with optional Answer marking."""
    field = config.get("field", "result" if kind == "react" else "response")
    return Node(
        key=key,
        type=kind,
        is_answer=marked,
        config={"field": field, **config},
        outputs=[FieldDef(key=field, type="json")],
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
def test_parallel_completion_order_and_failed_audit(last: Any) -> None:
    """Completion timing wins over declaration order and fails audit on invalid text."""
    defn = definition(
        [node("start", marked=False), node("slow", delay=0.08, value=last), node("fast", value="first")],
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
def test_loop_reentry_tracks_completion(parallel: bool, values: list[str], expected: str | None) -> None:
    """Serial and parallel loop instances share completion order within one run."""
    loop = Node(key="loop", type="loop", config={"body": ["reply"], "items": [1, 2, 3], "parallel": parallel})
    result = run(definition([loop, node(values=values, delay=0.03)]))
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
