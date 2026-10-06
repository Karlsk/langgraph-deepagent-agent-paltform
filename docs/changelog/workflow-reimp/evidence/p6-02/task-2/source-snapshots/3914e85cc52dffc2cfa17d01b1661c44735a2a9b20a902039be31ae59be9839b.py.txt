"""P5 task runs isolate VarPool state and persist the actual result/version."""

from pathlib import Path
from typing import Any

import pytest
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from app.models.workflow_run import WorkflowRun
from app.services.agents.workflow_bridge import _execute_current_workflow
from app.services.workflow.db_run_recorder import DbRunRecorder
from app.workflow import store
from app.workflow.nodes.python_node import PythonNode
from app.workflow.registry import WorkflowRegistry
from app.workflow.var_pool import VarPool
from tests.unit.workflow.p4_fixtures import leaf

pytestmark = pytest.mark.integration


def test_sequential_task_runs_start_without_previous_node_outputs(
    pg_engine: Engine, pg_session: Session, mirror_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Inspect the real node boundary twice, rather than inferring isolation from equal output."""
    store.save_definition(leaf(), session=pg_session)
    observed: list[dict[str, Any]] = []
    original = PythonNode.execute

    def observe(node: PythonNode, pool: VarPool) -> dict[str, Any]:
        observed.append(pool.snapshot())
        assert not pool.has(("nodes", "emit", "outputs", "value"))
        assert pool.get_or(("output", "value")) is None
        return original(node, pool)

    monkeypatch.setattr(PythonNode, "execute", observe)
    registry = WorkflowRegistry(recorder=DbRunRecorder(lambda: Session(pg_engine)))
    first = _execute_current_workflow(pg_session, registry, "child", {})
    second = _execute_current_workflow(pg_session, registry, "child", {})
    assert first.status == second.status == "success"
    assert first.output == second.output == {"value": "v1"}
    assert first.run_id != second.run_id
    assert len(observed) == 2
    first.output["value"] = "caller mutation"
    assert second.output == {"value": "v1"}
    runs = pg_session.exec(select(WorkflowRun).order_by(WorkflowRun.id)).all()
    assert [run.run_id for run in runs] == [first.run_id, second.run_id]
    assert all(run.status == "success" and run.workflow_version == 1 and run.kind == "task" for run in runs)
    assert all(run.input_data == {} and run.output_data == {"value": "v1"} for run in runs)


@pytest.mark.parametrize("bad_value", [123, None])
def test_task_output_contract_failure_records_selected_draft_version(
    pg_engine: Engine, pg_session: Session, mirror_dir: Path, bad_value: Any
) -> None:
    """A declared string with an invalid runtime value fails both execution and DB audit."""
    store.save_definition(leaf(), session=pg_session)
    published = store._publish_definition_committed(pg_session, "child", None)
    invalid = leaf()
    invalid.nodes[0].config["code"] = f"def main():\n    return {{'value': {bad_value!r}}}"
    store.save_definition(invalid, session=pg_session)
    registry = WorkflowRegistry(recorder=DbRunRecorder(lambda: Session(pg_engine)))
    result = _execute_current_workflow(pg_session, registry, "child", {})
    assert result.status == "failed"
    row = pg_session.exec(select(WorkflowRun)).one()
    assert row.run_id == result.run_id and row.status == "failed"
    assert row.workflow_version == published.version + 1 and row.kind == "task"
    assert row.error_message and result.error_message
    assert row.definition_snapshot and "status: draft" in row.definition_snapshot
