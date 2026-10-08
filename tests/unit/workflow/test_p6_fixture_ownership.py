"""Setup failures release only resources acquired by debug test fixtures."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import create_engine as sqlmodel_create_engine

from tests.integration.workflow import p6_debug_pg_fixtures as pg_fixtures
from tests.unit.workflow import test_api_node_debug as api_tests
from tests.unit.workflow import test_node_debug_preparation as preparation_tests

pytestmark = pytest.mark.unit


def test_preparation_fixture_disposes_when_create_all_fails(monkeypatch: pytest.MonkeyPatch) -> None:
    """Preparation owns its SQLite engine before table creation."""
    engine = sqlmodel_create_engine("sqlite://", poolclass=StaticPool)
    disposed: list[bool] = []
    original_dispose = engine.dispose
    monkeypatch.setattr(engine, "dispose", lambda: (disposed.append(True), original_dispose()))
    monkeypatch.setattr(preparation_tests, "create_engine", lambda *_a, **_k: engine)
    monkeypatch.setattr(preparation_tests.SQLModel.metadata, "create_all", lambda _engine: (_ for _ in ()).throw(RuntimeError("setup")))
    with pytest.raises(RuntimeError, match="setup"):
        next(preparation_tests.db.__wrapped__())
    assert disposed == [True]


@pytest.mark.parametrize("stage", ["create_all", "seed", "router"])
def test_api_fixture_disposes_on_setup_failure(monkeypatch: pytest.MonkeyPatch, stage: str) -> None:
    """The API fixture owns its engine through every setup stage."""
    engine = sqlmodel_create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    disposed: list[bool] = []
    original_dispose = engine.dispose
    monkeypatch.setattr(engine, "dispose", lambda: (disposed.append(True), original_dispose()))
    monkeypatch.setattr(api_tests, "create_engine", lambda *_a, **_k: engine)
    if stage == "create_all":
        monkeypatch.setattr(api_tests.SQLModel.metadata, "create_all", lambda _engine: (_ for _ in ()).throw(RuntimeError("setup")))
    elif stage == "seed":
        monkeypatch.setattr(api_tests, "seed", lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("setup")))
    else:
        monkeypatch.setattr(api_tests.FastAPI, "include_router", lambda *_a, **_k: (_ for _ in ()).throw(RuntimeError("setup")))
    with pytest.raises(RuntimeError, match="setup"):
        next(api_tests.client.__wrapped__(monkeypatch))
    assert disposed == [True]


class FakeOwner:
    """Record only schema ownership and disposal without a live database."""

    def __init__(self, *, create_fails: bool = False) -> None:
        """Choose whether the transaction's CREATE statement fails."""
        self.create_fails = create_fails
        self.sql: list[str] = []
        self.disposed = False

    @contextmanager
    def begin(self) -> Iterator["FakeOwner"]:
        yield self

    def execute(self, statement: Any) -> None:
        sql = str(statement)
        self.sql.append(sql)
        if self.create_fails and sql.startswith("CREATE SCHEMA"):
            raise RuntimeError("create failed")

    def dispose(self) -> None:
        self.disposed = True

    def scalar(self, _statement: Any, _parameters: Any) -> int:
        return 1


@pytest.mark.parametrize("stage", ["fingerprint", "create", "second_engine", "own_create_all"])
def test_pg_fixture_setup_owns_only_confirmed_schema(monkeypatch: pytest.MonkeyPatch, stage: str) -> None:
    """Only a committed own schema is dropped after setup errors."""
    owner = FakeOwner(create_fails=stage == "create")
    owned_engine = FakeOwner()
    monkeypatch.setenv("P6_DEBUG_SQLITE", "0")
    monkeypatch.setattr(pg_fixtures, "retained_identity", lambda: "private-url-not-used")
    calls = 0

    def engine_factory(*_args: Any, **_kwargs: Any) -> FakeOwner:
        nonlocal calls
        calls += 1
        if calls == 2:
            if stage == "second_engine":
                raise RuntimeError("second engine failed")
            return owned_engine
        return owner

    monkeypatch.setattr(pg_fixtures, "create_engine", engine_factory)
    monkeypatch.setattr(pg_fixtures, "public_digests", lambda _engine: (_ for _ in ()).throw(RuntimeError("fingerprint failed")) if stage == "fingerprint" else {})
    monkeypatch.setattr(pg_fixtures, "public_structure", lambda _engine: {})
    if stage == "own_create_all":
        monkeypatch.setattr(pg_fixtures.SQLModel.metadata, "create_all", lambda _engine: (_ for _ in ()).throw(RuntimeError("create_all failed")))
    with pytest.raises(RuntimeError):
        next(pg_fixtures.debug_database.__wrapped__())
    assert owner.disposed
    assert owned_engine.disposed is (stage == "own_create_all")
    assert sum(sql.startswith("DROP SCHEMA") for sql in owner.sql) == (1 if stage in {"second_engine", "own_create_all"} else 0)
