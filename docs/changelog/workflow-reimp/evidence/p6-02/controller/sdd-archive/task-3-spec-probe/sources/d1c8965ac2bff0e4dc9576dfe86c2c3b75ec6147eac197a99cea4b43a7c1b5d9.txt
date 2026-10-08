"""Retention configuration and maintenance-call guards."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlmodel import Session, create_engine

from app.core.config import Settings
from app.services.workflow.run_retention import delete_expired_debug_runs

pytestmark = pytest.mark.unit
NOW = datetime(2026, 9, 25, tzinfo=UTC)


def test_ttl_defaults_to_seven_days(monkeypatch: pytest.MonkeyPatch) -> None:
    """An omitted setting still supplies the approved seven-day retention interval."""
    monkeypatch.delenv("WORKFLOW_DEBUG_RUN_TTL", raising=False)
    assert timedelta(days=Settings().WORKFLOW_DEBUG_RUN_TTL) == timedelta(days=7)


def test_ttl_can_be_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    """Operators can choose a positive integer number of days."""
    monkeypatch.setenv("WORKFLOW_DEBUG_RUN_TTL", "14")
    assert timedelta(days=Settings().WORKFLOW_DEBUG_RUN_TTL) == timedelta(days=14)


@pytest.mark.parametrize("value", ["0", "-1", "1.5", "abc", "", "true"])
def test_invalid_ttl_rejected(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    """Invalid settings must fail loading instead of broadening the deletion window."""
    monkeypatch.setenv("WORKFLOW_DEBUG_RUN_TTL", value)
    with pytest.raises(ValueError, match="WORKFLOW_DEBUG_RUN_TTL"):
        Settings()


@pytest.mark.parametrize("ttl", [timedelta(0), timedelta(days=-1)])
def test_nonpositive_interval_rejected_before_database_access(ttl: timedelta) -> None:
    """The explicit callable also refuses unsafe intervals."""
    with Session() as session, pytest.raises(ValueError, match="ttl"):
        delete_expired_debug_runs(session, now=NOW, ttl=ttl)


def test_naive_now_rejected_before_database_access() -> None:
    """A timezone-ambiguous cutoff must never reach the database."""
    with Session() as session, pytest.raises(ValueError, match="timezone"):
        delete_expired_debug_runs(session, now=NOW.replace(tzinfo=None), ttl=timedelta(days=7))


def test_existing_transaction_rejected_without_committing_it() -> None:
    """Maintenance cannot commit or roll back a caller's unrelated transaction."""
    with Session() as session, session.begin():
        with pytest.raises(ValueError, match="fresh"):
            delete_expired_debug_runs(session, now=NOW, ttl=timedelta(days=7))
        assert session.in_transaction()


def test_unsupported_database_rejected() -> None:
    """No silent fallback to a backend without the required PostgreSQL table lock."""
    engine = create_engine("sqlite://")
    try:
        with Session(engine) as session, pytest.raises(ValueError, match="PostgreSQL"):
            delete_expired_debug_runs(session, now=NOW, ttl=timedelta(days=7))
        assert not session.in_transaction()
    finally:
        engine.dispose()
