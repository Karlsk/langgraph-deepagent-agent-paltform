"""Real PostgreSQL retention, rollback, and concurrent writer protection."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
from threading import Event
from time import monotonic
from typing import Any

import pytest
from sqlalchemy import event, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.exc import DBAPIError
from sqlmodel import Session, select

from app.models.workflow_run import WorkflowNodeRunAsset, WorkflowRun
from app.services.workflow.run_retention import delete_expired_debug_runs

pytestmark = pytest.mark.integration
NOW = datetime(2026, 9, 25, tzinfo=UTC)
OLD = NOW - timedelta(days=8)


def clean(session: Session) -> int:
    """Invoke the production cleanup using the approved seven-day interval."""
    return delete_expired_debug_runs(session, now=NOW, ttl=timedelta(days=7))


def run(run_id: str, **kwargs: Any) -> WorkflowRun:
    """Build a complete old debug audit row with deliberate per-case overrides."""
    values = dict(workflow_id="retention", mode="debug", status="success", created_at=OLD, root_run_id=run_id)
    values.update(kwargs)
    return WorkflowRun(run_id=run_id, **values)


def seed(engine: Engine, rows: list[WorkflowRun]) -> None:
    """Commit fixture runs and node rows so cleanup uses its own transaction."""
    with Session(engine) as session:
        session.add_all(rows)
        session.commit()
        session.add_all(
            WorkflowNodeRunAsset(run_id=row.run_id, node_key="probe", node_type="python", status="success")
            for row in rows
        )
        session.commit()


def remaining(engine: Engine) -> tuple[set[str], set[str]]:
    """Read persisted results independently of cleanup's identity map."""
    with Session(engine) as session:
        return set(session.exec(select(WorkflowRun.run_id))), set(session.exec(select(WorkflowNodeRunAsset.run_id)))


def manual_cleanup(engine: Engine, *, commit: bool) -> tuple[int, list[str]]:
    """Execute the documented SQL as a real preview/deletion/rollback demonstration."""
    document = Path("docs/changelog/workflow-reimp/p3-debug-retention.md").read_text()
    statements = document.split("```sql\n", 1)[1].split("```", 1)[0].strip().split(";")
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        count = 0
        roots = []
        for statement in statements:
            statement = statement.strip()
            if not statement:
                continue
            if commit and statement == "ROLLBACK":
                statement = "COMMIT"
            result = connection.execute(text(statement), {"cutoff": NOW - timedelta(days=7)})
            if statement.startswith("SELECT DISTINCT"):
                roots = list(result.scalars())
            if statement.startswith("SELECT count"):
                count = result.scalar_one()
        return count, roots


@pytest.mark.parametrize("operation", ["helper", "manual"])
def test_only_completed_expired_debug_tree_deleted(pg_engine: Engine, operation: str) -> None:
    """Strict cutoff and every running/non-debug/unknown descendant protect the entire tree."""
    rows = [
        run("expired-debug"),
        run(
            "expired-child",
            root_run_id="expired-debug",
            parent_run_id="expired-debug",
            status="failed",
            created_at=NOW,
        ),
        run("running-root", status="running"),
        run("fresh-debug", created_at=NOW),
        run("at-cutoff-debug", created_at=NOW - timedelta(days=7)),
        run("old-release", mode="release"),
        run("unknown-root", status="cancelled"),
        run("orphan", root_run_id="missing", parent_run_id="missing"),
    ]
    for name, status, mode in [
        ("running-child", "running", "debug"),
        ("release-child", "success", "release"),
        ("single-child", "success", "single_node"),
        ("unknown-child", "unknown", "debug"),
    ]:
        rows.extend(
            [
                run(name + "-root"),
                run(name, root_run_id=name + "-root", parent_run_id=name + "-root", status=status, mode=mode),
            ]
        )
    original = {row.run_id for row in rows}
    seed(pg_engine, rows)
    if operation == "helper":
        with Session(pg_engine) as session:
            assert clean(session) == 1
            assert not session.in_transaction()
            assert clean(session) == 0
    else:
        assert manual_cleanup(pg_engine, commit=True) == (1, ["expired-debug"])
        assert manual_cleanup(pg_engine, commit=True) == (0, [])
    expected = original - {"expired-debug", "expired-child"}
    assert remaining(pg_engine) == (expected, expected)


def test_manual_sql_defaults_to_rollback(pg_engine: Engine) -> None:
    """The documented demonstration previews the correct root and preserves all rows."""
    seed(pg_engine, [run("demo-root"), run("demo-child", root_run_id="demo-root", parent_run_id="demo-root")])
    assert manual_cleanup(pg_engine, commit=False) == (1, ["demo-root"])
    assert remaining(pg_engine) == ({"demo-root", "demo-child"}, {"demo-root", "demo-child"})


def test_parent_links_and_partial_root_links_both_protect(pg_engine: Engine) -> None:
    """Missing/intermediate parent rows and stale root IDs cannot hide a protected descendant."""
    rows = [
        run("parent-root"),
        run("middle", root_run_id=None, parent_run_id="parent-root"),
        run("deep-release", root_run_id="wrong", parent_run_id="middle", mode="release"),
        run("root-link-root"),
        run("missing-parent-child", root_run_id="root-link-root", parent_run_id="not-recorded", status="running"),
        run("legacy-root", root_run_id=None, status="failed"),
    ]
    seed(pg_engine, rows)
    with Session(pg_engine) as session:
        assert clean(session) == 1
    expected = {"parent-root", "middle", "deep-release", "root-link-root", "missing-parent-child"}
    assert remaining(pg_engine) == (expected, expected)


def test_database_failure_rolls_back_deletion_and_node_cascade(pg_engine: Engine) -> None:
    """A failure after DELETE must restore both audit tables and release the transaction."""
    seed(
        pg_engine,
        [run("rollback-root"), run("rollback-child", root_run_id="rollback-root", parent_run_id="rollback-root")],
    )

    def fail_after_delete(
        connection: Connection, cursor: Any, statement: str, parameters: Any, context: Any, executemany: bool
    ) -> None:
        if statement.lstrip().upper().startswith("DELETE FROM WORKFLOW_RUNS"):
            connection.exec_driver_sql("SELECT 1 / 0")

    event.listen(pg_engine, "after_cursor_execute", fail_after_delete)
    try:
        with Session(pg_engine) as session:
            with pytest.raises(DBAPIError):
                clean(session)
            assert not session.in_transaction()
    finally:
        event.remove(pg_engine, "after_cursor_execute", fail_after_delete)
    assert remaining(pg_engine) == ({"rollback-root", "rollback-child"}, {"rollback-root", "rollback-child"})


@pytest.mark.parametrize("change", ["insert", "status"])
def test_rechecks_committed_writer_after_waiting_for_table_lock(pg_engine: Engine, change: str) -> None:
    """An in-flight child INSERT or running transition committed before lock grant blocks deletion."""
    seed(pg_engine, [run("race-root"), run("race-child", root_run_id="race-root", parent_run_id="race-root")])
    lock_attempted = Event()

    def before_lock(
        connection: Connection, cursor: Any, statement: str, parameters: Any, context: Any, executemany: bool
    ) -> None:
        if statement.startswith("LOCK TABLE"):
            lock_attempted.set()

    def cleanup_worker() -> int:
        with Session(pg_engine) as session:
            return clean(session)

    event.listen(pg_engine, "before_cursor_execute", before_lock)
    try:
        with Session(pg_engine) as writer, ThreadPoolExecutor(max_workers=1) as executor:
            if change == "insert":
                writer.add(run("late-release", root_run_id="race-root", parent_run_id="race-root", mode="release"))
                writer.flush()
            else:
                writer.execute(text("UPDATE workflow_runs SET status='running' WHERE run_id='race-child'"))
            future = executor.submit(cleanup_worker)
            try:
                assert lock_attempted.wait(5)
                deadline = monotonic() + 5
                waiting = False
                with pg_engine.connect() as observer:
                    while monotonic() < deadline:
                        waiting = observer.scalar(
                            text(
                                "SELECT EXISTS (SELECT 1 FROM pg_locks "
                                "WHERE relation='workflow_runs'::regclass "
                                "AND mode='ShareRowExclusiveLock' AND NOT granted)"
                            )
                        )
                        if waiting:
                            break
                        Event().wait(0.01)
                assert waiting, "cleanup must actually wait behind the in-flight writer"
            finally:
                writer.commit()
            assert future.result(timeout=5) == 0
    finally:
        event.remove(pg_engine, "before_cursor_execute", before_lock)
    ids, nodes = remaining(pg_engine)
    assert {"race-root", "race-child"} <= ids
    assert nodes == {"race-root", "race-child"}
    if change == "insert":
        assert "late-release" in ids


def test_table_lock_blocks_phantom_insert_until_transaction_ends(pg_engine: Engine) -> None:
    """Child INSERT is a real conflicting table writer even though ancestry has no FK."""
    seed(pg_engine, [run("locked-root")])
    attempted = Event()

    def check_insert(
        connection: Connection, cursor: Any, statement: str, parameters: Any, context: Any, executemany: bool
    ) -> None:
        if statement.lstrip().upper().startswith("DELETE FROM WORKFLOW_RUNS"):
            with Session(pg_engine) as writer:
                writer.execute(text("SET LOCAL lock_timeout = '100ms'"))
                writer.add(run("phantom", root_run_id="locked-root", parent_run_id="locked-root", status="running"))
                with pytest.raises(DBAPIError, match="lock timeout"):
                    writer.commit()
                attempted.set()

    event.listen(pg_engine, "before_cursor_execute", check_insert)
    try:
        with Session(pg_engine) as session:
            assert clean(session) == 1
    finally:
        event.remove(pg_engine, "before_cursor_execute", check_insert)
    assert attempted.is_set()
    assert remaining(pg_engine) == (set(), set())


def test_repeatable_read_is_rejected(pg_engine: Engine) -> None:
    """A stale transaction snapshot must not bypass a child committed while waiting for the lock."""
    with Session(pg_engine.execution_options(isolation_level="REPEATABLE READ")) as session:
        with pytest.raises(ValueError, match="READ COMMITTED"):
            clean(session)
        assert not session.in_transaction()


@pytest.mark.parametrize("operation", ["helper", "manual"])
@pytest.mark.parametrize("protected", ["running", "release", "fresh", "eligible"])
@pytest.mark.parametrize("cross_link", ["parent", "root"])
@pytest.mark.parametrize("depth", ["direct", "deep"])
def test_cross_root_ancestry_preserves_whole_connected_trees(
    pg_engine: Engine, operation: str, protected: str, cross_link: str, depth: str
) -> None:
    """No shared descendant or candidate ancestor is deleted through contradictory ownership."""
    overrides = {
        "running": {"status": "running"},
        "release": {"mode": "release"},
        "fresh": {"created_at": NOW},
        "eligible": {},
    }
    rows = [run("candidate-a"), run("other-b", **overrides[protected])]
    external = "other-b"
    if depth == "deep":
        rows.append(run("other-middle", root_run_id="other-b", parent_run_id="other-b"))
        external = "other-middle"
    rows.append(
        run(
            "shared-child",
            root_run_id="candidate-a" if cross_link == "parent" else external,
            parent_run_id=external if cross_link == "parent" else "candidate-a",
        )
    )
    rows.append(run("shared-leaf", root_run_id="candidate-a", parent_run_id="shared-child"))
    seed(pg_engine, rows)
    if operation == "helper":
        with Session(pg_engine) as session:
            assert clean(session) == 0
    else:
        assert manual_cleanup(pg_engine, commit=True) == (0, [])
    expected = {"candidate-a", "other-b", "shared-child", "shared-leaf"}
    if depth == "deep":
        expected.add("other-middle")
    assert remaining(pg_engine) == (expected, expected)


@pytest.mark.parametrize("operation", ["helper", "manual"])
def test_missing_ancestor_and_internal_cycles_do_not_block_completed_tree(pg_engine: Engine, operation: str) -> None:
    """The ownership guard checks actual external rows, allowing partial audit gaps and finite cycles."""
    seed(
        pg_engine,
        [
            run("partial-root"),
            run("partial-child", root_run_id="partial-root", parent_run_id="missing-parent"),
            run("cycle-first", root_run_id="partial-root", parent_run_id="cycle-last"),
            run("cycle-last", root_run_id="missing-root", parent_run_id="cycle-first"),
        ],
    )
    if operation == "helper":
        with Session(pg_engine) as session:
            assert clean(session) == 1
    else:
        assert manual_cleanup(pg_engine, commit=True) == (1, ["partial-root"])
    assert remaining(pg_engine) == (set(), set())
