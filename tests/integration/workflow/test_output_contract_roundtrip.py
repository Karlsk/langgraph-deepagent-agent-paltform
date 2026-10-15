"""Current formal output persistence and exact version execution on task-owned PostgreSQL."""

import hashlib
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from sqlalchemy import event, text
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from app.core.config import settings
from app.models.workflow_definition import WorkflowDefinitionAsset, WorkflowNodeAsset, WorkflowVersionAsset
from app.models.workflow_run import WorkflowNodeRunAsset, WorkflowRun
from app.workflow.dsl import Edge, Node, WorkflowDefinition
from app.workflow import api, store
from tests.integration.workflow.test_p6_definition_preview import _snapshot
from tests.integration.workflow.test_p6_definition_preview import client as client  # noqa: F401 — shared real router fixture
from tests.unit.workflow.test_output_admission_paths import definition

pytestmark = pytest.mark.integration


@pytest.fixture(autouse=True)
def local_trace_only(monkeypatch: pytest.MonkeyPatch) -> None:
    """This PG-only gate creates no tracing transport or provider traffic."""
    monkeypatch.setattr(settings, "LANGFUSE_TRACING_ENABLED", False)


def test_normalized_definition_snapshot_mirror_task_and_node_audit_roundtrip(
    client: TestClient,  # noqa: F811 — shared real router fixture
    pg_engine: Engine,
    mirror_dir: Path,
) -> None:
    """Normalized result fields persist identically and execute through the actual HTTP/task path."""
    with Session(pg_engine) as session:
        assert session.exec(text("SELECT current_database(), current_user")).one() == (
            "workflow_fix01_test",
            "workflow_test",
        )
    raw = definition().model_dump(mode="json")
    preview = client.post("/workflows/validate", json={"definition": raw})
    assert preview.status_code == 200, preview.text
    with Session(pg_engine) as session:
        assert session.exec(select(WorkflowVersionAsset)).all() == []
        assert session.exec(select(WorkflowDefinitionAsset)).all() == []
    assert not list(mirror_dir.glob("*.yaml"))
    saved = client.put("/workflows/formal_admission", json=raw)
    assert saved.status_code == 200, saved.text
    canonical = saved.json()["data"]
    assert canonical["outputs"] == preview.json()["data"]["definition"]["outputs"]
    with Session(pg_engine) as session:
        row = session.exec(select(WorkflowDefinitionAsset)).one()
        snapshot = session.exec(select(WorkflowVersionAsset)).one()
        before = snapshot.body, snapshot.body_hash
        assert row.body == snapshot.body == (mirror_dir / "formal_admission.yaml").read_text()
        assert snapshot.body_hash == hashlib.sha256(snapshot.body.encode()).hexdigest()
        assert yaml.safe_load(snapshot.body)["nodes"] == canonical["nodes"]
        out = session.exec(select(WorkflowNodeAsset).where(WorkflowNodeAsset.name == "out")).one()
        assert out.inputs == canonical["nodes"][1]["inputs"] and out.outputs == canonical["nodes"][1]["outputs"]
    for _ in range(2):
        run = client.post("/workflows/formal_admission/tasks", json={})
        assert run.status_code == 200, run.text
        assert run.json()["data"]["outputs"] == {"summary": 'quoted "summary"', "count": 0}
        run_id = run.json()["data"]["run_id"]
        with Session(pg_engine) as session:
            audit = session.exec(select(WorkflowRun).where(WorkflowRun.run_id == run_id)).one()
            output_audit = session.exec(
                select(WorkflowNodeRunAsset).where(
                    WorkflowNodeRunAsset.run_id == run_id, WorkflowNodeRunAsset.node_key == "out"
                )
            ).one()
            assert audit.status == output_audit.status == "success"
            assert audit.output_data == output_audit.outputs == run.json()["data"]["outputs"]
            assert output_audit.node_type == "output" and output_audit.meta.get("execution_id")
            assert yaml.safe_load(audit.definition_snapshot)["nodes"] == canonical["nodes"]
            snapshot = session.exec(select(WorkflowVersionAsset)).one()
            assert (snapshot.body, snapshot.body_hash) == before


def test_parent_pin_uses_exact_child_result_and_keeps_selected_body_hash(
    client: TestClient,  # noqa: F811 — shared real router fixture
    pg_engine: Engine,
    mirror_dir: Path,
) -> None:
    """A newer child save does not redirect warm or cold parent execution away from its exact pin."""
    child = definition()
    child.workflow_id = "formal_child"
    first = client.put("/workflows/formal_child", json=child.model_dump(mode="json"))
    assert first.status_code == 200, first.text
    parent = WorkflowDefinition(
        workflow_id="formal_parent",
        entry_point="call",
        nodes=[
            Node(
                key="call",
                type="subworkflow",
                config={"workflow_id": child.workflow_id, "version": 1, "inputs_mapping": {}},
            ),
            Node(key="out", type="output", inputs={"summary": {"ref": ["nodes", "call", "outputs", "summary"]}}),
        ],
        edges=[Edge(source="call", target="out")],
    )
    saved = client.put("/workflows/formal_parent", json=parent.model_dump(mode="json"))
    assert saved.status_code == 200, saved.text
    with Session(pg_engine) as session:
        old = store._load_version_definition(session, child.workflow_id, 1)
        snapshot = session.exec(
            select(WorkflowVersionAsset).where(
                WorkflowVersionAsset.workflow_id == child.workflow_id, WorkflowVersionAsset.version == 1
            )
        ).one()
        before = snapshot.body, snapshot.body_hash
        assert old.outputs == store.load_definition(session, "formal_parent").nodes[0].outputs
    child.nodes[0].config["code"] = "def main(): return {'data': {'title': 'NEW', 'count': 1}}"
    assert client.put("/workflows/formal_child", json=child.model_dump(mode="json")).status_code == 200
    for cold in (False, True):
        if cold:
            client.app.state.workflow_registry.delete_workflow("formal_parent")
        run = client.post("/workflows/formal_parent/tasks", json={})
        assert run.status_code == 200, run.text
        assert run.json()["data"]["outputs"] == {"summary": 'quoted "summary"'}
        with Session(pg_engine) as session:
            snapshot = session.exec(
                select(WorkflowVersionAsset).where(
                    WorkflowVersionAsset.workflow_id == child.workflow_id, WorkflowVersionAsset.version == 1
                )
            ).one()
            assert (snapshot.body, snapshot.body_hash) == before
            child_runs = session.exec(select(WorkflowRun).where(WorkflowRun.workflow_id == child.workflow_id)).all()
            assert child_runs and all(row.workflow_version == 1 for row in child_runs)
    assert (mirror_dir / "formal_child.yaml").exists()


def test_formal_output_http_debug_reads_exact_pin_and_never_writes(
    client: TestClient,  # noqa: F811 — shared real router fixture
    pg_engine: Engine,
    mirror_dir: Path,
) -> None:
    """Actual PG host preparation/execution admits output and preserves all persistent facts."""
    child = definition()
    child.workflow_id = "debug_formal_child"
    assert client.put("/workflows/debug_formal_child", json=child.model_dump(mode="json")).status_code == 200
    root = WorkflowDefinition(
        workflow_id="debug_formal_parent",
        entry_point="call",
        nodes=[
            Node(
                key="call",
                type="subworkflow",
                config={"workflow_id": child.workflow_id, "version": 1, "inputs_mapping": {}},
            ),
            Node(
                key="out",
                type="output",
                inputs={"summary": {"ref": ["nodes", "call", "outputs", "summary"]}, "count": 0},
            ),
        ],
        edges=[Edge(source="call", target="out")],
    )
    assert client.put("/workflows/debug_formal_parent", json=root.model_dump(mode="json")).status_code == 200
    root.nodes.append(Node(key="unrelated", type="not_registered"))
    client.app.dependency_overrides[api.get_node_debug_session_factory] = lambda: lambda: Session(pg_engine)
    before = _snapshot(pg_engine, mirror_dir, client.app.state.workflow_registry)
    writes: list[str] = []

    def observe(_connection: object, _cursor: object, statement: str, *_args: object) -> None:
        verb = statement.lstrip().split(maxsplit=1)[0].upper()
        if verb in {"INSERT", "UPDATE", "DELETE", "CREATE", "ALTER", "DROP", "TRUNCATE"}:
            writes.append(verb)

    event.listen(pg_engine, "before_cursor_execute", observe)
    try:
        url = "/workflows/debug_formal_parent/nodes/out/debug"
        prepared = client.post(url + "/prepare", json={"definition": root.model_dump(mode="json")})
        assert prepared.status_code == 200, prepared.text
        data = prepared.json()["data"]
        result = client.post(
            url,
            json={
                "definition": data["definition"],
                "definition_hash": data["definition_hash"],
                "bindings": [{"path": ["nodes", "call", "outputs", "summary"], "value": "debug-only"}],
                "context": {},
            },
        )
        assert result.status_code == 200, result.text
        assert result.json()["data"]["outputs"] == {"summary": "debug-only", "count": 0}
        assert [(node["node_key"], node["node_type"]) for node in result.json()["data"]["nodes"]] == [
            ("out", "output")
        ]
        assert _snapshot(pg_engine, mirror_dir, client.app.state.workflow_registry) == before
        assert writes == []
        with Session(pg_engine) as session:
            assert session.exec(select(WorkflowNodeRunAsset)).all() == []
    finally:
        event.remove(pg_engine, "before_cursor_execute", observe)
