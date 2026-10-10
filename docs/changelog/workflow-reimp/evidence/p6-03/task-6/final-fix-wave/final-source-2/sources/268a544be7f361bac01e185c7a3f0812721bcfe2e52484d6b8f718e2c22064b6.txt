"""Live PG committed-view, caller ownership, zero-write and pin counterexamples."""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from contextlib import contextmanager
from collections.abc import Iterator
from typing import Any

import pytest
from fastapi import HTTPException
from sqlalchemy import event, text
from sqlalchemy.exc import OperationalError
from sqlmodel import Session, select

from app.models.provider import ModelConfig, Provider
from app.models.workflow_definition import WorkflowVersionAsset
from app.schemas.workflow_snippet import SnippetExportRequest, SnippetPrepareRequest
from app.services.workflow import snippet as service
from app.workflow.snippet_models import SnippetLimits, _snippet_wire
from tests.integration.workflow.p6_snippet_pg_fixtures import EVIDENCE, SnippetDatabase, snippet_database as snippet_database
from tests.unit.workflow.snippet_fixtures import ordinary_definition
from tests.unit.workflow.test_snippet_service import child_draft

pytestmark = pytest.mark.integration


@pytest.mark.parametrize("fault", ["wrong-isolation", "missing-readonly"])
def test_observer_rejects_bad_prepare_after_good_export(snippet_database: SnippetDatabase, monkeypatch: pytest.MonkeyPatch, fault: str) -> None:  # noqa: F811
    """A prior correct export must not certify a later READ COMMITTED/on or RR/off reader."""
    with Session(snippet_database.engine) as caller:
        source = child_draft(caller)
        document = export(caller, source).snippet

        @contextmanager
        def faulty_reader(_caller: Session) -> Iterator[Session]:
            isolation = "READ COMMITTED" if fault == "wrong-isolation" else "REPEATABLE READ"
            with snippet_database.engine.connect().execution_options(isolation_level=isolation) as connection:
                with connection.begin():
                    if fault != "missing-readonly":
                        connection.execute(text("SET TRANSACTION READ ONLY"))
                    with Session(connection, autoflush=False, join_transaction_mode="rollback_only") as reader:
                        try:
                            yield reader
                        finally:
                            reader.rollback()

        with pytest.raises(AssertionError, match="wrong effective transaction state"):
            with snippet_database.readonly_phase("observer-counterexample-" + fault):
                with snippet_database.request("bad-prepare", facts_required=True), monkeypatch.context() as patch:
                    patch.setattr(service, "_snippet_fact_reader", faulty_reader)
                    assert prepare(caller, ordinary_definition(), document).ready_to_apply
        failed = snippet_database.phases[-1]
        states = {(r["isolation"], r["readonly"]) for r in failed["requests"][0]["effective_transactions"]}
        assert states == {("read committed", "on")} if fault == "wrong-isolation" else states == {("repeatable read", "off")}
        assert failed["status"] == "FAIL"


def export(session: Session, draft: dict[str, Any]) -> Any:
    """Actual public host service over isolated committed PG facts."""
    return service.export_workflow_snippet(session, SnippetExportRequest(definition=draft, node_keys=["copy"]),
                                          limits=SnippetLimits(), max_nesting_depth=3)


def prepare(session: Session, draft: dict[str, Any], snippet: Any, bindings: list[Any] | None = None) -> Any:
    """Independently revalidate import without trusting a prior export result."""
    return service.prepare_workflow_snippet(session, SnippetPrepareRequest(
        definition=draft, snippet=_snippet_wire(snippet), bindings=bindings or []),
        limits=SnippetLimits(), max_nesting_depth=3)


def test_pg_caller_pending_new_dirty_and_transaction_preserved(snippet_database: SnippetDatabase) -> None:  # noqa: F811
    """A flush, rollback, caller-local fact read or disabled READ ONLY makes this fail."""
    with Session(snippet_database.engine) as caller:
        provider = Provider(name="offline", type="OPENAI")
        caller.add(provider)
        caller.flush()
        caller.add(ModelConfig(provider_id=provider.id, name="chat", model_id="fake"))
        caller.commit()
        caller.refresh(provider)
        provider.enabled = False
        pending = Provider(name="pending", type="OPENAI")
        caller.add(pending)
        transaction = caller.get_transaction()
        draft = ordinary_definition()
        draft["nodes"][1].update(type="llm", config={"provider_ref": "offline/chat"},
                                  inputs={"user_prompt": "offline"}, outputs=[])
        with snippet_database.readonly_phase("caller-pending"):
            with snippet_database.request("export", facts_required=True):
                result = export(caller, draft)
            with snippet_database.request("prepare", facts_required=True):
                assert prepare(caller, draft, result.snippet).ready_to_apply
            assert caller.get_transaction() is transaction and transaction is not None and transaction.is_active
            assert pending in caller.new and provider in caller.dirty and pending.id is None and not provider.enabled


def test_pg_repeatable_snapshot_and_next_request_visibility(snippet_database: SnippetDatabase) -> None:  # noqa: F811
    """Second connection commits after first read; current snapshot must retain old max pin."""
    with Session(snippet_database.engine) as caller:
        draft = child_draft(caller, child_version=2)
        original = deepcopy(draft)
        initial_digest = snippet_database.digest()
        snippet_database.statements.clear()
        fired = False

        def commit_after_first_read(_conn: Any, _cursor: Any, sql: str, *_args: Any) -> None:
            nonlocal fired
            if fired or not sql.startswith("SELECT workflows.workflow_id"):
                return
            fired = True
            with snippet_database.activity("contrast_writer"), Session(snippet_database.engine) as writer:
                old = writer.exec(select(WorkflowVersionAsset)).one()
                body = old.body.replace("version: 2", "version: 3")
                import_hash = hashlib.sha256(body.encode()).hexdigest()
                writer.add(WorkflowVersionAsset(workflow_id="child", version=3, body=body, body_hash=import_hash))
                writer.commit()

        event.listen(snippet_database.engine, "after_cursor_execute", commit_after_first_read)
        try:
            with snippet_database.readonly_phase("snapshot-first", contrast_writer=True):
                with snippet_database.request("export", facts_required=True):
                    first = export(caller, draft)
        finally:
            event.remove(snippet_database.engine, "after_cursor_execute", commit_after_first_read)
        assert fired and first.snippet.nodes[0].config["version"] == 2
        mixed_sql = list(snippet_database.statements)
        before = snippet_database.digest()
        assert before["workflow_version"]["count"] == initial_digest["workflow_version"]["count"] + 1
        (EVIDENCE / f"snapshot-contrast-{snippet_database.schema}.json").write_text(json.dumps({
            "phase": "explicit_second_connection_commit", "schema": snippet_database.schema,
            "before": initial_digest, "after": before, "sql_verb_table": mixed_sql,
            "first_request_snapshot_pin": first.snippet.nodes[0].config["version"], "later_committed_pin": 3,
            "separate_from_later_zero_write_phase": True}, indent=2) + "\n")
        with snippet_database.readonly_phase("snapshot-next-pin"):
            with snippet_database.request("next-export", facts_required=True):
                assert export(caller, draft).snippet.nodes[0].config["version"] == 3
            with snippet_database.request("old-pin-prepare", facts_required=True):
                prepared = prepare(caller, ordinary_definition(), first.snippet)
            assert prepared.ready_to_apply and prepared.prepared.nodes[0].config["version"] == 2
            assert draft == original


@pytest.mark.parametrize("case", ["success", "missing", "reject", "exception", "concurrent"])
def test_pg_zero_write_across_outcomes(snippet_database: SnippetDatabase, monkeypatch: pytest.MonkeyPatch, case: str) -> None:  # noqa: F811
    """Every snippet outcome leaves all seven tables and involved asset contents unchanged."""
    with Session(snippet_database.engine) as caller:
        draft = child_draft(caller)
        copied = export(caller, draft).snippet
        target = ordinary_definition()
        with snippet_database.readonly_phase(case) as phase:
            if case == "success":
                with snippet_database.request("prepare", facts_required=True):
                    assert prepare(caller, target, copied).ready_to_apply
            elif case == "missing":
                with snippet_database.request("ordinary-export-no-facts", facts_required=False):
                    external = export(caller, ordinary_definition()).snippet
                with snippet_database.request("missing-binding-prepare-no-facts", facts_required=False):
                    result = prepare(caller, target, external)
                assert not result.ready_to_apply and result.prepared is None
            elif case == "reject":
                copied.nodes[0].config["version"] = 999
                with snippet_database.request("prepare", facts_required=True), pytest.raises(HTTPException) as caught:
                    prepare(caller, target, copied)
                assert caught.value.status_code == 422
            elif case == "exception":
                def unavailable(*_args: Any, **_kwargs: Any) -> Any:
                    raise OperationalError("SELECT", {}, Exception("sanitized test failure"))
                with snippet_database.request("prepare-connect-refused-no-start", facts_required=False), monkeypatch.context() as patch:
                    patch.setattr(snippet_database.engine, "connect", unavailable)
                    with pytest.raises(HTTPException) as caught:
                        prepare(caller, target, copied)
                    assert caught.value.status_code == 503
            else:
                def worker(index: int) -> Any:
                    with Session(snippet_database.engine) as own:
                        with snippet_database.request(f"export-{index}", facts_required=True, phase=phase):
                            exported = export(own, draft)
                        with snippet_database.request(f"prepare-{index}", facts_required=True, phase=phase):
                            return prepare(own, target, exported.snippet)
                with ThreadPoolExecutor(max_workers=4) as pool:
                    results = list(pool.map(worker, range(8)))
                assert all(result.ready_to_apply for result in results)



def test_pg_deleted_pin_rejected_and_formal_save_revalidates(snippet_database: SnippetDatabase) -> None:  # noqa: F811
    """A former successful export cannot authorize a deleted immutable fact."""
    with Session(snippet_database.engine) as caller:
        draft = child_draft(caller, pin=2)
        document = export(caller, draft).snippet
        row = caller.exec(select(WorkflowVersionAsset)).one()
        caller.delete(row)
        caller.commit()
        with snippet_database.readonly_phase("deleted-pin"):
            with snippet_database.request("prepare", facts_required=True), pytest.raises(HTTPException) as caught:
                prepare(caller, ordinary_definition(), document)
            assert caught.value.status_code == 422
            assert any(issue["code"] == "SUBWORKFLOW_NOT_FOUND" for issue in caught.value.detail)
