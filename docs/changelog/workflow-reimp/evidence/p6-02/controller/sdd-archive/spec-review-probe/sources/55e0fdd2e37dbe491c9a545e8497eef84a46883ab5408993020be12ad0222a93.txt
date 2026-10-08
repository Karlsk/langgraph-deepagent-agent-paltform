"""Exercise the incremental revision on the explicitly disposable PostgreSQL DB."""

import importlib.util
import os
import subprocess
import sys
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import MetaData, Table, inspect, select, text
from sqlalchemy.engine import Engine, make_url
from sqlmodel import create_engine

from app.models.user import User
from app.models.workflow_definition import WorkflowDefinitionAsset, WorkflowVersionAsset
from app.models.workflow_run import WorkflowNodeRunAsset, WorkflowRun

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[3]
REVISION = "s6b9d3f0a5c2"
META_REVISION = "u7c3a9e4b2d1"
P4_REVISION = "v8d4b0f5c3e2"
P5_REVISION = "w9e5c1a7f3d4"
REVISION_ORDER = ("r5a8c2e9d4f1", REVISION, META_REVISION, P4_REVISION, P5_REVISION)
COLUMNS = {
    "workflows": ("created_at", "updated_at"),
    "workflow_version": ("created_at",),
    "workflow_runs": ("created_at",),
    "workflow_node_runs": ("created_at", "started_at", "finished_at"),
}


@pytest.fixture()
def isolated_engine() -> Iterator[Engine]:
    """Assert both configured endpoint and live database before any mutation."""
    url = make_url(os.environ["WORKFLOW_TEST_DATABASE_URL"])
    assert (url.get_backend_name(), url.host, url.port, url.database, url.username) == (
        "postgresql",
        "127.0.0.1",
        15449,
        "workflow_fix01_test",
        "workflow_test",
    )
    engine = create_engine(url)
    incoming: str | None = None
    try:
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT current_database()")) == "workflow_fix01_test"
            assert connection.scalar(text("SELECT current_user")) == "workflow_test"
            incoming = connection.scalar(text("SELECT version_num FROM alembic_version"))
        assert incoming in REVISION_ORDER
        yield engine
    finally:
        try:
            if incoming is not None:
                with engine.connect() as connection:
                    current = connection.scalar(text("SELECT version_num FROM alembic_version"))
                assert current in REVISION_ORDER
                if current != incoming:
                    direction = (
                        "upgrade" if REVISION_ORDER.index(current) < REVISION_ORDER.index(incoming) else "downgrade"
                    )
                    migrate(engine, direction, incoming)
                if incoming in (META_REVISION, P4_REVISION, P5_REVISION):
                    with engine.connect() as connection:
                        assert "meta" in {
                            column["name"] for column in inspect(connection).get_columns("workflow_node_runs")
                        }
                        connection.execute(text("SELECT meta FROM workflow_node_runs LIMIT 1")).all()
        finally:
            engine.dispose()


def migrate(engine: Engine, direction: str, revision: str) -> None:
    """Run the real Alembic entrypoint with an explicit guarded environment."""
    url = engine.url
    env = dict(
        os.environ,
        APP_ENV="test",
        POSTGRES_HOST=str(url.host),
        POSTGRES_PORT=str(url.port),
        POSTGRES_DB=str(url.database),
        POSTGRES_USER=str(url.username),
        POSTGRES_PASSWORD=str(url.password),
    )
    completed = subprocess.run(  # noqa: S603 — fixed local Alembic arguments and guarded environment
        [sys.executable, "-m", "alembic", direction, revision],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr


def test_incremental_migration_preserves_rows_and_utc_instants(isolated_engine: Engine) -> None:
    """Changing the revision to rebuild/drop tables or local-time conversion fails this test."""
    assert (ROOT / "alembic/versions/s6b9d3f0a5c2_workflow_timestamp_alignment.py").exists()
    with isolated_engine.connect() as connection:
        current = connection.scalar(text("SELECT version_num FROM alembic_version"))
    assert current in REVISION_ORDER
    if current != "r5a8c2e9d4f1":
        migrate(isolated_engine, "downgrade", "r5a8c2e9d4f1")
    instant = datetime(2024, 1, 2, 3, 4, 5)
    with isolated_engine.begin() as connection:
        connection.execute(text("DELETE FROM workflow_node_runs"))
        connection.execute(text("DELETE FROM workflow_runs"))
        connection.execute(text("DELETE FROM workflow_version"))
        connection.execute(text("DELETE FROM workflows"))
        connection.execute(
            text(
                "INSERT INTO workflows(workflow_id,entry_point,name,config,created_at) "
                "VALUES ('timestamp_guard','start','preserve business','{\"nested\":[1,2]}',:ts)"
            ),
            {"ts": instant},
        )
        connection.execute(
            text("INSERT INTO workflow_nodes(workflow_id,name,type) VALUES ('timestamp_guard','start','probe')")
        )
        connection.execute(
            text("INSERT INTO workflow_edges(workflow_id,source,target) VALUES ('timestamp_guard','start','END')")
        )
        connection.execute(
            text(
                "INSERT INTO workflow_version(workflow_id,version,body_hash,body,created_at) "
                "VALUES ('timestamp_guard',8,'abc','untouched history',:ts)"
            ),
            {"ts": instant},
        )
        connection.execute(
            text(
                "INSERT INTO workflow_runs(workflow_id,run_id,status,created_at) "
                "VALUES ('timestamp_guard','old_run','success',:ts)"
            ),
            {"ts": instant},
        )
        connection.execute(
            text(
                "INSERT INTO workflow_node_runs(run_id,node_key,node_type,status,created_at) "
                "VALUES ('old_run','start','probe','success',:ts)"
            ),
            {"ts": instant},
        )
        before = {
            table: connection.execute(select(Table(table, MetaData(), autoload_with=connection))).mappings().all()
            for table in (*COLUMNS, "workflow_nodes", "workflow_edges")
        }
        oids = connection.execute(
            text("SELECT relname,oid FROM pg_class WHERE relname IN ('workflows','workflow_nodes','workflow_edges')")
        ).all()
    migrate(isolated_engine, "upgrade", REVISION)
    with isolated_engine.connect() as connection:
        connection.execute(text("SET TIME ZONE 'Asia/Shanghai'"))
        assert connection.scalar(text("SELECT version_num FROM alembic_version")) == REVISION
        assert (
            connection.execute(
                text(
                    "SELECT relname,oid FROM pg_class WHERE relname IN ('workflows','workflow_nodes','workflow_edges')"
                )
            ).all()
            == oids
        )
        for table, columns in COLUMNS.items():
            reflected = {col["name"]: col for col in inspect(connection).get_columns(table)}
            for column in columns:
                assert reflected[column]["type"].timezone is True
            actual = connection.scalar(select(Table(table, MetaData(), autoload_with=connection).c.created_at))
            assert actual.astimezone(UTC) == instant.replace(tzinfo=UTC)
        for table, rows in before.items():
            after = connection.execute(select(Table(table, MetaData(), autoload_with=connection))).mappings().all()
            assert len(after) == len(rows)
            for old, new in zip(rows, after, strict=True):
                assert {k: v for k, v in old.items() if k not in COLUMNS.get(table, ())} == {
                    k: v for k, v in new.items() if k not in COLUMNS.get(table, ())
                }
    migrate(isolated_engine, "downgrade", "r5a8c2e9d4f1")
    with isolated_engine.connect() as connection:
        assert connection.scalar(text("SELECT created_at FROM workflow_version")) == instant
        assert connection.scalar(text("SELECT body FROM workflow_version")) == "untouched history"
    migrate(isolated_engine, "upgrade", current)
    if current in (META_REVISION, P4_REVISION, P5_REVISION):
        with isolated_engine.connect() as connection:
            assert connection.scalar(text("SELECT meta FROM workflow_node_runs WHERE run_id = 'old_run'")) == {}


def test_workflow_orm_has_aware_timestamps_only() -> None:
    """ORM/server defaults agree without changing unrelated BaseModel timestamps."""
    assert User.__table__.columns["created_at"].type.timezone is False
    for model in (WorkflowDefinitionAsset, WorkflowVersionAsset, WorkflowRun, WorkflowNodeRunAsset):
        for name in COLUMNS[model.__tablename__]:
            assert model.__table__.columns[name].type.timezone is True
        field = model.model_fields["created_at"]
        assert field.default_factory is not None
        assert field.default_factory().utcoffset().total_seconds() == 0
        assert model.__table__.columns["created_at"].server_default is not None


def test_incremental_ddl_is_transactional(isolated_engine: Engine) -> None:
    """Run actual revision operations in PG and roll back a failed maintenance DDL transaction."""
    path = ROOT / "alembic/versions/s6b9d3f0a5c2_workflow_timestamp_alignment.py"
    spec = importlib.util.spec_from_file_location("timestamp_revision", path)
    assert spec is not None and spec.loader is not None
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    assert revision.down_revision == "r5a8c2e9d4f1"
    with isolated_engine.connect() as connection:
        before = connection.execute(text("SELECT workflow_id,created_at FROM workflow_version ORDER BY id")).all()
        connection.rollback()
        with pytest.raises(RuntimeError, match="injected DDL failure"), connection.begin():
            with Operations.context(MigrationContext.configure(connection)):
                revision.downgrade()
                assert (
                    next(c for c in inspect(connection).get_columns("workflows") if c["name"] == "created_at")[
                        "type"
                    ].timezone
                    is False
                )
                revision.upgrade()
                assert (
                    next(c for c in inspect(connection).get_columns("workflows") if c["name"] == "created_at")[
                        "type"
                    ].timezone
                    is True
                )
                revision.downgrade()
                raise RuntimeError("injected DDL failure")
        assert (
            next(c for c in inspect(connection).get_columns("workflows") if c["name"] == "created_at")["type"].timezone
            is True
        )
        assert (
            connection.execute(text("SELECT workflow_id,created_at FROM workflow_version ORDER BY id")).all() == before
        )
