"""Chatflow turns persist independent root and nested audit rows in the guarded DB."""

import asyncio

import pytest
from langchain_core.messages import HumanMessage
from langgraph.checkpoint.memory import MemorySaver
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from app.models.workflow_run import WorkflowRun
from app.services.agents import workflow_bridge
from app.services.agents.chatflow_graph import build_chatflow_graph
from app.services.agents.runtime import WorkflowAppRuntime
from app.services.workflow.db_run_recorder import DbRunRecorder
from app.workflow import dsl, store
from app.workflow.registry import WorkflowRegistry
from tests.unit.agents.test_workflow_runtime import _make_app
from tests.unit.workflow.test_graph_builder import make_definition, make_node
from tests.unit.workflow.test_registry_nesting import _outer_def

pytestmark = pytest.mark.integration


def test_chat_turns_and_stream_persist_owned_nested_run_trees(
    pg_engine: Engine, pg_session: Session, mirror_dir: object, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Both invoke paths write one root per turn and carry its identity into children."""
    child = make_definition(
        workflow_id="chat-child",
        nodes=[make_node("a", inputs={"value": "ok"})],
        outputs=[dsl.FieldDef(key="value", type=dsl.FieldType.str)],
        result_bindings={"a": {"value": {"ref": ["nodes", "a", "outputs", "value"]}}},
    )
    parent = _outer_def("chat-root", "chat-child")
    parent.kind = "chat"
    parent.nodes = [parent.nodes[0]]
    parent.nodes[0].outputs = child.outputs
    parent.features.memory = dsl.MemoryConfig(enabled=True, strategy="full")
    answer = dsl.FieldDef(key="answer", type=dsl.FieldType.str)
    parent.outputs = [answer]
    parent.nodes.append(
        dsl.Node(
            key="reply",
            type="python",
            outputs=[answer],
            inputs={"value": {"ref": ["nodes", "sub_1", "outputs", "value"]}, "history": {"ref": ["sys", "history"]}},
            config={
                "sandboxed": False,
                "code": "def main(value, history):\n    return {'answer': value + ':' + str(len(history))}",
            },
        )
    )
    parent.edges = [dsl.Edge(source="sub_1", target="reply"), dsl.Edge(source="reply", target="END")]
    store.save_definition(child, session=pg_session)
    published_child = store._publish_definition_committed(pg_session, "chat-child", None)
    parent.nodes[0].config["version"] = published_child.version
    store.save_definition(parent, session=pg_session)
    published_root = store._publish_definition_committed(pg_session, "chat-root", None)

    registry = WorkflowRegistry(recorder=DbRunRecorder(lambda: Session(pg_engine)))
    monkeypatch.setattr(workflow_bridge.database_service, "engine", pg_engine)
    workflow_bridge.set_workflow_registry(registry)
    saver = MemorySaver()
    graph = build_chatflow_graph("chat-root", saver, workflow_version=published_root.version)
    runtime = WorkflowAppRuntime(
        app_cfg=_make_app(workflow_id="chat-root", workflow_version=published_root.version),
        graph=graph,
        checkpointer=saver,
    )
    config = runtime._build_config("session-a", "17", "ada")

    async def three_turns() -> None:
        first = await runtime._run({"messages": [HumanMessage(content="hello")]}, config)
        second = await runtime._run({"messages": [HumanMessage(content="next")]}, config)
        assert first["messages"][-1].content == "ok:0"
        assert second["messages"][-1].content == "ok:2"
        chunks = [chunk async for chunk in runtime._stream({"messages": [HumanMessage(content="streamed")]}, config)]
        assert len(chunks) == 1 and chunks[0].content == "ok:4"

    try:
        asyncio.run(three_turns())
    finally:
        workflow_bridge.reset_workflow_registry()

    with Session(pg_engine) as session:
        runs = session.exec(select(WorkflowRun).order_by(WorkflowRun.id)).all()
    roots = [run for run in runs if run.parent_run_id is None]
    children = [run for run in runs if run.parent_run_id is not None]
    assert len(roots) == len(children) == 3
    assert len({run.run_id for run in roots}) == 3
    assert [run.session_id for run in roots] == ["session-a"] * 3
    assert all(run.created_by == "ada" and run.trigger == "chat" and run.mode == "release" for run in roots)
    assert all(run.kind == "chat" and run.status == "success" for run in roots)
    assert [run.input_data for run in roots] == [{"query": query} for query in ("hello", "next", "streamed")]
    assert all(run.workflow_version == published_root.version for run in roots)
    assert all(run.workflow_version == published_child.version for run in children)
    for root, child_run in zip(roots, children, strict=True):
        assert child_run.session_id == root.session_id
        assert child_run.created_by == root.created_by
        assert child_run.trigger == "subworkflow"
        assert child_run.parent_run_id == root.run_id == child_run.root_run_id
        assert child_run.trace_id == root.trace_id and root.trace_id
