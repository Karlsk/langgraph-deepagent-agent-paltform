"""One current preview wrapper with safe field paths and scoped candidates."""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.workflow import api
from tests.unit.workflow.p4_fixtures import leaf
from tests.unit.workflow import test_api_validation as preview_fixtures

pytestmark = pytest.mark.unit
client = preview_fixtures.client


def _raw() -> dict:
    raw = leaf("editor_preview").model_dump(mode="json")
    raw["inputs"] = [
        {"key": "optional", "type": "str", "required": False},
        {"key": "explicit", "type": "json", "default": None},
    ]
    return raw


def test_wrapper_preview_retains_declaration_presence_and_omits_only_candidates(client: TestClient) -> None:
    """Plain preview preserves null/default omission and never synthesizes candidate authority."""
    response = client.post("/workflows/validate", json={"definition": _raw()})
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert set(data) == {"definition", "catalog", "warnings"}
    assert "default" not in data["definition"]["inputs"][0]
    assert data["definition"]["inputs"][1]["default"] is None
    assert client.post("/workflows/validate", json=_raw()).status_code == 422


def test_candidate_preview_returns_scoped_projection_without_persisting(client: TestClient) -> None:
    """Consumer reads source output after the actual predecessor and receives a stable revision."""
    body = {
        "definition": _raw(),
        "consumer": {
            "node_key": "result",
            "field_path": ["nodes", "1", "inputs", "value"],
            "phase": "input",
            "binding_mode": "ref",
        },
    }
    response = client.post("/workflows/validate", json=body)
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    candidates = data["candidates"]
    entry = next(item for item in candidates["entries"] if item["path"] == ["nodes", "emit", "outputs", "value"])
    assert entry["available"] and entry["reason"] is None
    repeated = client.post("/workflows/validate", json=body)
    assert repeated.json()["data"]["candidates"]["revision"] == candidates["revision"]
    assert client.get("/workflows/editor_preview").status_code == 404


@pytest.mark.parametrize(
    "patch,field",
    [
        ({"accepted_types": ["str"]}, "accepted_types"),
        (
            {"consumer": {"node_key": "result", "field_path": [], "phase": "input", "binding_mode": "ref"}},
            "consumer/field_path",
        ),
        (
            {
                "consumer": {
                    "node_key": "result",
                    "field_path": ["nodes", "1", "config", "code"],
                    "phase": "input",
                    "binding_mode": "ref",
                }
            },
            "consumer/field_path",
        ),
        (
            {"consumer": {"node_key": "result", "field_path": ["nodes", "1", "inputs", "value"], "phase": "input"}},
            "consumer/binding_mode",
        ),
    ],
)
def test_invalid_consumer_is_located_in_wrapper_without_echoing_values(
    client: TestClient, patch: dict, field: str
) -> None:
    """Wrapper errors never masquerade as nested definition paths or leak submitted values."""
    response = client.post("/workflows/validate", json={"definition": _raw(), **patch})
    assert response.status_code == 422
    issues = response.json()["data"]["metadata"]["issues"]
    assert issues[0]["field"] == field
    assert issues[0]["code"] == "VARIABLE_CONSUMER_INVALID"


def test_definition_shape_error_stays_dsl_relative(client: TestClient) -> None:
    """Existing DSL issue consumers keep nodes/... locators after the wrapper change."""
    raw = _raw()
    raw["nodes"][0]["outputs"][0]["secret-key"] = "do-not-echo"
    response = client.post("/workflows/validate", json={"definition": raw})
    assert response.status_code == 422
    assert response.json()["data"]["metadata"]["issues"][0]["field"] == "nodes/0/outputs/0"
    assert "do-not-echo" not in response.text and "secret-key" not in response.text


def test_candidate_preview_database_failure_is_503(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """A failed fact snapshot cannot produce authoritative empty candidates."""

    def unavailable(*args: object, **kwargs: object) -> None:
        raise SQLAlchemyError("private-db-detail")

    monkeypatch.setattr(api, "_provider_ref_report", unavailable)
    response = client.post(
        "/workflows/validate",
        json={
            "definition": _raw(),
            "consumer": {
                "node_key": "result",
                "field_path": ["nodes", "1", "inputs", "value"],
                "phase": "input",
                "binding_mode": "ref",
            },
        },
    )
    assert response.status_code == 503
    assert "private-db-detail" not in response.text


def test_oversized_numeric_consumer_index_is_a_safe_422(client: TestClient) -> None:
    """An untrusted numeric path segment must not reach Python's int conversion limit."""
    response = client.post(
        "/workflows/validate",
        json={
            "definition": _raw(),
            "consumer": {
                "node_key": "result",
                "field_path": ["nodes", "9" * 5000, "inputs", "value"],
                "phase": "input",
                "binding_mode": "ref",
            },
        },
    )
    assert response.status_code == 422
    issues = response.json()["data"]["metadata"]["issues"]
    assert issues[0]["code"] == "VARIABLE_CONSUMER_INVALID"
    assert issues[0]["field"] == "consumer/field_path"
