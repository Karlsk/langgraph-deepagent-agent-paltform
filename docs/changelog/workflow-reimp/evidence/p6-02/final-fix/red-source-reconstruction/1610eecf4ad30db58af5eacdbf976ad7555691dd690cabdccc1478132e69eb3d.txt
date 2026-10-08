"""P5 authenticated immutable version pagination."""

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from app.models.workflow_definition import WorkflowVersionAsset
from app.workflow import api, store
from tests.unit.workflow import test_api_publish as fixtures
from tests.unit.workflow.p4_fixtures import leaf

pytestmark = [pytest.mark.unit, pytest.mark.usefixtures("isolated_user_workflow_dir")]


@pytest.fixture()
def db_engine() -> Generator[Engine, None, None]:
    """Db engine."""
    yield from fixtures.db_engine.__wrapped__()


@pytest.fixture()
def client(tmp_path: Path, db_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    """Client."""
    yield from fixtures.client.__wrapped__(tmp_path, db_engine, monkeypatch)


def test_versions_descending_stable_pages_and_snapshot_fields(client: TestClient, db_engine: Engine) -> None:
    """Versions descending stable pages and snapshot fields."""
    fixtures.seed(db_engine)
    assert client.post("/workflows/child/publish", json={"comment": "release"}).status_code == 200
    with Session(db_engine) as session:
        store.save_definition(leaf(value="draft"), session=session)
    (store.user_workflow_dir() / "child.yaml").write_text("broken mirror")
    response = client.get("/workflows/child/versions?page=1&pageSize=2")
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["page"] == 1 and data["pageSize"] == 2 and data["total"] == 3
    assert [item["version"] for item in data["items"]] == [3, 2]
    assert [item["status"] for item in data["items"]] == ["draft", "published"]
    assert data["items"][1]["comment"] == "release"
    assert all(set(item) == {"version", "kind", "created_at", "comment", "status"} for item in data["items"])
    assert client.get("/workflows/child/versions?page=1&pageSize=2").json() == response.json()
    assert client.get("/workflows/child/versions?page=2&pageSize=2").json()["data"]["items"][0]["version"] == 1
    assert client.get("/workflows/child/versions?page=3&pageSize=2").json()["data"]["items"] == []
    defaults = client.get("/workflows/child/versions").json()["data"]
    assert defaults["page"] == 1 and defaults["pageSize"] == 20


@pytest.mark.parametrize("query", ["pageSize=0", "pageSize=101", "page=0"])
def test_versions_invalid_pagination(client: TestClient, query: str) -> None:
    """Versions invalid pagination."""
    assert client.get(f"/workflows/child/versions?{query}").status_code == 422


def test_versions_auth_unknown_and_bad_snapshot(client: TestClient, db_engine: Engine) -> None:
    """Versions auth unknown and bad snapshot."""
    assert client.get("/workflows/missing/versions").status_code == 404
    fixtures.seed(db_engine)
    with Session(db_engine) as session:
        row = session.exec(select(WorkflowVersionAsset)).one()
        row.body_hash = "corrupt"
        session.add(row)
        session.commit()
    assert client.get("/workflows/child/versions").status_code == 500
    fixtures.fixtures._add_mock_auth(client.app, username="ordinary_user")
    assert client.get("/workflows/missing/versions").status_code == 404
    client.app.dependency_overrides.pop(api.get_current_user)
    assert client.get("/workflows/child/versions").status_code == 403


def test_publish_and_versions_have_independent_rate_buckets(client: TestClient, db_engine: Engine) -> None:
    """Publish and versions have independent rate buckets."""
    fixtures.seed(db_engine)
    for _ in range(20):
        assert client.post("/workflows/child/publish").status_code == 200
    assert client.post("/workflows/child/publish").status_code == 429
    assert client.get("/workflows/child/versions").status_code == 200
