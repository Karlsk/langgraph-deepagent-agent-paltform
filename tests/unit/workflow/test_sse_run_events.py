"""Run-scoped event identity at real workflow execution boundaries."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.models.workflow_run import WorkflowNodeRunAsset, WorkflowRun
from app.services.workflow.db_run_recorder import DbRunRecorder
from app.workflow import dsl
from app.workflow._events import use_run_event_sink
from app.workflow.ports import NodeDeps, NodeMeta, RunContext, RunEvent
from app.workflow.registry import RunResult, WorkflowRegistry
from tests.unit.workflow.test_graph_builder import make_definition, make_node
from tests.unit.workflow.test_p3_loop_audit import loop_definition
from tests.unit.workflow.test_registry_nesting import _inner_def, _outer_def
from tests.unit.workflow.test_registry_recorder import Recorder

pytestmark = pytest.mark.unit


class Sink:
    def __init__(self, fail: bool = False) -> None:
        """Capture events and optionally simulate an outage."""
        self.events: list[RunEvent] = []
        self.fail = fail

    def emit(self, event: RunEvent) -> None:
        self.events.append(event)
        if self.fail:
            raise RuntimeError("secret=event-canary")


def test_run_events_follow_recorder_calls() -> None:
    """Each event follows its matching audit call, with one paired node ID."""
    order: list[str] = []

    class OrderedRecorder(Recorder):
        def start_run(self, ctx: RunContext) -> None:
            order.append("audit_run_started")
            super().start_run(ctx)

        def start_node(self, run_id: str, node_key: str, node_type: str, inputs: dict) -> None:
            order.append("audit_node_started")
            super().start_node(run_id, node_key, node_type, inputs)

        def finish_node(
            self, run_id: str, node_key: str, outputs: dict | None, error: str | None, meta: NodeMeta
        ) -> None:
            order.append("audit_node_finished")
            super().finish_node(run_id, node_key, outputs, error, meta)

        def finish_run(self, run_id: str, result: RunResult) -> None:
            order.append("audit_run_finished")
            super().finish_run(run_id, result)

    class OrderedSink(Sink):
        def emit(self, event: RunEvent) -> None:
            order.append(event.type)
            super().emit(event)

    sink = OrderedSink()
    recorder = OrderedRecorder()
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(
        make_definition(
            outputs=[dsl.FieldDef(key="value", type=dsl.FieldType.str)],
            result_bindings={"a": {"value": {"ref": ["nodes", "a", "outputs", "value"]}}},
        )
    )
    with use_run_event_sink(sink):
        result = registry.execute_workflow("wf_test", {})
    assert result.status == "success"
    assert order == [
        "audit_run_started",
        "run_started",
        "audit_node_started",
        "node_started",
        "audit_node_finished",
        "node_finished",
        "audit_node_started",
        "node_started",
        "audit_node_finished",
        "node_finished",
        "audit_run_finished",
        "run_finished",
    ]
    started, finished = sink.events[1:3]
    assert started.execution_id and started.execution_id == finished.execution_id
    assert recorder.ends[0][4].execution_id == started.execution_id
    assert all(event.run_id == result.run_id and event.root_run_id == result.run_id for event in sink.events)
    assert sink.events[0].status == "running" and sink.events[-1].status == "success"
    assert sink.events[-1].workflow_id == "wf_test" and sink.events[-1].workflow_version == 1
    assert sink.events[2].outputs == {"value": "from_a"}


def test_repeated_node_and_loop_activation_ids_pair() -> None:
    """Parallel loop bodies and the synthetic loop each retain distinct activation IDs."""
    sink = Sink()
    recorder = Recorder()
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(loop_definition(parallel=True))
    with use_run_event_sink(sink):
        result = registry.execute_workflow("wf_test", {})
    assert result.status == "success"
    starts = [event for event in sink.events if event.type == "node_started"]
    ends = [event for event in sink.events if event.type == "node_finished"]
    assert len(starts) == len(ends) == 5
    ids = [event.execution_id for event in starts]
    assert all(ids) and len(set(ids)) == 5
    assert sorted(ids) == sorted(event.execution_id for event in ends)
    assert sorted(event.iteration_index for event in ends if event.node_key == "body_task") == [0, 1, 2]
    assert len([event for event in ends if event.node_key == "bounded_loop"]) == 1
    assert [event.node_key for event in ends] == [entry[1] for entry in recorder.ends]
    assert [event.execution_id for event in ends] == [entry[4].execution_id for entry in recorder.ends]
    assert sink.events[-1].type == "run_finished"


def test_fanout_subrun_and_overlap_isolation() -> None:
    """Nested runs inherit the root lineage, while parallel roots keep their own sink."""
    fanout_sink = Sink()
    fanout = WorkflowRegistry()
    fanout.register_workflow(
        make_definition(
            nodes=[make_node("a"), make_node("b"), make_node("c")],
            edges=[
                dsl.Edge(source="a", target="b"),
                dsl.Edge(source="a", target="c"),
                dsl.Edge(source="b", target="END"),
                dsl.Edge(source="c", target="END"),
            ],
        )
    )
    with use_run_event_sink(fanout_sink):
        assert fanout.execute_workflow("wf_test", {}).status == "success"
    fanout_starts = [event for event in fanout_sink.events if event.type == "node_started"]
    fanout_ends = [event for event in fanout_sink.events if event.type == "node_finished"]
    assert {event.node_key for event in fanout_starts} == {"a", "b", "c"}
    assert len({event.execution_id for event in fanout_starts}) == 3
    assert {event.execution_id for event in fanout_starts} == {event.execution_id for event in fanout_ends}

    registry = WorkflowRegistry()
    registry.register_workflow(_inner_def())
    registry.register_workflow(_outer_def("wf_outer", "wf_inner"))
    barrier = Barrier(2)

    def invoke() -> tuple[str, Sink]:
        sink = Sink()
        with use_run_event_sink(sink):
            barrier.wait()
            result = registry.execute_workflow("wf_outer", {})
        return result.run_id, sink

    with ThreadPoolExecutor(max_workers=2) as executor:
        first = executor.submit(invoke)
        second = executor.submit(invoke)
        pairs = [first.result(), second.result()]
    assert pairs[0][0] != pairs[1][0]
    for root_id, sink in pairs:
        assert len([event for event in sink.events if event.type == "run_started"]) == 2
        assert {event.root_run_id for event in sink.events} == {root_id}
        child = next(event for event in sink.events if event.type == "run_started" and event.run_id != root_id)
        assert child.parent_run_id == root_id and child.parent_node_key == "sub_1"
        assert sink.events[-1].run_id == root_id
    assert set(event.run_id for event in pairs[0][1].events).isdisjoint(event.run_id for event in pairs[1][1].events)


@pytest.mark.parametrize("failure", ["start_run", "start_node", "finish_node", "finish_run", "sink"])
def test_sink_or_recorder_error_does_not_change_result(failure: str) -> None:
    """Audit and event outages leave a successful business result intact."""
    recorder = Recorder(failure)
    sink = Sink(fail=failure == "sink")
    registry = WorkflowRegistry(recorder=recorder, deps=NodeDeps(event_sink=Sink()))
    registry.register_workflow(
        make_definition(
            outputs=[dsl.FieldDef(key="value", type=dsl.FieldType.str)],
            result_bindings={"a": {"value": {"ref": ["nodes", "a", "outputs", "value"]}}},
        )
    )
    with use_run_event_sink(sink):
        result = registry.execute_workflow("wf_test", {})
    assert result.status == "success" and result.output == {"value": "from_a"}
    assert [event.type for event in sink.events] == [
        "run_started",
        "node_started",
        "node_finished",
        "node_started",
        "node_finished",
        "run_finished",
    ]


def test_static_sink_and_scope_reset() -> None:
    """Direct runs use static injection; a request scope overrides it temporarily."""
    static = Sink()
    scoped = Sink()
    registry = WorkflowRegistry(deps=NodeDeps(event_sink=static))
    registry.register_workflow(make_definition())
    with use_run_event_sink(scoped):
        assert registry.execute_workflow("wf_test", {}).status == "success"
    assert registry.execute_workflow("wf_test", {}).status == "success"
    assert len(scoped.events) == len(static.events) == 4
    assert {event.run_id for event in scoped.events}.isdisjoint(event.run_id for event in static.events)


def test_execution_id_persists_in_existing_node_meta() -> None:
    """The host recorder stores the emitted activation ID in its existing JSON column."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine, tables=[WorkflowRun.__table__, WorkflowNodeRunAsset.__table__])
    recorder = DbRunRecorder(lambda: Session(engine))
    sink = Sink()
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(make_definition())
    with use_run_event_sink(sink):
        assert registry.execute_workflow("wf_test", {}).status == "success"
    with Session(engine) as session:
        row = session.exec(select(WorkflowNodeRunAsset)).one()
    started = next(event for event in sink.events if event.type == "node_started")
    assert row.meta["execution_id"] == started.execution_id
    engine.dispose()


def test_finished_event_redacts_sensitive_output_text() -> None:
    """Streaming node output must mask the same secret assignments as audit rows."""
    sink = Sink()
    registry = WorkflowRegistry()
    registry.register_workflow(
        make_definition(
            nodes=[
                dsl.Node(
                    key="a",
                    type="probe",
                    inputs={"note": "Authorization: Bearer private-canary"},
                    outputs=[dsl.FieldDef(key="note", type=dsl.FieldType.str)],
                ),
            ]
        )
    )
    with use_run_event_sink(sink):
        assert registry.execute_workflow("wf_test", {}).status == "success"
    finished = next(event for event in sink.events if event.type == "node_finished")
    assert "private-canary" not in str(finished.outputs)


def test_long_quoted_secret_masks_before_truncation_and_matches_audit() -> None:
    """A closing quote past the limit must not expose later words of a secret."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine, tables=[WorkflowRun.__table__, WorkflowNodeRunAsset.__table__])
    sink = Sink()
    registry = WorkflowRegistry(recorder=DbRunRecorder(lambda: Session(engine)))
    registry.register_workflow(
        make_definition(
            nodes=[
                make_node(
                    "a",
                    inputs={
                        "note": 'password: "prefix ' + "private-canary " * 1000 + '"',
                        "plain": "ordinary " * 1200,
                    },
                )
            ]
        )
    )
    with use_run_event_sink(sink):
        assert registry.execute_workflow("wf_test", {}).status == "success"
    finished = next(event for event in sink.events if event.type == "node_finished")
    with Session(engine) as session:
        row = session.exec(select(WorkflowNodeRunAsset)).one()
    assert finished.outputs == row.outputs
    assert "private-canary" not in str(finished.outputs)
    assert finished.outputs["note"] == "password: ***"
    assert finished.outputs["plain"] == ("ordinary " * 1200)[:10_000] + "...(truncated)"
    engine.dispose()


def test_failed_node_and_run_emit_failed_status_without_leaking_scope() -> None:
    """Output-contract failure closes both event pairs and resets the scoped sink."""
    sink = Sink()
    registry = WorkflowRegistry()
    registry.register_workflow(
        make_definition(
            nodes=[
                make_node(
                    "a",
                    outputs=[
                        dsl.FieldDef(key="value", type=dsl.FieldType.int),
                    ],
                )
            ]
        )
    )
    with use_run_event_sink(sink):
        result = registry.execute_workflow("wf_test", {})
    assert result.status == "failed"
    assert [event.type for event in sink.events] == [
        "run_started",
        "node_started",
        "node_finished",
        "run_finished",
    ]
    assert sink.events[2].status == sink.events[3].status == "failed"
    assert sink.events[2].execution_id == sink.events[1].execution_id
    assert "ContractMismatchError" in (sink.events[2].error or "")
    registry.execute_workflow("wf_test", {})
    assert len(sink.events) == 4
