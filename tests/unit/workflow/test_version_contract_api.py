"""Exact immutable I/O projection and safe HTTP failure classes."""

import hashlib
from typing import Any
from collections.abc import Iterator

import pytest
import yaml
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy.pool import StaticPool
from sqlalchemy import event
from sqlalchemy.exc import SQLAlchemyError
from sqlmodel import SQLModel, Session, create_engine, select

from app.models.workflow_definition import WorkflowDefinitionAsset, WorkflowVersionAsset
from app.api.error_handlers import http_exception_handler
from app.api.v1.auth import get_current_user
from app.api.v1.agent_assets_common import get_db_session
from app.core.limiter import limiter
from app.workflow import api
from app.workflow.registry import WorkflowRegistry
from tests.unit.workflow.p4_fixtures import leaf

pytestmark = pytest.mark.unit
AUTH = {"Authorization": "Bearer offline"}
SENTINEL = "private-prompt-must-not-leak"


@pytest.fixture()
def client() -> Iterator[TestClient]:
    """Use the actual host HTTP-error envelope with an isolated, offline database."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    app = FastAPI()
    app.state.limiter = limiter
    app.state.workflow_registry = WorkflowRegistry()
    app.state.test_engine = engine
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.add_exception_handler(HTTPException, http_exception_handler)  # pyright: ignore[reportArgumentType]
    app.include_router(api.router)

    def database() -> Iterator[Session]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db_session] = database
    app.dependency_overrides[get_current_user] = lambda: object()
    previous = limiter.enabled
    limiter.enabled = False
    try:
        with TestClient(app) as http:
            yield http
    finally:
        limiter.enabled = previous
        engine.dispose()


def _snapshot(client: TestClient, version: int = 1, corruption: str = "") -> str:
    raw = leaf("contract").model_dump(mode="json")
    raw["version"] = version
    raw["status"] = "published" if version == 2 else "draft"
    raw["description"] = SENTINEL
    raw["secrets"] = {"token": {"env": "PRIVATE_ENV_NAME"}}
    raw["inputs"] = [
        {"key": "query" if version == 1 else "count", "type": "str" if version == 1 else "int", "required": True},
        {"key": "optional", "type": "json", "required": False},
    ]
    if corruption == "identity":
        raw["workflow_id"] = "other"
    elif corruption == "schema":
        raw["schema_version"] = "unknown"
    elif corruption == "status":
        raw["status"] = "unknown"
    elif corruption == "nonfinite":
        raw["inputs"][0]["default"] = float("nan")
    body = yaml.safe_dump(raw, allow_unicode=True, sort_keys=False)
    if corruption == "yaml":
        body = "[unterminated"
    digest = hashlib.sha256(body.encode()).hexdigest()
    with Session(client.app.state.test_engine) as session:
        session.add(
            WorkflowVersionAsset(
                workflow_id="contract",
                version=version,
                body=body,
                body_hash="0" * 64 if corruption == "hash" else digest,
            )
        )
        session.commit()
    return digest


def test_exact_version_projection_preserves_presence_and_never_returns_body(client: TestClient) -> None:
    """Read two exact I/O projections without exposing either full body."""
    first = _snapshot(client)
    second = _snapshot(client, 2)
    for version, digest, key, status in [(1, first, "query", "draft"), (2, second, "count", "published")]:
        response = client.get(f"/workflows/contract/versions/{version}/contract", headers=AUTH)
        assert response.status_code == 200, response.text
        data = response.json()["data"]
        assert set(data) == {
            "workflow_id",
            "version",
            "schema_version",
            "kind",
            "status",
            "body_hash",
            "inputs",
            "outputs",
            "descriptor_revision",
        }
        assert (data["workflow_id"], data["version"], data["body_hash"], data["status"]) == (
            "contract",
            version,
            digest,
            status,
        )
        assert data["inputs"][0]["key"] == key
        assert "default" not in data["inputs"][1]
        assert len(data["descriptor_revision"]) == 64
        assert SENTINEL not in response.text and "PRIVATE_ENV_NAME" not in response.text
    with Session(client.app.state.test_engine) as session:
        assert session.exec(select(WorkflowDefinitionAsset)).all() == []
        assert len(session.exec(select(WorkflowVersionAsset)).all()) == 2
    assert client.app.state.workflow_registry.list_workflows() == []


def test_missing_bearer_is_401_before_snapshot_access(client: TestClient) -> None:
    """The explicit bearer gate uses the existing host authentication envelope."""
    response = client.get("/workflows/contract/versions/1/contract")
    assert response.status_code == 401
    assert response.json()["code"] == 401


@pytest.mark.parametrize("version", ["0", "-1", "1.0", "abc", "+1"])
def test_nonpositive_or_noninteger_versions_are_safe_422(client: TestClient, version: str) -> None:
    """Invalid decimal versions cannot reach persistence."""
    response = client.get(f"/workflows/contract/versions/{version}/contract", headers=AUTH)
    assert response.status_code == 422
    assert response.json()["code"] == 422
    assert response.json()["data"]["metadata"]["code"] == "VALIDATION_FAILED"


def test_absent_version_is_404_without_falling_back_to_another_snapshot(client: TestClient) -> None:
    """Another stored version is never an implicit fallback."""
    _snapshot(client)
    response = client.get("/workflows/contract/versions/2/contract", headers=AUTH)
    assert response.status_code == 404
    assert response.json()["data"]["metadata"]["code"] == "WORKFLOW_VERSION_NOT_FOUND"


@pytest.mark.parametrize("corruption", ["hash", "identity", "schema", "status", "yaml", "nonfinite"])
def test_corruption_is_safe_500_and_never_a_missing_fallback(client: TestClient, corruption: str) -> None:
    """Corrupt committed rows are distinct from absent identities."""
    _snapshot(client, 2, corruption)
    response = client.get("/workflows/contract/versions/2/contract", headers=AUTH)
    assert response.status_code == 500
    assert response.json()["data"]["metadata"]["code"] == "WORKFLOW_SNAPSHOT_INVALID"
    assert SENTINEL not in response.text and "PRIVATE_ENV_NAME" not in response.text


def test_database_failure_is_safe_503(client: TestClient) -> None:
    """SQL failure metadata is stable and excludes the underlying exception."""

    def unavailable(*_args: Any) -> None:
        raise SQLAlchemyError("private-database-detail")

    event.listen(client.app.state.test_engine, "before_cursor_execute", unavailable)
    try:
        response = client.get("/workflows/contract/versions/1/contract", headers=AUTH)
    finally:
        event.remove(client.app.state.test_engine, "before_cursor_execute", unavailable)
    assert response.status_code == 503
    assert response.json()["data"]["metadata"]["code"] == "WORKFLOW_STORE_UNAVAILABLE"
    assert "private-database-detail" not in response.text


@pytest.mark.parametrize(
    "version", ["2147483648", "9" * 5000], ids=["outside_pg_integer", "outside_python_conversion"]
)
def test_positive_versions_outside_storage_range_are_missing_not_server_errors(
    client: TestClient, version: str
) -> None:
    """Unrepresentable positive identities cannot overflow Python or the DB integer."""
    response = client.get(f"/workflows/contract/versions/{version}/contract", headers=AUTH)
    assert response.status_code == 404
    assert response.json()["data"]["metadata"]["code"] == "WORKFLOW_VERSION_NOT_FOUND"
