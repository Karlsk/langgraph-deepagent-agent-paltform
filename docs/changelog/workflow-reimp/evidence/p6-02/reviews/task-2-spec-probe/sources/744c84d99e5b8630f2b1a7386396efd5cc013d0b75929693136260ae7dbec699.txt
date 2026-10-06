"""Guarded PostgreSQL acceptance of detached chat wrapper checkpoints and audit."""

import asyncio
import os
from uuid import uuid4

import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langchain_core.messages import AIMessage
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from sqlalchemy import delete, text
from sqlalchemy.engine import make_url
from sqlmodel import Session, create_engine, select

from app.models.agent_assets import AgentApp
from app.models.workflow_definition import WorkflowDefinitionAsset, WorkflowVersionAsset
from app.models.workflow_run import WorkflowRun
from app.services.agents import chat_service, chatflow_graph, runtime, workflow_bridge
from app.services.workflow.db_run_recorder import DbRunRecorder
from app.workflow import store
from app.workflow.ports import NodeDeps
from app.workflow.registry import WorkflowRegistry
from tests.unit.agents.test_chat_workflow_sse import host as _host  # noqa: F401 — offline host fixture

pytestmark = pytest.mark.integration


def test_disconnect_before_iteration_persists_one_turn_and_success_audit(host, monkeypatch, tmp_path) -> None:
    """Actual product pump, registry, published pin and PostgreSQL saver execute once."""
    raw = os.environ.get("WORKFLOW_TEST_DATABASE_URL")
    assert raw, "explicit isolated workflow PostgreSQL URL required"
    url = make_url(raw)
    assert (url.get_backend_name(), url.host, url.port, url.database, url.username) == (
        "postgresql",
        "127.0.0.1",
        15449,
        "workflow_fix01_test",
        "workflow_test",
    ), "isolated PostgreSQL endpoint required"
    engine = create_engine(url)
    workflow_id = "sse-" + uuid4().hex
    thread_id = "p6-task5-" + uuid4().hex
    verified = False
    try:
        with engine.connect() as connection:
            assert tuple(
                connection.execute(text("SELECT current_database(), current_user, inet_server_port()")).one()
            ) == ("workflow_fix01_test", "workflow_test", 5432), "live isolated PostgreSQL identity required"
        verified = True
        monkeypatch.setattr(store, "user_workflow_dir", lambda: tmp_path)
        monkeypatch.setattr(workflow_bridge.database_service, "engine", engine)
        definition = host.definition.model_copy(deep=True, update={"workflow_id": workflow_id})
        with Session(engine) as session:
            store.save_definition(definition, session=session)
            published = store._publish_definition_committed(session, workflow_id, None)
        registry = WorkflowRegistry(
            deps=NodeDeps(chat_model_factory=lambda *_: FakeListChatModel(responses=[" answer \n"])),
            recorder=DbRunRecorder(lambda: Session(engine)),
        )
        workflow_bridge.set_workflow_registry(registry)
        monkeypatch.setattr(
            chatflow_graph, "_load_published_chat_snapshot", workflow_bridge._load_published_chat_snapshot
        )
        monkeypatch.setattr(
            chatflow_graph, "execute_pinned_host_workflow", workflow_bridge.execute_pinned_host_workflow
        )
        monkeypatch.setattr(chatflow_graph, "Session", Session)
        host.target.id = thread_id
        app = AgentApp(
            id=1,
            name="pg-chat",
            engine="workflow",
            status="published",
            workflow_id=workflow_id,
            workflow_version=published.version,
        )
        conninfo = url.set(drivername="postgresql").render_as_string(hide_password=False)

        async def run() -> None:
            async with AsyncPostgresSaver.from_conn_string(conninfo) as saver:
                await saver.setup()
                try:
                    graph = chatflow_graph.build_chatflow_graph(workflow_id, saver, workflow_version=published.version)
                    rt = runtime.WorkflowAppRuntime(
                        app_cfg=app, graph=graph, checkpointer=saver, workflow_streaming=True
                    )
                    monkeypatch.setattr(rt, "_fire_memory_add", lambda *args: None)
                    monkeypatch.setattr(rt, "_fire_context_record", lambda *args, **kwargs: None)

                    async def get_runtime(*args, **kwargs):
                        return rt

                    monkeypatch.setattr(runtime, "get_runtime", get_runtime)
                    bridge = await chat_service.start_chat_stream(
                        host.db, host.target, host.messages, user_id=1, username="owner"
                    )
                    # The response iterator has never been constructed or advanced.
                    bridge.disconnect()
                    await asyncio.gather(*chat_service._detached_tasks)
                    replay = await chat_service.get_task_updates(bridge.task_id, 0, thread_id)
                    assert replay.replay_state == "complete"
                    assert [f.content for f in replay.events if f.type == "answer_final"] == [" answer \n"]
                    async with AsyncPostgresSaver.from_conn_string(conninfo) as reader:
                        checkpoint = await reader.aget_tuple({"configurable": {"thread_id": thread_id}})
                        assert checkpoint is not None
                        messages = checkpoint.checkpoint["channel_values"]["messages"]
                        assert len(messages) == 2
                        assert [m.content for m in messages if isinstance(m, AIMessage)] == [" answer \n"]
                    with Session(engine) as session:
                        runs = session.exec(select(WorkflowRun).where(WorkflowRun.session_id == thread_id)).all()
                        assert len(runs) == 1 and runs[0].status == "success"
                        assert runs[0].run_id == replay.run_id
                finally:
                    await saver.adelete_thread(thread_id)

        asyncio.run(run())
    finally:
        workflow_bridge.reset_workflow_registry()
        if verified:
            with engine.begin() as connection:
                connection.execute(delete(WorkflowRun).where(WorkflowRun.session_id == thread_id))
                connection.execute(
                    delete(WorkflowDefinitionAsset).where(WorkflowDefinitionAsset.workflow_id == workflow_id)
                )
                connection.execute(delete(WorkflowVersionAsset).where(WorkflowVersionAsset.workflow_id == workflow_id))
        engine.dispose()
