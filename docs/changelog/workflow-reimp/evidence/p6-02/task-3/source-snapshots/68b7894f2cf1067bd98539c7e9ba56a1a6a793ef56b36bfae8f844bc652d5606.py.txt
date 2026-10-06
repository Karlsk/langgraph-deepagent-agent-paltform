"""P5 atomic publication, immutable snapshots and HTTP authorization."""

from collections.abc import Generator
from pathlib import Path
from unittest.mock import Mock

import pytest
import yaml
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlmodel import Session, select

from app.core.config import settings
from app.models.workflow_definition import WorkflowDefinitionAsset, WorkflowVersionAsset
from app.workflow import api, store
from tests.unit.workflow import test_api as fixtures
from tests.unit.workflow.p4_fixtures import caller, leaf
from tests.unit.workflow.test_publish_gate import edge, flow, node

pytestmark = [pytest.mark.unit, pytest.mark.usefixtures("isolated_user_workflow_dir")]


@pytest.fixture()
def db_engine() -> Generator[Engine, None, None]:
    """Db engine."""
    yield from fixtures.db_engine.__wrapped__()


@pytest.fixture()
def client(tmp_path: Path, db_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    """Client."""
    api.limiter.reset()
    monkeypatch.setattr(settings, "WORKFLOW_ADMIN_USERNAMES", ["admin_user"])
    yield from fixtures.save_client.__wrapped__(tmp_path, db_engine)


def seed(db_engine: Engine) -> None:
    """Seed."""
    with Session(db_engine) as session:
        store.save_definition(leaf(), session=session)


def test_put_always_drafts_client_published_status(client: TestClient) -> None:
    """Put always drafts client published status."""
    definition = leaf()
    definition.status = "published"
    definition.version = 999
    definition.nodes[0].config["sandboxed"] = True
    payload = definition.model_dump(mode="json")
    for expected in (1, 2):
        response = client.put("/workflows/child", json=payload)
        assert response.status_code == 200, response.text
        assert response.json()["data"]["status"] == "draft"
        assert response.json()["data"]["version"] == expected


def test_publish_repeat_is_read_only_and_put_requires_new_publication(
    client: TestClient, db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Publish repeat is read only and put requires new publication."""
    seed(db_engine)
    first = client.post("/workflows/child/publish", json={"comment": "first"})
    assert first.status_code == 200, first.text
    assert first.json()["data"]["version"] == 2
    with Session(db_engine) as session:
        current = store.load_definition(session, "child")
        assert current.status == "published"
        assert store._load_version_definition(session, "child", 1).status == "draft"
        old_snapshot = store._load_version_definition(session, "child", 2)
    with monkeypatch.context() as patcher:
        for target, name in (
            (store, "_upsert_dsl_definition"),
            (store, "rebuild_references"),
            (store, "_atomic_write"),
            (api, "_publish_current_definition"),
            (Session, "commit"),
        ):
            patcher.setattr(target, name, Mock(side_effect=AssertionError("repeat must not write")))
        repeat = client.post("/workflows/child/publish", json={"comment": "ignored"})
    assert repeat.status_code == 200, repeat.text
    assert repeat.json()["data"]["no_change"] is True
    assert repeat.json()["data"]["published_at"] == first.json()["data"]["published_at"]
    assert repeat.json()["data"]["version"] == 2
    with Session(db_engine) as session:
        store.save_definition(current, session=session)
        assert store.load_definition(session, "child").status == "draft"
    newer = client.post("/workflows/child/publish")
    assert newer.status_code == 200 and newer.json()["data"]["version"] == 4
    with Session(db_engine) as session:
        assert store._load_version_definition(session, "child", 2) == old_snapshot
        assert (
            session.exec(select(WorkflowVersionAsset).where(WorkflowVersionAsset.version == 2)).one().comment
            == "first"
        )


def test_publish_failure_rolls_back_all_rows_and_mirror(
    client: TestClient, db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Publish failure rolls back all rows and mirror."""
    seed(db_engine)
    before = (store.user_workflow_dir() / "child.yaml").read_bytes()
    monkeypatch.setattr(store, "rebuild_references", Mock(side_effect=RuntimeError("sk-secret-canary")))
    response = client.post("/workflows/child/publish")
    assert response.status_code == 500
    assert "sk-secret-canary" not in response.text
    with Session(db_engine) as session:
        assert store.load_definition(session, "child").version == 1
        assert len(session.exec(select(WorkflowVersionAsset)).all()) == 1
    assert (store.user_workflow_dir() / "child.yaml").read_bytes() == before


def test_publish_uses_pinned_status_not_current_status(client: TestClient, db_engine: Engine) -> None:
    """Publish uses pinned status not current status."""
    seed(db_engine)
    with Session(db_engine) as session:
        store.save_definition(caller(), session=session)
    rejected = client.post("/workflows/parent/publish")
    assert rejected.status_code == 422
    issues = rejected.json()["data"]["metadata"]["issues"]
    assert "PUBLISH_DEP_NOT_PUBLISHED" in {issue["code"] for issue in issues}
    assert all(set(issue) == {"field", "message", "code"} for issue in issues)
    assert client.post("/workflows/child/publish").status_code == 200
    with Session(db_engine) as session:
        store.save_definition(leaf(value="new draft"), session=session)
        store.save_definition(caller(pin=2), session=session)
    assert client.post("/workflows/parent/publish").status_code == 200


@pytest.mark.parametrize("damage", ["hash", "identity", "version", "status", "missing_status"])
def test_bad_published_snapshot_fails_closed(client: TestClient, db_engine: Engine, damage: str) -> None:
    """Bad published snapshot fails closed."""
    seed(db_engine)
    assert client.post("/workflows/child/publish").status_code == 200
    with Session(db_engine) as session:
        row = session.exec(select(WorkflowVersionAsset).where(WorkflowVersionAsset.version == 2)).one()
        body = yaml.safe_load(row.body)
        if damage == "identity":
            body["workflow_id"] = "other"
        elif damage == "version":
            body["version"] = 99
        elif damage == "status":
            body["status"] = "draft"
        elif damage == "missing_status":
            del body["status"]
        row.body = yaml.safe_dump(body)
        row.body_hash = "bad" if damage == "hash" else store._sha256(row.body)
        session.add(row)
        session.commit()
    assert client.post("/workflows/child/publish").status_code == 500


def test_publish_unknown_authorization_and_comment_validation(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Publish unknown authorization and comment validation."""
    assert client.post("/workflows/missing/publish").status_code == 404
    assert client.post("/workflows/missing/publish", json={"comment": "x" * 513}).status_code == 422
    assert client.post("/workflows/missing/publish", json={"extra": True}).status_code == 422
    monkeypatch.setattr(settings, "WORKFLOW_ADMIN_USERNAMES", [])
    assert client.post("/workflows/missing/publish").status_code == 403
    client.app.dependency_overrides.pop(api.get_current_user)
    assert client.post("/workflows/missing/publish").status_code == 403


def test_mirror_and_registry_failure_keep_successful_publication(
    client: TestClient, db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Mirror and registry failure keep successful publication."""
    seed(db_engine)
    monkeypatch.setattr(store, "_atomic_write", Mock(side_effect=OSError("private path")))
    monkeypatch.setattr(api, "_publish_current_definition", Mock(side_effect=RuntimeError("registry down")))
    response = client.post("/workflows/child/publish")
    assert response.status_code == 200
    assert response.json()["data"]["metadata"]["warnings"][0]["code"] == "WORKFLOW_MIRROR_SYNC_FAILED"
    with Session(db_engine) as session:
        assert session.get(WorkflowDefinitionAsset, "child").status == "published"


@pytest.mark.parametrize("kind", ["task", "chat"])
def test_publish_proves_all_required_outputs_before_any_write(
    client: TestClient, db_engine: Engine, kind: str
) -> None:
    """A valid draft with a missing branch output produces the pure gate's located HTTP issue."""
    definition = flow(
        [node("choose", answer=kind == "chat"), node("emit", "citation"), node("skip")],
        [edge("choose", "emit", True), edge("choose", "skip", True)],
        "citation",
        kind="chat" if kind == "chat" else "task",
    )
    with Session(db_engine) as session:
        store.save_definition(definition, session=session)
    response = client.post("/workflows/publish-proof/publish")
    assert response.status_code == 422, response.text
    assert any(
        issue["code"] == "PUBLISH_OUTPUTS_INCOMPLETE" and issue["field"] == "outputs/0"
        for issue in response.json()["data"]["metadata"]["issues"]
    )
    with Session(db_engine) as session:
        assert session.exec(select(WorkflowVersionAsset)).one().version == 1
        assert store.load_definition(session, "publish-proof").status == "draft"


def test_publish_creates_snapshot_once_in_same_commit_as_current_definition(
    client: TestClient, db_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Observe one commit containing coherent current rows and immutable history."""
    seed(db_engine)
    commits = []
    original = Session.commit

    def verify_commit(session: Session) -> None:
        current = store._load_definition(session, "child")
        snapshot = store._load_version_definition(session, "child", current.version)
        assert current == snapshot and current.status == "published"
        commits.append(current.version)
        original(session)

    monkeypatch.setattr(Session, "commit", verify_commit)
    response = client.post("/workflows/child/publish")
    assert response.status_code == 200, response.text
    assert commits == [2]
