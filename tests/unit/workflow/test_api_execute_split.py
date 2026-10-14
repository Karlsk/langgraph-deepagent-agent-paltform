"""The deprecated execute route shares task semantics."""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlmodel import Session as DBSession

from app.api.v1.auth import get_current_user
from app.core.config import Settings, settings
from app.workflow import api
from app.workflow.store import delete_definition_yaml, save_definition
from tests.unit.workflow import test_api as api_fixtures


@pytest.fixture(name="db_engine")
def execute_db_engine() -> Generator[Engine, None, None]:
    """Reuse the established isolated database fixture."""
    yield from api_fixtures.db_engine.__wrapped__()


@pytest.fixture(name="client")
def execute_client(tmp_path, db_engine: Engine) -> Generator[TestClient, None, None]:
    """Reuse the established real HTTP harness."""
    yield from api_fixtures.client.__wrapped__(tmp_path, db_engine)


pytestmark = [pytest.mark.unit, pytest.mark.usefixtures("isolated_user_workflow_dir")]


def test_old_execute_uses_task_service_and_header(client: TestClient) -> None:
    """The compatibility route shares task output and advertises deprecation."""
    task = client.post("/workflows/echo_demo/tasks", json={})
    old = client.post("/workflows/echo_demo/execute", json={})
    assert task.status_code == old.status_code == 200
    assert task.json()["data"]["outputs"] == old.json()["data"]["outputs"]
    assert old.headers["Deprecation"] == 'version="workflow.execute"'
    assert "Sunset" not in old.headers


def test_execute_sunset_is_fixed_configured_date(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """A configured HTTP date is sent verbatim as the Sunset header."""
    value = "Wed, 30 Sep 2026 00:00:00 GMT"
    monkeypatch.setenv("WORKFLOW_EXECUTE_SUNSET_AT", value)
    configured = Settings()
    monkeypatch.setattr(settings, "WORKFLOW_EXECUTE_SUNSET_AT", configured.WORKFLOW_EXECUTE_SUNSET_AT)
    response = client.post("/workflows/echo_demo/execute", json={})
    assert response.headers["Sunset"] == value


def test_execute_rejects_extra_input_with_deprecation_header(client: TestClient) -> None:
    """The old route applies the same field validation and always sends its header."""
    response = client.post("/workflows/echo_demo/execute", json={"input": {"unknown": "value"}})
    assert response.status_code == 422
    assert response.headers["Deprecation"] == 'version="workflow.execute"'
    assert response.json()["data"]["metadata"]["issues"][0]["field"] == "input"


def test_execute_chat_uses_same_kind_split(client: TestClient, db_engine: Engine) -> None:
    """The compatibility route rejects chat and still advertises deprecation."""
    definition = client.app.state.workflow_registry.get_workflow_definition("echo_demo")
    definition.kind = "chat"
    definition.nodes = [node for node in definition.nodes if node.type != "output"]
    definition.edges = []
    definition.outputs[0].key = "answer"
    definition.nodes[0].outputs[0].key = "answer"
    definition.nodes[0].inputs = {"answer": "hello"}
    with DBSession(db_engine) as session:
        # kind is immutable once stored: drop the current row and rebuild under the same id.
        delete_definition_yaml(definition.workflow_id, session=session)
        save_definition(definition, session=session)
    response = client.post("/workflows/echo_demo/execute", json={})
    assert response.status_code == 409
    assert response.headers["Deprecation"] == 'version="workflow.execute"'


def test_execute_auth_failure_keeps_deprecation_headers(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Dependency failures still advertise the deprecated route and fixed Sunset."""
    value = "Wed, 30 Sep 2026 00:00:00 GMT"
    monkeypatch.setenv("WORKFLOW_EXECUTE_SUNSET_AT", value)
    monkeypatch.setattr(settings, "WORKFLOW_EXECUTE_SUNSET_AT", Settings().WORKFLOW_EXECUTE_SUNSET_AT)
    client.app.dependency_overrides.pop(get_current_user)
    response = client.post("/workflows/echo_demo/execute", json={})
    assert response.status_code in (401, 403)
    assert response.headers["Deprecation"] == 'version="workflow.execute"'
    assert response.headers["Sunset"] == value


def test_execute_malformed_json_keeps_deprecation_header(client: TestClient) -> None:
    """Framework JSON parsing failures retain the compatibility header."""
    response = client.post(
        "/workflows/echo_demo/execute", content="{bad", headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422
    assert response.headers["Deprecation"] == 'version="workflow.execute"'


def test_execute_rate_limit_keeps_deprecation_header(client: TestClient) -> None:
    """Slowapi errors retain the compatibility header."""
    api.limiter.reset()
    responses = [client.post("/workflows/echo_demo/execute", json={}) for _ in range(21)]
    assert responses[-1].status_code == 429
    assert responses[-1].headers["Deprecation"] == 'version="workflow.execute"'
