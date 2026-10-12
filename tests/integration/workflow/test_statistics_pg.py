"""Monitoring buckets land on UTC day boundaries against real timestamptz and JSONB."""

from datetime import UTC, datetime, time, timedelta

import pytest
from sqlalchemy import delete
from sqlalchemy.engine import Engine
from sqlmodel import Session as DBSession
from sqlmodel import col

from app.models.user import User
from app.models.workflow_run import WorkflowNodeRunAsset, WorkflowRun
from tests.unit.workflow.test_api_runs_p3 import runs_client

pytestmark = pytest.mark.integration

OWNER_ID = 9301
RUN_IDS = ["stats-today", "stats-yesterday", "stats-old", "stats-elsewhere"]


def _run(run_id: str, workflow_id: str, created_at: datetime) -> WorkflowRun:
    return WorkflowRun(
        run_id=run_id,
        workflow_id=workflow_id,
        root_run_id=run_id,
        status="success",
        created_by="stats-owner",
        created_at=created_at,
        input_data={},
        output_data={},
        execution_logs=[],
    )


def _node(run_id: str, total: int) -> WorkflowNodeRunAsset:
    return WorkflowNodeRunAsset(
        run_id=run_id,
        node_key="llm-1",
        node_type="llm",
        status="success",
        tokens={"in": total - 2, "out": 2, "total": total},
        inputs={},
        outputs={},
        meta={},
    )


def test_postgres_statistics_buckets_by_utc_day(pg_engine: Engine) -> None:
    """A run minutes after UTC midnight belongs to the new day, not the previous one.

    ``date(timestamptz)`` follows the server session timezone; the pgvector image runs
    UTC, which is what the endpoint's labels assume. This test fails loudly if that
    deployment assumption ever changes.
    """
    today = datetime.now(UTC).date()
    yesterday = today - timedelta(days=1)
    try:
        with DBSession(pg_engine) as db:
            db.add(User(id=OWNER_ID, username="stats-owner", email="stats@example.test", hashed_password="unused"))  # noqa: S106 — inert test hash
            db.add(_run("stats-today", "stats-main", datetime.combine(today, time(0, 5), tzinfo=UTC)))
            db.add(_run("stats-yesterday", "stats-main", datetime.combine(yesterday, time(23, 55), tzinfo=UTC)))
            db.add(
                _run("stats-old", "stats-main", datetime.combine(today - timedelta(days=4), time(9, 0), tzinfo=UTC))
            )
            db.add(_run("stats-elsewhere", "stats-other", datetime.combine(today, time(9, 0), tzinfo=UTC)))
            db.commit()
            db.add(_node("stats-today", 42))
            db.add(_node("stats-yesterday", 8))
            db.add(_node("stats-elsewhere", 999))
            db.commit()
            owner = db.get(User, OWNER_ID)
            assert owner is not None
            db.expunge(owner)

        with runs_client(pg_engine, owner) as client:
            body = client.get("/workflows/stats-main/statistics?days=2").json()
            assert body["code"] == 200
            data = body["data"]
            assert data["labels"] == [yesterday.isoformat(), today.isoformat()]
            assert data["runs"] == [1, 1]
            # JSONB path access is cast to integer server-side; SUM over it stays numeric.
            assert data["token_cost"] == [8, 42]
            assert data["totals"] == {
                "runs": 2,
                "active_users": 1,
                "token_cost": 50,
                "avg_runs_per_user": 2.0,
            }
            assert client.get("/workflows/stats-main/statistics?days=0").status_code == 422
    finally:
        with DBSession(pg_engine) as db:
            db.exec(delete(WorkflowNodeRunAsset).where(col(WorkflowNodeRunAsset.run_id).in_(RUN_IDS)))
            db.exec(delete(WorkflowRun).where(col(WorkflowRun.run_id).in_(RUN_IDS)))
            db.exec(delete(User).where(col(User.id) == OWNER_ID))
            db.commit()
