"""Exact I/O facts use real read-only repeatable-read snapshots on an owned PostgreSQL."""

import hashlib
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from typing import Any

import pytest
import yaml
from sqlalchemy import text
from sqlmodel import Session, select

from app.models.workflow_definition import WorkflowDefinitionAsset, WorkflowVersionAsset
from app.services.workflow import version_contract as service
from tests.integration.workflow.p6_debug_pg_fixtures import DebugDatabase
from tests.integration.workflow import p6_debug_pg_fixtures as fixtures
from tests.unit.workflow.p4_fixtures import leaf

pytestmark = pytest.mark.integration
debug_database = fixtures.debug_database


def _body(*, published: bool = False) -> tuple[str, str]:
    raw = leaf("contract").model_dump(mode="json")
    raw["version"] = 1
    raw["status"] = "published" if published else "draft"
    raw["inputs"] = [
        {"key": "changed" if published else "query", "type": "str", "required": True},
        {"key": "optional", "type": "bool", "required": False, "default": False},
    ]
    raw["description"] = "private-body-not-projected"
    body = yaml.safe_dump(raw, allow_unicode=True, sort_keys=False)
    return body, hashlib.sha256(body.encode()).hexdigest()


def _seed(database: DebugDatabase) -> str:
    body, digest = _body()
    with Session(database.engine) as session:
        session.add(WorkflowVersionAsset(workflow_id="contract", version=1, body=body, body_hash=digest))
        session.commit()
    return digest


def test_real_read_only_projection_has_no_runtime_current_or_write_side_effects(debug_database: DebugDatabase) -> None:
    """A caller's pending changes survive, and independent facts remain committed/read-only."""
    database = debug_database
    assert database.schema is not None, "real PostgreSQL is mandatory for this acceptance"
    digest = _seed(database)
    before = database.digest()
    database.statements.clear()
    with Session(database.engine) as caller:
        stored = caller.exec(select(WorkflowVersionAsset)).one()
        stored.body = "caller-local-dirty-body"
        pending = WorkflowVersionAsset(workflow_id="pending", version=2, body="pending", body_hash="0" * 64)
        caller.add(pending)
        contract = service.read_version_contract(caller, "contract", 1)
        assert stored in caller.dirty and pending in caller.new and caller.in_transaction()
        data = contract.model_dump(mode="json")
        assert data["body_hash"] == digest and data["inputs"][0]["key"] == "query"
        assert "default" not in data["inputs"][0] and data["inputs"][1]["default"] is False
        assert "private-body-not-projected" not in str(data)
    assert database.digest() == before
    assert not any(verb in {"INSERT", "UPDATE", "DELETE"} for verb, _table in database.statements)
    assert database.transactions and set(database.transactions) == {("repeatable read", "on")}
    with Session(database.engine) as session:
        assert session.exec(select(WorkflowDefinitionAsset)).all() == []


def test_concurrent_row_change_cannot_mix_status_io_and_hash(
    debug_database: DebugDatabase, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Expiring the identity map forces a second physical read inside the same PG snapshot."""
    database = debug_database
    assert database.schema is not None
    original_hash = _seed(database)
    loaded, release = Event(), Event()
    actual_load = service._load_version_definition

    def pause(reader: Session, workflow_id: str, version: int) -> Any:
        definition = actual_load(reader, workflow_id, version)
        reader.expire_all()
        loaded.set()
        assert release.wait(10), "snapshot writer did not release reader"
        return definition

    def read() -> Any:
        with Session(database.engine) as caller:
            return service.read_version_contract(caller, "contract", 1)

    monkeypatch.setattr(service, "_load_version_definition", pause)
    with ThreadPoolExecutor(max_workers=1) as worker:
        future = worker.submit(read)
        try:
            assert loaded.wait(10), "snapshot reader did not reach first SELECT"
            body, changed_hash = _body(published=True)
            with Session(database.engine) as writer:
                row = writer.exec(select(WorkflowVersionAsset)).one()
                row.body, row.body_hash = body, changed_hash
                writer.commit()
        finally:
            release.set()
        contract = future.result(timeout=10)
    assert (contract.status, contract.inputs[0].key, contract.body_hash) == ("draft", "query", original_hash)
    monkeypatch.setattr(service, "_load_version_definition", actual_load)
    with Session(database.engine) as caller:
        changed = service.read_version_contract(caller, "contract", 1)
    assert (changed.status, changed.inputs[0].key, changed.body_hash) == ("published", "changed", changed_hash)
    assert set(database.transactions) == {("repeatable read", "on")}
    with database.engine.connect() as connection:
        assert connection.scalar(text("SELECT current_schema()")) == database.schema
