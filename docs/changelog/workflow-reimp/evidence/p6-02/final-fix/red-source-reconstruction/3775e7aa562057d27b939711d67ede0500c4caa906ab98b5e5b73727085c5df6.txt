"""Authorized run trees use real PostgreSQL predicates across all HTTP forms."""

import pytest
from sqlalchemy import delete
from sqlalchemy.engine import Engine
from sqlmodel import Session as DBSession

from app.core.config import settings
from app.models.session import Session as SessionRow
from app.models.user import User
from tests.unit.workflow.test_api_runs_p3 import runs_client, seed_runs

pytestmark = pytest.mark.integration


def test_postgres_owner_filter_tree_detail_session_and_count(
    pg_engine: Engine, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The guarded real DB enforces identical visibility even for malformed ancestry."""
    monkeypatch.setattr(settings, "WORKFLOW_ADMIN_USERNAMES", ["admin"])
    try:
        users = seed_runs(pg_engine)
        with runs_client(pg_engine, users["owner-a"]) as client:
            data = client.get("/workflows/main/runs?pageSize=1").json()["data"]
            assert data["total"] == 2 and data["items"][0]["run_id"] == "public"
            tree = client.get("/workflows/main/runs?root_run_id=a-root&pageSize=1").json()["data"]
            assert [row["run_id"] for row in tree] == ["a-root", "a-child", "a-grandchild"]
            assert tree[1]["parent_node_key"] == "call"
            detail = client.get("/workflows/main/runs/a-root").json()["data"]
            assert detail["nodes"][0]["sub_run_id"] == "a-child"
            assert detail["nodes"][0]["meta"] == {"warnings": ["loop_max_iterations_hit"]}
            assert len(client.get("/runs?session_id=p3-a").json()["data"]) == 4
            for run in ("b-root", "missing-session", "deleted-session"):
                assert client.get(f"/workflows/main/runs/{run}").status_code == 404
                assert client.get(f"/workflows/main/runs?root_run_id={run}").status_code == 404
            assert client.get("/workflows/child/runs/b-child").status_code == 404
            assert client.get("/workflows/child/runs/hidden-child").status_code == 404
            assert client.get("/workflows/wrong/runs?root_run_id=a-root").status_code == 404
            assert client.get("/runs?session_id=p3-b").json()["data"] == []
        with runs_client(pg_engine, users["admin"]) as client:
            assert client.get("/workflows/main/runs").json()["data"]["total"] == 5
            assert len(client.get("/workflows/main/runs?root_run_id=a-root").json()["data"]) == 4
            assert client.get("/workflows/main/runs/deleted-session").status_code == 200
            assert len(client.get("/runs?session_id=p3-b").json()["data"]) == 3
    finally:
        with DBSession(pg_engine) as db:
            db.exec(delete(SessionRow).where(SessionRow.id.in_(["p3-a", "p3-b", "p3-deleted"])))
            db.exec(delete(User).where(User.id.in_([8101, 8102, 8103])))
            db.commit()
