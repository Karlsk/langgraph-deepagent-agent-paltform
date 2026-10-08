"""Reference projection and current-root deletion impact on real PostgreSQL."""

import pytest
from sqlalchemy import delete
from sqlmodel import Session, select

from app.models import workflow_definition as assets
from app.workflow import store
from tests.unit.workflow.p4_fixtures import caller, leaf

pytestmark = pytest.mark.integration


def test_reference_services_do_not_commit(pg_session: Session, mirror_dir: object) -> None:
    """Rebuild must leave the caller's transaction open; projection is advisory for deletes."""
    reference = assets.WorkflowReferenceAsset
    store.save_definition(leaf(), session=pg_session)
    store.save_definition(caller(), session=pg_session)
    pg_session.exec(delete(reference))
    pg_session.commit()

    store.rebuild_references(pg_session, "parent")
    rows = pg_session.exec(select(reference)).all()
    assert [(row.workflow_id, row.node_key, row.referenced_id, row.referenced_version) for row in rows] == [
        ("parent", "call_child", "child", 1)
    ]
    pg_session.rollback()
    assert pg_session.exec(select(reference)).all() == []
    assert [impact.model_dump() for impact in store.assert_deletable(pg_session, "child")] == [
        {"workflow_id": "parent", "node_key": "call_child"}
    ]


def test_indirect_historical_pin_reports_current_first_hop(pg_session: Session, mirror_dir: object) -> None:
    """A current root through B@1 protects C even when B current no longer calls C."""
    store.save_definition(leaf("C"), session=pg_session)
    store.save_definition(caller("B", child_id="C"), session=pg_session)
    store.save_definition(caller("A", child_id="B"), session=pg_session)
    store.save_definition(leaf("B", version=2), session=pg_session)

    assert [impact.model_dump() for impact in store.assert_deletable(pg_session, "C")] == [
        {"workflow_id": "A", "node_key": "call_child"}
    ]
    store.save_definition(leaf("A", version=2), session=pg_session)
    assert store.assert_deletable(pg_session, "C") == []


def test_missing_or_corrupt_snapshot_fails_closed(pg_session: Session, mirror_dir: object) -> None:
    """A broken historical chain cannot be mistaken for an empty impact set."""
    store.save_definition(leaf("C"), session=pg_session)
    store.save_definition(caller("B", child_id="C"), session=pg_session)
    store.save_definition(caller("A", child_id="B"), session=pg_session)
    store.save_definition(leaf("B", version=2), session=pg_session)
    snapshot = pg_session.exec(
        select(assets.WorkflowVersionAsset).where(
            assets.WorkflowVersionAsset.workflow_id == "B", assets.WorkflowVersionAsset.version == 1
        )
    ).one()
    snapshot.body_hash = "0" * 64
    pg_session.commit()

    with pytest.raises(ValueError):
        store.assert_deletable(pg_session, "C")


@pytest.mark.parametrize("corruption", ["missing", "wrong_id", "wrong_version", "unpinned"])
def test_abnormal_historical_snapshots_fail_closed(pg_session: Session, mirror_dir: object, corruption: str) -> None:
    """Missing, misidentified and unpinned historical facts cannot authorize deletion."""
    store.save_definition(leaf("C"), session=pg_session)
    store.save_definition(caller("B", child_id="C"), session=pg_session)
    store.save_definition(caller("A", child_id="B"), session=pg_session)
    store.save_definition(leaf("B"), session=pg_session)
    snapshot = pg_session.exec(
        select(assets.WorkflowVersionAsset).where(
            assets.WorkflowVersionAsset.workflow_id == "B", assets.WorkflowVersionAsset.version == 1
        )
    ).one()
    if corruption == "missing":
        pg_session.delete(snapshot)
    else:
        historical = caller("B", child_id="C")
        if corruption == "wrong_id":
            historical.workflow_id = "other"
        elif corruption == "wrong_version":
            historical.version = 99
        else:
            historical.nodes[0].config["version"] = None
        snapshot.body = store._render_dsl_body(historical)
        snapshot.body_hash = store._sha256(snapshot.body)
    pg_session.commit()
    with pytest.raises(ValueError):
        store.assert_deletable(pg_session, "C")
