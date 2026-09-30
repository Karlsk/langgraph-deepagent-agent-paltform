"""Real detached host turns must serialize checkpoint history across coordinators."""

import asyncio
import hashlib
import os
import threading
from contextlib import asynccontextmanager
from typing import Any
from uuid import uuid4

import pytest
from langchain_core.language_models.fake_chat_models import FakeListChatModel
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg.rows import dict_row
from psycopg_pool import AsyncConnectionPool
from sqlalchemy import delete, text
from sqlalchemy.engine import make_url
from sqlmodel import Session, create_engine, select

from app.models.agent_assets import AgentApp
from app.models.workflow_definition import WorkflowDefinitionAsset, WorkflowVersionAsset
from app.models.workflow_run import WorkflowRun
from app.schemas.chat import Message
from app.services.agents import chat_service, chatflow_graph, runtime, workflow_bridge
from app.services.workflow.db_run_recorder import DbRunRecorder
from app.workflow import store
from app.workflow.ports import NodeDeps
from app.workflow.registry import WorkflowRegistry
from tests.unit.agents.test_chat_workflow_sse import host as _host  # noqa: F401

pytestmark = pytest.mark.integration


class _PrivateDsn(str):
    """Keep disposable credentials out of pytest fixture representations."""

    def __repr__(self) -> str:
        return "<private-test-dsn>"


@pytest.fixture
def pg_host(host, monkeypatch, tmp_path):
    """Only uniquely owned rows/threads in the explicitly identified test DB."""
    raw = os.environ.get("WORKFLOW_TEST_DATABASE_URL")
    assert raw, "explicit isolated database required"
    url = make_url(raw)
    assert (url.get_backend_name(), url.host, url.port, url.database, url.username) == (
        "postgresql",
        "127.0.0.1",
        15449,
        "workflow_fix01_test",
        "workflow_test",
    )
    engine = create_engine(url)
    workflow_id = "sse-" + uuid4().hex
    verified = False
    threads: list[str] = []
    workflow_ids = [workflow_id]
    try:
        with engine.connect() as connection:
            assert tuple(
                connection.execute(text("SELECT current_database(), current_user, inet_server_port()")).one()
            ) == ("workflow_fix01_test", "workflow_test", 5432)
            assert connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "w9e5c1a7f3d4"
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
        host.target.id = "p6-task8-" + uuid4().hex
        threads.append(host.target.id)
        host.app = AgentApp(
            id=1,
            name="pg-chat",
            engine="workflow",
            status="published",
            workflow_id=workflow_id,
            workflow_version=published.version,
        )
        host.pg_engine, host.pg_threads = engine, threads
        host.pg_workflows = workflow_ids
        host.pg_dsn = _PrivateDsn(url.set(drivername="postgresql").render_as_string(hide_password=False))
        yield host
    finally:
        workflow_bridge.reset_workflow_registry()
        if verified:
            with engine.begin() as connection:
                connection.execute(delete(WorkflowRun).where(WorkflowRun.session_id.in_(threads)))
                connection.execute(
                    delete(WorkflowDefinitionAsset).where(WorkflowDefinitionAsset.workflow_id.in_(workflow_ids))
                )
                connection.execute(
                    delete(WorkflowVersionAsset).where(WorkflowVersionAsset.workflow_id.in_(workflow_ids))
                )
        engine.dispose()


@asynccontextmanager
async def saver_for(host: Any, form: str):
    """Exercise both construction forms used by the app and integration callers."""
    async with AsyncPostgresSaver.from_conn_string(host.pg_dsn) as reader:
        await reader.setup()
        try:
            if form == "pool":
                async with AsyncConnectionPool(
                    host.pg_dsn,
                    min_size=1,
                    max_size=2,
                    open=False,
                    kwargs={"autocommit": True, "row_factory": dict_row},
                ) as pool:
                    yield AsyncPostgresSaver(pool), reader
            else:
                yield reader, reader
        finally:
            for thread_id in host.pg_threads:
                await reader.adelete_thread(thread_id)


def bind_runtime(host, saver, monkeypatch):
    """Bind an independent coordinator with real checkpointing and no external memory."""
    graph = chatflow_graph.build_chatflow_graph(
        host.app.workflow_id, saver, workflow_version=host.app.workflow_version
    )
    rt = runtime.WorkflowAppRuntime(app_cfg=host.app, graph=graph, checkpointer=saver, workflow_streaming=True)
    monkeypatch.setattr(rt, "_fire_memory_add", lambda *args: None)
    monkeypatch.setattr(rt, "_fire_context_record", lambda *args, **kwargs: None)
    return rt


@pytest.mark.parametrize("form", ["pool", "single"])
def test_overlapping_detached_turns_keep_both_checkpoint_pairs(pg_host, monkeypatch, form):
    """Losing whole-turn exclusion lets q2 finish then late q1 erase q2."""
    first_started, release_first = threading.Event(), threading.Event()
    original = chatflow_graph.execute_pinned_host_workflow

    def execute(workflow_id, version, payload, **kwargs):
        if payload["query"] == "q1":
            first_started.set()
            assert release_first.wait(60), "test must release first turn"
        return original(workflow_id, version, payload, **kwargs)

    monkeypatch.setattr(chatflow_graph, "execute_pinned_host_workflow", execute)

    async def run():
        async with saver_for(pg_host, form) as (saver, reader):
            # Independent runtime/graph objects share only database checkpoint identity.
            runtimes = [bind_runtime(pg_host, saver, monkeypatch) for _ in range(2)]

            async def get_runtime(*args, **kwargs):
                return runtimes.pop(0)

            monkeypatch.setattr(runtime, "get_runtime", get_runtime)
            first = await chat_service.start_chat_stream(
                pg_host.db, pg_host.target, [Message(role="user", content="q1")], user_id=1, username="owner"
            )
            first.disconnect()
            assert await asyncio.to_thread(first_started.wait, 30)
            second = await chat_service.start_chat_stream(
                pg_host.db, pg_host.target, [Message(role="user", content="q2")], user_id=1, username="owner"
            )
            second.disconnect()
            try:
                # Bounded scheduled overlap, not a two-business-node barrier that deadlocks a correct serial implementation.
                await asyncio.sleep(0.4)
            finally:
                release_first.set()
            await asyncio.wait_for(asyncio.gather(*chat_service._detached_tasks), 60)
            checkpoint = await reader.aget_tuple({"configurable": {"thread_id": pg_host.target.id}})
            assert checkpoint is not None
            assert [message.content for message in checkpoint.checkpoint["channel_values"]["messages"]] == [
                "q1",
                " answer \n",
                "q2",
                " answer \n",
            ]
            for bridge in (first, second):
                replay = await chat_service.get_task_updates(bridge.task_id, 0, pg_host.target.id)
                assert replay.replay_state == "complete"
                assert len([f for f in replay.events if f.type == "answer_final"]) == 1
                assert [(f.status, f.workflow_status) for f in replay.events if f.type == "done"] == [
                    ("success", "success")
                ]
            with Session(pg_host.pg_engine) as session:
                runs = session.exec(select(WorkflowRun).where(WorkflowRun.session_id == pg_host.target.id)).all()
                assert len(runs) == 2 and all(row.status == "success" for row in runs)

    try:
        asyncio.run(run())
    finally:
        release_first.set()


def test_lost_guard_connection_fences_old_writer_without_rerunning_old_business(pg_host, monkeypatch):
    """A replacement turn uses q2; the stale successful q1 cannot overwrite it."""
    first_finished, release_first, second_started = threading.Event(), threading.Event(), threading.Event()
    queries = []
    original = chatflow_graph.execute_pinned_host_workflow

    def execute(workflow_id, version, payload, **kwargs):
        queries.append(payload["query"])
        result = original(workflow_id, version, payload, **kwargs)
        if payload["query"] == "q1":
            first_finished.set()
            assert release_first.wait(60)
        else:
            second_started.set()
        return result

    monkeypatch.setattr(chatflow_graph, "execute_pinned_host_workflow", execute)

    async def run():
        async with saver_for(pg_host, "pool") as (saver, reader):
            runtimes = [bind_runtime(pg_host, saver, monkeypatch) for _ in range(2)]

            async def get_runtime(*args, **kwargs):
                return runtimes.pop(0)

            monkeypatch.setattr(runtime, "get_runtime", get_runtime)
            first = await chat_service.start_chat_stream(
                pg_host.db, pg_host.target, [Message(role="user", content="q1")], user_id=1, username="owner"
            )
            first.disconnect()
            assert await asyncio.to_thread(first_finished.wait, 30)
            key = int.from_bytes(hashlib.sha256(f"workflow-chat-turn:{pg_host.target.id}".encode()).digest()[:8])
            # Terminate only this unique test thread's granted lock owner.
            cursor = await reader.conn.execute(
                "SELECT pg_terminate_backend(pid) AS killed FROM pg_locks WHERE locktype = 'advisory' AND granted AND classid = %s AND objid = %s AND objsubid = 1",
                (key >> 32, key & 0xFFFFFFFF),
            )
            assert await cursor.fetchall() == [{"killed": True}]
            previous_pumps = set(chat_service._detached_tasks)
            second = await chat_service.start_chat_stream(
                pg_host.db, pg_host.target, [Message(role="user", content="q2")], user_id=1, username="owner"
            )
            second.disconnect()
            second_pumps = chat_service._detached_tasks - previous_pumps
            assert len(second_pumps) == 1
            second_pump = second_pumps.pop()
            try:
                saw_q2 = await asyncio.to_thread(second_started.wait, 20)
                if saw_q2:
                    # Await q2's own delivery/checkpoint completion while q1 remains held.
                    await asyncio.wait_for(asyncio.shield(second_pump), 30)
                    assert not release_first.is_set()
                    assert any(not task.done() for task in previous_pumps)
                    completed = await chat_service.get_task_updates(second.task_id, 0, pg_host.target.id)
                    assert completed.replay_state == "complete"
                    assert [(f.status, f.workflow_status) for f in completed.events if f.type == "done"] == [
                        ("success", "success")
                    ]
            finally:
                release_first.set()
            await asyncio.wait_for(asyncio.gather(*chat_service._detached_tasks), 60)
            assert saw_q2 and queries == ["q1", "q2"], "must never auto-resume the already executed old question"
            checkpoint = await reader.aget_tuple({"configurable": {"thread_id": pg_host.target.id}})
            assert checkpoint is not None
            assert [m.content for m in checkpoint.checkpoint["channel_values"]["messages"]] == [
                "q1",
                "q2",
                " answer \n",
            ]
            old = await chat_service.get_task_updates(first.task_id, 0, pg_host.target.id)
            new = await chat_service.get_task_updates(second.task_id, 0, pg_host.target.id)
            assert not any(f.type == "answer_final" for f in old.events)
            assert [(f.status, f.workflow_status) for f in old.events if f.type == "done"] == [("failed", "success")]
            assert [(f.status, f.workflow_status) for f in new.events if f.type == "done"] == [("success", "success")]
            with Session(pg_host.pg_engine) as session:
                rows = session.exec(select(WorkflowRun).where(WorkflowRun.session_id == pg_host.target.id)).all()
                assert len(rows) == 2 and all(row.status == "success" for row in rows)

    try:
        asyncio.run(run())
    finally:
        release_first.set()


def test_waiting_same_session_turns_do_not_starve_other_session_with_small_pool(pg_host, monkeypatch):
    """Blocked lock waiters must return pool slots so another session can finish."""
    first_started, release_first, other_finished = threading.Event(), threading.Event(), threading.Event()
    original = chatflow_graph.execute_pinned_host_workflow

    def execute(workflow_id, version, payload, **kwargs):
        if payload["query"] == "q1":
            first_started.set()
            assert release_first.wait(60)
        result = original(workflow_id, version, payload, **kwargs)
        if payload["query"] == "other":
            other_finished.set()
        return result

    monkeypatch.setattr(chatflow_graph, "execute_pinned_host_workflow", execute)

    async def run():
        async with saver_for(pg_host, "pool") as (saver, reader):

            async def get_runtime(*args, **kwargs):
                return bind_runtime(pg_host, saver, monkeypatch)

            monkeypatch.setattr(runtime, "get_runtime", get_runtime)
            first = await chat_service.start_chat_stream(
                pg_host.db, pg_host.target, [Message(role="user", content="q1")], user_id=1, username="owner"
            )
            first.disconnect()
            assert await asyncio.to_thread(first_started.wait, 30)
            for index in range(4):
                bridge = await chat_service.start_chat_stream(
                    pg_host.db,
                    pg_host.target,
                    [Message(role="user", content=f"waiter{index}")],
                    user_id=1,
                    username="owner",
                )
                bridge.disconnect()
            other = pg_host.target.model_copy(update={"id": "p6-task8-" + uuid4().hex})
            pg_host.pg_threads.append(other.id)
            bridge = await chat_service.start_chat_stream(
                pg_host.db, other, [Message(role="user", content="other")], user_id=1, username="owner"
            )
            bridge.disconnect()
            try:
                independent = await asyncio.to_thread(other_finished.wait, 20)
            finally:
                release_first.set()
            await asyncio.wait_for(asyncio.gather(*chat_service._detached_tasks), 60)
            assert independent, "another session must execute while q1 is held"
            state = await reader.aget_tuple({"configurable": {"thread_id": pg_host.target.id}})
            assert state is not None
            assert len(state.checkpoint["channel_values"]["messages"]) == 10

    try:
        asyncio.run(run())
    finally:
        release_first.set()
