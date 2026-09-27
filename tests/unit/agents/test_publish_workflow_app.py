"""AgentApp publication pins immutable chat snapshots without workspace materialization.

SQLite unit fixtures cover selection, failure and cache identity. Real PostgreSQL
serialization and migration preservation live in the P5 integration suite.
"""

import asyncio
import hashlib
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from threading import Event, Timer
from time import perf_counter
from types import SimpleNamespace
from typing import Any

import pytest
import yaml
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel
from sqlmodel import Session as DBSession
from sqlmodel import create_engine, select

from app.core.config import settings
from app.models.agent_assets import AgentApp, UserAgentAppAssociation
from app.models.provider import ModelConfig, Provider
from app.models.user import User
from app.models.workflow_definition import WorkflowDefinitionAsset, WorkflowVersionAsset
from app.services.agents import agent_apps_service, skills_store, workflow_bridge
from app.services.database import database_service
from app.workflow.dsl import ConditionTree, Edge, FieldDef, FieldType, Node, WorkflowDefinition
from app.workflow.registry import WorkflowRegistry
from app.services.agents.workflow_bridge import (
    reset_workflow_registry,
    set_workflow_registry,
)
from tests.unit.workflow.p4_fixtures import leaf

pytestmark = pytest.mark.unit


class FakeRegistry:
    """Minimal registry stub: only ``has_workflow`` is consulted on publish."""

    def __init__(self, registered: set[str]) -> None:
        """Bind the set of workflow ids treated as registered."""
        self._registered = registered

    def has_workflow(self, workflow_id: str) -> bool:
        return workflow_id in self._registered


@pytest.fixture
def data_root(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Redirect settings.DATA_ROOT into an isolated tmp directory."""
    root = tmp_path / "data"
    monkeypatch.setattr(settings, "DATA_ROOT", str(root))
    return root


@pytest.fixture
def db() -> Generator[DBSession, None, None]:
    """In-memory SQLite session with every table created (StaticPool)."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    session = DBSession(engine)
    yield session
    session.close()


@pytest.fixture(autouse=True)
def reset_bridge() -> Generator[None, None, None]:
    """Isolate the module-level registry bridge between tests."""
    reset_workflow_registry()
    yield
    reset_workflow_registry()


@pytest.fixture
def default_pair(db: DBSession) -> None:
    """Seed the default provider/model pair (deepagents regression path)."""
    provider = Provider(name="default", type="OPENAI_COMPATIBLE", auth_config={"api_key": "sk-test"})
    db.add(provider)
    db.commit()
    db.refresh(provider)
    db.add(ModelConfig(provider_id=provider.id, name="default", model_id="MiniMax-M3"))
    db.commit()


@pytest.fixture
def owner(db: DBSession) -> User:
    """Admin user acting as the current_user_id audit source."""
    row = User(
        email="wf-owner@example.com",
        hashed_password=User.hash_password("Passw0rd!Strong"),
        username="wf-owner",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


@pytest.fixture
def member(db: DBSession) -> User:
    """End user being associated with apps under test."""
    row = User(
        email="wf-member@example.com",
        hashed_password=User.hash_password("Passw0rd!Strong"),
        username="wf-member",
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def _seed_workflow_asset(db: DBSession, workflow_id: str, body: str) -> WorkflowDefinitionAsset:
    """Insert one workflow definition row with a content_hash."""
    row = WorkflowDefinitionAsset(
        workflow_id=workflow_id,
        entry_point="start",
        body=body,
        content_hash=hashlib.sha256(body.encode("utf-8")).hexdigest(),
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    _snapshot(db, workflow_id, 1, text=body)
    return row


def _snapshot(
    db: DBSession, workflow_id: str, version: int, *, text: str = "reply", status: str = "published"
) -> None:
    """Seed an immutable, typed chat snapshot independently of the current draft."""
    answer = FieldDef(key="answer", type=FieldType.str)
    definition = WorkflowDefinition(
        workflow_id=workflow_id,
        version=version,
        status=status,
        kind="chat",
        entry_point="start",
        outputs=[answer],
        nodes=[
            Node(
                key="start",
                type="python",
                outputs=[answer],
                config={"code": f"def main():\n    return {{'answer': {text!r}}}", "sandboxed": False},
            )
        ],
    )
    body = yaml.safe_dump(definition.model_dump(mode="json"))
    db.add(
        WorkflowVersionAsset(
            workflow_id=workflow_id, version=version, body=body, body_hash=hashlib.sha256(body.encode()).hexdigest()
        )
    )
    db.commit()


def _seed_workflow_app(
    db: DBSession, *, workflow_id: str | None, status: str = "draft", name: str = "chatflow-app"
) -> AgentApp:
    """Insert one engine='workflow' AgentApp row."""
    row = AgentApp(
        name=name,
        system_prompt="",
        engine="workflow",
        workflow_id=workflow_id,
        skill_names=[],
        subagent_names=[],
        status=status,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


# ---------------------------------------------------------------------------
# publish — workflow engine branch (D7)
# ---------------------------------------------------------------------------


def test_publish_workflow_app_skips_workspace(db: DBSession, data_root: Path, owner: User) -> None:
    """A registered workflow publishes with no agent_dir / workspace_hash."""
    _seed_workflow_asset(db, "wf-1", "nodes: []")
    app_row = _seed_workflow_app(db, workflow_id="wf-1")
    set_workflow_registry(FakeRegistry({"wf-1"}))  # type: ignore[arg-type]

    result = asyncio.run(agent_apps_service.publish_agent_app(db, app_cfg=app_row, current_user_id=owner.id))

    assert result.status == "published"
    assert result.version == 2
    assert result.workflow_version == 1
    assert result.agent_dir is None
    assert result.workspace_hash is None
    assert result.published_hash
    # No skills workspace was materialized on disk.
    assert not skills_store._agent_dir(app_row.id).exists()


def test_publish_workflow_app_hash_tracks_content(db: DBSession, data_root: Path, owner: User) -> None:
    """The published hash differs when the bound workflow content differs."""
    _seed_workflow_asset(db, "wf-a", "body-a")
    app_a = _seed_workflow_app(db, workflow_id="wf-a", name="chatflow-a")
    set_workflow_registry(FakeRegistry({"wf-a", "wf-b"}))  # type: ignore[arg-type]
    hash_a = asyncio.run(
        agent_apps_service.publish_agent_app(db, app_cfg=app_a, current_user_id=owner.id)
    ).published_hash

    _seed_workflow_asset(db, "wf-b", "body-b")
    app_b = _seed_workflow_app(db, workflow_id="wf-b", name="chatflow-b")
    hash_b = asyncio.run(
        agent_apps_service.publish_agent_app(db, app_cfg=app_b, current_user_id=owner.id)
    ).published_hash

    assert hash_a != hash_b


def test_publish_workflow_app_unregistered_raises(db: DBSession, data_root: Path, owner: User) -> None:
    """Binding a workflow absent from the registry is rejected."""
    app_row = _seed_workflow_app(db, workflow_id="ghost")
    set_workflow_registry(FakeRegistry(set()))  # type: ignore[arg-type]

    with pytest.raises(agent_apps_service.AgentAppNotPublishedError, match="not found"):
        asyncio.run(agent_apps_service.publish_agent_app(db, app_cfg=app_row, current_user_id=owner.id))

    assert app_row.status == "draft"


def test_publish_workflow_app_missing_binding_raises(db: DBSession, data_root: Path, owner: User) -> None:
    """A workflow app without a workflow_id cannot publish."""
    app_row = _seed_workflow_app(db, workflow_id=None)
    set_workflow_registry(FakeRegistry({"wf-1"}))  # type: ignore[arg-type]

    with pytest.raises(agent_apps_service.AgentAppNotPublishedError, match="workflow_id"):
        asyncio.run(agent_apps_service.publish_agent_app(db, app_cfg=app_row, current_user_id=owner.id))


# ---------------------------------------------------------------------------
# associate — workflow engine skips materialization
# ---------------------------------------------------------------------------


def test_associate_workflow_app_skips_materialize(db: DBSession, data_root: Path, owner: User, member: User) -> None:
    """Associating a user with a workflow app creates no User skills layer."""
    app_row = _seed_workflow_app(db, workflow_id="wf-1", status="published")

    called: list[dict[str, Any]] = []

    async def spy_materialize(session: Any, *, app_cfg: Any, user_id: int, subagent_cfgs: Any) -> None:
        called.append({"user_id": user_id})

    mp = pytest.MonkeyPatch()
    mp.setattr(skills_store, "materialize_to_user_combined", spy_materialize)
    try:
        asyncio.run(
            agent_apps_service.associate_user_with_app(
                db, user_id=member.id, app_id=app_row.id, current_user_id=owner.id
            )
        )
    finally:
        mp.undo()

    assert called == []  # never materialized
    assoc = db.exec(select(UserAgentAppAssociation)).one()
    assert assoc.user_id == member.id


# ---------------------------------------------------------------------------
# deepagents regression
# ---------------------------------------------------------------------------


def test_publish_deepagents_app_unchanged(db: DBSession, data_root: Path, default_pair: None, owner: User) -> None:
    """The deepagents publish path still stamps agent_dir + workspace_hash."""
    app_row = AgentApp(name="deep-app", system_prompt="x", engine="deepagents", skill_names=[], status="draft")
    db.add(app_row)
    db.commit()
    db.refresh(app_row)

    result = asyncio.run(agent_apps_service.publish_agent_app(db, app_cfg=app_row, current_user_id=owner.id))

    assert result.status == "published"
    assert result.agent_workspace_status == "active"
    assert result.agent_dir == str(skills_store._agent_dir(app_row.id))
    assert result.workspace_hash == hashlib.sha256(b"").hexdigest()


def test_publish_pins_latest_published_and_republish_changes_identity(db: DBSession, owner: User) -> None:
    """A newer draft cannot redirect an old App, and identical content gets a new pin identity."""
    _seed_workflow_asset(db, "wf-1", "reply")
    first = _seed_workflow_app(db, workflow_id="wf-1", name="first")
    second = _seed_workflow_app(db, workflow_id="wf-1", name="second")
    set_workflow_registry(FakeRegistry({"wf-1"}))  # type: ignore[arg-type]
    asyncio.run(agent_apps_service.publish_agent_app(db, app_cfg=first, current_user_id=owner.id))
    old_hash = first.published_hash
    _snapshot(db, "wf-1", 2, status="draft")
    asyncio.run(agent_apps_service.publish_agent_app(db, app_cfg=second, current_user_id=owner.id))
    assert second.workflow_version == first.workflow_version == 1
    _snapshot(db, "wf-1", 3)
    asyncio.run(agent_apps_service.publish_agent_app(db, app_cfg=second, current_user_id=owner.id))
    assert first.workflow_version == 1
    assert second.workflow_version == 3
    assert second.published_hash != old_hash


def test_publish_reloads_app_inside_clean_workflow_lock(
    db: DBSession, owner: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pin write is committed inside the shared lock, after expiration and reload."""
    _seed_workflow_asset(db, "wf-1", "reply")
    app_row = _seed_workflow_app(db, workflow_id="wf-1")
    set_workflow_registry(FakeRegistry({"wf-1"}))  # type: ignore[arg-type]
    commits: list[tuple[str | None, bool]] = []
    original = DBSession.commit

    def commit(session: DBSession) -> None:
        commits.append((session.info.get("workflow_lock_id"), session is not db))
        assert session.get(AgentApp, app_row.id).workflow_version == 1
        original(session)

    monkeypatch.setattr(DBSession, "commit", commit)
    asyncio.run(agent_apps_service.publish_agent_app(db, app_cfg=app_row, current_user_id=owner.id))
    assert commits == [("wf-1", True)]


def test_workflow_publish_lock_wait_keeps_event_loop_responsive(
    db: DBSession, owner: User, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An unrelated async task can run while the workflow pin waits for its lock."""
    _seed_workflow_asset(db, "wf-1", "reply")
    app_row = _seed_workflow_app(db, workflow_id="wf-1")
    monkeypatch.setattr(database_service, "engine", db.get_bind())
    original_lock = agent_apps_service._workflow_lock
    released = Event()

    @contextmanager
    def delayed_lock(session: DBSession, workflow_id: str) -> Generator[None, None, None]:
        with original_lock(session, workflow_id):
            assert released.wait(timeout=2)
            yield

    monkeypatch.setattr(agent_apps_service, "_workflow_lock", delayed_lock)

    async def measure() -> float:
        started = perf_counter()
        publication = asyncio.create_task(
            agent_apps_service.publish_agent_app(db, app_cfg=app_row, current_user_id=owner.id)
        )
        await asyncio.sleep(0.03)
        elapsed = perf_counter() - started
        await publication
        return elapsed

    timer = Timer(0.3, released.set)
    timer.start()
    try:
        elapsed = asyncio.run(measure())
    finally:
        released.set()
        timer.join()
    assert elapsed < 0.15


@pytest.mark.parametrize("case", ["no_published", "corrupt", "deleted"])
def test_publish_fails_closed_on_unavailable_snapshot(db: DBSession, owner: User, case: str) -> None:
    """No registry or older snapshot fallback can hide missing/corrupt persisted facts."""
    asset = _seed_workflow_asset(db, "wf-1", "reply")
    app_row = _seed_workflow_app(db, workflow_id="wf-1")
    set_workflow_registry(FakeRegistry({"wf-1"}))  # type: ignore[arg-type]
    if case == "deleted":
        db.delete(asset)
    else:
        snapshot = db.exec(select(WorkflowVersionAsset)).one()
        if case == "no_published":
            db.delete(snapshot)
        else:
            snapshot.body_hash = "bad"
            db.add(snapshot)
    db.commit()
    with pytest.raises((ValueError, agent_apps_service.AgentAppNotPublishedError)):
        asyncio.run(agent_apps_service.publish_agent_app(db, app_cfg=app_row, current_user_id=owner.id))
    assert app_row.status == "draft"


def test_publish_rejects_hash_valid_legacy_chat_without_answer(db: DBSession, owner: User) -> None:
    """A newer intact pre-P5 snapshot cannot bypass the Answer publish gate."""
    _seed_workflow_asset(db, "wf-1", "valid old answer")
    _snapshot(db, "wf-1", 2, text="legacy reply")
    snapshot = db.exec(select(WorkflowVersionAsset).where(WorkflowVersionAsset.version == 2)).one()
    body = yaml.safe_load(snapshot.body)
    body["outputs"] = []
    body["nodes"][0]["outputs"] = []
    snapshot.body = yaml.safe_dump(body)
    snapshot.body_hash = hashlib.sha256(snapshot.body.encode()).hexdigest()
    db.add(snapshot)
    db.commit()
    app_row = _seed_workflow_app(db, workflow_id="wf-1")

    with pytest.raises(agent_apps_service.AgentAppNotPublishedError, match="ANSWER_OUTLET_MISSING"):
        asyncio.run(agent_apps_service.publish_agent_app(db, app_cfg=app_row, current_user_id=owner.id))

    db.refresh(app_row)
    assert app_row.status == "draft" and app_row.workflow_version is None


def test_publish_rejects_hash_valid_legacy_chat_with_incomplete_exit(db: DBSession, owner: User) -> None:
    """An intact legacy snapshot cannot publish when a successful path omits Answer."""
    _seed_workflow_asset(db, "wf-1", "valid old answer")
    _snapshot(db, "wf-1", 2)
    snapshot = db.exec(select(WorkflowVersionAsset).where(WorkflowVersionAsset.version == 2)).one()
    body = yaml.safe_load(snapshot.body)
    body["entry_point"] = "choose"
    body["nodes"].insert(0, Node(key="choose", type="python", config={"code": "def main():\n    return {}"}).model_dump(mode="json"))
    body["nodes"].append(Node(key="skip", type="python", config={"code": "def main():\n    return {}"}).model_dump(mode="json"))
    body["edges"] = [
        Edge(source="choose", target=target, condition=ConditionTree(
            op="eq", left={"ref": ["input", "query"]}, right=target
        )).model_dump(mode="json")
        for target in ("start", "skip")
    ]
    snapshot.body = yaml.safe_dump(body)
    snapshot.body_hash = hashlib.sha256(snapshot.body.encode()).hexdigest()
    db.add(snapshot)
    db.commit()
    app_row = _seed_workflow_app(db, workflow_id="wf-1")

    with pytest.raises(agent_apps_service.AgentAppNotPublishedError, match="PUBLISH_OUTPUTS_INCOMPLETE outputs/0"):
        asyncio.run(agent_apps_service.publish_agent_app(db, app_cfg=app_row, current_user_id=owner.id))
    db.refresh(app_row)
    assert app_row.status == "draft" and app_row.workflow_version is None


def test_publish_rejects_hash_valid_chat_pinning_draft_child(db: DBSession, owner: User) -> None:
    """A historical root with an intact draft pin cannot be advertised by an App."""
    _seed_workflow_asset(db, "wf-1", "valid old answer")
    child = leaf("child")
    child.status = "draft"
    child_body = yaml.safe_dump(child.model_dump(mode="json"))
    db.add(
        WorkflowDefinitionAsset(
            workflow_id="child",
            entry_point="emit",
            body=child_body,
            content_hash=hashlib.sha256(child_body.encode()).hexdigest(),
        )
    )
    db.add(
        WorkflowVersionAsset(
            workflow_id="child", version=1, body=child_body, body_hash=hashlib.sha256(child_body.encode()).hexdigest()
        )
    )
    db.commit()
    _snapshot(db, "wf-1", 2)
    snapshot = db.exec(
        select(WorkflowVersionAsset).where(
            WorkflowVersionAsset.workflow_id == "wf-1", WorkflowVersionAsset.version == 2
        )
    ).one()
    body = yaml.safe_load(snapshot.body)
    body["nodes"][0]["type"] = "subworkflow"
    body["nodes"][0]["config"] = {"workflow_id": "child", "version": 1, "inputs_mapping": {}, "timeout": 600}
    snapshot.body = yaml.safe_dump(body)
    snapshot.body_hash = hashlib.sha256(snapshot.body.encode()).hexdigest()
    db.add(snapshot)
    db.commit()
    app_row = _seed_workflow_app(db, workflow_id="wf-1")

    with pytest.raises(agent_apps_service.AgentAppNotPublishedError, match="PUBLISH_DEP_NOT_PUBLISHED.*nodes/0"):
        asyncio.run(agent_apps_service.publish_agent_app(db, app_cfg=app_row, current_user_id=owner.id))
    db.refresh(app_row)
    assert app_row.status == "draft" and app_row.workflow_version is None


@pytest.mark.parametrize(
    ("pin", "expected"),
    [(None, "SUBWORKFLOW_CONFIG_INVALID nodes/0/config/version"), (1, "SUBWORKFLOW_NOT_FOUND nodes/0/config")],
)
def test_publish_locates_unavailable_historical_child_without_fallback(
    db: DBSession, owner: User, pin: int | None, expected: str
) -> None:
    """A hash-valid legacy root reports its bad pin, ignoring a newer child version."""
    _seed_workflow_asset(db, "wf-1", "valid old answer")
    child = leaf("child", version=2)
    child.status = "published"
    child_body = yaml.safe_dump(child.model_dump(mode="json"))
    child_hash = hashlib.sha256(child_body.encode()).hexdigest()
    db.add(WorkflowDefinitionAsset(workflow_id="child", entry_point="emit", body=child_body, content_hash=child_hash))
    db.add(WorkflowVersionAsset(workflow_id="child", version=2, body=child_body, body_hash=child_hash))
    db.commit()
    _snapshot(db, "wf-1", 2)
    snapshot = db.exec(select(WorkflowVersionAsset).where(
        WorkflowVersionAsset.workflow_id == "wf-1", WorkflowVersionAsset.version == 2
    )).one()
    body = yaml.safe_load(snapshot.body)
    body["nodes"][0]["type"] = "subworkflow"
    body["nodes"][0]["config"] = {"workflow_id": "child", "inputs_mapping": {}, "timeout": 600}
    if pin is not None:
        body["nodes"][0]["config"]["version"] = pin
    snapshot.body = yaml.safe_dump(body)
    snapshot.body_hash = hashlib.sha256(snapshot.body.encode()).hexdigest()
    db.add(snapshot)
    db.commit()
    app_row = _seed_workflow_app(db, workflow_id="wf-1")

    with pytest.raises(agent_apps_service.AgentAppNotPublishedError, match=expected):
        asyncio.run(agent_apps_service.publish_agent_app(db, app_cfg=app_row, current_user_id=owner.id))
    db.refresh(app_row)
    assert app_row.status == "draft" and app_row.workflow_version is None


def test_pinned_host_executes_old_snapshot_and_rejects_deleted_root(
    db: DBSession, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A real registry runs the requested published body and never rescues a deleted root."""
    asset = _seed_workflow_asset(db, "wf-1", "original")
    _snapshot(db, "wf-1", 2, text="new reply")
    monkeypatch.setattr(workflow_bridge, "database_service", SimpleNamespace(engine=db.get_bind()))
    set_workflow_registry(WorkflowRegistry())
    result = workflow_bridge.execute_pinned_host_workflow("wf-1", 1, {"query": "hello", "history": []})
    assert result.status == "success", result.error_message
    assert result.output == {"answer": "original"}
    assert result.workflow_version == 1
    db.delete(asset)
    db.commit()
    with pytest.raises(ValueError, match="not found"):
        workflow_bridge.execute_pinned_host_workflow("wf-1", 1, {"query": "hello", "history": []})


def test_publish_rejects_pending_app_edits_without_discarding_them(db: DBSession, owner: User) -> None:
    """Publication cannot rollback caller edits merely to obtain a clean lock scope."""
    _seed_workflow_asset(db, "wf-1", "reply")
    row = _seed_workflow_app(db, workflow_id="wf-1")
    owner_id = owner.id
    row.name = "unsaved-edit"
    with pytest.raises(RuntimeError, match="pending writes"):
        asyncio.run(agent_apps_service.publish_agent_app(db, app_cfg=row, current_user_id=owner_id))
    assert row.name == "unsaved-edit"
    assert row in db.dirty and row.status == "draft" and row.workflow_version is None


def test_snapshot_lookup_rechecks_current_identity_after_external_deletion(db: DBSession) -> None:
    """A Session identity-map hit cannot hide deletion when a cached runtime is looked up."""
    asset = _seed_workflow_asset(db, "wf-1", "reply")
    assert asset.workflow_id == "wf-1"
    with DBSession(db.get_bind()) as writer:
        current = writer.get(WorkflowDefinitionAsset, "wf-1")
        assert current is not None
        writer.delete(current)
        writer.commit()
    with pytest.raises(ValueError, match="not found"):
        workflow_bridge._load_published_chat_snapshot(db, "wf-1", 1)
