"""Task-owned isolated schemas; never depends on the destructive pg_engine fixture."""

import hashlib
import json
import os
import re
import subprocess
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import event, inspect, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, create_engine


@dataclass
class DebugDatabase:
    """Own one engine and sanitized observations, with no SQL parameter capture."""

    engine: Engine
    schema: str | None
    statements: list[tuple[str, str]] = field(default_factory=list)
    transactions: list[tuple[str, str]] = field(default_factory=list)
    checked_out: int = 0

    def digest(self) -> dict[str, str]:
        """Hash all rows without retaining any row data in evidence."""
        result = {}
        with self.engine.connect() as connection:
            for name in sorted(inspect(connection).get_table_names()):
                assert re.fullmatch(r"[a-z_][a-z0-9_]*", name)
                rows = connection.execute(text(f'SELECT * FROM "{name}"')).all()  # noqa: S608 — regex-validated catalog identifier
                encoded = sorted(json.dumps(list(row), sort_keys=True, default=str) for row in rows)
                result[name] = hashlib.sha256(json.dumps(encoded).encode()).hexdigest()
        return result


def retained_identity() -> Any:
    """Read-only exact endpoint/container/live revision gate before schema creation."""
    assert os.environ.get("P6_ALLOW_PG") == "1"
    raw = os.environ.get("WORKFLOW_TEST_DATABASE_URL")
    assert raw, "private test environment missing"
    url = make_url(raw)
    assert (url.get_backend_name(), url.host, url.port, url.database, url.username) == (
        "postgresql",
        "127.0.0.1",
        15449,
        "workflow_fix01_test",
        "workflow_test",
    )
    container = os.environ.get("WORKFLOW_TEST_CONTAINER_NAME")
    identity = os.environ.get("WORKFLOW_TEST_CONTAINER_ID")
    suite = os.environ.get("WORKFLOW_TEST_SPEC", "02")
    assert suite in {"02", "03", "04"}
    assert container and re.fullmatch(rf"pml-spec{suite}-final-pg-[a-f0-9]{{8}}", container)
    assert identity and re.fullmatch(r"[a-f0-9]{64}", identity)
    info = json.loads(subprocess.check_output(["docker", "inspect", container]))[0]  # noqa: S603,S607 — validated read-only argv
    assert info["Id"] == identity and info["Name"] == "/" + container and info["State"]["Running"]
    assert info["Config"]["Labels"]["codex.task"] == "workflow-config-redesign-spec" + suite
    assert info["Config"]["Labels"]["codex.purpose"] == "final-verification"
    assert info["NetworkSettings"]["Ports"]["5432/tcp"] == [{"HostIp": "127.0.0.1", "HostPort": "15449"}]
    engine = create_engine(url, hide_parameters=True)
    try:
        with engine.connect() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            assert connection.execute(text("SELECT current_database(), current_user")).one() == (
                "workflow_fix01_test",
                "workflow_test",
            )
            assert connection.scalar(text("SELECT version_num FROM public.alembic_version")) == "w9e5c1a7f3d4"
    finally:
        engine.dispose()
    return url


def public_digests(engine: Engine) -> dict[str, str]:
    """Read-only aggregate fingerprints of every retained public table, no values logged."""
    result = {}
    with engine.connect() as connection:
        connection.execute(text("SET TRANSACTION READ ONLY"))
        for name in inspect(connection).get_table_names(schema="public"):
            assert re.fullmatch(r"[a-z_][a-z0-9_]*", name)
            result[name] = connection.scalar(
                text(
                    f"SELECT md5(COALESCE(string_agg(h,'' ORDER BY h),'')) "  # noqa: S608 — regex-validated catalog identifier
                    f'FROM (SELECT md5(to_jsonb(t)::text) h FROM public."{name}" t) q'
                )
            )
    return result


@pytest.fixture()
def debug_database() -> Iterator[DebugDatabase]:
    """SQLite is an explicitly labelled offline harness, never live-PG evidence."""
    schema = None
    owner = None
    before = None
    engine = None
    schema_created = False
    if os.environ.get("P6_DEBUG_SQLITE") == "1":
        engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    else:
        url = retained_identity()
        owner = create_engine(url, hide_parameters=True)
    try:
        if owner is not None:
            before = {**public_digests(owner), **public_structure(owner)}
            schema = "p602_debug_" + uuid4().hex
            with owner.begin() as connection:
                connection.execute(text(f'CREATE SCHEMA "{schema}"'))
            schema_created = True
            engine = create_engine(
                url, hide_parameters=True, connect_args={"options": f"-csearch_path={schema},pg_catalog"}
            )
        assert engine is not None
        database = DebugDatabase(engine, schema)
        SQLModel.metadata.create_all(engine)
        if schema:
            with engine.connect() as connection:
                assert connection.scalar(text("SELECT current_schema()")) == schema
                assert "public" not in connection.scalar(text("SHOW search_path"))
                assert connection.scalar(text("SELECT to_regclass('alembic_version')")) is None
                foreign_schemas = (
                    connection.execute(
                        text(
                            "SELECT DISTINCT n.nspname FROM pg_constraint c JOIN pg_class t ON t.oid=c.conrelid "
                            "JOIN pg_namespace s ON s.oid=t.relnamespace JOIN pg_class r ON r.oid=c.confrelid "
                            "JOIN pg_namespace n ON n.oid=r.relnamespace WHERE s.nspname=:schema AND c.contype='f'"
                        ),
                        {"schema": schema},
                    )
                    .scalars()
                    .all()
                )
                assert set(foreign_schemas) <= {schema}

        def checkout(*_args: Any) -> None:
            database.checked_out += 1

        def checkin(*_args: Any) -> None:
            database.checked_out -= 1

        def statement(_connection: Any, _cursor: Any, sql: str, _params: Any, _context: Any, _many: bool) -> None:
            verb = sql.lstrip().split(maxsplit=1)[0].upper()
            match = re.search(r'\b(?:FROM|INTO|UPDATE|TABLE)\s+"?([a-z_][a-z0-9_]*)', sql, re.I)
            database.statements.append((verb, match.group(1) if match else ""))

        def after_statement(connection: Any, _cursor: Any, sql: str, _params: Any, _context: Any, _many: bool) -> None:
            if schema and sql in {"SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY", "SET TRANSACTION READ ONLY"}:
                raw = connection.connection.driver_connection
                with raw.cursor() as cursor:
                    cursor.execute("SHOW transaction_isolation")
                    isolation = cursor.fetchone()[0]
                    cursor.execute("SHOW transaction_read_only")
                    database.transactions.append((isolation, cursor.fetchone()[0]))

        # after_cursor_execute observes SET effects without changing transaction ordering.
        event.listen(engine, "checkout", checkout)
        event.listen(engine, "checkin", checkin)
        event.listen(engine, "before_cursor_execute", statement)
        event.listen(engine, "after_cursor_execute", after_statement)
        yield database
        assert database.checked_out == 0
    finally:
        try:
            if engine is not None:
                engine.dispose()
        finally:
            if owner is not None:
                try:
                    if schema_created:
                        assert schema and re.fullmatch(r"p602_debug_[a-f0-9]{32}", schema)
                        try:
                            public_before_drop = {**public_digests(owner), **public_structure(owner)}
                        finally:
                            with owner.begin() as connection:
                                assert (
                                    connection.scalar(
                                        text("SELECT count(*) FROM pg_namespace WHERE nspname=:schema"),
                                        {"schema": schema},
                                    )
                                    == 1
                                )
                                connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
                        assert public_before_drop == before, "retained public fingerprint changed"
                        assert {**public_digests(owner), **public_structure(owner)} == before
                finally:
                    owner.dispose()


def public_structure(engine: Engine) -> dict[str, str]:
    """Fingerprint retained logical DDL and sequence state as well as row contents."""
    queries = {
        "relations": "SELECT c.relname,c.relkind,c.relpersistence FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' ORDER BY 1",
        "columns": "SELECT c.relname,a.attname,a.atttypid,a.atttypmod,a.attnotnull,a.attidentity,a.attgenerated,pg_get_expr(d.adbin,d.adrelid) FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid JOIN pg_namespace n ON n.oid=c.relnamespace LEFT JOIN pg_attrdef d ON d.adrelid=c.oid AND d.adnum=a.attnum WHERE n.nspname='public' AND a.attnum>0 AND NOT a.attisdropped ORDER BY 1,2",
        "constraints": "SELECT c.relname,k.conname,pg_get_constraintdef(k.oid) FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' ORDER BY 1,2",
        "indexes": "SELECT tablename,indexname,indexdef FROM pg_indexes WHERE schemaname='public' ORDER BY 1,2",
        "types": "SELECT t.typname,t.typtype,t.typbasetype,t.typdefault FROM pg_type t JOIN pg_namespace n ON n.oid=t.typnamespace WHERE n.nspname='public' ORDER BY 1",
        "enums": "SELECT t.typname,e.enumlabel,e.enumsortorder FROM pg_enum e JOIN pg_type t ON t.oid=e.enumtypid JOIN pg_namespace n ON n.oid=t.typnamespace WHERE n.nspname='public' ORDER BY 1,3",
    }
    result = {}
    with engine.connect() as connection:
        connection.execute(text("SET TRANSACTION READ ONLY"))
        for key, query in queries.items():
            rows = [list(row) for row in connection.execute(text(query)).all()]
            result[key] = hashlib.sha256(json.dumps(rows, default=str).encode()).hexdigest()
        names = (
            connection.execute(text("SELECT sequencename FROM pg_sequences WHERE schemaname='public' ORDER BY 1"))
            .scalars()
            .all()
        )
        for name in names:
            assert re.fullmatch(r"[a-z_][a-z0-9_]*", name)
            row = list(connection.execute(text(f'SELECT last_value,is_called FROM public."{name}"')).one())  # noqa: S608 — regex-validated catalog identifier
            result["sequence:" + name] = hashlib.sha256(json.dumps(row).encode()).hexdigest()
    return result
