"""Run-log listing filters narrow the page without touching authorization."""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.pool import StaticPool
from sqlmodel import Session as DBSession
from sqlmodel import SQLModel, create_engine

from app.api.v1.agent_assets_common import get_db_session
from app.api.v1.auth import get_current_user
from app.core.config import settings
from app.models.session import Session as SessionRow
from app.models.user import User
from app.models.workflow_run import WorkflowRun
from app.workflow import api

pytestmark = pytest.mark.unit

SUNSET = datetime(2026, 12, 31, 0, 0, tzinfo=UTC)

# run_id, workflow_id, session_id, status, created_at, error_message
SEED: list[tuple[str, str, str | None, str, datetime, str | None]] = [
    ("ok-1", "main", None, "success", datetime(2026, 9, 20, 10, tzinfo=UTC), None),
    ("fail-1", "main", None, "failed", datetime(2026, 9, 22, 10, tzinfo=UTC), "upstream timeout 504"),
    ("hidden-b", "main", "f-b", "failed", datetime(2026, 9, 23, 10, tzinfo=UTC), "another owner failure"),
    ("100%_done", "main", None, "success", datetime(2026, 9, 24, 10, tzinfo=UTC), None),
    ("ok-2", "main", "f-a", "success", datetime(2026, 9, 25, 10, tzinfo=UTC), None),
    ("running-1", "main", None, "running", datetime(2026, 9, 26, 10, tzinfo=UTC), None),
    ("other-1", "other", None, "success", datetime(2026, 9, 26, 11, tzinfo=UTC), None),
]


@pytest.fixture()
def engine() -> Iterator[Engine]:
    """An isolated DB exercises the real filter predicates and pagination."""
    created = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(created)
    yield created
    created.dispose()


def seed(engine: Engine) -> dict[str, User]:
    """Seed two owners, one session each, plus public and foreign runs."""
    users = {
        name: User(id=identifier, username=name, email=f"logs-{name}@example.test", hashed_password="unused")  # noqa: S106 — inert test hash
        for identifier, name in enumerate(("owner-a", "owner-b", "admin"), 9101)
    }
    with DBSession(engine) as db:
        for user in users.values():
            db.add(user)
        db.add(SessionRow(id="f-a", user_id=9101))
        db.add(SessionRow(id="f-b", user_id=9102))
        db.commit()
        for run_id, workflow_id, session_id, status, created_at, error in SEED:
            db.add(
                WorkflowRun(
                    run_id=run_id,
                    workflow_id=workflow_id,
                    session_id=session_id,
                    root_run_id=run_id,
                    status=status,
                    error_message=error,
                    created_at=created_at,
                    duration_ms=12.5,
                    node_count=2,
                    workflow_version=3,
                    kind="task",
                    mode="release",
                    trigger="api",
                    input_data={},
                    output_data={},
                    execution_logs=[],
                )
            )
        db.commit()
        for user in users.values():
            db.refresh(user)
            db.expunge(user)
    return users


def logs_client(engine: Engine, user: User) -> TestClient:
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
def history(engine: Engine, monkeypatch: pytest.MonkeyPatch) -> tuple[Engine, dict[str, User]]:
    """A configured sunset date makes the deprecation headers observable."""
    monkeypatch.setattr(settings, "WORKFLOW_RUNS_SUNSET_AT", SUNSET, raising=False)
    return engine, seed(engine)


def page(client: TestClient, **params: Any) -> dict[str, Any]:
    """Read one run-log page as {run_ids, total, headers, status_code}."""
    response = client.get("/workflows/main/runs", params=params)
    assert response.status_code == 200
    data = response.json()["data"]
    return {
        "run_ids": [row["run_id"] for row in data["items"]],
        "total": data["total"],
        "headers": response.headers,
        "status_code": response.status_code,
    }


def test_unfiltered_page_keeps_deprecation_headers(history: Any) -> None:
    """The legacy flat page still announces deprecation and the fixed sunset date."""
    engine, users = history
    with logs_client(engine, users["owner-a"]) as client:
        result = page(client)
        assert result["total"] == 5
        assert result["headers"]["Deprecation"] == "true"
        assert result["headers"]["Sunset"] == "Thu, 31 Dec 2026 00:00:00 GMT"


def test_status_filter_narrows_page_and_drops_deprecation_headers(history: Any) -> None:
    """A filtered request is the supported run-log query, not the legacy shape."""
    engine, users = history
    with logs_client(engine, users["owner-a"]) as client:
        result = page(client, status="failed")
        assert result["run_ids"] == ["fail-1"]
        assert result["total"] == 1
        assert "Deprecation" not in result["headers"]
        assert "Sunset" not in result["headers"]


@pytest.mark.parametrize(
    "status,expected",
    [
        ("success", ["ok-2", "100%_done", "ok-1"]),
        ("failed", ["fail-1"]),
        ("running", ["running-1"]),
    ],
)
def test_status_filter_covers_every_lifecycle_value(history: Any, status: str, expected: list[str]) -> None:
    """Newest-first ordering is preserved inside a status filter."""
    engine, users = history
    with logs_client(engine, users["owner-a"]) as client:
        assert page(client, status=status)["run_ids"] == expected


@pytest.mark.parametrize(
    "term,expected",
    [
        ("timeout", ["fail-1"]),
        ("ok-", ["ok-2", "ok-1"]),
        ("RUNNING-1", ["running-1"]),
        ("no-such-run", []),
    ],
)
def test_term_matches_run_id_or_error_message(history: Any, term: str, expected: list[str]) -> None:
    """One search box covers run ids and failure reasons, case-insensitively."""
    engine, users = history
    with logs_client(engine, users["owner-a"]) as client:
        assert page(client, q=term)["run_ids"] == expected


@pytest.mark.parametrize(
    "term,expected",
    [
        ("%", ["100%_done"]),
        ("_", ["100%_done"]),
        ("0%_", ["100%_done"]),
        ("%%", []),
        ("_%", []),
    ],
)
def test_term_never_acts_as_a_like_wildcard(history: Any, term: str, expected: list[str]) -> None:
    """Metacharacters are escaped, so a broad term cannot match unrelated runs."""
    engine, users = history
    with logs_client(engine, users["owner-a"]) as client:
        assert page(client, q=term)["run_ids"] == expected


def test_created_at_window_is_inclusive(history: Any) -> None:
    """Both bounds are closed, so a run exactly on the edge stays visible."""
    engine, users = history
    with logs_client(engine, users["owner-a"]) as client:
        result = page(
            client,
            start_time="2026-09-22T10:00:00+00:00",
            end_time="2026-09-25T10:00:00+00:00",
        )
        assert result["run_ids"] == ["ok-2", "100%_done", "fail-1"]
        assert result["total"] == 3


def test_timezone_less_window_is_read_as_utc(history: Any) -> None:
    """Naive timestamps compare against the timezone-aware created_at column."""
    engine, users = history
    with logs_client(engine, users["owner-a"]) as client:
        result = page(client, start_time="2026-09-24T00:00:00", end_time="2026-09-25T23:59:59")
        assert result["run_ids"] == ["ok-2", "100%_done"]


def test_filters_combine_and_stay_inside_pagination(history: Any) -> None:
    """The filtered total drives pagination, so pages never run past the last match."""
    engine, users = history
    with logs_client(engine, users["owner-a"]) as client:
        first = page(client, status="success", page=1, pageSize=2)
        assert first["run_ids"] == ["ok-2", "100%_done"] and first["total"] == 3
        second = page(client, status="success", page=2, pageSize=2)
        assert second["run_ids"] == ["ok-1"] and second["total"] == 3


def test_filters_never_widen_session_authorization(history: Any) -> None:
    """A foreign session run stays hidden even when its status is requested."""
    engine, users = history
    with logs_client(engine, users["owner-b"]) as client:
        assert page(client, status="failed")["run_ids"] == ["hidden-b", "fail-1"]
        assert page(client, q="another owner")["run_ids"] == ["hidden-b"]
    with logs_client(engine, users["admin"]) as client:
        assert page(client, status="failed")["run_ids"] == ["fail-1"]
        assert page(client, q="another owner")["run_ids"] == []


def test_other_workflow_runs_never_leak_into_a_filtered_page(history: Any) -> None:
    """The workflow scope is applied before every filter."""
    engine, users = history
    with logs_client(engine, users["owner-a"]) as client:
        assert page(client, q="other-1")["run_ids"] == []
        assert page(client, start_time="2026-09-26T10:30:00+00:00")["run_ids"] == []


def test_inverted_window_is_rejected(history: Any) -> None:
    """A reversed range is a client error, not a silently empty page."""
    engine, users = history
    with logs_client(engine, users["owner-a"]) as client:
        response = client.get(
            "/workflows/main/runs",
            params={"start_time": "2026-09-26T00:00:00+00:00", "end_time": "2026-09-20T00:00:00+00:00"},
        )
        assert response.status_code == 422
        body = response.json()
        assert body["code"] == 422 and body["data"] is None


@pytest.mark.parametrize("params", [{"status": "unknown"}, {"start_time": "not-a-date"}])
def test_malformed_filter_values_are_rejected(history: Any, params: dict[str, str]) -> None:
    """Query validation happens before any database read."""
    engine, users = history
    with logs_client(engine, users["owner-a"]) as client:
        assert client.get("/workflows/main/runs", params=params).status_code == 422


def test_root_tree_ignores_run_log_filters(history: Any) -> None:
    """A tree request stays complete: filters belong to the flat page only."""
    engine, users = history
    with logs_client(engine, users["owner-a"]) as client:
        response = client.get("/workflows/main/runs", params={"root_run_id": "fail-1", "status": "success"})
        assert response.status_code == 200
        assert [row["run_id"] for row in response.json()["data"]] == ["fail-1"]
        assert "Deprecation" not in response.headers
