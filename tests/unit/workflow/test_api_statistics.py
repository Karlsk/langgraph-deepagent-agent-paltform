"""Monitoring aggregation stays inside the run authorization predicate."""

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.engine import Engine
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.pool import StaticPool
from sqlmodel import Session as DBSession
from sqlmodel import SQLModel, create_engine

from app.api.v1.agent_assets_common import get_db_session
from app.api.v1.auth import get_current_user
from app.core.config import settings
from app.models.session import Session as SessionRow
from app.models.user import User
from app.models.workflow_run import WorkflowNodeRunAsset, WorkflowRun
from app.workflow import api

pytestmark = pytest.mark.unit

NOW = datetime(2026, 9, 26, 12, 0, tzinfo=UTC)
LABELS_3D = ["2026-09-24", "2026-09-25", "2026-09-26"]

# run_id, workflow_id, session_id, created_by, created_at
RUNS: list[tuple[str, str, str | None, str | None, datetime]] = [
    ("before", "main", None, "alice", NOW - timedelta(days=9)),
    ("d24-a", "main", None, "alice", datetime(2026, 9, 24, 8, tzinfo=UTC)),
    ("d24-b", "main", None, "bob", datetime(2026, 9, 24, 9, tzinfo=UTC)),
    ("d25-hidden", "main", "f-b", "carol", datetime(2026, 9, 25, 9, tzinfo=UTC)),
    ("d25-other", "other", None, "alice", datetime(2026, 9, 25, 9, tzinfo=UTC)),
    ("d26-a", "main", None, "alice", datetime(2026, 9, 26, 10, tzinfo=UTC)),
]

# run_id, node_key, tokens
NODES: list[tuple[str, str, dict[str, int] | None]] = [
    ("d24-a", "llm-1", {"in": 40, "out": 60, "total": 100}),
    ("d24-a", "llm-2", {"in": 20, "out": 30, "total": 50}),
    ("d24-b", "llm-1", None),
    ("d25-hidden", "llm-1", {"total": 7}),
    ("d25-other", "llm-1", {"total": 999}),
    ("d26-a", "llm-1", {"total": 30}),
    ("d26-a", "http-1", {}),
    ("orphan", "llm-1", {"total": 123}),
]


@pytest.fixture()
def engine() -> Iterator[Engine]:
    """A real DB exercises the day bucketing, the token join and the visibility filter."""
    created = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(created)
    yield created
    created.dispose()


def seed(engine: Engine) -> dict[str, User]:
    """Seed two owners with one session each, plus public and foreign runs."""
    users = {
        name: User(id=identifier, username=name, email=f"stats-{name}@example.test", hashed_password="unused")  # noqa: S106 — inert test hash
        for identifier, name in enumerate(("owner-a", "owner-b"), 9201)
    }
    with DBSession(engine) as db:
        for user in users.values():
            db.add(user)
        db.add(SessionRow(id="f-a", user_id=9201))
        db.add(SessionRow(id="f-b", user_id=9202))
        db.commit()
        for run_id, workflow_id, session_id, created_by, created_at in RUNS:
            db.add(
                WorkflowRun(
                    run_id=run_id,
                    workflow_id=workflow_id,
                    session_id=session_id,
                    root_run_id=run_id,
                    status="success",
                    created_by=created_by,
                    created_at=created_at,
                    input_data={},
                    output_data={},
                    execution_logs=[],
                )
            )
        db.commit()
        for run_id, node_key, tokens in NODES:
            db.add(
                WorkflowNodeRunAsset(
                    run_id=run_id,
                    node_key=node_key,
                    node_type="llm",
                    status="success",
                    tokens=tokens,
                    inputs={},
                    outputs={},
                    meta={},
                )
            )
        db.commit()
        for user in users.values():
            db.refresh(user)
            db.expunge(user)
    return users


@pytest.fixture()
def users(engine: Engine) -> dict[str, User]:
    """Seed the fixture DB once per test."""
    return seed(engine)


def statistics(engine: Engine, user: User, *, days: int = 3) -> dict[str, Any]:
    """Call the aggregator directly so the window anchor is deterministic."""
    with DBSession(engine) as db:
        return api._query_workflow_statistics(db, user, "main", days, NOW)


def stats_client(engine: Engine, user: User) -> TestClient:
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


def test_series_is_dense_and_ordered(engine: Engine, users: dict[str, User]) -> None:
    """Empty days are present so the chart axis needs no client-side padding."""
    data = statistics(engine, users["owner-a"])
    assert data["labels"] == LABELS_3D
    assert data["days"] == 3
    assert data["workflow_id"] == "main"


def test_daily_runs_and_callers_are_counted(engine: Engine, users: dict[str, User]) -> None:
    """Run counts and distinct callers land in their own day bucket."""
    data = statistics(engine, users["owner-a"])
    assert data["runs"] == [2, 0, 1]
    assert data["active_users"] == [2, 0, 1]


def test_token_cost_sums_node_usage_and_skips_missing(engine: Engine, users: dict[str, User]) -> None:
    """NULL and empty token payloads contribute nothing rather than failing the sum."""
    data = statistics(engine, users["owner-a"])
    assert data["token_cost"] == [150, 0, 30]


def test_avg_runs_per_user_is_zero_without_callers(engine: Engine, users: dict[str, User]) -> None:
    """An idle day reports a zero average rather than dividing by zero."""
    data = statistics(engine, users["owner-a"])
    assert data["avg_runs_per_user"] == [1.0, 0.0, 1.0]


def test_totals_count_a_caller_once_across_days(engine: Engine, users: dict[str, User]) -> None:
    """One caller on two days is still a single active user for the window."""
    totals = statistics(engine, users["owner-a"])["totals"]
    assert totals == {"runs": 3, "active_users": 2, "token_cost": 180, "avg_runs_per_user": 1.5}


def test_window_excludes_older_and_foreign_rows(engine: Engine, users: dict[str, User]) -> None:
    """The day before the window, another workflow and orphan nodes stay out."""
    data = statistics(engine, users["owner-a"], days=7)
    assert data["labels"][0] == "2026-09-20"
    assert sum(data["runs"]) == 3
    assert sum(data["token_cost"]) == 180


def test_foreign_session_runs_are_counted_only_for_their_owner(engine: Engine, users: dict[str, User]) -> None:
    """Monitoring reuses _visible_runs_stmt: owner-b's session run stays out of owner-a's series."""
    owner_b = statistics(engine, users["owner-b"])
    assert owner_b["runs"] == [2, 1, 1]
    assert owner_b["active_users"] == [2, 1, 1]
    assert owner_b["token_cost"] == [150, 7, 30]
    assert owner_b["totals"] == {
        "runs": 4,
        "active_users": 3,
        "token_cost": 187,
        "avg_runs_per_user": 1.33,
    }


def test_single_day_window(engine: Engine, users: dict[str, User]) -> None:
    """days=1 yields exactly one bucket, ending today."""
    data = statistics(engine, users["owner-a"], days=1)
    assert data["labels"] == ["2026-09-26"]
    assert data["runs"] == [1]


def seed_recent(engine: Engine) -> None:
    """Add one run for today so the HTTP layer is asserted against the live window."""
    now = datetime.now(UTC)
    with DBSession(engine) as db:
        db.add(
            WorkflowRun(
                run_id="today",
                workflow_id="main",
                root_run_id="today",
                status="success",
                created_by="alice",
                created_at=now,
                input_data={},
                output_data={},
                execution_logs=[],
            )
        )
        db.commit()
        db.add(
            WorkflowNodeRunAsset(
                run_id="today",
                node_key="llm-1",
                node_type="llm",
                status="success",
                tokens={"in": 12, "out": 30, "total": 42},
                inputs={},
                outputs={},
                meta={},
            )
        )
        db.commit()


def test_endpoint_projects_the_host_envelope(engine: Engine, users: dict[str, User]) -> None:
    """The wire shape is the unified envelope; assertions stay midnight-safe via totals."""
    seed_recent(engine)
    response = stats_client(engine, users["owner-a"]).get("/workflows/main/statistics?days=3")
    assert response.status_code == 200
    body = response.json()
    assert body["code"] == 200
    data = body["data"]
    assert data["workflow_id"] == "main"
    assert data["days"] == 3
    assert data["labels"][-1] == datetime.now(UTC).date().isoformat()
    assert sum(data["runs"]) == 1
    assert sum(data["token_cost"]) == 42
    assert data["totals"] == {"runs": 1, "active_users": 1, "token_cost": 42, "avg_runs_per_user": 1.0}


def test_endpoint_defaults_to_seven_days(engine: Engine, users: dict[str, User]) -> None:
    """Omitting days keeps the documented seven-day default."""
    body = stats_client(engine, users["owner-a"]).get("/workflows/main/statistics").json()
    assert body["data"]["days"] == 7
    assert len(body["data"]["labels"]) == 7


@pytest.mark.parametrize("days", [0, 91, -1])
def test_endpoint_rejects_out_of_range_windows(engine: Engine, users: dict[str, User], days: int) -> None:
    """The bucket count is bounded so a request cannot scan an arbitrary history."""
    response = stats_client(engine, users["owner-a"]).get(f"/workflows/main/statistics?days={days}")
    assert response.status_code == 422


def test_endpoint_reports_database_unavailability(
    engine: Engine, users: dict[str, User], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A database failure degrades to the 503 envelope instead of a traceback."""

    def broken(*args: Any, **kwargs: Any) -> dict[str, Any]:
        raise SQLAlchemyError("unreachable")

    monkeypatch.setattr(api, "_query_workflow_statistics", broken)
    response = stats_client(engine, users["owner-a"]).get("/workflows/main/statistics")
    assert response.status_code == 503
    assert response.json()["code"] == 503
    assert response.json()["data"] is None


def test_statistics_rate_limit_is_configured() -> None:
    """The endpoint carries its own limiter key (commandment 1)."""
    assert settings.RATE_LIMIT_ENDPOINTS["workflows_statistics"] == ["20 per minute"]
