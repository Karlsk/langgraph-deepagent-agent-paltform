"""Cross-path P4 acceptance against the guarded disposable PostgreSQL database."""

from pathlib import Path

import pytest
import yaml
from sqlalchemy.engine import Engine
from sqlmodel import Session, create_engine, select

from app.models.workflow_definition import WorkflowVersionAsset
from app.models.workflow_run import WorkflowNodeRunAsset, WorkflowRun
from app.services.agents import workflow_bridge
from app.services.workflow.db_run_recorder import DbRunRecorder
from app.workflow import dsl, store
from app.workflow.ports import RunContext
from app.workflow.registry import WorkflowRegistry
from tests.unit.workflow.p4_fixtures import caller, leaf

pytestmark = pytest.mark.integration

_LOOP_FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "workflow" / "fix01"


def test_host_pin_and_real_audit_share_bounded_pool(pg_engine: Engine, mirror_dir: Path) -> None:
    """Host snapshot lookup must release its connection before recorder workers start."""
    with Session(pg_engine) as session:
        store.save_definition(leaf(value="old"), session=session)
        store.save_definition(caller(pin=None), session=session)
        store.save_definition(leaf(value="new"), session=session)

    bounded = create_engine(pg_engine.url, pool_size=1, max_overflow=0, pool_timeout=0.25)
    try:
        registry = WorkflowRegistry(recorder=DbRunRecorder(lambda: Session(bounded)))
        with Session(bounded) as session:
            result = workflow_bridge._execute_current_workflow(
                session,
                registry,
                "parent",
                {},
                run_ctx=RunContext(
                    run_id="p4-bounded-root", workflow_id="parent", session_id="p4-session", trace_id="a" * 32
                ),
            )
        assert result.status == "success", result.error_message
        assert result.output == {"value": "old"}
        with Session(pg_engine) as session:
            parent = store.load_definition(session, "parent")
            assert next(node for node in parent.nodes if node.key == "call_child").config["version"] == 1
            root = session.exec(select(WorkflowRun).where(WorkflowRun.run_id == result.run_id)).one()
            child = session.exec(select(WorkflowRun).where(WorkflowRun.parent_run_id == result.run_id)).one()
            nodes = session.exec(
                select(WorkflowNodeRunAsset).where(WorkflowNodeRunAsset.run_id == result.run_id)
            ).all()
            old_snapshot = session.exec(
                select(WorkflowVersionAsset).where(
                    WorkflowVersionAsset.workflow_id == "child", WorkflowVersionAsset.version == 1
                )
            ).one()
            assert root.status == child.status == "success"
            assert child.workflow_version == 1
            assert child.root_run_id == root.run_id
            assert child.trace_id == root.trace_id == "a" * 32
            assert child.session_id == root.session_id == "p4-session"
            assert yaml.safe_load(child.definition_snapshot) == yaml.safe_load(old_snapshot.body)
            assert next(node for node in nodes if node.node_key == "call_child").sub_run_id == child.run_id
    finally:
        bounded.dispose()


@pytest.mark.parametrize("parent_parallel", [False, True])
@pytest.mark.parametrize("child_parallel", [False, True])
def test_pinned_loop_composition_persists_independent_runs(
    pg_engine: Engine, mirror_dir: Path, parent_parallel: bool, child_parallel: bool
) -> None:
    """All Fix-01 loop schedules keep child inputs, cursors and run trees separate."""
    child = dsl.load_dsl_from_yaml(_LOOP_FIXTURES / "task_child_loop.yaml")
    parent = dsl.load_dsl_from_yaml(_LOOP_FIXTURES / "task_parent_loop.yaml")
    child.nodes[0].config["parallel"] = child_parallel
    parent.nodes[0].config["parallel"] = parent_parallel
    with Session(pg_engine) as session:
        store.save_definition(child, session=session)
        store.save_definition(parent, session=session)
    registry = WorkflowRegistry(recorder=DbRunRecorder(lambda: Session(pg_engine)))
    with Session(pg_engine) as session:
        result = workflow_bridge._execute_current_workflow(session, registry, parent.workflow_id, {})
    assert result.status == "success", result.error_message
    collected = result.output["collected"]
    assert len(collected) == 2
    for index, entry in enumerate(collected):
        assert entry["iteration_index"] == index
        after = entry["outputs"]["after"]
        assert (after["index"], after["item"]) == (index, f"p{index}")
        assert after["child"] == [
            {"iteration_index": n, "outputs": {"after": {"index": n, "item": f"c{n}", "parent": f"p{index}"}}}
            for n in range(3)
        ]
    with Session(pg_engine) as session:
        children = session.exec(select(WorkflowRun).where(WorkflowRun.parent_run_id == result.run_id)).all()
        assert len(children) == 2
        assert {str(child_run.input_data["parent_item"]) for child_run in children} == {"p0", "p1"}
        assert all(set(child_run.input_data) == {"parent_item"} for child_run in children)
        assert all(child_run.status == "success" and child_run.workflow_version == 1 for child_run in children)
        assert all(child_run.root_run_id == result.run_id for child_run in children)
        callers = session.exec(
            select(WorkflowNodeRunAsset).where(
                WorkflowNodeRunAsset.run_id == result.run_id, WorkflowNodeRunAsset.node_key == "sub"
            )
        ).all()
        assert {node.sub_run_id for node in callers} == {child_run.run_id for child_run in children}
        assert all(node.status == "success" for node in callers)


def test_child_output_contract_failure_propagates_to_parent_audit(pg_engine: Engine, mirror_dir: Path) -> None:
    """A child returning no declared output fails both runs and the caller node."""
    child = leaf()
    child.nodes[0].config["code"] = "def main():\n    return {}"
    with Session(pg_engine) as session:
        store.save_definition(child, session=session)
        store.save_definition(caller(), session=session)
    registry = WorkflowRegistry(recorder=DbRunRecorder(lambda: Session(pg_engine)))
    with Session(pg_engine) as session:
        result = workflow_bridge._execute_current_workflow(session, registry, "parent", {})
    assert result.status == "failed"
    assert result.output == {}
    with Session(pg_engine) as session:
        root = session.exec(select(WorkflowRun).where(WorkflowRun.run_id == result.run_id)).one()
        child_run = session.exec(select(WorkflowRun).where(WorkflowRun.parent_run_id == result.run_id)).one()
        caller_node = session.exec(
            select(WorkflowNodeRunAsset).where(
                WorkflowNodeRunAsset.run_id == result.run_id, WorkflowNodeRunAsset.node_key == "call_child"
            )
        ).one()
        assert root.status == child_run.status == caller_node.status == "failed"
        assert caller_node.sub_run_id == child_run.run_id
        assert child_run.output_data == root.output_data == {}


def test_pinned_optional_empty_output_replaces_stale_value(pg_engine: Engine, mirror_dir: Path) -> None:
    """Node values never project into a task result without an executed formal output."""
    optional = dsl.FieldDef(key="value", type=dsl.FieldType.str, required=False)
    child = leaf(value="stale-child")
    child.outputs = [optional]
    child.nodes.append(
        dsl.Node(
            key="empty",
            type="python",
            outputs=[optional],
            config={"code": "def main():\n    return {}", "sandboxed": False},
        )
    )
    child.nodes = [node for node in child.nodes if node.type != "output"]
    child.outputs = [optional]
    child.inputs = [dsl.FieldDef(key="provide", type=dsl.FieldType.bool, required=False, default=False)]
    child.nodes.append(
        dsl.Node(
            key="result",
            type="output",
            inputs={"value": {"ref": ["nodes", "empty", "outputs", "value"]}},
            outputs=[optional],
        )
    )
    child.edges = [
        dsl.Edge(source="emit", target="empty"),
        dsl.Edge(
            source="empty",
            target="result",
            condition={"op": "eq", "left": {"ref": ["input", "provide"]}, "right": True},
        ),
        dsl.Edge(source="empty", target="END", condition={"op": "truthy", "left": True}),
    ]
    parent = caller()
    parent.outputs = [optional]
    parent.inputs = [dsl.FieldDef(key="provide", type=dsl.FieldType.bool, required=False, default=False)]
    parent.nodes[-1].outputs = [optional]
    parent.entry_point = "emit_parent"
    parent.nodes.insert(
        0,
        dsl.Node(
            key="emit_parent",
            type="python",
            outputs=[optional],
            config={"code": "def main():\n    return {'value': 'stale-parent'}", "sandboxed": False},
        ),
    )
    parent.edges = [
        dsl.Edge(source="emit_parent", target="call_child"),
        dsl.Edge(
            source="call_child",
            target="result",
            condition={"op": "eq", "left": {"ref": ["input", "provide"]}, "right": True},
        ),
        dsl.Edge(source="call_child", target="END", condition={"op": "truthy", "left": True}),
    ]
    with Session(pg_engine) as session:
        store.save_definition(child, session=session)
        store.save_definition(parent, session=session)
    registry = WorkflowRegistry(recorder=DbRunRecorder(lambda: Session(pg_engine)))
    with Session(pg_engine) as session:
        result = workflow_bridge._execute_current_workflow(session, registry, "parent", {})
    assert result.status == "success", result.error_message
    assert result.output == {}
    with Session(pg_engine) as session:
        root = session.exec(select(WorkflowRun).where(WorkflowRun.run_id == result.run_id)).one()
        child_run = session.exec(select(WorkflowRun).where(WorkflowRun.parent_run_id == result.run_id)).one()
        caller_node = session.exec(
            select(WorkflowNodeRunAsset).where(
                WorkflowNodeRunAsset.run_id == result.run_id, WorkflowNodeRunAsset.node_key == "call_child"
            )
        ).one()
        prior_parent = session.exec(
            select(WorkflowNodeRunAsset).where(
                WorkflowNodeRunAsset.run_id == result.run_id, WorkflowNodeRunAsset.node_key == "emit_parent"
            )
        ).one()
        prior_child = session.exec(
            select(WorkflowNodeRunAsset).where(
                WorkflowNodeRunAsset.run_id == child_run.run_id, WorkflowNodeRunAsset.node_key == "emit"
            )
        ).one()
        assert root.status == child_run.status == caller_node.status == "success"
        assert prior_parent.outputs == {"value": "stale-parent"}
        assert prior_child.outputs == {"value": "stale-child"}
        assert root.output_data == child_run.output_data == caller_node.outputs == {}
        assert caller_node.sub_run_id == child_run.run_id


def test_child_audit_write_failure_preserves_business_result(
    pg_engine: Engine, mirror_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A recorder node-write failure remains best effort for the nested business path."""
    with Session(pg_engine) as session:
        store.save_definition(leaf(value="old"), session=session)
        store.save_definition(caller(), session=session)
    recorder = DbRunRecorder(lambda: Session(pg_engine))
    start_node = recorder.start_node
    faults = 0

    def fail_child_node(run_id: str, node_key: str, node_type: str, inputs: dict) -> None:
        nonlocal faults
        if node_key == "emit":
            faults += 1
            raise RuntimeError("injected audit outage")
        start_node(run_id, node_key, node_type, inputs)

    monkeypatch.setattr(recorder, "start_node", fail_child_node)
    registry = WorkflowRegistry(recorder=recorder)
    with Session(pg_engine) as session:
        result = workflow_bridge._execute_current_workflow(session, registry, "parent", {})
    assert faults == 1
    assert result.status == "success"
    assert result.output == {"value": "old"}
    with Session(pg_engine) as session:
        root = session.exec(select(WorkflowRun).where(WorkflowRun.run_id == result.run_id)).one()
        child = session.exec(select(WorkflowRun).where(WorkflowRun.parent_run_id == result.run_id)).one()
        assert root.status == child.status == "success"
        assert (
            session.exec(
                select(WorkflowNodeRunAsset).where(
                    WorkflowNodeRunAsset.run_id == child.run_id, WorkflowNodeRunAsset.node_key == "emit"
                )
            ).all()
            == []
        )
        caller_node = session.exec(
            select(WorkflowNodeRunAsset).where(
                WorkflowNodeRunAsset.run_id == result.run_id, WorkflowNodeRunAsset.node_key == "call_child"
            )
        ).one()
        assert caller_node.sub_run_id == child.run_id


def test_one_parent_run_selects_two_child_versions(pg_engine: Engine, mirror_dir: Path) -> None:
    """One selected parent uses both pinned snapshots of the same child ID."""
    with Session(pg_engine) as session:
        store.save_definition(leaf(value="old"), session=session)
        store.save_definition(leaf(value="new"), session=session)
        parent = caller(pin=1)
        newer = parent.nodes[0].model_copy(deep=True)
        newer.key = "call_new"
        newer.config["version"] = 2
        parent.nodes.append(newer)
        parent.nodes[1].inputs = {"value": {"ref": ["nodes", "call_new", "outputs", "value"]}}
        parent.edges = [dsl.Edge(source="call_child", target="call_new"), dsl.Edge(source="call_new", target="result")]
        store.save_definition(parent, session=session)
    registry = WorkflowRegistry(recorder=DbRunRecorder(lambda: Session(pg_engine)))
    with Session(pg_engine) as session:
        result = workflow_bridge._execute_current_workflow(session, registry, "parent", {})
    assert result.status == "success", result.error_message
    assert result.output == {"value": "new"}
    with Session(pg_engine) as session:
        children = session.exec(select(WorkflowRun).where(WorkflowRun.parent_run_id == result.run_id)).all()
        assert {(child.parent_node_key, child.workflow_version, child.output_data["value"]) for child in children} == {
            ("call_child", 1, "old"),
            ("call_new", 2, "new"),
        }
        nodes = session.exec(select(WorkflowNodeRunAsset).where(WorkflowNodeRunAsset.run_id == result.run_id)).all()
        assert {node.node_key: node.sub_run_id for node in nodes if node.node_type == "subworkflow"} == {
            child.parent_node_key: child.run_id for child in children
        }
