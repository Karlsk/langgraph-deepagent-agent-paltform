"""Real LangGraph workers pair recorder rows against the guarded PostgreSQL."""

import pytest
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from app.models.workflow_run import WorkflowNodeRunAsset, WorkflowRun
from app.services.workflow.db_run_recorder import DbRunRecorder
from app.workflow import dsl
from app.workflow.registry import WorkflowRegistry
from tests.unit.workflow.test_graph_builder import make_definition, make_node
from tests.unit.workflow.test_registry_nesting import _outer_def

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("fail", [False, True])
def test_real_registry_root_child_rows_close_and_preserve_lineage(pg_engine: Engine, fail: bool) -> None:
    """Context-local row pairing survives nested LangGraph worker invocation."""
    registry = WorkflowRegistry(recorder=DbRunRecorder(lambda: Session(pg_engine)))
    child = make_definition(
        workflow_id="child",
        inputs=[dsl.FieldDef(key="child_name", type=dsl.FieldType.str)],
        nodes=[make_node("a", inputs={"value": 7 if fail else {"ref": ["input", "child_name"]}})],
        outputs=[dsl.FieldDef(key="value", type=dsl.FieldType.str)],
        result_bindings={"a": {"value": {"ref": ["nodes", "a", "outputs", "value"]}}},
    )
    parent = _outer_def("parent", "child")
    parent.nodes[0].config["inputs_mapping"] = {"child_name": "Ada"}
    registry.register_workflow(child)
    registry.register_workflow(parent)
    result = registry.execute_workflow("parent", {})
    expected = "failed" if fail else "success"
    assert result.status == expected
    with Session(pg_engine) as session:
        root = session.exec(select(WorkflowRun).where(WorkflowRun.run_id == result.run_id)).one()
        child_run = session.exec(select(WorkflowRun).where(WorkflowRun.parent_run_id == result.run_id)).one()
        nodes = session.exec(select(WorkflowNodeRunAsset)).all()
        assert len(nodes) == (2 if fail else 4)
        by_key = {node.node_key: node for node in nodes}
        assert root.status == child_run.status == by_key["a"].status == by_key["sub_1"].status == expected
        assert child_run.run_id != root.run_id == child_run.root_run_id
        assert child_run.parent_node_key == "sub_1"
        assert root.trace_id == child_run.trace_id and root.trace_id
        assert by_key["sub_1"].sub_run_id == child_run.run_id
        assert by_key["a"].run_id == child_run.run_id
        assert child_run.input_data == {"child_name": "Ada"}
        assert all(node.finished_at is not None for node in nodes)
        assert all(
            set(node.meta) == {"execution_id"}
            and isinstance(node.meta["execution_id"], str)
            and node.meta["execution_id"]
            for node in nodes
        )
        assert len({node.meta["execution_id"] for node in nodes}) == len(nodes)
