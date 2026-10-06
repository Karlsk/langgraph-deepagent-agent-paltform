"""The P4 reference migration preserves existing definitions, snapshots, and audit."""

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine, make_url
from sqlmodel import create_engine

pytestmark = pytest.mark.integration
ROOT = Path(__file__).resolve().parents[3]
PREVIOUS = "u7c3a9e4b2d1"
REVISION = "v8d4b0f5c3e2"
P5_REVISION = "w9e5c1a7f3d4"
REVISION_ORDER = (PREVIOUS, REVISION, P5_REVISION)


def migrate(engine: Engine, direction: str, revision: str) -> None:
    """Apply only the adjacent P4 revision against the guarded test endpoint."""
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
    completed = subprocess.run(  # noqa: S603 — fixed local Alembic command and guarded test endpoint
        [sys.executable, "-m", "alembic", direction, revision],
        cwd=ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stdout + completed.stderr


@pytest.fixture()
def isolated_engine() -> Iterator[Engine]:
    """Check configured and live identity before migration or row mutation."""
    raw = os.environ.get("WORKFLOW_TEST_DATABASE_URL")
    assert raw, "WORKFLOW_TEST_DATABASE_URL must be explicitly set"
    url = make_url(raw)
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
                    migrate(
                        engine,
                        "upgrade" if REVISION_ORDER.index(current) < REVISION_ORDER.index(incoming) else "downgrade",
                        incoming,
                    )
        finally:
            engine.dispose()


def test_reference_migration_preserves_rows(isolated_engine: Engine) -> None:
    """Existing definition, immutable version, and audit survive both directions."""
    with isolated_engine.connect() as connection:
        current = connection.scalar(text("SELECT version_num FROM alembic_version"))
    if current != PREVIOUS:
        migrate(isolated_engine, "downgrade", PREVIOUS)
    with isolated_engine.begin() as connection:
        connection.execute(text("DELETE FROM workflows WHERE workflow_id = 'p4_migration_parent'"))
        connection.execute(text("DELETE FROM workflow_version WHERE workflow_id = 'p4_migration_parent'"))
        connection.execute(text("DELETE FROM workflow_runs WHERE run_id = 'p4_migration_run'"))
        connection.execute(
            text("INSERT INTO workflows (workflow_id, entry_point) VALUES ('p4_migration_parent', 'emit')")
        )
        connection.execute(
            text(
                "INSERT INTO workflow_version (workflow_id, version, body_hash, body) "
                "VALUES ('p4_migration_parent', 1, 'seed_hash', 'seed_body')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO workflow_version (workflow_id, version, body_hash, body) "
                "VALUES ('p4_migration_parent', 2, 'second_hash', 'second_body')"
            )
        )
        connection.execute(
            text(
                "INSERT INTO workflow_runs (workflow_id, run_id, status) "
                "VALUES ('p4_migration_parent', 'p4_migration_run', 'success')"
            )
        )
    try:
        for _ in range(2):
            migrate(isolated_engine, "upgrade", REVISION)
            with isolated_engine.connect() as connection:
                assert "workflow_reference" in inspect(connection).get_table_names()
                assert (
                    connection.scalar(
                        text("SELECT entry_point FROM workflows WHERE workflow_id = 'p4_migration_parent'")
                    )
                    == "emit"
                )
                assert connection.execute(
                    text(
                        "SELECT version, body FROM workflow_version "
                        "WHERE workflow_id = 'p4_migration_parent' ORDER BY version"
                    )
                ).all() == [(1, "seed_body"), (2, "second_body")]
                assert (
                    connection.scalar(text("SELECT status FROM workflow_runs WHERE run_id = 'p4_migration_run'"))
                    == "success"
                )
            migrate(isolated_engine, "downgrade", PREVIOUS)
            with isolated_engine.connect() as connection:
                assert "workflow_reference" not in inspect(connection).get_table_names()
                assert (
                    connection.scalar(
                        text("SELECT entry_point FROM workflows WHERE workflow_id = 'p4_migration_parent'")
                    )
                    == "emit"
                )
    finally:
        with isolated_engine.begin() as connection:
            connection.execute(text("DELETE FROM workflows WHERE workflow_id = 'p4_migration_parent'"))
            connection.execute(text("DELETE FROM workflow_version WHERE workflow_id = 'p4_migration_parent'"))
            connection.execute(text("DELETE FROM workflow_runs WHERE run_id = 'p4_migration_run'"))
