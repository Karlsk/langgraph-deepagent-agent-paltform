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
from app.models.workflow_definition import (
    WorkflowDefinitionAsset,
    WorkflowEdgeAsset,
    WorkflowNodeAsset,
    WorkflowReferenceAsset,
    WorkflowVersionAsset,
)
from app.models.workflow_run import WorkflowRun
from app.models.provider import ModelConfig, Provider
from app.workflow import api
from app.workflow.auth import require_workflow_admin
from app.workflow.registry import WorkflowRegistry
from app.services.llm.llm_store import load_model_config
from tests.unit.workflow.p4_fixtures import caller, leaf

pytestmark = pytest.mark.integration


@pytest.fixture()
def client(pg_engine: Engine, mirror_dir: Path) -> Iterator[TestClient]:
    """The real route uses only the guarded test DB and a temporary mirror."""
    app = FastAPI()
    app.state.limiter = limiter
    app.state.workflow_registry = WorkflowRegistry()
    app.include_router(api.router)

    def database() -> Iterator[Session]:
        with Session(pg_engine) as session:
            yield session

    app.dependency_overrides[get_db_session] = database
    app.dependency_overrides[require_workflow_admin] = lambda: object()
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
    preview = client.post("/workflows/validate", json=invalid)
    saved = client.put("/workflows/parent", json=invalid)
    assert preview.status_code == saved.status_code == 422
    assert preview.json()["data"]["metadata"]["issues"] == saved.json()["data"]["metadata"]["issues"]

    valid = caller(pin=None).model_dump(mode="json")
    preview = client.post("/workflows/validate", json=valid)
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
    assert client.post("/workflows/validate", json=valid).status_code == 200
    assert _snapshot(pg_engine, mirror_dir, registry) == before
    valid["nodes"][0]["config"]["inherit_input"] = True
    assert client.post("/workflows/validate", json=valid).status_code == 422
    assert _snapshot(pg_engine, mirror_dir, registry) == before


def test_put_revalidates_after_preview_fact_change(client: TestClient) -> None:
    """A later child version is selected by PUT, never cached from the preview."""
    assert client.put("/workflows/child", json=leaf().model_dump(mode="json")).status_code == 200
    candidate = caller(pin=None).model_dump(mode="json")
    preview = client.post("/workflows/validate", json=candidate)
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
        "outputs": [{"key": "value", "type": "str"}],
    }
    try:
        preview = client.post("/workflows/validate", json=payload)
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
