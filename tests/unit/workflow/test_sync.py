"""One-way mirror synchronization never promotes disk content to DB truth."""

from __future__ import annotations

import hashlib
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import Mock

import pytest
import yaml
from sqlalchemy import event
from sqlmodel import Session, SQLModel, create_engine

from app.models.workflow_definition import WorkflowDefinitionAsset
from app.workflow import api, store
from tests.unit.workflow.test_store import _make_definition

pytestmark = pytest.mark.unit
STATUSES = {"unchanged", "created", "updated", "would_create", "would_update", "orphan", "failed"}


@pytest.fixture()
def sync_session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Session]:
    """Isolate mirrors and dispose this test's SQLite engine."""
    monkeypatch.setattr(store, "user_workflow_dir", lambda: tmp_path / "mirrors")
    engine = create_engine("sqlite://")
    SQLModel.metadata.create_all(engine)
    try:
        with Session(engine) as session:
            yield session
    finally:
        engine.dispose()


def assert_report(report: store.WorkflowSyncReport, statuses: list[str]) -> None:
    """Check all frozen counters, order, and exact success semantics."""
    assert [item.status for item in report.items] == statuses
    assert set(report.summary) == STATUSES
    assert report.summary == {status: statuses.count(status) for status in STATUSES}
    assert report.ok == ("failed" not in statuses)
    assert [item.workflow_id for item in report.items] == sorted({item.workflow_id for item in report.items})
    assert all(item.error is None for item in report.items if item.status != "failed")


@pytest.mark.parametrize("dry_run", [False, True])
@pytest.mark.parametrize("disk", ["missing", "canonical", "stale", "corrupt", "crlf"])
def test_statuses_hash_actual_bytes_and_do_not_write_database(
    sync_session: Session, monkeypatch: pytest.MonkeyPatch, dry_run: bool, disk: str
) -> None:
    """Every comparison preserves DB rows/snapshots and canonical bytes skip replace."""
    path = store.save_definition(_make_definition(), session=sync_session)
    canonical = path.read_bytes()
    if disk == "missing":
        path.unlink()
    elif disk == "stale":
        path.write_bytes(b"old: content\n")
    elif disk == "corrupt":
        path.write_bytes(b"\xff\x00not yaml")
    elif disk == "crlf":
        path.write_bytes(canonical.replace(b"\n", b"\r\n"))
    old = path.read_bytes() if path.exists() else None
    stat = path.stat() if path.exists() else None
    writes = Mock(wraps=store._atomic_write)
    monkeypatch.setattr(store, "_atomic_write", writes)
    statements: list[str] = []
    event.listen(
        sync_session.get_bind(), "before_cursor_execute", lambda c, cur, s, p, ctx, many: statements.append(s)
    )
    report = store.sync_workflow_mirrors(sync_session, ["test_wf", "test_wf"], dry_run=dry_run)
    expected = "unchanged" if disk == "canonical" else ("created" if disk == "missing" else "updated")
    if dry_run and expected != "unchanged":
        expected = "would_" + expected.removesuffix("d")
    assert_report(report, [expected])
    item = report.items[0]
    assert item.version == 1
    assert item.db_hash == hashlib.sha256(canonical).hexdigest()
    assert item.disk_hash == (hashlib.sha256(old).hexdigest() if old is not None else None)
    assert not any(s.lstrip().upper().startswith(("INSERT", "UPDATE", "DELETE")) for s in statements)
    if dry_run or disk == "canonical":
        writes.assert_not_called()
        assert (path.read_bytes() if path.exists() else None) == old
        if stat is not None:
            assert path.stat().st_mtime_ns == stat.st_mtime_ns
    else:
        assert path.read_bytes() == canonical


def test_dry_run_creates_no_directory_or_tempfile(sync_session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    """A missing mirror root remains absent after dry-run."""
    path = store.save_definition(_make_definition(), session=sync_session)
    path.unlink()
    path.parent.rmdir()
    write = Mock(side_effect=AssertionError("dry-run wrote filesystem"))
    monkeypatch.setattr(store, "_atomic_write", write)
    report = store.sync_workflow_mirrors(sync_session, dry_run=True)
    assert_report(report, ["would_create"])
    assert not path.parent.exists()
    write.assert_not_called()


def test_union_preserves_orphans_and_reports_missing(sync_session: Session) -> None:
    """An orphan is retained; an explicitly missing ID is a sanitized item failure."""
    path = store.save_definition(_make_definition(), session=sync_session)
    orphan = path.with_name("aaa_orphan.yaml")
    orphan.write_bytes(b"never import this")
    (path.parent / "ignored.txt").write_text("outside scope")
    report = store.sync_workflow_mirrors(sync_session)
    assert_report(report, ["orphan", "unchanged"])
    assert report.items[0].version is None and report.items[0].db_hash is None
    assert report.items[0].disk_hash == hashlib.sha256(b"never import this").hexdigest()
    assert orphan.read_bytes() == b"never import this"
    report = store.sync_workflow_mirrors(sync_session, ["missing"])
    assert_report(report, ["failed"])
    assert report.items[0].error == "WORKFLOW_NOT_FOUND"
    assert sync_session.get(WorkflowDefinitionAsset, "aaa_orphan") is None


@pytest.mark.parametrize("ids", [[], ["../escape"], ["bad/name"], ["bad\n"], [""], ["x" * 65]])
def test_invalid_ids_rejected_before_filesystem(
    sync_session: Session, monkeypatch: pytest.MonkeyPatch, ids: list[str]
) -> None:
    """No path lookup occurs before the entire ID list is validated."""
    lookup = Mock(side_effect=AssertionError("filesystem touched"))
    monkeypatch.setattr(store, "user_workflow_dir", lookup)
    with pytest.raises(ValueError):
        store.sync_workflow_mirrors(sync_session, ids)
    lookup.assert_not_called()
    with pytest.raises(ValueError):
        api.WorkflowSyncRequest(workflow_ids=ids)


def test_request_normalizes_selection() -> None:
    """Duplicate requested IDs have a single stable report position."""
    assert api.WorkflowSyncRequest(workflow_ids=["z", "a", "z"]).workflow_ids == ["a", "z"]
    assert api.WorkflowSyncRequest().workflow_ids is None


def test_three_table_truth_and_canonical_unicode_order(sync_session: Session) -> None:
    """Stale body/hash cannot override business columns or reorder nodes/edges/lists."""
    definition = _make_definition().model_copy(update={"config": {"z": [3, 1, 2], "a": {"乙": 2, "甲": 1}}})
    definition = definition.model_copy(
        update={"nodes": list(reversed(definition.nodes)), "edges": list(reversed(definition.edges))}
    )
    path = store.save_definition(definition, session=sync_session)
    row = sync_session.get(WorkflowDefinitionAsset, "test_wf")
    assert row is not None
    row.body, row.content_hash = "wrong", "wrong"
    sync_session.commit()
    path.write_text("wrong")
    report = store.sync_workflow_mirrors(sync_session)
    assert_report(report, ["updated"])
    content = path.read_bytes()
    parsed = yaml.safe_load(content)
    assert content.endswith(b"\n") and b"\r\n" not in content
    assert "乙" in content.decode()
    assert list(parsed) == sorted(parsed)
    assert list(parsed["config"]) == ["a", "z"]
    assert parsed["config"]["z"] == [3, 1, 2]
    assert parsed["nodes"] == [
        {
            **node.model_dump(mode="json"),
            "outputs": [{"key": "result", "type": "str", "required": True, "description": "", "fields": None}],
        }
        for node in definition.nodes
    ]
    assert parsed["edges"] == [edge.model_dump(mode="json") for edge in definition.edges]
    retained = sync_session.get(WorkflowDefinitionAsset, "test_wf")
    assert retained is not None and retained.body == "wrong"


def test_write_failure_before_replace_keeps_old_bytes_and_continues(
    sync_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Atomic replacement failure retains the prior full file and isolates one item."""
    path = store.save_definition(_make_definition(), session=sync_session)
    store.save_definition(_make_definition().model_copy(update={"workflow_id": "zzz"}), session=sync_session)
    path.write_bytes(b"old full contents")
    monkeypatch.setattr(store.os, "replace", Mock(side_effect=OSError("secret /private/server")))
    report = store.sync_workflow_mirrors(sync_session)
    assert_report(report, ["failed", "unchanged"])
    assert report.items[0].error == "MIRROR_WRITE_FAILED"
    assert path.read_bytes() == b"old full contents"
    assert not list(path.parent.glob("*.tmp"))
    assert "private" not in report.model_dump_json()


def test_symlink_never_reads_or_writes_outside_target(sync_session: Session, tmp_path: Path) -> None:
    """A managed symlink cannot expose or overwrite outside bytes; orphan links survive."""
    path = store.save_definition(_make_definition(), session=sync_session)
    outside = tmp_path / "outside.yaml"
    outside.write_bytes(b"private outside contents")
    path.unlink()
    path.symlink_to(outside)
    orphan = path.with_name("orphan.yaml")
    orphan.symlink_to(outside)
    report = store.sync_workflow_mirrors(sync_session)
    assert_report(report, ["orphan", "failed"])
    assert report.items[1].error == "MIRROR_READ_FAILED"
    assert all(item.disk_hash is None for item in report.items)
    assert outside.read_bytes() == b"private outside contents"
    assert path.is_symlink() and orphan.is_symlink()


def test_corrupt_definition_isolated(sync_session: Session) -> None:
    """Broken structured columns cause DEFINITION_INVALID while valid peers still sync."""
    store.save_definition(_make_definition(), session=sync_session)
    other = store.save_definition(_make_definition().model_copy(update={"workflow_id": "zzz"}), session=sync_session)
    row = sync_session.get(WorkflowDefinitionAsset, "test_wf")
    assert row is not None
    row.kind = "invalid"
    sync_session.commit()
    other.unlink()
    report = store.sync_workflow_mirrors(sync_session)
    assert_report(report, ["failed", "created"])
    assert report.items[0].error == "DEFINITION_INVALID"


def test_sync_rejects_pending_writes_without_flushing(sync_session: Session) -> None:
    """An all-ID scan must not autoflush unrelated caller changes."""
    row = WorkflowDefinitionAsset(workflow_id="pending", entry_point="n")
    sync_session.add(row)
    with pytest.raises(RuntimeError, match="pending"):
        store.sync_workflow_mirrors(sync_session)
    assert row in sync_session.new


def test_unexpected_item_error_is_sanitized_and_isolated(
    sync_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An unexpected per-definition error has a stable code and does not stop peers."""
    store.save_definition(_make_definition(), session=sync_session)
    store.save_definition(_make_definition("zzz"), session=sync_session)
    actual = store._render_dsl_body

    def render(definition: store.dsl.WorkflowDefinition) -> str:
        if definition.workflow_id == "test_wf":
            raise RuntimeError("private token=unsafe")
        return actual(definition)

    monkeypatch.setattr(store, "_render_dsl_body", render)
    report = store.sync_workflow_mirrors(sync_session)
    assert_report(report, ["failed", "unchanged"])
    assert report.items[0].error == "SYNC_FAILED"
    assert "private" not in report.model_dump_json()
