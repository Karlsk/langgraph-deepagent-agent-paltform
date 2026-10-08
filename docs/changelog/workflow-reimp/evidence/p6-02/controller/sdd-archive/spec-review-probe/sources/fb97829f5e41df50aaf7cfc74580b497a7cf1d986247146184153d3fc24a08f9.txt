"""Exercise the additive node audit migration on the disposable PostgreSQL database."""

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
PREVIOUS = "s6b9d3f0a5c2"
REVISION = "u7c3a9e4b2d1"
P4_REVISION = "v8d4b0f5c3e2"
P5_REVISION = "w9e5c1a7f3d4"
REVISION_ORDER = (PREVIOUS, REVISION, P4_REVISION, P5_REVISION)
RUN_ID = "p3_meta_migration_run"


def migrate(engine: Engine, direction: str, revision: str) -> None:
    """Use Alembic's actual entrypoint against the verified disposable endpoint."""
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


@pytest.fixture()
def isolated_engine() -> Iterator[Engine]:
    """Validate configured and live identity before changing schema or rows."""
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
                    direction = (
                        "upgrade" if REVISION_ORDER.index(current) < REVISION_ORDER.index(incoming) else "downgrade"
                    )
                    migrate(engine, direction, incoming)
        finally:
            engine.dispose()


def test_node_meta_migration_preserves_existing_audit_rows(isolated_engine: Engine) -> None:
    """Old IDs and payloads survive upgrade and a downgrade/upgrade round trip."""
    with isolated_engine.connect() as connection:
        current = connection.scalar(text("SELECT version_num FROM alembic_version"))
    if current != PREVIOUS:
        migrate(isolated_engine, "downgrade", PREVIOUS)
    with isolated_engine.begin() as connection:
        connection.execute(text("DELETE FROM workflow_runs WHERE run_id = :run_id"), {"run_id": RUN_ID})
        run_id = connection.scalar(
            text(
                "INSERT INTO workflow_runs (workflow_id, run_id, status, input_data, output_data) "
                "VALUES ('p3_meta_migration_wf', :run_id, 'success', '{\"seed\": 17}', '{\"ok\": true}') "
                "RETURNING id"
            ),
            {"run_id": RUN_ID},
        )
        node_id = connection.scalar(
            text(
                "INSERT INTO workflow_node_runs (run_id, node_key, node_type, status, inputs, outputs) "
                "VALUES (:run_id, 'seed_node', 'probe', 'success', '{\"answer\": 42}', "
                '\'{"result": "kept"}\') RETURNING id'
            ),
            {"run_id": RUN_ID},
        )
    try:
        for _ in range(2):
            migrate(isolated_engine, "upgrade", REVISION)
            with isolated_engine.connect() as connection:
                assert "meta" in {column["name"] for column in inspect(connection).get_columns("workflow_node_runs")}
                assert connection.execute(
                    text("SELECT id, status, input_data, output_data FROM workflow_runs WHERE run_id = :run_id"),
                    {"run_id": RUN_ID},
                ).one() == (run_id, "success", {"seed": 17}, {"ok": True})
                assert connection.execute(
                    text("SELECT id, status, inputs, outputs, meta FROM workflow_node_runs WHERE run_id = :run_id"),
                    {"run_id": RUN_ID},
                ).one() == (node_id, "success", {"answer": 42}, {"result": "kept"}, {})
            migrate(isolated_engine, "downgrade", PREVIOUS)
            with isolated_engine.connect() as connection:
                assert {"workflow_runs", "workflow_node_runs"} <= set(inspect(connection).get_table_names())
                assert (
                    connection.scalar(
                        text("SELECT id FROM workflow_node_runs WHERE run_id = :run_id"), {"run_id": RUN_ID}
                    )
                    == node_id
                )
    finally:
        with isolated_engine.begin() as connection:
            connection.execute(text("DELETE FROM workflow_runs WHERE run_id = :run_id"), {"run_id": RUN_ID})
