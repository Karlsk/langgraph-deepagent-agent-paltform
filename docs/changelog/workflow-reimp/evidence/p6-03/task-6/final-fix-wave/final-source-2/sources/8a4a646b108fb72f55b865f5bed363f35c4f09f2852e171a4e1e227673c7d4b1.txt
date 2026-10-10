"""Host audit recorder behavior without a network or shared request session."""

from contextvars import copy_context
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.models.workflow_run import WorkflowNodeRunAsset, WorkflowRun
from app.services.workflow.db_run_recorder import DbRunRecorder
from app.workflow.models import ExecutionLog
from app.workflow.ports import NodeMeta, RunContext
from app.workflow.registry import RunResult

pytestmark = pytest.mark.unit


@pytest.fixture()
def recorder_and_engine():
    """Provide isolated in-memory audit tables for each unit example."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine, tables=[WorkflowRun.__table__, WorkflowNodeRunAsset.__table__])
    try:
        yield DbRunRecorder(lambda: Session(engine)), engine
    finally:
        engine.dispose()


def _result(run_id: str, output: dict, *, status: str = "success", error: str | None = None) -> RunResult:
    started = datetime.now(UTC)
    return RunResult(
        workflow_id="wf",
        run_id=run_id,
        output=output,
        execution_logs=[
            ExecutionLog(node_name="step", node_type="probe", input_data={}, output_data=output, execution_time_ms=1)
        ],
        started_at=started,
        finished_at=started + timedelta(milliseconds=12),
        status=status,
        error_message=error,
        root_run_id=run_id,
    )


def test_same_node_key_pairs_each_execution_context_exactly(recorder_and_engine) -> None:
    """Reverse completion order must not exchange two node row identities."""
    recorder, engine = recorder_and_engine
    recorder.start_run(RunContext(run_id="r", workflow_id="wf", root_run_id="r"))
    first = copy_context()
    second = copy_context()
    first.run(recorder.start_node, "r", "step", "probe", {"branch": "first"})
    second.run(recorder.start_node, "r", "step", "probe", {"branch": "second"})
    second.run(recorder.finish_node, "r", "step", {"branch": "second"}, "failed", NodeMeta(iteration_index=2))
    first.run(recorder.finish_node, "r", "step", {"branch": "first"}, None, NodeMeta(iteration_index=1))
    with Session(engine) as session:
        rows = list(session.exec(select(WorkflowNodeRunAsset).order_by(WorkflowNodeRunAsset.id)))
        assert len({row.id for row in rows}) == 2
        assert [(row.inputs["branch"], row.outputs["branch"], row.status, row.iteration_index) for row in rows] == [
            ("first", "first", "success", 1),
            ("second", "second", "failed", 2),
        ]


def test_finish_failure_keeps_running_row_and_clears_pending_handle(
    recorder_and_engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A failed finish leaves a running row and removes the local handle."""
    recorder, engine = recorder_and_engine
    recorder.start_run(RunContext(run_id="r", workflow_id="wf"))
    recorder.start_node("r", "step", "probe", {})
    real_commit = Session.commit

    def fail_commit(self: Session) -> None:
        raise RuntimeError("injected commit failure")

    monkeypatch.setattr(Session, "commit", fail_commit)
    with pytest.raises(RuntimeError, match="injected commit failure"):
        recorder.finish_node("r", "step", {}, None, NodeMeta())
    monkeypatch.setattr(Session, "commit", real_commit)
    with pytest.raises(LookupError):
        recorder.finish_node("r", "step", {}, None, NodeMeta())
    with Session(engine) as session:
        row = session.exec(select(WorkflowNodeRunAsset)).one()
        assert row.status == "running"


def test_run_and_node_use_distinct_short_lived_sessions() -> None:
    """Every transition opens its own Session instance."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine, tables=[WorkflowRun.__table__, WorkflowNodeRunAsset.__table__])
    sessions: list[Session] = []

    def make_session() -> Session:
        session = Session(engine)
        sessions.append(session)
        return session

    recorder = DbRunRecorder(make_session)
    recorder.start_run(RunContext(run_id="r", workflow_id="wf"))
    recorder.start_node("r", "step", "probe", {})
    recorder.finish_node("r", "step", {}, None, NodeMeta())
    recorder.finish_run("r", _result("r", {}))
    assert len(sessions) == 4 and len({id(session) for session in sessions}) == 4
    with Session(engine) as session:
        assert session.exec(select(WorkflowRun)).one().status == "success"
    engine.dispose()


class _Opaque:
    def __str__(self) -> str:
        return "password=opaque-canary"


def test_opaque_and_malformed_runtime_payloads_never_persist_secret_text(recorder_and_engine) -> None:
    """Opaque values and free text cannot evade audit redaction."""
    recorder, engine = recorder_and_engine
    recorder.start_run(RunContext(run_id="r", workflow_id="wf", input_data={"opaque": _Opaque()}))
    recorder.start_node("r", "step", "probe", {"nested": [{"note": "Authorization: Bearer free-text-canary"}]})
    recorder.finish_node("r", "step", {"opaque": _Opaque()}, None, NodeMeta(meta={"odd": {1: _Opaque()}}))
    with Session(engine) as session:
        run = session.exec(select(WorkflowRun)).one()
        node = session.exec(select(WorkflowNodeRunAsset)).one()
        assert "opaque-canary" not in str(run.input_data)
        assert "free-text-canary" not in str(node.inputs)
        assert "opaque-canary" not in str(node.outputs)
        assert "opaque-canary" not in str(node.meta)
        assert isinstance(node.meta["odd"]["1"], str)


@pytest.mark.parametrize(
    "payload",
    [
        "Authorization: Basic basic-canary",
        "Authorization: Bearer bearer-canary",
        'password: "two words colon-canary"',
        "password: 'two words single-colon-canary'",
        'password="two words equals-canary"',
        "password='two words single-equals-canary'",
        "db_password='two words prefixed-canary'",
    ],
)
def test_free_text_credentials_are_fully_removed_from_runtime_audit(recorder_and_engine, payload: str) -> None:
    """Auth schemes and quoted multiword values cannot leave a trailing secret."""
    recorder, engine = recorder_and_engine
    recorder.start_run(RunContext(run_id="r", workflow_id="wf", input_data={"note": payload}))
    recorder.start_node("r", "step", "probe", {"note": payload})
    recorder.finish_node("r", "step", {"note": payload}, payload, NodeMeta(meta={"note": payload}))
    recorder.finish_run("r", _result("r", {"note": payload}, status="failed", error=payload))
    with Session(engine) as session:
        run = session.exec(select(WorkflowRun)).one()
        node = session.exec(select(WorkflowNodeRunAsset)).one()
        persisted = str(
            (
                run.input_data,
                run.output_data,
                run.error_message,
                run.execution_logs,
                node.inputs,
                node.outputs,
                node.error,
                node.meta,
            )
        )
        assert "canary" not in persisted
