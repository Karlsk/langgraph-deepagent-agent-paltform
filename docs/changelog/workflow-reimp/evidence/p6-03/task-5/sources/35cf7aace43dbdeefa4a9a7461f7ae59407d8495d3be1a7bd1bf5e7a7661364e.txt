"""Upgrade/downgrade round-trip test for the workflow 5-table redesign.

Runs the real revision chain against an in-memory SQLite database, seeds
legacy rows (workflow_definition + children, workflow_run) at the previous
head, then asserts the upgrade swaps in the new schema: definition tables
renamed to workflows/workflow_nodes/workflow_edges with the full DSL column
set and legacy rows cleared, audit tables workflow_runs (renamed, with the
P3 run-tree columns) and workflow_node_runs, plus the immutable
workflow_version snapshot table with UNIQUE(workflow_id, version). The
downgrade restores the legacy schema slice.
"""

from collections.abc import Generator
from pathlib import Path

import pytest
import sqlalchemy as sa
from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.operations import Operations
from alembic.script import ScriptDirectory
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError
from sqlalchemy.pool import StaticPool

from app.models.workflow_run import WorkflowNodeRunAsset

pytestmark = pytest.mark.unit

_ALEMBIC_DIR = Path(__file__).resolve().parents[3] / "alembic"
_PRE_REVISION = "q2e5f7g9h3i4"
_HEAD_REVISION = "r5a8c2e9d4f1"  # workflow 5-table redesign (spec-p1)


def test_node_run_meta_has_detached_empty_default() -> None:
    """Each ORM row owns an independent structured metadata payload."""
    first = WorkflowNodeRunAsset(run_id="first", node_key="n", node_type="probe", status="running")
    second = WorkflowNodeRunAsset(run_id="second", node_key="n", node_type="probe", status="running")
    first.meta["warnings"] = ["loop_max_iterations_hit"]
    assert second.meta == {}
    assert WorkflowNodeRunAsset.__table__.columns["meta"].nullable is False


def _script() -> ScriptDirectory:
    cfg = Config()
    cfg.set_main_option("script_location", str(_ALEMBIC_DIR))
    return ScriptDirectory.from_config(cfg)


def _run_migrations(engine: Engine, script: ScriptDirectory, target: str, *, down: bool = False) -> None:
    with engine.begin() as conn:

        def run(rev: str, context: MigrationContext) -> list:
            if down:
                return script._downgrade_revs(target, rev)  # noqa: SLF001
            return script._upgrade_revs(target, rev)  # noqa: SLF001

        ctx = MigrationContext.configure(conn, opts={"fn": run})
        with Operations.context(ctx):
            ctx.run_migrations()


def _upgrade_to(engine: Engine, script: ScriptDirectory, target: str) -> None:
    _run_migrations(engine, script, target)


def _downgrade_to(engine: Engine, script: ScriptDirectory, target: str) -> None:
    _run_migrations(engine, script, target, down=True)


@pytest.fixture()
def seeded_engine() -> Generator[Engine, None, None]:
    """SQLite engine upgraded to the previous head with legacy seed rows."""
    engine = sa.create_engine("sqlite://", poolclass=StaticPool)
    script = _script()
    _upgrade_to(engine, script, _PRE_REVISION)
    with engine.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO workflow_definition (workflow_id, description, entry_point,"
                " content_hash, version, scope, created_at, updated_at)"
                " VALUES ('legacy_wf', 'old', 'greet', 'hash-1', 1, 'user',"
                " '2026-09-01 00:00:00', '2026-09-01 00:00:00')"
            )
        )
        conn.execute(
            sa.text(
                "INSERT INTO workflow_node (workflow_id, name, type, config)"
                " VALUES ('legacy_wf', 'greet', 'llm', '{}')"
            )
        )
        conn.execute(
            sa.text(
                "INSERT INTO workflow_edge (workflow_id, source, target, condition)"
                " VALUES ('legacy_wf', 'greet', 'END', NULL)"
            )
        )
        conn.execute(
            sa.text(
                "INSERT INTO workflow_run (workflow_id, run_id, status, created_at)"
                " VALUES ('legacy_wf', 'run-1', 'success', '2026-09-01 00:00:00')"
            )
        )
    yield engine
    engine.dispose()


def test_upgrade_renames_definition_tables_and_clears_legacy(seeded_engine: Engine) -> None:
    """Definition tables get plural names + full DSL columns; legacy rows are cleared."""
    script = _script()
    _upgrade_to(seeded_engine, script, _HEAD_REVISION)

    inspector = sa.inspect(seeded_engine)
    tables = set(inspector.get_table_names())
    assert {"workflows", "workflow_nodes", "workflow_edges"} <= tables
    assert "workflow_definition" not in tables
    assert "workflow_node" not in tables
    assert "workflow_edge" not in tables

    wf_cols = {col["name"] for col in inspector.get_columns("workflows")}
    assert {
        "workflow_id", "schema_version", "kind", "name", "description", "status",
        "entry_point", "version", "inputs", "outputs", "features", "config",
        "secrets", "state", "ui_layout", "max_cycles", "body", "content_hash",
        "scope",
    } <= wf_cols
    assert "allow_private_networks" not in wf_cols

    node_cols = {col["name"] for col in inspector.get_columns("workflow_nodes")}
    assert {"id", "workflow_id", "name", "label", "type", "config", "inputs", "outputs", "is_answer"} <= node_cols

    edge_cols = {col["name"] for col in inspector.get_columns("workflow_edges")}
    assert {"id", "workflow_id", "source", "target", "condition", "label"} <= edge_cols

    with seeded_engine.connect() as conn:
        assert conn.execute(sa.text("SELECT count(*) FROM workflows")).scalar_one() == 0
        assert conn.execute(sa.text("SELECT count(*) FROM workflow_nodes")).scalar_one() == 0
        assert conn.execute(sa.text("SELECT count(*) FROM workflow_edges")).scalar_one() == 0

    fk = inspector.get_foreign_keys("workflow_nodes")[0]
    assert fk["referred_table"] == "workflows"
    assert fk.get("options", {}).get("ondelete") == "CASCADE"


def test_upgrade_swaps_audit_tables(seeded_engine: Engine) -> None:
    """workflow_run becomes workflow_runs with P3 run-tree columns; workflow_node_runs appears."""
    script = _script()
    _upgrade_to(seeded_engine, script, _HEAD_REVISION)

    inspector = sa.inspect(seeded_engine)
    tables = set(inspector.get_table_names())
    assert {"workflow_runs", "workflow_node_runs"} <= tables
    assert "workflow_run" not in tables

    run_cols = {col["name"] for col in inspector.get_columns("workflow_runs")}
    assert {
        "id", "workflow_id", "run_id", "status", "input_data", "output_data",
        "error_message", "execution_logs", "duration_ms", "node_count", "created_by",
        "root_run_id", "parent_run_id", "parent_node_key", "session_id", "trace_id",
        "workflow_version", "kind", "mode", "trigger", "definition_snapshot",
    } <= run_cols

    node_run_cols = {col["name"] for col in inspector.get_columns("workflow_node_runs")}
    assert {
        "id", "run_id", "node_key", "node_type", "attempt", "iteration_index",
        "sub_run_id", "status", "inputs", "outputs", "error", "span_id",
        "started_at", "finished_at", "duration_ms", "tokens",
    } <= node_run_cols

    with seeded_engine.connect() as conn:
        assert conn.execute(sa.text("SELECT count(*) FROM workflow_runs")).scalar_one() == 0


def test_upgrade_version_snapshot_unique(seeded_engine: Engine) -> None:
    """workflow_version snapshot table rejects duplicate (workflow_id, version)."""
    script = _script()
    _upgrade_to(seeded_engine, script, _HEAD_REVISION)

    with seeded_engine.begin() as conn:
        conn.execute(
            sa.text(
                "INSERT INTO workflow_version (workflow_id, version, body_hash, body, created_at)"
                " VALUES ('wf', 1, 'hash-a', 'body-a', '2026-09-01 00:00:00')"
            )
        )
        with pytest.raises(IntegrityError):
            conn.execute(
                sa.text(
                    "INSERT INTO workflow_version (workflow_id, version, body_hash, body, created_at)"
                    " VALUES ('wf', 1, 'hash-b', 'body-b', '2026-09-01 00:00:00')"
                )
            )


def test_downgrade_restores_legacy_schema(seeded_engine: Engine) -> None:
    """Downgrade recreates the legacy tables and drops the new slice."""
    script = _script()
    _upgrade_to(seeded_engine, script, _HEAD_REVISION)
    _downgrade_to(seeded_engine, script, _PRE_REVISION)

    inspector = sa.inspect(seeded_engine)
    tables = set(inspector.get_table_names())
    assert {"workflow_definition", "workflow_node", "workflow_edge", "workflow_run"} <= tables
    assert {
        "workflows", "workflow_nodes", "workflow_edges", "workflow_runs",
        "workflow_node_runs", "workflow_version",
    }.isdisjoint(tables)

    wf_cols = {col["name"] for col in inspector.get_columns("workflow_definition")}
    assert "kind" not in wf_cols
    assert "allow_private_networks" in wf_cols
