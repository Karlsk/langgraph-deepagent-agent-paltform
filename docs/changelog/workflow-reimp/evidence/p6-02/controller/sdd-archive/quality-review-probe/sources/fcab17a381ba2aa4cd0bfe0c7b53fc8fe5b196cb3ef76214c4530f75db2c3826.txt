"""Run history authorization is identical across every HTTP query form."""

from collections.abc import Iterator
from datetime import UTC, datetime
from threading import get_ident
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session as DBSession
from sqlmodel import SQLModel, create_engine

from app.api.v1.agent_assets_common import get_db_session
from app.api.v1.auth import get_current_user
from app.core.config import Settings, settings
from app.models.session import Session as SessionRow
from app.models.user import User
from app.models.workflow_run import WorkflowNodeRunAsset, WorkflowRun
from app.workflow import api

pytestmark = pytest.mark.unit


@pytest.fixture()
def runs_engine() -> Iterator[Engine]:
    """An isolated DB exercises real ownership predicates and pagination."""
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    yield engine
    engine.dispose()


def seed_runs(engine: Engine) -> dict[str, User]:
    """Seed misleading creators, mixed workflow children, and orphaned ownership."""
    users = {
        name: User(id=index, username=name, email=f"p3-{name}@example.test", hashed_password="unused")  # noqa: S106 — inert test hash
        for index, name in enumerate(("owner-a", "owner-b", "admin"), 8101)
    }
    with DBSession(engine) as db:
        for user in users.values():
            db.add(user)
        db.commit()
        db.add(SessionRow(id="p3-a", user_id=8101))
        db.add(SessionRow(id="p3-b", user_id=8102))
        db.add(SessionRow(id="p3-deleted", user_id=8101))
        db.commit()
        entries = [
            ("a-root", "main", "p3-a", None, "a-root"),
            ("a-child", "child", "p3-a", "a-root", "a-root"),
            ("a-grandchild", "grandchild", "p3-a", "a-child", "a-root"),
            ("b-root", "main", "p3-b", None, "b-root"),
            ("b-child", "child", "p3-b", "b-root", "b-root"),
            ("public", "main", None, None, "public"),
            ("missing-session", "main", "missing", None, "missing-session"),
            ("deleted-session", "main", "p3-deleted", None, "deleted-session"),
            ("missing-parent", "child", "p3-a", "gone", "gone"),
            ("hidden-child", "child", "p3-b", "a-root", "a-root"),
        ]
        for run_id, workflow, session, parent, root in entries:
            db.add(
                WorkflowRun(
                    run_id=run_id,
                    workflow_id=workflow,
                    session_id=session,
                    parent_run_id=parent,
                    root_run_id=root,
                    parent_node_key="call" if parent else None,
                    status="success",
                    created_by="owner-b" if session == "p3-a" else "owner-a",
                    created_at=datetime(2026, 9, 25, tzinfo=UTC),
                    trace_id="trace",
                    workflow_version=3,
                    kind="chat",
                    mode="release",
                    trigger="chat",
                    definition_snapshot="schema_version: '2'",
                    input_data={"question": "hello"},
                    output_data={"answer": "hi"},
                    execution_logs=[{"node_name": "call"}],
                )
            )
        db.commit()
        db.add(
            WorkflowNodeRunAsset(
                run_id="a-root",
                node_key="call",
                node_type="subworkflow",
                attempt=2,
                iteration_index=1,
                sub_run_id="a-child",
                status="success",
                inputs={"x": 1},
                outputs={"y": 2},
                error=None,
                span_id="span",
                tokens={"input_tokens": 3},
                meta={"warnings": ["loop_max_iterations_hit"]},
                started_at=datetime(2026, 9, 25, tzinfo=UTC),
                finished_at=datetime(2026, 9, 25, tzinfo=UTC),
                duration_ms=2,
            )
        )
        deleted = db.get(SessionRow, "p3-deleted")
        assert deleted is not None
        db.delete(deleted)
        db.commit()
        for user in users.values():
            db.refresh(user)
            db.expunge(user)
    return users


def runs_client(engine: Engine, user: User) -> TestClient:
    """Wire the real router to one controlled authenticated identity."""
    api.limiter.reset()
    app = FastAPI()
    app.include_router(api.router)

    def database() -> Iterator[DBSession]:
        with DBSession(engine) as db:
            yield db

    app.dependency_overrides[get_db_session] = database
    app.dependency_overrides[get_current_user] = lambda: user
    return TestClient(app)


@pytest.fixture()
def history(runs_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> tuple[Engine, dict[str, User]]:
    """Keep auth configuration deterministic without an external service."""
    monkeypatch.setattr(settings, "WORKFLOW_ADMIN_USERNAMES", ["admin"])
    monkeypatch.setattr(settings, "WORKFLOW_RUNS_SUNSET_AT", None, raising=False)
    return runs_engine, seed_runs(runs_engine)


@pytest.mark.parametrize(
    "name,expected",
    [
        ("owner-a", ["public", "a-root"]),
        ("owner-b", ["public", "b-root"]),
        ("admin", ["deleted-session", "missing-session", "public", "b-root", "a-root"]),
    ],
)
def test_flat_list_filters_before_count_and_pagination(history: Any, name: str, expected: list[str]) -> None:
    """A creator string cannot grant access or inflate visible totals."""
    engine, users = history
    with runs_client(engine, users[name]) as client:
        for page, run_id in enumerate(expected, 1):
            response = client.get(f"/workflows/main/runs?page={page}&pageSize=1")
            data = response.json()["data"]
            assert data["total"] == len(expected)
            assert data["page"] == page and data["pageSize"] == 1
            assert [row["run_id"] for row in data["items"]] == [run_id]
            assert response.headers["Deprecation"] == "true"
            assert "Sunset" not in response.headers


def test_tree_is_complete_ordered_and_filters_each_descendant(history: Any) -> None:
    """Tree requests cross workflow boundaries and ignore flat-list page limits."""
    engine, users = history
    with runs_client(engine, users["owner-a"]) as client:
        response = client.get("/workflows/main/runs?root_run_id=a-root&pageSize=1&page=2")
        assert response.status_code == 200
        rows = response.json()["data"]
        assert [row["run_id"] for row in rows] == ["a-root", "a-child", "a-grandchild"]
        assert rows[1]["workflow_id"] == "child" and rows[1]["parent_node_key"] == "call"
        assert rows[2]["parent_run_id"] == "a-child"
        assert "Deprecation" not in response.headers


@pytest.mark.parametrize(
    "path",
    [
        "/workflows/main/runs?root_run_id=b-root",
        "/workflows/child/runs?root_run_id=b-child",
        "/workflows/main/runs/b-root",
        "/workflows/child/runs/b-child",
        "/workflows/child/runs/hidden-child",
        "/workflows/main/runs/missing-session",
        "/workflows/main/runs/deleted-session",
        "/workflows/main/runs?root_run_id=deleted-session",
        "/workflows/main/runs?root_run_id=missing-session",
        "/workflows/guessed/runs/a-root",
        "/workflows/guessed/runs?root_run_id=a-root",
        "/workflows/child/runs?root_run_id=gone",
        "/workflows/main/runs/unknown",
    ],
)
def test_guessed_ids_do_not_reveal_runs(history: Any, path: str) -> None:
    """Unknown roots, removed parents, and foreign owners all use nonrevealing 404."""
    engine, users = history
    with runs_client(engine, users["owner-a"]) as client:
        response = client.get(path)
        assert response.status_code == 404
        assert response.json()["data"] is None


@pytest.mark.parametrize(
    "name,session,expected",
    [
        ("owner-a", "p3-a", ["a-root", "a-child", "a-grandchild", "missing-parent"]),
        ("owner-a", "p3-b", []),
        ("owner-a", "missing", []),
        ("owner-a", "p3-deleted", []),
        ("admin", "p3-b", ["b-root", "b-child", "hidden-child"]),
        ("admin", "p3-deleted", ["deleted-session"]),
        ("admin", "missing", ["missing-session"]),
    ],
)
def test_session_query_reuses_owner_predicate(history: Any, name: str, session: str, expected: list[str]) -> None:
    """Session reads include owned orphan children but do not infer ownership from ancestry."""
    engine, users = history
    with runs_client(engine, users[name]) as client:
        response = client.get("/runs", params={"session_id": session})
        assert response.status_code == 200
        assert [row["run_id"] for row in response.json()["data"]] == expected


def test_detail_contains_node_metadata_and_additive_run_fields(history: Any) -> None:
    """Full node rows and old logs coexist; summaries expose only additive run fields."""
    engine, users = history
    with runs_client(engine, users["owner-a"]) as client:
        detail = client.get("/workflows/main/runs/a-root").json()["data"]
        assert detail["input_data"] == {"question": "hello"}
        assert detail["output_data"] == {"answer": "hi"}
        assert detail["execution_logs"] == [{"node_name": "call"}]
        assert detail["definition_snapshot"] == "schema_version: '2'"
        node = detail["nodes"][0]
        assert {
            key: node[key]
            for key in (
                "attempt",
                "iteration_index",
                "sub_run_id",
                "status",
                "inputs",
                "outputs",
                "error",
                "span_id",
                "tokens",
                "meta",
            )
        } == {
            "attempt": 2,
            "iteration_index": 1,
            "sub_run_id": "a-child",
            "status": "success",
            "inputs": {"x": 1},
            "outputs": {"y": 2},
            "error": None,
            "span_id": "span",
            "tokens": {"input_tokens": 3},
            "meta": {"warnings": ["loop_max_iterations_hit"]},
        }
        assert node["node_key"] == "call" and node["node_type"] == "subworkflow"
        assert node["started_at"] and node["finished_at"] and node["duration_ms"] == 2
        summary = client.get("/workflows/main/runs").json()["data"]["items"][-1]
        for key in (
            "root_run_id",
            "parent_run_id",
            "parent_node_key",
            "session_id",
            "trace_id",
            "workflow_version",
            "kind",
            "mode",
            "trigger",
        ):
            assert summary[key] == detail[key]
        assert client.get("/workflows/child/runs/missing-parent").status_code == 200
        assert client.get("/workflows/main/runs/public").status_code == 200


def test_admin_can_read_every_detail_and_tree(history: Any) -> None:
    """Admin bypass is consistent, including deleted-session audit records."""
    engine, users = history
    with runs_client(engine, users["admin"]) as client:
        for run_id in ("a-root", "b-root", "missing-session", "deleted-session", "public"):
            assert client.get(f"/workflows/main/runs/{run_id}").status_code == 200
            assert client.get(f"/workflows/main/runs?root_run_id={run_id}").status_code == 200
        rows = client.get("/workflows/main/runs?root_run_id=a-root").json()["data"]
        assert [row["run_id"] for row in rows] == ["a-root", "a-child", "a-grandchild", "hidden-child"]


def test_configured_sunset_is_fixed_http_date(history: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    """A configured deployment date survives parsing and header serialization."""
    value = "Wed, 30 Sep 2026 00:00:00 GMT"
    monkeypatch.setenv("WORKFLOW_RUNS_SUNSET_AT", value)
    configured = Settings()
    monkeypatch.setattr(settings, "WORKFLOW_RUNS_SUNSET_AT", configured.WORKFLOW_RUNS_SUNSET_AT)
    engine, users = history
    with runs_client(engine, users["owner-a"]) as client:
        response = client.get("/workflows/main/runs")
        assert response.headers["Sunset"] == value
        assert response.headers["Deprecation"] == "true"


@pytest.mark.parametrize(
    "value",
    [
        "tomorrow",
        "2026-09-30",
        "Wed, 30 Sep 2026 00:00:00",
        "Wed, 30 Sep 2026 00:00:00 +0800",
        "Tue, 30 Sep 2026 00:00:00 GMT",
    ],
)
def test_invalid_sunset_config_rejected(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    """Malformed or timezone-less dates must not be served as Sunset headers."""
    monkeypatch.setenv("WORKFLOW_RUNS_SUNSET_AT", value)
    with pytest.raises(ValueError, match="WORKFLOW_RUNS_SUNSET_AT"):
        Settings()


def test_database_reads_do_not_block_async_route_thread(history: Any) -> None:
    """All four queries execute SQL in worker threads, including node detail reads."""
    engine, users = history
    threads: list[int] = []

    def record_thread(*args: Any) -> None:
        threads.append(get_ident())

    event.listen(engine, "before_cursor_execute", record_thread)
    try:
        with runs_client(engine, users["owner-a"]) as client:
            assert client.portal is not None
            loop_thread = client.portal.call(get_ident)
            for path in (
                "/workflows/main/runs",
                "/workflows/main/runs?root_run_id=a-root",
                "/workflows/main/runs/a-root",
                "/runs?session_id=p3-a",
            ):
                threads.clear()
                assert client.get(path).status_code == 200
                assert threads and loop_thread not in threads
    finally:
        event.remove(engine, "before_cursor_execute", record_thread)
