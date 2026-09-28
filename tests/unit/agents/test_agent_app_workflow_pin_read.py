"""Read responses expose the existing publish pin without accepting client writes."""

from collections.abc import Generator
from unittest.mock import AsyncMock, MagicMock

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.v1 import apps
from app.core.limiter import limiter
from app.models.agent_assets import AgentApp
from app.models.user import User
from app.schemas.agent_apps import AgentAppCreate, AgentAppUpdate

pytestmark = pytest.mark.unit


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    """Exercise real route response serialization with an in-memory ORM row."""
    row = AgentApp(id=1, name="chat", system_prompt="", engine="workflow", workflow_id="chat", workflow_version=4, status="published")
    db = MagicMock()
    db.get.return_value = row
    db.exec.return_value.all.return_value = [row]
    monkeypatch.setattr(apps, "paginate_by_name", lambda *args, **kwargs: {"items": [row], "total": 1, "page": 1, "page_size": 20})
    monkeypatch.setattr(apps.agent_apps_service, "publish_agent_app", AsyncMock(return_value=row))
    application = FastAPI()
    application.state.limiter = limiter
    limiter.reset()
    application.include_router(apps.router)
    application.dependency_overrides[apps.get_db_session] = lambda: db
    application.dependency_overrides[apps.get_current_user] = lambda: User(id=1, email="pin@example.test", hashed_password="test")  # noqa: S106 — test double
    with TestClient(application) as test_client:
        yield test_client


@pytest.mark.parametrize("path", ["/apps", "/apps/page", "/apps/published", "/apps/1", "/apps/1/publish"])
def test_read_routes_project_orm_pin(client: TestClient, path: str) -> None:
    """All list/detail/publication responses retain the persisted pin."""
    response = client.post(path) if path.endswith("publish") else client.get(path)
    assert response.status_code == 200
    data = response.json()["data"]
    row = data[0] if isinstance(data, list) else data["items"][0] if "items" in data else data
    assert row["workflow_version"] == 4


@pytest.mark.parametrize("engine", ["workflow", "deepagents"])
def test_null_pin_is_preserved(engine: str) -> None:
    """Unpublished workflow and deepagents rows retain null pins."""
    from_attributes = apps.AgentAppRead.model_validate(
        AgentApp(id=2, name="unpinned", system_prompt="", engine=engine, workflow_id="chat" if engine == "workflow" else None),
        from_attributes=True,
    )
    assert from_attributes.model_dump()["workflow_version"] is None


@pytest.mark.parametrize("schema,payload", [(AgentAppCreate, {"name": "chat", "engine": "workflow", "workflow_id": "chat"}), (AgentAppUpdate, {"workflow_id": "chat"})])
def test_pin_cannot_be_written(schema: type[AgentAppCreate] | type[AgentAppUpdate], payload: dict[str, str]) -> None:
    """Read-only pin injection is rejected by both mutation schemas."""
    with pytest.raises(ValidationError):
        schema.model_validate({**payload, "workflow_version": 99})
