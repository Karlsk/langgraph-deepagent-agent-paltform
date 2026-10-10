"""Run-log filters keep their meaning on real PostgreSQL types (timestamptz, LIKE escape)."""

import pytest
from sqlalchemy import delete
from sqlalchemy.engine import Engine
from sqlmodel import Session as DBSession

from app.models.session import Session as SessionRow
from app.models.user import User
from app.models.workflow_run import WorkflowRun
from tests.unit.workflow.test_api_runs_p3 import runs_client, seed_runs

pytestmark = pytest.mark.integration


def test_postgres_run_log_filters_and_deprecation_headers(pg_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    """Filters narrow the authorized page and drop the legacy deprecation hint."""
    monkeypatch.setattr("app.workflow.api.settings.WORKFLOW_RUNS_SUNSET_AT", None, raising=False)
    try:
        users = seed_runs(pg_engine)
        with runs_client(pg_engine, users["owner-a"]) as client:
            legacy = client.get("/workflows/main/runs")
            assert legacy.json()["data"]["total"] == 2
            assert legacy.headers["Deprecation"] == "true"
            assert "Sunset" not in legacy.headers

            filtered = client.get("/workflows/main/runs?status=success")
            assert filtered.json()["data"]["total"] == 2
            assert "Deprecation" not in filtered.headers

            assert client.get("/workflows/main/runs?status=failed").json()["data"]["items"] == []
            matched = client.get("/workflows/main/runs?q=a-ro").json()["data"]
            assert [row["run_id"] for row in matched["items"]] == ["a-root"]
            # LIKE metacharacters stay literal instead of matching every run.
            assert client.get("/workflows/main/runs?q=%25").json()["data"]["items"] == []

            window = client.get(
                "/workflows/main/runs?start_time=2026-09-25T00:00:00%2B00:00&end_time=2026-09-25T23:59:59%2B00:00"
            ).json()["data"]
            assert window["total"] == 2
            assert (
                client.get("/workflows/main/runs?start_time=2026-09-26T00:00:00%2B00:00").json()["data"]["total"] == 0
            )
            # Timezone-less bounds are read as UTC against the timestamptz column.
            naive = client.get("/workflows/main/runs?start_time=2026-09-25T00:00:00").json()["data"]
            assert naive["total"] == 2
            assert (
                client.get("/workflows/main/runs?start_time=2026-09-24T00:00:00&end_time=2026-09-24T23:59:59").json()[
                    "data"
                ]["total"]
                == 0
            )
    finally:
        with DBSession(pg_engine) as db:
            db.exec(
                delete(WorkflowRun).where(
                    WorkflowRun.run_id.in_(  # pyright: ignore[reportArgumentType]
                        [
                            "a-root",
                            "a-child",
                            "a-grandchild",
                            "b-root",
                            "b-child",
                            "public",
                            "missing-session",
                            "deleted-session",
                            "missing-parent",
                            "hidden-child",
                        ]
                    )
                )
            )
            db.exec(delete(SessionRow).where(SessionRow.id.in_(["p3-a", "p3-b", "p3-deleted"])))
            db.exec(delete(User).where(User.id.in_([8101, 8102, 8103])))
            db.commit()
