"""Explicitly guarded PostgreSQL fixtures for workflow lifecycle acceptance."""

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import delete, text
from sqlalchemy.engine import Engine, make_url
from sqlmodel import Session, create_engine

from app.models.workflow_definition import WorkflowDefinitionAsset, WorkflowVersionAsset
from app.models.workflow_run import WorkflowRun
from app.workflow import store
from app.workflow.nodes.factory import register_node_type
from tests.unit.workflow.test_graph_builder import ProbeNode


@pytest.fixture()
def pg_engine() -> Iterator[Engine]:
    """Use only the explicitly provisioned disposable PostgreSQL database."""
    raw = os.environ.get("WORKFLOW_TEST_DATABASE_URL")
    if not raw:
        pytest.fail("WORKFLOW_TEST_DATABASE_URL must name the disposable workflow_fix01_test database")
    url = make_url(raw)
    if (url.get_backend_name(), url.host, url.port, url.database, url.username) != (
        "postgresql", "127.0.0.1", 15449, "workflow_fix01_test", "workflow_test"
    ):
        pytest.fail("workflow integration tests require the isolated PostgreSQL test endpoint")
    engine = create_engine(url, pool_size=5, max_overflow=5)
    try:
        with engine.begin() as connection:
            if (
                connection.scalar(text("SELECT current_database()")),
                connection.scalar(text("SELECT current_user")),
            ) != ("workflow_fix01_test", "workflow_test"):
                pytest.fail("workflow integration tests require the live isolated PostgreSQL identity")
            connection.execute(delete(WorkflowDefinitionAsset))
            connection.execute(delete(WorkflowVersionAsset))
            connection.execute(delete(WorkflowRun))
        register_node_type("probe", ProbeNode)
        yield engine
    finally:
        engine.dispose()


@pytest.fixture()
def pg_session(pg_engine: Engine) -> Iterator[Session]:
    """Pg session."""
    with Session(pg_engine) as session:
        yield session
        session.rollback()


@pytest.fixture()
def mirror_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Mirror dir."""
    monkeypatch.setattr(store, "user_workflow_dir", lambda: tmp_path)
    return tmp_path
