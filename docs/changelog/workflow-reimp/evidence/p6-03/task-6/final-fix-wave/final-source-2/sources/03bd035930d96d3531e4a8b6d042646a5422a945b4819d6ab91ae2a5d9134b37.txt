"""Real registry/host/checkpoint/audit paths across structural workflow shapes."""

import asyncio
import json
import threading

import pytest
from sqlmodel import Session, select

from app.models.workflow_run import WorkflowNodeRunAsset, WorkflowRun
from app.schemas.chat import Message
from app.services.agents import chat_service, chatflow_graph, runtime
from app.workflow import store
from app.workflow.dsl import Edge, FieldDef, FieldType, Node
from tests.integration.agents.test_chat_turn_isolation import (
    bind_runtime,
    pg_host,
    saver_for,
)
from tests.unit.agents.test_chat_workflow_sse import host as _host  # noqa: F401
from tests.unit.workflow.p4_fixtures import leaf

pytestmark = pytest.mark.integration

# Imported fixtures retain their guarded, uniquely owned database cleanup.
__all__ = ["pg_host"]


@pytest.mark.parametrize("shape", ["serial", "fanout", "serial_loop", "parallel_loop", "subflow"])
def test_overlapping_roots_match_live_replay_and_persisted_execution_identity(pg_host, monkeypatch, shape):
    """Structural instances stay paired and root-scoped across real detached hosts."""
    with Session(pg_host.pg_engine) as session:
        definition = store.load_definition(session, pg_host.app.workflow_id)
        reply = definition.nodes[0]
        step = leaf("unused").nodes[0].model_copy(update={"key": "step"})
        if shape == "serial":
            definition.nodes = [step, reply]
            definition.entry_point = "step"
            definition.edges = [Edge(source="step", target="reply")]
        elif shape == "fanout":
            left = step.model_copy(deep=True, update={"key": "left"})
            right = step.model_copy(deep=True, update={"key": "right"})
            definition.nodes = [step, left, right, reply]
            definition.entry_point = "step"
            definition.edges = [
                Edge(source=a, target=b)
                for a, b in (("step", "left"), ("step", "right"), ("left", "reply"), ("right", "reply"))
            ]
        elif shape.endswith("loop"):
            loop = Node(
                key="iterate",
                type="loop",
                config={"items": [1, 2], "body": ["step"], "parallel": shape == "parallel_loop"},
            )
            definition.nodes = [loop, step, reply]
            definition.entry_point = "iterate"
            definition.edges = [Edge(source="iterate", target="reply")]
        else:
            child = leaf(definition.workflow_id + "-child")
            pg_host.pg_workflows.append(child.workflow_id)
            store.save_definition(child, session=session)
            published_child = store._publish_definition_committed(session, child.workflow_id, None)
            call = Node(
                key="call",
                type="subworkflow",
                outputs=[FieldDef(key="value", type=FieldType.str)],
                config={"workflow_id": child.workflow_id, "version": published_child.version, "inputs_mapping": {}},
            )
            definition.nodes = [call, reply]
            definition.entry_point = "call"
            definition.edges = [Edge(source="call", target="reply")]
        definition.edges.append(Edge(source="reply", target="END"))
        store.save_definition(definition, session=session)
        published = store._publish_definition_committed(session, definition.workflow_id, None)
        pg_host.app.workflow_version = published.version
    barrier = threading.Barrier(2)
    original = chatflow_graph.execute_pinned_host_workflow

    def execute(*args, **kwargs):
        barrier.wait(timeout=5)
        return original(*args, **kwargs)

    monkeypatch.setattr(chatflow_graph, "execute_pinned_host_workflow", execute)

    async def run():
        async with saver_for(pg_host, "pool") as (saver, reader):

            async def get_runtime(*args, **kwargs):
                return bind_runtime(pg_host, saver, monkeypatch)

            monkeypatch.setattr(runtime, "get_runtime", get_runtime)
            other = pg_host.target.model_copy(update={"id": pg_host.target.id + "-other"})
            pg_host.pg_threads.append(other.id)

            async def consume(target):
                bridge = await chat_service.start_chat_stream(
                    pg_host.db, target, [Message(role="user", content="question")], user_id=1, username="owner"
                )
                live = [
                    json.loads(frame[6:])
                    async for frame in chat_service.stream_frames(bridge)
                    if frame.startswith("data: ")
                ]
                replay = await chat_service.get_task_updates(bridge.task_id, 0, target.id)
                assert [frame.model_dump(exclude_none=True) for frame in replay.events] == live
                assert replay.replay_state == "complete"
                assert live[-1]["status"] == live[-1]["workflow_status"] == "success"
                return live

            live_sets = await asyncio.gather(consume(pg_host.target), consume(other))
            root_ids = [frames[0]["run_id"] for frames in live_sets]
            assert root_ids[0] != root_ids[1]
            for target, frames, root_id in zip((pg_host.target, other), live_sets, root_ids, strict=True):
                starts = [f for f in frames if f["type"] == "node_started"]
                finishes = [f for f in frames if f["type"] == "node_finished"]
                assert {(f["run_id"], f["execution_id"]) for f in starts} == {
                    (f["run_id"], f["execution_id"]) for f in finishes
                }
                assert all(
                    f["root_run_id"] == root_id
                    for f in frames
                    if f["type"] in {"run_started", "run_finished", "node_started", "node_finished"}
                )
                assert len([f for f in frames if f["type"] == "answer_final"]) == 1
                if shape.endswith("loop"):
                    assert sorted(f["iteration_index"] for f in finishes if f["node_key"] == "step") == [0, 1]
                checkpoint = await reader.aget_tuple({"configurable": {"thread_id": target.id}})
                assert checkpoint is not None and len(checkpoint.checkpoint["channel_values"]["messages"]) == 2
                with Session(pg_host.pg_engine) as session:
                    runs = session.exec(select(WorkflowRun).where(WorkflowRun.root_run_id == root_id)).all()
                    assert len(runs) == (2 if shape == "subflow" else 1)
                    nodes = session.exec(
                        select(WorkflowNodeRunAsset).where(
                            WorkflowNodeRunAsset.run_id.in_([row.run_id for row in runs])
                        )
                    ).all()
                    assert {(row.run_id, row.meta["execution_id"]) for row in nodes} == {
                        (f["run_id"], f["execution_id"]) for f in finishes
                    }

    asyncio.run(run())
