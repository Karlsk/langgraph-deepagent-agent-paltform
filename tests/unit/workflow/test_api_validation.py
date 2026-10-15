"""The editor preview and PUT share safe, located save diagnostics."""

import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine

from app.api.v1.auth import get_current_user
from app.api.v1.agent_assets_common import get_db_session
from app.core.limiter import limiter
from app.models.provider import ModelConfig, Provider
from app.workflow import api
from app.workflow.registry import WorkflowRegistry
from app.workflow.validation import ValidationIssue, ValidationReport
from tests.unit.workflow.p4_fixtures import leaf

pytestmark = pytest.mark.unit


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[TestClient]:
    """Use a disposable in-memory DB and no external service."""
    engine: Engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    app = FastAPI()
    app.state.limiter = limiter
    app.state.workflow_registry = WorkflowRegistry()
    app.state.test_engine = engine
    app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)
    app.include_router(api.router)

    def database() -> Iterator[Session]:
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_db_session] = database
    app.dependency_overrides[get_current_user] = lambda: object()
    monkeypatch.setattr(api, "validate_reference", lambda _ref: (_ for _ in ()).throw(ValueError("sk-provider-leak")))
    previous = limiter.enabled
    limiter.enabled = False
    try:
        with TestClient(app) as http:
            yield http
    finally:
        limiter.enabled = previous
        engine.dispose()


def _issues(response: object) -> list[dict[str, str]]:
    """Extract the frozen 422 issue list."""
    assert isinstance(response, dict)
    assert response["code"] == 422
    issues: list[dict[str, str]] = response["data"]["metadata"]["issues"]
    assert all(set(issue) == {"field", "message", "code"} for issue in issues)
    return issues


def test_preview_redacts_bad_shape_and_provider_secret(client: TestClient) -> None:
    """Malformed values and provider details never reach diagnostics or summaries."""
    payload = leaf("shape").model_dump(mode="json")
    payload["nodes"][0]["config"]["credential"] = "sk-shape-leak"
    payload["nodes"][0]["outputs"][0]["credential"] = "sk-shape-leak"
    for request in (client.post("/workflows/validate", json={"definition": payload}), client.put("/workflows/shape", json=payload)):
        assert request.status_code == 422
        assert {issue["code"] for issue in _issues(request.json())} == {"DSL_SHAPE_INVALID"}
        assert _issues(request.json())[0]["field"] == "nodes/0/outputs/0"
        assert "sk-shape-leak" not in request.text

    provider = leaf("provider").model_dump(mode="json")
    provider["nodes"][0] = {
        "key": "emit",
        "type": "llm",
        "config": {"provider_ref": "sk-provider-leak"},
        "outputs": [{"key": "value", "type": "str"}],
    }
    for request in (
        client.post("/workflows/validate", json={"definition": provider}),
        client.put("/workflows/provider", json=provider),
    ):
        assert request.status_code == 422
        assert _issues(request.json())[0]["field"] == "nodes/0/config/provider_ref"
        assert _issues(request.json())[0]["code"] == "NODE_POLICY_INVALID"
        assert "sk-provider-leak" not in request.text


def test_preview_rejects_unsafe_workflow_id(client: TestClient) -> None:
    """The body ID is checked before any DB or mirror path can be derived."""
    payload = leaf("safe").model_dump(mode="json")
    payload["workflow_id"] = "../escape"
    response = client.post("/workflows/validate", json={"definition": payload})
    assert response.status_code == 422
    assert _issues(response.json())[0]["field"] == "workflow_id"
    assert _issues(response.json())[0]["code"] == "DSL_SHAPE_INVALID"
    assert "../escape" not in response.text


def test_preview_node_policy_matches_put(client: TestClient) -> None:
    """The HTTP python code guard gives the same located issue on both routes."""
    payload = leaf("policy").model_dump(mode="json")
    payload["nodes"][0]["config"] = {"entry": "sk-policy-leak"}
    preview = client.post("/workflows/validate", json={"definition": payload})
    saved = client.put("/workflows/policy", json=payload)
    assert preview.status_code == saved.status_code == 422
    assert _issues(preview.json()) == _issues(saved.json())
    assert _issues(preview.json())[0]["field"] == "nodes/0/config/entry"
    assert _issues(preview.json())[0]["code"] == "NODE_POLICY_INVALID"
    assert "sk-policy-leak" not in preview.text + saved.text


def test_preview_reports_database_unavailable_as_503(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """A DB read failure cannot be mistaken for an empty dependency catalog."""

    def unavailable(*_args: object, **_kwargs: object) -> None:
        raise SQLAlchemyError("internal db detail")

    monkeypatch.setattr(api, "_preview_definition", unavailable)
    response = client.post("/workflows/validate", json={"definition": leaf("offline").model_dump(mode="json")})
    assert response.status_code == 503
    assert "internal db detail" not in response.text


def test_preview_provider_database_unavailable_as_503(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """A provider catalog outage is also a preview DB outage."""

    def unavailable(*_args: object) -> None:
        raise SQLAlchemyError("provider db detail")

    monkeypatch.setattr(api, "validate_reference_in_session", unavailable)
    payload = leaf("provider_offline").model_dump(mode="json")
    payload["nodes"][0] = {"key": "emit", "type": "llm", "config": {"provider_ref": "acme/model"}}
    response = client.post("/workflows/validate", json={"definition": payload})
    assert response.status_code == 503
    assert "provider db detail" not in response.text


def test_preview_requires_login(client: TestClient) -> None:
    """The route must retain the host login dependency."""

    def forbidden() -> None:
        raise HTTPException(status_code=403, detail="forbidden")

    client.app.dependency_overrides[get_current_user] = forbidden
    response = client.post("/workflows/validate", json={"definition": leaf("forbidden").model_dump(mode="json")})
    assert response.status_code == 403


def test_semantic_issues_never_echo_submitted_values(client: TestClient) -> None:
    """The entire 422 envelope hides submitted keys and refs while locating their map."""
    payload = leaf("semantic").model_dump(mode="json")
    payload["nodes"][0] = {
        "key": "sk_secret_node",
        "type": "llm",
        "inputs": {"sk_secret_key": "${input.sk_secret_ref}", "user_prompt": "${input.sk_secret_ref}"},
        "outputs": [{"key": "value", "type": "str"}],
    }
    payload["entry_point"] = "sk_secret_node"
    payload["edges"] = [{"source": "sk_secret_node", "target": "END"}]
    for response in (
        client.post("/workflows/validate", json={"definition": payload}),
        client.put("/workflows/semantic", json=payload),
    ):
        assert response.status_code == 422
        body = response.json()
        issues = _issues(body)
        assert any(issue["code"] == "REF_NOT_FOUND" for issue in issues)
        assert any(issue["field"] == "nodes/0/inputs/*" for issue in issues)
        assert any(issue["field"] == "nodes/0/inputs/user_prompt" for issue in issues)
        for marker in ("sk_secret_node", "sk_secret_key", "sk_secret_ref"):
            assert marker not in response.text


@pytest.mark.parametrize("node_type", ["llm", "react"])
@pytest.mark.parametrize("provider_state", ["missing", "disabled_provider", "disabled_model"])
def test_preview_and_put_reject_unavailable_provider_for_model_nodes(
    client: TestClient, node_type: str, provider_state: str
) -> None:
    """Both model node types use the request DB snapshot before either route accepts a reference."""
    with Session(client.app.state.test_engine) as session:
        if provider_state != "missing":
            provider = Provider(
                name="acme",
                type="OPENAI",
                enabled=provider_state != "disabled_provider",
                auth_config={"api_key": "sk-db-secret"},
            )
            session.add(provider)
            session.flush()
            assert provider.id is not None
            session.add(
                ModelConfig(
                    provider_id=provider.id,
                    name="model",
                    model_id="model",
                    enabled=provider_state != "disabled_model",
                )
            )
            session.commit()

    payload = leaf("provider_guard").model_dump(mode="json")
    payload["nodes"][0] = {
        "key": "emit",
        "type": node_type,
        "config": {"provider_ref": "acme/model"},
        "inputs": {"user_prompt": "hello", **({"tools": ["tool"]} if node_type == "react" else {})},
        "outputs": [{"key": "value", "type": "str"}],
    }
    preview = client.post("/workflows/validate", json={"definition": payload})
    saved = client.put("/workflows/provider_guard", json=payload)
    assert preview.status_code == saved.status_code == 422
    for response in (preview, saved):
        assert _issues(response.json()) == [
            {"field": "nodes/0/config/provider_ref", "message": "provider_ref invalid", "code": "NODE_POLICY_INVALID"}
        ]
        assert "sk-db-secret" not in response.text
    with Session(client.app.state.test_engine) as session:
        assert session.get(api.WorkflowDefinitionAsset, "provider_guard") is None


def test_known_ports_are_located_without_disclosing_dynamic_inputs(client: TestClient) -> None:
    """A fixed React input port retains its field path while arbitrary submitted keys stay hidden."""
    payload = leaf("ports").model_dump(mode="json")
    payload["nodes"][0] = {
        "key": "emit",
        "type": "react",
        "inputs": {"system_prompt": "${input.sk_secret_ref}", "sk_secret_key": "${input.sk_secret_ref}", "tools": []},
        "outputs": [{"key": "value", "type": "str"}],
    }
    for response in (client.post("/workflows/validate", json={"definition": payload}), client.put("/workflows/ports", json=payload)):
        assert response.status_code == 422
        fields = {issue["field"] for issue in _issues(response.json())}
        assert "nodes/0/inputs/system_prompt" in fields
        assert "nodes/0/inputs/*" in fields
        assert "sk_secret" not in response.text


def test_preview_and_put_accept_react_with_available_provider(client: TestClient) -> None:
    """A resolved React provider stays usable on both paths and survives save."""
    with Session(client.app.state.test_engine) as session:
        provider = Provider(name="acme", type="OPENAI", auth_config={"api_key": "sk-db-secret"})
        session.add(provider)
        session.flush()
        assert provider.id is not None
        session.add(ModelConfig(provider_id=provider.id, name="model", model_id="model"))
        session.commit()
    payload = leaf("react_ok").model_dump(mode="json")
    payload["nodes"][0] = {
        "key": "emit",
        "type": "react",
        "config": {"provider_ref": "acme/model"},
        "inputs": {"user_prompt": "hello", "tools": ["tool"]},
        "outputs": [{"key": "value", "type": "str"}],
    }
    assert client.post("/workflows/validate", json={"definition": payload}).status_code == 200
    response = client.put("/workflows/react_ok", json=payload)
    assert response.status_code == 200
    assert response.json()["data"]["nodes"][0]["config"]["provider_ref"] == "acme/model"
    assert "sk-db-secret" not in response.text


def test_preview_limiter_is_independent_of_put(client: TestClient) -> None:
    """Exhausting the preview bucket does not consume the save route's bucket."""
    assert limiter._storage.__class__.__name__ == "MemoryStorage"  # noqa: SLF001 — isolated unit test storage
    limiter._storage.reset()  # noqa: SLF001 — isolate the global in-memory limiter
    limiter.enabled = True
    try:
        invalid = {"schema_version": "1"}
        for _ in range(20):
            assert client.post("/workflows/validate", json={"definition": invalid}).status_code == 422
        assert client.post("/workflows/validate", json={"definition": invalid}).status_code == 429
        assert client.put("/workflows/limiter_probe", json=invalid).status_code == 422
    finally:
        limiter.enabled = False
        limiter._storage.reset()  # noqa: SLF001 — leave no cross-test counters


@pytest.mark.parametrize(
    ("path", "safe_field"),
    [
        (("nodes", "0", "inputs", "sk_secret_key", "nested"), "nodes/0/inputs/*"),
        (("secrets", "sk_secret_key"), "secrets/*"),
        (("nodes", "0", "config", "inputs_mapping", "sk_secret_key"), "nodes/0/config/inputs_mapping/*"),
        (("nodes", "0", "config", "sk_secret_key"), "nodes/0/config/*"),
    ],
)
def test_issue_projection_hides_dynamic_path_segments(path: tuple[str, ...], safe_field: str) -> None:
    """The HTTP projection must not trust validator paths containing arbitrary map keys."""
    report = ValidationReport(issues=[ValidationIssue(code="REF_INVALID", path=path, message="sk_secret_value")])
    response = api._request_rejection(report)
    assert response.status_code == 422
    assert _issues(json.loads(response.body))[0]["field"] == safe_field
    assert b"sk_secret" not in response.body


def test_put_provider_database_error_is_safe_503(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    """Provider DB failure during admission must stay in the host envelope."""

    def unavailable(*_args: object, **_kwargs: object) -> None:
        raise SQLAlchemyError("sk-provider-db-secret")

    monkeypatch.setattr(api, "validate_reference", unavailable)
    monkeypatch.setattr(api, "validate_reference_in_session", unavailable)
    payload = leaf("provider_db_offline").model_dump(mode="json")
    payload["nodes"][0] = {"key": "emit", "type": "llm", "config": {"provider_ref": "acme/model"}}
    response = client.put("/workflows/provider_db_offline", json=payload)
    assert response.status_code == 503
    assert response.json()["code"] == 503
    assert "sk-provider-db-secret" not in response.text


@pytest.mark.usefixtures("isolated_user_workflow_dir")
def test_preview_and_put_reject_a_kind_change(client: TestClient) -> None:
    """Both save routes locate a kind flip on the ``kind`` field and keep the stored row."""
    assert client.put("/workflows/kind_pin", json=leaf("kind_pin").model_dump(mode="json")).status_code == 200

    flipped = leaf("kind_pin").model_dump(mode="json")
    flipped["kind"] = "chat"
    for response in (
        client.post("/workflows/validate", json={"definition": flipped}),
        client.put("/workflows/kind_pin", json=flipped),
    ):
        assert response.status_code == 422
        located = [issue for issue in _issues(response.json()) if issue["code"] == "KIND_IMMUTABLE"]
        assert [issue["field"] for issue in located] == ["kind"]

    with Session(client.app.state.test_engine) as session:
        asset = session.get(api.WorkflowDefinitionAsset, "kind_pin")
    assert asset is not None and asset.kind == "task"
