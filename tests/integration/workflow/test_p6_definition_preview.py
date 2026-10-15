"""Read-only definition preview against the guarded disposable PostgreSQL fixture."""

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from app.api.v1.agent_assets_common import get_db_session
from app.core.limiter import limiter
from app.models.user import User
from app.services.workflow.db_run_recorder import DbRunRecorder
from app.workflow.store import load_definition
from app.models.workflow_definition import (
    WorkflowDefinitionAsset,
    WorkflowEdgeAsset,
    WorkflowNodeAsset,
    WorkflowReferenceAsset,
    WorkflowVersionAsset,
)
from app.models.workflow_run import WorkflowRun
from app.models.provider import ModelConfig, Provider
from app.workflow.snippet_models import _snippet_wire
from app.workflow import api
from app.workflow.registry import WorkflowRegistry
from app.services.llm.llm_store import load_model_config
from tests.unit.workflow.p4_fixtures import caller, leaf

pytestmark = pytest.mark.integration


@pytest.fixture()
def client(pg_engine: Engine, mirror_dir: Path) -> Iterator[TestClient]:
    """The real route uses only the guarded test DB and a temporary mirror."""
    app = FastAPI()
    app.state.limiter = limiter
    app.state.workflow_registry = WorkflowRegistry(recorder=DbRunRecorder(lambda: Session(pg_engine)))
    app.include_router(api.router)

    def database() -> Iterator[Session]:
        with Session(pg_engine) as session:
            yield session

    app.dependency_overrides[get_db_session] = database
    app.dependency_overrides[api.get_current_user] = lambda: User(
        id=1,
        username="p6-test",
        email="p6@example.test",
        hashed_password="unused",  # noqa: S106 — in-memory auth fixture, never authenticated
    )
    previous = limiter.enabled
    limiter.enabled = False
    try:
        with TestClient(app) as http:
            yield http
    finally:
        limiter.enabled = previous


def _snapshot(engine: Engine, mirror_dir: Path, registry: WorkflowRegistry) -> tuple[object, ...]:
    """Capture every persistent and process state the preview must leave alone."""
    with Session(engine) as session:
        tables = (
            WorkflowDefinitionAsset,
            WorkflowNodeAsset,
            WorkflowEdgeAsset,
            WorkflowVersionAsset,
            WorkflowReferenceAsset,
            WorkflowRun,
        )
        rows = tuple(
            tuple(sorted(repr(row.model_dump(mode="json")) for row in session.exec(select(table)).all()))
            for table in tables
        )
        versions = tuple(
            (row.workflow_id, row.version, row.body_hash) for row in session.exec(select(WorkflowVersionAsset)).all()
        )
    mirrors = tuple(sorted((path.name, path.read_bytes()) for path in mirror_dir.iterdir()))
    return rows, versions, mirrors, tuple(registry.list_workflows())


def test_preview_matches_put_validation_without_writes(client: TestClient) -> None:
    """A candidate has the same validation outcome and automatic child pin as PUT."""
    assert client.put("/workflows/child", json=leaf().model_dump(mode="json")).status_code == 200
    invalid = caller(pin=None).model_dump(mode="json")
    invalid["nodes"][0]["config"]["inherit_input"] = True
    preview = client.post("/workflows/validate", json={"definition": invalid})
    saved = client.put("/workflows/parent", json=invalid)
    assert preview.status_code == saved.status_code == 422
    assert preview.json()["data"]["metadata"]["issues"] == saved.json()["data"]["metadata"]["issues"]

    valid = caller(pin=None).model_dump(mode="json")
    preview = client.post("/workflows/validate", json={"definition": valid})
    assert preview.status_code == 200, preview.text
    data = preview.json()["data"]
    assert set(data) == {"definition", "catalog", "warnings"}
    assert data["definition"]["nodes"][0]["config"]["version"] == 1
    assert data["warnings"][0]["code"] == "SUBWORKFLOW_VERSION_PINNED"
    assert "sys" in data["catalog"]
    saved = client.put("/workflows/parent", json=valid)
    assert saved.status_code == 200, saved.text
    assert saved.json()["data"]["nodes"][0]["config"]["version"] == 1
    assert data["warnings"] == saved.json()["data"]["metadata"]["warnings"]


def test_preview_does_not_change_versions_references_mirror_registry_or_runs(
    client: TestClient, pg_engine: Engine, mirror_dir: Path
) -> None:
    """Successful and rejected previews have no write side effects."""
    assert client.put("/workflows/child", json=leaf().model_dump(mode="json")).status_code == 200
    registry = client.app.state.workflow_registry
    before = _snapshot(pg_engine, mirror_dir, registry)
    valid = caller(pin=None).model_dump(mode="json")
    assert client.post("/workflows/validate", json={"definition": valid}).status_code == 200
    assert _snapshot(pg_engine, mirror_dir, registry) == before
    valid["nodes"][0]["config"]["inherit_input"] = True
    assert client.post("/workflows/validate", json={"definition": valid}).status_code == 422
    assert _snapshot(pg_engine, mirror_dir, registry) == before


def test_put_revalidates_after_preview_fact_change(client: TestClient) -> None:
    """A later child version is selected by PUT, never cached from the preview."""
    assert client.put("/workflows/child", json=leaf().model_dump(mode="json")).status_code == 200
    candidate = caller(pin=None).model_dump(mode="json")
    preview = client.post("/workflows/validate", json={"definition": candidate})
    assert preview.status_code == 200
    assert preview.json()["data"]["definition"]["nodes"][0]["config"]["version"] == 1
    assert client.put("/workflows/child", json=leaf().model_dump(mode="json")).status_code == 200
    saved = client.put("/workflows/parent", json=candidate)
    assert saved.status_code == 200
    assert saved.json()["data"]["nodes"][0]["config"]["version"] == 2


def test_put_rechecks_provider_after_admission_before_commit(
    client: TestClient, pg_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A provider disabled after request admission cannot be saved as usable."""
    with Session(pg_engine) as session:
        provider = Provider(name="p6-preview-race", type="OPENAI", auth_config={})
        session.add(provider)
        session.flush()
        model = ModelConfig(provider_id=provider.id or 0, name="unit", model_id="unit")
        session.add(model)
        session.commit()
        model_id = model.id

    def old_admission_check(reference: str) -> None:
        with Session(pg_engine) as session:
            load_model_config(session, reference)

    monkeypatch.setattr(api, "validate_reference", old_admission_check)
    original_save = api._save_and_reload

    def disable_then_save(db: Session, definition: Any, *, max_nesting_depth: int) -> Any:
        with Session(pg_engine) as session:
            row = session.get(ModelConfig, model_id)
            assert row is not None
            row.enabled = False
            session.add(row)
            session.commit()
        return original_save(db, definition, max_nesting_depth=max_nesting_depth)

    payload = leaf("provider_race").model_dump(mode="json")
    payload["nodes"][0] = {
        "key": "emit",
        "type": "llm",
        "inputs": {"user_prompt": "hello"},
        "config": {"provider_ref": "p6-preview-race/unit"},
        "outputs": [],
    }
    payload["nodes"][1]["inputs"] = {"value": {"ref": ["nodes", "emit", "outputs", "response"]}}
    try:
        preview = client.post("/workflows/validate", json={"definition": payload})
        assert preview.status_code == 200, preview.text
        valid = {**payload, "workflow_id": "provider_valid"}
        assert client.put("/workflows/provider_valid", json=valid).status_code == 200
        monkeypatch.setattr(api, "_save_and_reload", disable_then_save)
        saved = client.put("/workflows/provider_race", json=payload)
        assert saved.status_code == 422, saved.text
        assert saved.json()["data"]["metadata"]["issues"][0]["field"] == "nodes/0/config/provider_ref"
        with Session(pg_engine) as session:
            assert session.get(WorkflowDefinitionAsset, "provider_race") is None
    finally:
        with Session(pg_engine) as session:
            row = session.get(ModelConfig, model_id)
            if row is not None:
                session.delete(row)
            provider = session.exec(select(Provider).where(Provider.name == "p6-preview-race")).first()
            if provider is not None:
                session.delete(provider)
            session.commit()


def _rich_executable(parallel: bool) -> dict[str, Any]:
    """Publishable loop/subflow graph: both ordered conditions converge before output."""
    definition = leaf("cross_path").model_dump(mode="json")
    definition.update(
        name="Rich task",
        description="before editing",
        entry_point="route",
        inputs=[{"key": "items", "type": "list", "required": True}],
        config={"nested": {"list": [1, {"keep": True}]}},
        state={"history": {"type": "list", "default": [], "reducer": "add"}},
        secrets={"token": {"env": "P6_TEST_TOKEN"}},
        max_cycles=9,
        ui_layout={"nodes": {"route": {"x": 1, "y": 2}}, "viewport": {"zoom": 0.8}},
    )
    definition["outputs"] = [{"key": "value", "type": "list", "required": True}]
    definition["nodes"] = [
        {
            "key": "route",
            "name": "same name",
            "type": "python",
            "inputs": {},
            "config": {"code": "def main():\n    return {'flag': True}", "sandboxed": False},
            "outputs": [{"key": "flag", "type": "bool"}],
        },
        {
            "key": "loop",
            "type": "loop",
            "inputs": {},
            "config": {
                "items": {"ref": ["input", "items"]},
                "body": ["call_child"],
                "parallel": parallel,
                "max_iterations": 3,
                "max_concurrency": 2,
                "raise_on_max": True,
            },
            "outputs": [{"key": "collected", "type": "list"}],
        },
        {**caller(pin=None).model_dump(mode="json")["nodes"][0], "name": "same name"},
        {
            "key": "finish",
            "type": "python",
            "inputs": {"rows": {"ref": ["nodes", "loop", "outputs", "collected"]}},
            "config": {"code": "def main(rows):\n    return {'value': rows}", "sandboxed": False},
            "outputs": definition["outputs"],
        },
    ]
    definition["edges"] = [
        {
            "source": "route",
            "target": "loop",
            "label": "yes",
            "condition": {"op": "eq", "left": {"ref": ["nodes", "route", "outputs", "flag"]}, "right": True},
        },
        {
            "source": "route",
            "target": "loop",
            "label": "no",
            "condition": {"op": "eq", "left": {"ref": ["nodes", "route", "outputs", "flag"]}, "right": False},
        },
        {"source": "loop", "target": "finish"},
        {"source": "finish", "target": "result"},
    ]
    definition["nodes"].append(
        {
            "key": "result",
            "type": "output",
            "inputs": {"value": {"ref": ["nodes", "finish", "outputs", "value"]}},
            "config": {},
            "outputs": definition["outputs"],
        }
    )
    definition["edges"].append({"source": "result", "target": "END"})
    return definition


@pytest.mark.parametrize("parallel", [False, True])
def test_rich_get_edit_preview_put_publish_task_and_audit(
    client: TestClient, pg_engine: Engine, mirror_dir: Path, monkeypatch: pytest.MonkeyPatch, parallel: bool
) -> None:
    """Real DB/API/compiler round trip keeps all DSL fields and per-invocation audit identities."""
    monkeypatch.setenv("P6_TEST_TOKEN", "offline-only")
    assert client.put("/workflows/child", json=leaf().model_dump(mode="json")).status_code == 200
    assert client.post("/workflows/child/publish").status_code == 200
    created = client.put("/workflows/cross_path", json=_rich_executable(parallel))
    assert created.status_code == 200, created.text
    loaded = client.get("/workflows/cross_path").json()["data"]
    assert loaded["nodes"][2]["config"]["version"] == 2
    loaded["description"] = "edited through v2"
    loaded["ui_layout"]["nodes"]["route"]["x"] = 42
    before = _snapshot(pg_engine, mirror_dir, client.app.state.workflow_registry)
    preview = client.post("/workflows/validate", json={"definition": loaded})
    assert preview.status_code == 200, preview.text
    assert _snapshot(pg_engine, mirror_dir, client.app.state.workflow_registry) == before
    saved = client.put("/workflows/cross_path", json=loaded)
    assert saved.status_code == 200, saved.text
    expected = {**loaded, "version": 2, "status": "draft"}
    assert saved.json()["data"] == expected
    with Session(pg_engine) as session:
        assert _snippet_wire(load_definition(session, "cross_path")) == {
            key: value for key, value in expected.items() if key != "metadata"
        }
    published = client.post("/workflows/cross_path/publish")
    assert published.status_code == 200, published.text
    assert published.json()["data"]["version"] == 3
    assert client.post("/workflows/cross_path/publish").json()["data"]["no_change"] is True
    # Moving the child current definition cannot silently rebind the parent's published pin.
    assert client.put("/workflows/child", json=leaf(value="changed").model_dump(mode="json")).status_code == 200
    executed = client.post("/workflows/cross_path/tasks", json={"items": ["a", "b"]})
    assert executed.status_code == 200, executed.text
    result = executed.json()["data"]
    assert result["workflow_version"] == 3
    assert result["outputs"]["value"] == [
        {"iteration_index": index, "outputs": {"call_child": {"value": "v1"}}} for index in range(2)
    ]
    root = result["run_id"]
    detail = client.get(f"/workflows/cross_path/runs/{root}").json()["data"]
    calls = [node for node in detail["nodes"] if node["node_key"] == "call_child"]
    assert sorted(node["iteration_index"] for node in calls) == [0, 1]
    assert len({(node["run_id"], node["id"]) for node in calls}) == 2
    assert all(node["status"] == "success" and node["sub_run_id"] for node in calls)
    tree = client.get(f"/workflows/cross_path/runs?root_run_id={root}").json()["data"]
    children = [row for row in tree if row["parent_run_id"] == root]
    assert len(children) == 2
    assert {row["run_id"] for row in children} == {node["sub_run_id"] for node in calls}
    assert all(row["workflow_version"] == 2 and row["parent_node_key"] == "call_child" for row in children)


def test_unknown_plugin_roundtrip_preserves_without_claiming_execution(client: TestClient) -> None:
    """Unregistered plugins fail current admission without erasing the authored draft."""
    payload = leaf("plugin_draft").model_dump(mode="json")
    payload["nodes"][0].update(
        type="future_plugin", config={"nested": [1, {"flag": True}]}, inputs={"literal": {"deep": [1, 2]}}
    )
    preview = client.post("/workflows/validate", json={"definition": payload})
    assert preview.status_code == 422, preview.text
    assert preview.json()["data"]["metadata"]["issues"][0]["code"] == "NODE_TYPE_UNKNOWN"
    saved = client.put("/workflows/plugin_draft", json=payload)
    assert saved.status_code == 422 and saved.json() == preview.json()
    assert payload["nodes"][0]["config"] == {"nested": [1, {"flag": True}]}
    assert client.get("/workflows/plugin_draft").status_code == 404
