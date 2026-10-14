"""Real task compilation publishes only formal bindings and preserves chat semantics."""

from typing import Any

import pytest
from langchain_core.messages import AIMessage

from app.workflow import graph_builder
from app.workflow.dsl import Edge, FieldDef, Node, WorkflowDefinition
from app.workflow.graph_builder import GraphBuilder, build_initial_state
from app.workflow.models import ContractMismatchError, WorkflowValidationError
from app.workflow.ports import NodeDeps
from app.workflow.state import create_state
from langgraph.graph import StateGraph, START, END

pytestmark = pytest.mark.unit


class _Model:
    def invoke(self, messages: Any, config: Any = None) -> AIMessage:
        return AIMessage(content='quoted "summary"\nnext line', response_metadata={"model_name": "offline"})


def _run(definition: WorkflowDefinition) -> dict[str, Any]:
    builder = GraphBuilder(deps=NodeDeps(chat_model_factory=lambda *_: _Model()))
    built = builder.build_graph(definition)
    return built.compiled_graph.invoke(
        build_initial_state(definition, {}, secrets_env={}),
        config={"recursion_limit": builder.recursion_limit(definition)},
    )


def test_terminal_business_node_is_rejected_as_an_unbound_task_result() -> None:
    """Task results cannot be guessed from a same-named terminal business value."""
    definition = WorkflowDefinition(
        workflow_id="no_projection",
        entry_point="llm",
        nodes=[Node(key="llm", type="llm", config={"provider_ref": "offline/model"}, inputs={"user_prompt": "hello"})],
        outputs=[FieldDef(key="response")],
    )
    with pytest.raises(WorkflowValidationError, match="OUTPUT_BINDING_INVALID"):
        _run(definition)


def test_only_output_nodes_write_task_result() -> None:
    """A renamed binding is the sole result; model and usage stay in node outputs."""
    definition = WorkflowDefinition(
        workflow_id="formal_output",
        entry_point="llm",
        nodes=[
            Node(key="llm", type="llm", config={"provider_ref": "offline/model"}, inputs={"user_prompt": "hello"}),
            Node(
                key="out",
                type="output",
                inputs={"summary": {"ref": ["nodes", "llm", "outputs", "response"]}},
                outputs=[FieldDef(key="summary")],
            ),
        ],
        edges=[Edge(source="llm", target="out"), Edge(source="out", target="END")],
        outputs=[FieldDef(key="summary")],
        ui_layout={"outputs": [{"source": "llm", "fields": [{"key": "response"}]}]},
    )
    result = _run(definition)
    assert result["output"] == {"summary": 'quoted "summary"\nnext line'}
    assert set(result["nodes__llm__outputs"]) == {"response", "model", "tokens"}
    assert result["nodes__out__outputs"] == result["output"]


def test_parallel_distinct_formal_fields_merge() -> None:
    """Independent formal exits merge disjoint fields without a LastValue conflict."""
    definition = WorkflowDefinition(
        workflow_id="parallel_output",
        entry_point="start",
        nodes=[
            Node(
                key="start",
                type="python",
                config={"code": 'def main():\n    return {"ready": True}'},
                outputs=[FieldDef(key="ready", type="bool")],
            ),
            Node(key="a", type="output", inputs={"summary": "ok"}, outputs=[FieldDef(key="summary")]),
            Node(key="b", type="output", inputs={"count": 0}, outputs=[FieldDef(key="count", type="int")]),
        ],
        edges=[Edge(source="start", target="a"), Edge(source="start", target="b")],
        outputs=[FieldDef(key="summary"), FieldDef(key="count", type="int")],
    )
    assert _run(definition)["output"] == {"summary": "ok", "count": 0}


@pytest.mark.parametrize("invalid", ["chat", "successor", "body", "cycle", "config"])
def test_output_node_rejects_invalid_location_or_config(invalid: str) -> None:
    """Formal output is an empty-config task outer exit, never repeatable business logic."""
    definition = WorkflowDefinition(
        workflow_id="bad_output",
        entry_point="out",
        nodes=[Node(key="out", type="output", inputs={"summary": "ok"}, outputs=[FieldDef(key="summary")])],
        outputs=[FieldDef(key="summary")],
    )
    if invalid == "chat":
        definition.kind = "chat"
    elif invalid == "config":
        definition.nodes[0].config = {"ignored": True}
    elif invalid == "successor":
        definition.nodes.append(Node(key="later", type="llm", inputs={"user_prompt": "hi"}))
        definition.edges = [Edge(source="out", target="later")]
    elif invalid == "body":
        definition.nodes.append(Node(key="loop", type="loop", config={"body": ["out"], "items": [1]}))
        definition.entry_point = "loop"
    else:
        definition.edges = [
            Edge(source="out", target="out", condition={"op": "truthy", "left": True}),
            Edge(source="out", target="END", condition={"op": "truthy", "left": False}),
        ]
    with pytest.raises((ValueError, WorkflowValidationError)):
        GraphBuilder().build_graph(definition)


def test_task_reducer_rejects_even_identical_repeat_while_chat_replaces_owned_fields() -> None:
    """Private task conflict defense must not break chat's repeated answer projection."""
    from_state = WorkflowDefinition(
        workflow_id="reducers", entry_point="n", nodes=[Node(key="n", type="llm", inputs={"user_prompt": "hi"})]
    )
    builder = StateGraph(create_state(from_state))
    builder.add_node("n", lambda _: {})
    builder.add_edge(START, "n")
    builder.add_edge("n", END)
    task = builder.compile()
    reducer = task.channels["output"].operator
    assert reducer({"summary": "ok"}, {"count": 0}) == {"summary": "ok", "count": 0}
    with pytest.raises(ContractMismatchError):
        reducer({"summary": "ok"}, {"summary": "ok"})
    from_state.kind = "chat"
    builder = StateGraph(create_state(from_state))
    builder.add_node("n", lambda _: {})
    builder.add_edge(START, "n")
    builder.add_edge("n", END)
    chat = builder.compile()
    assert chat.channels["output"].operator({"answer": "old", "other": 0}, [["answer"], {"answer": "new"}]) == {
        "answer": "new",
        "other": 0,
    }


def test_output_default_business_successor_is_rejected() -> None:
    """Effective compiler fallback edges cannot let an output exit schedule business nodes."""
    definition = WorkflowDefinition(
        workflow_id="fallback",
        entry_point="out",
        nodes=[
            Node(key="out", type="output", inputs={"value": "ok"}),
            Node(
                key="later",
                type="python",
                config={"code": "def main(): return {'value': 'later'}"},
                outputs=[FieldDef(key="value")],
            ),
        ],
        edges=[Edge(source="out", target="END", condition={"op": "truthy", "left": False})],
    )
    with pytest.raises(WorkflowValidationError, match="business successor"):
        GraphBuilder(no_match_policy="default").build_graph(definition, default_edges={"out": "later"})


def test_only_dsl_output_type_can_publish_even_if_runtime_node_mislabels_itself(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Factory labels do not grant publication to a business node."""
    from_dsl = WorkflowDefinition(
        workflow_id="label",
        entry_point="business",
        nodes=[
            Node(
                key="business",
                type="python",
                config={"code": "def main(): return {'value': 'business'}", "sandboxed": False},
                outputs=[FieldDef(key="value")],
            ),
        ],
    )
    original = graph_builder.create_node

    def mislabeled(node: Node, **kwargs: Any) -> Any:
        runtime = original(node, **kwargs)
        runtime.node_type = "output"
        return runtime

    monkeypatch.setattr(graph_builder, "create_node", mislabeled)
    result = _run(from_dsl)
    assert result["output"] == {}
    assert result["nodes__business__outputs"] == {"value": "business"}
