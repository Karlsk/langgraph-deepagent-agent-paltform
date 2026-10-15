"""Every authenticated team member can manage shared workflows without a role."""

from collections.abc import Iterator
from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from app.api.v1.auth import get_current_user
from app.core.config import settings
from tests.unit.workflow import test_api_auth as auth_fixtures

pytestmark = [pytest.mark.unit, pytest.mark.usefixtures("isolated_user_workflow_dir")]


@pytest.fixture()
def client(tmp_path: Path) -> Iterator[TestClient]:
    """Reuse the offline router and in-memory database fixture."""
    yield from auth_fixtures.client.__wrapped__(tmp_path)


@pytest.mark.parametrize("username", ["team_member", "admin"])
@pytest.mark.parametrize(
    "method,path,payload,status",
    [
        ("GET", "/workflows/capabilities", None, 200),
        ("PUT", "/workflows/echo_demo", auth_fixtures._SAVE_PAYLOAD, 200),
        ("DELETE", "/workflows/echo_demo", None, 200),
        ("POST", "/workflows/validate", {"definition": auth_fixtures._SAVE_PAYLOAD}, 200),
        ("POST", "/workflows/sync", {"dry_run": True}, 200),
        ("POST", "/workflows/echo_demo/publish", {}, 200),
        ("POST", "/workflows/echo_demo/nodes/greet/debug/prepare", {}, 422),
        ("POST", "/workflows/echo_demo/nodes/greet/debug", {}, 422),
        ("POST", "/workflows/echo_demo/snippet", {}, 422),
        ("POST", "/workflows/echo_demo/snippet/prepare", {}, 422),
    ],
)
def test_management_requires_login_only(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
    username: str,
    method: str,
    path: str,
    payload: dict[str, object] | None,
    status: int,
) -> None:
    """Ordinary members reach real operation or validation with no allowlist."""
    monkeypatch.setenv("WORKFLOW_ADMIN_USERNAMES", "")
    assert not hasattr(settings, "WORKFLOW_ADMIN_USERNAMES")

    async def current_member() -> MagicMock:
        return auth_fixtures._make_user(1, username)

    client.app.dependency_overrides[get_current_user] = current_member
    response = client.request(method, path, json=payload, headers={"Authorization": "Bearer test-member"})
    assert response.status_code == status, response.text
    if path.endswith("/capabilities"):
        assert response.json()["data"]["can_edit"] is True


@pytest.mark.parametrize(
    "method,path",
    [
        ("GET", "/workflows/capabilities"),
        ("PUT", "/workflows/echo_demo"),
        ("DELETE", "/workflows/echo_demo"),
        ("POST", "/workflows/validate"),
        ("POST", "/workflows/sync"),
        ("POST", "/workflows/echo_demo/publish"),
        ("POST", "/workflows/echo_demo/nodes/greet/debug/prepare"),
        ("POST", "/workflows/echo_demo/nodes/greet/debug"),
        ("POST", "/workflows/echo_demo/snippet"),
        ("POST", "/workflows/echo_demo/snippet/prepare"),
    ],
)
def test_management_still_requires_authentication(client: TestClient, method: str, path: str) -> None:
    """Removing roles never makes shared workflow operations anonymous."""
    response = client.request(method, path, json={})
    assert response.status_code in (401, 403), response.text
