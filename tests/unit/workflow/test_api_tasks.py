"""P5 task execution contract at the HTTP boundary."""

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlmodel import Session as DBSession
from sqlmodel import select

from app.models.workflow_run import WorkflowRun
from app.workflow import api, dsl
from app.workflow.store import delete_definition_yaml, save_definition
from tests.unit.workflow import test_api as api_fixtures


@pytest.fixture(name="db_engine")
def task_db_engine() -> Generator[Engine, None, None]:
    """Reuse the established isolated database fixture."""
    yield from api_fixtures.db_engine.__wrapped__()


@pytest.fixture(name="client")
def task_client(tmp_path, db_engine: Engine) -> Generator[TestClient, None, None]:
    """Reuse the established real HTTP harness."""
    yield from api_fixtures.client.__wrapped__(tmp_path, db_engine)


pytestmark = [pytest.mark.unit, pytest.mark.usefixtures("isolated_user_workflow_dir")]


def test_task_success_shape(client: TestClient) -> None:
    """Return the frozen task response shape."""
    response = client.post("/workflows/echo_demo/tasks", json={})
    assert response.status_code == 200
    assert set(response.json()["data"]) == {"outputs", "output_json", "run_id", "workflow_version", "duration_ms"}
    assert response.json()["data"]["outputs"] == {"response": "hello"}


def test_task_input_field_errors_do_not_start_run(client: TestClient, db_engine) -> None:
    """Reject invalid fields before invoking a workflow."""
    definition = client.app.state.workflow_registry.get_workflow_definition("echo_demo")
    definition.inputs = [dsl.FieldDef(key="secret", type=dsl.FieldType.str)]
    with DBSession(db_engine) as session:
        save_definition(definition, session=session)
    response = client.post("/workflows/echo_demo/tasks", json={"secret": 7, "extra": "sk-secret-canary"})
    assert response.status_code == 422
    issues = response.json()["data"]["metadata"]["issues"]
    assert {issue["field"] for issue in issues} == {"secret", "extra"}
    assert "sk-secret-canary" not in response.text
    with DBSession(db_engine) as session:
        assert session.exec(select(WorkflowRun)).all() == []


def test_named_input_key_is_not_unwrapped(client: TestClient, db_engine, monkeypatch: pytest.MonkeyPatch) -> None:
    """The selected version is used by both input preflight and the run."""
    definition = client.app.state.workflow_registry.get_workflow_definition("echo_demo")
    definition.inputs = [dsl.FieldDef(key="input", type=dsl.FieldType.str)]
    with DBSession(db_engine) as session:
        save_definition(definition, session=session)
    selected_versions: list[int] = []
    original = api._task_preflight

    def record_preflight(selected: dsl.WorkflowDefinition, raw: dict) -> dict:
        selected_versions.append(selected.version)
        return original(selected, raw)

    monkeypatch.setattr(api, "_task_preflight", record_preflight)
    response = client.post("/workflows/echo_demo/tasks", json={"input": "named field"})
    assert response.status_code == 200
    version = response.json()["data"]["workflow_version"]
    assert selected_versions == [version] and version == 2
    with DBSession(db_engine) as session:
        run = session.exec(select(WorkflowRun)).one()
        assert run.workflow_version == version and run.input_data == {"input": "named field"}


def test_chat_task_is_rejected(client: TestClient, db_engine) -> None:
    """Chat workflows require their session entry point."""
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
    response = client.post("/workflows/echo_demo/tasks", json={})
    assert response.status_code == 409


def test_non_object_input_has_field_issue_after_definition_selection(client: TestClient) -> None:
    """Malformed bodies use the task envelope while unknown IDs remain 404."""
    response = client.post("/workflows/echo_demo/tasks", json=["not an object"])
    assert response.status_code == 422
    assert response.json()["data"]["metadata"]["issues"] == [
        {"field": "", "message": "expects object", "code": "FIELD_INVALID"}
    ]
    assert client.post("/workflows/missing/tasks", json=["not an object"]).status_code == 404


@pytest.mark.parametrize("route", ["tasks", "execute"])
def test_explicit_null_does_not_start_empty_input_run(client: TestClient, db_engine: Engine, route: str) -> None:
    """Explicit JSON null differs from an omitted body and creates no audit row."""
    response = client.post(
        f"/workflows/echo_demo/{route}", content="null", headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422
    assert response.json()["data"]["metadata"]["issues"] == [
        {"field": "", "message": "expects object", "code": "FIELD_INVALID"}
    ]
    with DBSession(db_engine) as session:
        assert session.exec(select(WorkflowRun)).all() == []
