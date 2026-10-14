"""TC-P3-08 real PostgreSQL row cardinality across compiled graph workers."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier, Event
from typing import Any

import pytest
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from app.models.workflow_run import WorkflowNodeRunAsset, WorkflowRun
from app.services.workflow.db_run_recorder import DbRunRecorder
from app.workflow import dsl
from app.workflow._audit import _LOOP_ACTIVATION, _LOOP_AUDIT, _NODE_META, _RUN_CONTEXT
from app.workflow.ports import NodeMeta
from app.workflow.var_pool import VarPool
from app.workflow.registry import WorkflowRegistry
from tests.unit.workflow.test_graph_builder import ProbeNode, make_definition, make_node
from tests.unit.workflow.test_loop_node import conditional_loop_definition
from tests.unit.workflow.test_p3_loop_audit import loop_definition

pytestmark = pytest.mark.integration


@pytest.mark.parametrize(
    "parallel,driver,bounded,empty,failure",
    [
        (False, "items", False, False, ""),
        (False, "items", True, False, ""),
        (False, "while", True, False, ""),
        (True, "items", True, False, ""),
        (True, "items", False, False, ""),
        (True, "items", False, True, ""),
        (False, "items", True, False, "bound"),
        (True, "items", True, False, "bound"),
        (False, "items", False, False, "body"),
        (True, "items", False, False, "body"),
        (True, "items", True, False, "body"),
    ],
)
def test_loop_rows_indices_bounds_and_failure_drain(
    pg_engine: Engine, parallel: bool, driver: str, bounded: bool, empty: bool, failure: str
) -> None:
    """Only actual invocations persist, and exactly one loop row closes per run."""
    recorder = DbRunRecorder(lambda: Session(pg_engine))
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(
        loop_definition(
            parallel=parallel,
            driver=driver,
            bounded=bounded,
            empty=empty,
            fail=failure == "body",
            raise_on_max=failure == "bound",
        )
    )
    result = registry.execute_workflow("wf_test", {})
    assert result.status == ("failed" if failure else "success")
    with Session(pg_engine) as session:
        rows = session.exec(select(WorkflowNodeRunAsset).where(WorkflowNodeRunAsset.run_id == result.run_id)).all()
        root = session.exec(select(WorkflowRun).where(WorkflowRun.run_id == result.run_id)).one()
    loops = [row for row in rows if row.node_key == "bounded_loop"]
    bodies = sorted([row for row in rows if row.node_key == "body_task"], key=lambda row: row.id or 0)
    assert len(loops) == 1
    assert loops[0].status == root.status == result.status
    assert all(row.status != "running" and row.finished_at is not None for row in rows)
    assert isinstance(loops[0].meta.get("execution_id"), str) and loops[0].meta["execution_id"]
    assert {key: value for key, value in loops[0].meta.items() if key != "execution_id"} == (
        {"warnings": ["loop_max_iterations_hit"]} if bounded else {}
    )
    assert len({row.meta["execution_id"] for row in rows}) == len(rows)
    if not failure:
        assert sorted(row.iteration_index for row in bodies) == ([] if empty else [0, 1, 2])
        assert len({row.id for row in bodies}) == (0 if empty else 3)
        assert loops[0].outputs == result.output
    if failure == "bound" and parallel:
        assert bodies == []
    if failure == "body":
        assert bodies and all(row.status == "failed" for row in bodies)


@pytest.mark.parametrize("failed_index", [None, 1])
def test_same_key_send_overlap_reverse_finishes_keep_exact_rows(
    pg_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
    failed_index: int | None,
) -> None:
    """Reverse finishes cannot attach another Send instance's inputs or status."""
    barrier = Barrier(3)
    finished = [Event() for _ in range(3)]
    completion: list[int] = []
    original = ProbeNode.execute

    class OrderedRecorder(DbRunRecorder):
        def finish_node(
            self, run_id: str, node_key: str, outputs: dict | None, error: str | None, meta: NodeMeta
        ) -> None:
            super().finish_node(run_id, node_key, outputs, error, meta)
            if node_key == "body_task":
                assert meta.iteration_index is not None
                completion.append(meta.iteration_index)
                finished[meta.iteration_index].set()

    def execute(node: ProbeNode, pool: VarPool) -> dict[str, Any]:
        index = pool.get(("sys", "iteration_index"))
        barrier.wait(timeout=10)
        if index < 2:
            assert finished[index + 1].wait(timeout=10)
        if index == failed_index:
            raise RuntimeError(f"body failure {index}")
        return original(node, pool)

    monkeypatch.setattr(ProbeNode, "execute", execute)
    recorder = OrderedRecorder(lambda: Session(pg_engine))
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(loop_definition(parallel=True))
    result = registry.execute_workflow("wf_test", {})
    assert result.status == ("failed" if failed_index is not None else "success")
    with Session(pg_engine) as session:
        rows = session.exec(select(WorkflowNodeRunAsset).where(WorkflowNodeRunAsset.node_key == "body_task")).all()
    assert completion == [2, 1, 0]
    assert len(rows) == 3 and len({row.id for row in rows}) == 3
    assert max(row.started_at for row in rows) < min(row.finished_at for row in rows)
    for row in rows:
        index = row.iteration_index
        assert row.inputs == {"value": index}
        assert row.status == ("failed" if index == failed_index else "success")
        assert row.outputs == ({} if index == failed_index else {"value": index})
    assert recorder._pending_loops == {}


@pytest.mark.parametrize("parallel", [False, True])
def test_conditional_body_only_records_executed_members(pg_engine: Engine, parallel: bool) -> None:
    """Skipped branches must have neither phantom rows nor previous-round values."""
    registry = WorkflowRegistry(recorder=DbRunRecorder(lambda: Session(pg_engine)))
    definition = conditional_loop_definition(parallel=parallel)
    registry.register_workflow(definition)
    result = registry.execute_workflow(definition.workflow_id, {})
    assert result.status == "success"
    with Session(pg_engine) as session:
        rows = session.exec(select(WorkflowNodeRunAsset)).all()
    assert sorted((row.node_key, row.iteration_index) for row in rows if row.node_type not in {"loop", "output"}) == [
        ("choose", 0),
        ("choose", 1),
        ("finish", 0),
        ("finish", 1),
        ("left", 0),
        ("right", 1),
    ]
    assert len([row for row in rows if row.node_type == "loop"]) == 1


@pytest.mark.parametrize("parallel", [False, True])
@pytest.mark.parametrize("fail_child", [False, True])
def test_task_subworkflow_owns_its_loop_and_resets_parent_iteration(
    pg_engine: Engine,
    parallel: bool,
    fail_child: bool,
) -> None:
    """Parent body metadata resumes after each independent child loop scope."""
    child = loop_definition(fail=fail_child)
    child.workflow_id = "child"
    child.inputs = [dsl.FieldDef(key="parent_index", type=dsl.FieldType.int)]
    child.nodes.insert(0, make_node("child_entry"))
    child.entry_point = "child_entry"
    child.edges.insert(0, dsl.Edge(source="child_entry", target="bounded_loop"))
    parent = loop_definition(parallel=parallel)
    parent.nodes[1] = dsl.Node(
        key="body_task",
        type="subworkflow",
        config={
            "workflow_id": "child",
            "version": 1,
            "inputs_mapping": {"parent_index": {"ref": ["sys", "iteration_index"]}},
        },
        outputs=[dsl.FieldDef(key="collected", type=dsl.FieldType.list)],
    )
    recorder = DbRunRecorder(lambda: Session(pg_engine))
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(child)
    registry.register_workflow(parent)
    result = registry.execute_workflow("wf_test", {})
    assert result.status == ("failed" if fail_child else "success")
    with Session(pg_engine) as session:
        runs = session.exec(select(WorkflowRun)).all()
        rows = session.exec(select(WorkflowNodeRunAsset)).all()
    children = [run for run in runs if run.parent_run_id == result.run_id]
    assert len(children) == (1 if fail_child and not parallel else 3)
    parent_instances = [row for row in rows if row.run_id == result.run_id and row.node_key == "body_task"]
    assert {row.sub_run_id for row in parent_instances} == {run.run_id for run in children}
    for child_run in children:
        parent_row = next(row for row in parent_instances if row.sub_run_id == child_run.run_id)
        assert parent_row.iteration_index == child_run.input_data["parent_index"]
        assert child_run.root_run_id == result.run_id
        child_rows = [row for row in rows if row.run_id == child_run.run_id]
        entry = next(row for row in child_rows if row.node_key == "child_entry")
        assert entry.iteration_index is None
        assert len([row for row in child_rows if row.node_key == "bounded_loop"]) == 1
        assert sorted(row.iteration_index for row in child_rows if row.node_key == "body_task") == (
            [0] if fail_child else [0, 1, 2]
        )
    assert all(row.status != "running" for row in rows)
    assert recorder._pending_loops == {}


def test_fanout_join_and_ordinary_cycle_record_every_actual_activation(
    pg_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Three cycle turns keep branch rows and place the join after both finishes."""
    barrier = Barrier(2)
    turns = 0
    original = ProbeNode.execute

    def execute(node: ProbeNode, pool: VarPool) -> dict[str, Any]:
        nonlocal turns
        if node.key == "split":
            turns += 1
            return {"turn": turns}
        if node.key in {"left", "right"}:
            barrier.wait(timeout=10)
        return original(node, pool)

    monkeypatch.setattr(ProbeNode, "execute", execute)
    definition = make_definition(
        entry_point="split",
        max_cycles=3,
        nodes=[
            make_node("split", {}, [dsl.FieldDef(key="turn", type=dsl.FieldType.int)]),
            make_node("left"),
            make_node("right"),
            make_node("join"),
            make_node("exit"),
        ],
        edges=[
            dsl.Edge(source="split", target="left"),
            dsl.Edge(source="split", target="right"),
            dsl.Edge(source="left", target="join"),
            dsl.Edge(source="right", target="join"),
            dsl.Edge(
                source="join",
                target="split",
                condition=dsl.ConditionTree(op="lt", left={"ref": ["nodes", "split", "outputs", "turn"]}, right=3),
            ),
            dsl.Edge(
                source="join",
                target="exit",
                condition=dsl.ConditionTree(op="ge", left={"ref": ["nodes", "split", "outputs", "turn"]}, right=3),
            ),
        ],
    )
    registry = WorkflowRegistry(recorder=DbRunRecorder(lambda: Session(pg_engine)))
    registry.register_workflow(definition)
    result = registry.execute_workflow("wf_test", {})
    assert result.status == "success"
    with Session(pg_engine) as session:
        rows = session.exec(
            select(WorkflowNodeRunAsset).order_by(WorkflowNodeRunAsset.started_at, WorkflowNodeRunAsset.id)
        ).all()
    members = {key: [row for row in rows if row.node_key == key] for key in ("split", "left", "right", "join", "exit")}
    assert [len(members[key]) for key in members] == [3, 3, 3, 3, 1]
    for index in range(3):
        assert members["join"][index].started_at >= max(members[key][index].finished_at for key in ("left", "right"))
    assert members["exit"][0].started_at >= members["join"][-1].finished_at
    # Deliberately no dispatch iteration_index/max_cycles business assertions: P8.


@pytest.mark.parametrize("boundary", ["start", "finish"])
def test_loop_db_outage_releases_handles_and_next_run_pairs_cleanly(pg_engine: Engine, boundary: str) -> None:
    """Failed DB IO cannot retain a pending loop ID or poison a later invocation."""
    broken = True
    phase = ""

    def sessions() -> Session:
        if broken and _LOOP_ACTIVATION.get() is not None and phase == boundary:
            raise RuntimeError("isolated audit outage")
        return Session(pg_engine)

    class OutageRecorder(DbRunRecorder):
        def start_node(self, run_id: str, node_key: str, node_type: str, inputs: dict) -> None:
            nonlocal phase
            phase = "start"
            super().start_node(run_id, node_key, node_type, inputs)

        def finish_node(
            self, run_id: str, node_key: str, outputs: dict | None, error: str | None, meta: NodeMeta
        ) -> None:
            nonlocal phase
            phase = "finish"
            super().finish_node(run_id, node_key, outputs, error, meta)

    recorder = OutageRecorder(sessions)
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(loop_definition())
    first = registry.execute_workflow("wf_test", {})
    assert first.status == "success"
    assert recorder._pending_loops == {}
    assert _LOOP_AUDIT.get() is None and _LOOP_ACTIVATION.get() is None
    broken = False
    second = registry.execute_workflow("wf_test", {})
    assert second.status == "success" and second.output == first.output
    with Session(pg_engine) as session:
        rows = session.exec(select(WorkflowNodeRunAsset).where(WorkflowNodeRunAsset.node_key == "bounded_loop")).all()
    good = [row for row in rows if row.run_id == second.run_id]
    assert len(good) == 1 and good[0].status == "success"
    original = [row for row in rows if row.run_id == first.run_id]
    assert original == [] if boundary == "start" else len(original) == 1 and original[0].status == "running"
    assert recorder._pending_loops == {}


def test_same_workflow_concurrent_loop_runs_have_independent_lifecycles(
    pg_engine: Engine,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Shared compiled nodes cannot exchange run-local loop activation handles."""
    barrier = Barrier(2)
    original = ProbeNode.execute

    def execute(node: ProbeNode, pool: VarPool) -> dict[str, Any]:
        barrier.wait(timeout=10)
        with Session(pg_engine) as session:
            loop = session.exec(
                select(WorkflowNodeRunAsset).where(
                    WorkflowNodeRunAsset.run_id == pool.get(("sys", "run_id")),
                    WorkflowNodeRunAsset.node_type == "loop",
                )
            ).one()
            assert loop.status == "running"
        return original(node, pool)

    monkeypatch.setattr(ProbeNode, "execute", execute)
    recorder = DbRunRecorder(lambda: Session(pg_engine))
    registry = WorkflowRegistry(recorder=recorder)
    registry.register_workflow(loop_definition())

    def run(_: int) -> Any:
        result = registry.execute_workflow("wf_test", {})
        assert _LOOP_AUDIT.get() is None and _LOOP_ACTIVATION.get() is None
        assert _NODE_META.get() is None and _RUN_CONTEXT.get() is None
        return result

    with ThreadPoolExecutor(max_workers=2) as executor:
        results = list(executor.map(run, [0, 1]))
    assert all(result.status == "success" for result in results)
    with Session(pg_engine) as session:
        rows = session.exec(select(WorkflowNodeRunAsset)).all()
    for result in results:
        owned = [row for row in rows if row.run_id == result.run_id]
        assert len(owned) == 5 and all(row.status == "success" for row in owned)
        loop = next(row for row in owned if row.node_type == "loop")
        assert loop.finished_at >= max(row.finished_at for row in owned if row.node_type not in {"loop", "output"})
    assert recorder._pending_loops == {}
