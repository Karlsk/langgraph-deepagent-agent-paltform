"""Deadline failures retain truthful running rows until actual synchronous return."""

from concurrent.futures import ThreadPoolExecutor
from threading import Event
from typing import Any

import pytest
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from app.models.workflow_run import WorkflowNodeRunAsset, WorkflowRun
from app.services.workflow.db_run_recorder import DbRunRecorder
from app.workflow import rules
from app.workflow import registry as registry_module
from app.workflow.dsl import Edge
from app.workflow.nodes.python_node import PythonNode
from app.workflow.ports import NodeMeta
from app.workflow.registry import WorkflowRegistry
from app.workflow.var_pool import VarPool
from tests.unit.workflow.p4_fixtures import caller, leaf
from tests.unit.workflow.test_p3_loop_audit import loop_definition

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("parallel", [False, True])
def test_deadline_audit_waits_for_real_business_completion(
    pg_engine: Engine, monkeypatch: pytest.MonkeyPatch, parallel: bool
) -> None:
    """Both run rows stay running while a worker is blocked, even after peer failure."""
    now = [10.0]
    monkeypatch.setattr(rules, "_monotonic", lambda: now[0], raising=False)
    entered, release, peer_finished = Event(), Event(), Event()

    class ObservedRecorder(DbRunRecorder):
        def finish_node(
            self, run_id: str, node_key: str, outputs: dict | None, error: str | None, meta: NodeMeta
        ) -> None:
            super().finish_node(run_id, node_key, outputs, error, meta)
            if node_key == "expire":
                peer_finished.set()

    registry = WorkflowRegistry(recorder=ObservedRecorder(lambda: Session(pg_engine)))
    child = leaf()
    keys = ("start", "blocked", "expire", "next") if parallel else ("start", "blocked", "next")
    child.nodes = [leaf().nodes[0].model_copy(update={"key": key}) for key in keys]
    child.entry_point = "start"
    child.nodes.append(leaf().nodes[-1].model_copy(deep=True))
    child.nodes[-1].inputs = {"value": {"ref": ["nodes", "next", "outputs", "value"]}}
    child.edges = [
        Edge(source="start", target="blocked"),
        Edge(source="blocked", target="next"),
        Edge(source="next", target="result"),
    ]
    if parallel:
        child.edges.extend([Edge(source="start", target="expire"), Edge(source="expire", target="next")])
    for definition in (child, caller(timeout=5)):
        registry.register_uncompiled(definition)
    original = PythonNode.execute
    successors: list[str] = []

    def execute(node: PythonNode, pool: VarPool) -> dict:
        if node.key == "blocked":
            entered.set()
            assert release.wait(15)
        elif node.key == "expire":
            assert entered.wait(15)
            now[0] = 15
        elif node.key == "next":
            successors.append(node.key)
        return original(node, pool)

    monkeypatch.setattr(PythonNode, "execute", execute)
    with ThreadPoolExecutor() as executor:
        future = executor.submit(registry.execute_workflow, "parent", {})
        try:
            assert entered.wait(15)
            if parallel:
                assert peer_finished.wait(15)
            else:
                now[0] = 15
            assert not future.done()
            with Session(pg_engine) as session:
                runs = session.exec(select(WorkflowRun)).all()
                nodes = session.exec(select(WorkflowNodeRunAsset)).all()
                assert len(runs) == 2 and all(row.status == "running" for row in runs)
                by_key = {row.node_key: row for row in nodes}
                assert by_key["blocked"].status == by_key["call_child"].status == "running"
                assert by_key["blocked"].finished_at is None
                assert by_key["start"].status == "success"
                if parallel:
                    assert by_key["expire"].status == "failed"
                assert "next" not in by_key
        finally:
            release.set()
        result = future.result(15)
    assert result.status == "failed" and result.output == {} and successors == []
    with Session(pg_engine) as session:
        runs = session.exec(select(WorkflowRun)).all()
        nodes = session.exec(select(WorkflowNodeRunAsset)).all()
        assert len(runs) == 2 and all(row.status == "failed" for row in runs)
        assert all(row.output_data == {} for row in runs)
        root = next(row for row in runs if row.workflow_id == "parent")
        child_run = next(row for row in runs if row.workflow_id == "child")
        assert child_run.parent_run_id == root.run_id == child_run.root_run_id
        by_key = {row.node_key: row for row in nodes}
        assert by_key["call_child"].sub_run_id == child_run.run_id
        assert by_key["start"].status == "success"
        assert by_key["blocked"].status == by_key["call_child"].status == "failed"
        assert all(row.finished_at is not None for row in nodes)
        assert "next" not in by_key


@pytest.mark.parametrize("parallel", [False, True])
def test_expired_loop_aggregation_persists_failed_audit(
    pg_engine: Engine, monkeypatch: pytest.MonkeyPatch, parallel: bool
) -> None:
    """The logical loop row cannot commit success after its aggregation expires."""
    now = [10.0]
    monkeypatch.setattr(rules, "_monotonic", lambda: now[0])
    child = loop_definition(parallel=parallel, empty=True)
    parent = caller(child_id=child.workflow_id, timeout=5)
    parent.outputs = child.outputs
    parent.nodes[-1].inputs = {"collected": {"ref": ["nodes", "call_child", "outputs", "collected"]}}
    parent.nodes[-1].outputs = child.outputs
    registry = WorkflowRegistry(recorder=DbRunRecorder(lambda: Session(pg_engine)))
    for definition in (child, parent):
        registry.register_uncompiled(definition)
    original = VarPool.drain

    def drain(pool: VarPool) -> dict:
        updates = original(pool)
        if "nodes__bounded_loop__outputs" in updates and (
            not parallel or pool.has(("nodes", "bounded_loop", "outputs", "collected"))
        ):
            now[0] = 15
        return updates

    monkeypatch.setattr(VarPool, "drain", drain)
    result = registry.execute_workflow("parent", {})
    assert result.status == "failed" and result.output == {}
    with Session(pg_engine) as session:
        runs = session.exec(select(WorkflowRun)).all()
        nodes = session.exec(select(WorkflowNodeRunAsset)).all()
        assert len(runs) == 2 and all(row.status == "failed" and row.output_data == {} for row in runs)
        assert len(nodes) == 2 and all(row.status == "failed" for row in nodes)
        loop = next(row for row in nodes if row.node_key == "bounded_loop")
        assert "deadline exceeded" in str(loop.error)


def test_envelope_expiry_preserves_child_success_and_records_parent_failure(
    pg_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Return preparation can fail the caller without rewriting completed child audit."""
    now = [10.0]
    monkeypatch.setattr(rules, "_monotonic", lambda: now[0])
    parent = caller(timeout=5)
    parent.nodes.append(leaf().nodes[0].model_copy(update={"key": "after"}))
    parent.edges = [Edge(source="call_child", target="after"), Edge(source="after", target="result")]
    registry = WorkflowRegistry(recorder=DbRunRecorder(lambda: Session(pg_engine)))
    for definition in (leaf(), parent):
        registry.register_uncompiled(definition)
    original_copy, execute = registry_module.deepcopy, PythonNode.execute
    successors: list[str] = []

    def slow_envelope(value: Any) -> Any:
        copied = original_copy(value)
        if value == "v1":
            now[0] = 15
        return copied

    def business(node: PythonNode, pool: VarPool) -> dict:
        if node.key == "after":
            successors.append(node.key)
        return execute(node, pool)

    monkeypatch.setattr(registry_module, "deepcopy", slow_envelope)
    monkeypatch.setattr(PythonNode, "execute", business)
    result = registry.execute_workflow("parent", {})
    assert result.status == "failed" and result.output == {} and successors == []
    assert rules._DEADLINE.get() is None
    with Session(pg_engine) as session:
        runs = session.exec(select(WorkflowRun)).all()
        nodes = session.exec(select(WorkflowNodeRunAsset)).all()
        by_workflow = {row.workflow_id: row for row in runs}
        assert len(runs) == 2
        assert by_workflow["parent"].status == "failed" and by_workflow["parent"].output_data == {}
        assert by_workflow["child"].status == "success" and by_workflow["child"].output_data == {"value": "v1"}
        by_key = {row.node_key: row for row in nodes}
        assert len(nodes) == 3 and "after" not in by_key
        assert by_key["result"].node_type == "output" and by_key["result"].status == "success"
        assert by_key["emit"].status == "success" and by_key["emit"].error is None
        assert by_key["call_child"].status == "failed" and "deadline exceeded" in str(by_key["call_child"].error)
        assert by_key["call_child"].sub_run_id == by_workflow["child"].run_id
        assert by_workflow["child"].parent_run_id == by_workflow["parent"].run_id
