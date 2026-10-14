"""Task6 exclusively owned PG schemas and sanitized, durable observations."""

import hashlib
import json
import os
import re
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from typing import Any
from uuid import uuid4

import pytest
from rich.console import Console
from sqlalchemy import event, inspect, text
from sqlalchemy.engine import Engine
from sqlmodel import SQLModel, create_engine

from tests.integration.workflow.p6_debug_pg_fixtures import public_digests, retained_identity

EVIDENCE = (
    Path(__file__).resolve().parents[3] / "docs/changelog/workflow-config-redesign/evidence/spec-02/final/pg-snippet"
)
WORKFLOW_TABLES = {
    "workflows",
    "workflow_nodes",
    "workflow_edges",
    "workflow_version",
    "workflow_reference",
    "workflow_runs",
    "workflow_node_runs",
}


def public_structure_digest(engine: Engine) -> dict[str, Any]:
    """Read canonical public catalog metadata; retain only counts and its digest."""
    queries = {
        "relations": "SELECT c.relname,c.relkind FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' ORDER BY 1,2",
        "columns": "SELECT c.relname,a.attnum,a.attname,format_type(a.atttypid,a.atttypmod),a.attnotnull,a.attidentity,a.attgenerated,pg_get_expr(d.adbin,d.adrelid) FROM pg_attribute a JOIN pg_class c ON c.oid=a.attrelid JOIN pg_namespace n ON n.oid=c.relnamespace LEFT JOIN pg_attrdef d ON d.adrelid=a.attrelid AND d.adnum=a.attnum WHERE n.nspname='public' AND a.attnum>0 AND NOT a.attisdropped ORDER BY 1,2",
        "constraints": "SELECT c.relname,k.conname,k.contype,pg_get_constraintdef(k.oid) FROM pg_constraint k JOIN pg_class c ON c.oid=k.conrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' ORDER BY 1,2",
        "indexes": "SELECT c.relname,i.relname,pg_get_indexdef(i.oid) FROM pg_index x JOIN pg_class c ON c.oid=x.indrelid JOIN pg_class i ON i.oid=x.indexrelid JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='public' ORDER BY 1,2",
    }
    with engine.connect() as connection:
        connection.execute(text("SET TRANSACTION READ ONLY"))
        structure = {key: [list(row) for row in connection.execute(text(sql)).all()] for key, sql in queries.items()}
    canonical = json.dumps(structure, sort_keys=True, separators=(",", ":"), default=str)
    return {
        "counts": {key: len(rows) for key, rows in structure.items()},
        "sha256": hashlib.sha256(canonical.encode()).hexdigest(),
    }


@dataclass
class SnippetDatabase:
    """One schema, with no parameter or row capture in persisted SQL observations."""

    engine: Engine
    schema: str
    statements: list[tuple[str, str]] = field(default_factory=list)
    phases: list[dict[str, Any]] = field(default_factory=list)
    _phase: ContextVar[Any] = field(default_factory=lambda: ContextVar("snippet_observation_phase", default=None))
    _request: ContextVar[Any] = field(default_factory=lambda: ContextVar("snippet_observation_request", default=None))
    _role: ContextVar[str] = field(default_factory=lambda: ContextVar("snippet_observation_role", default="unscoped"))

    @contextmanager
    def activity(self, role: str) -> Iterator[None]:
        """Keep observer digest and explicit contrast-writer SQL separate from service SQL."""
        token = self._role.set(role)
        try:
            yield
        finally:
            self._role.reset(token)

    @contextmanager
    def request(self, name: str, *, facts_required: bool, phase: Any = None) -> Iterator[None]:
        """One service operation must supply its own fresh connection/state observations."""
        phase = phase or self._phase.get()
        assert phase is not None, "request observation requires a measured phase"
        request = {"name": name, "facts_required": facts_required, "sql": [], "effective_transactions": []}
        with phase["lock"]:
            assert all(previous["name"] != name for previous in phase["requests"]), (
                "request names must be phase-unique"
            )
            phase["requests"].append(request)
        pt = self._phase.set(phase)
        rt = self._request.set(request)
        try:
            with self.activity("service_reader"):
                yield
        finally:
            self._request.reset(rt)
            self._phase.reset(pt)

    def observe_sql(self, conn: Any, _cursor: Any, sql: str, _params: Any, _ctx: Any, _many: bool) -> None:
        """Retain only verb/table, with phase/request/connection/role attribution."""
        verb = sql.lstrip().split(maxsplit=1)[0].upper()
        table = re.search(r'\b(?:FROM|INTO|UPDATE|TABLE)\s+"?([a-z_][a-z0-9_]*)', sql, re.I)
        table_name = table.group(1) if table else ""
        self.statements.append((verb, table_name))
        phase = self._phase.get()
        if phase is None:
            return
        connections = phase["connection_ids"]
        with phase["lock"]:
            if conn not in connections:
                connections[conn] = "connection-" + str(len(connections) + 1)
        request = self._request.get()
        role = self._role.get()
        record = {
            "phase": phase["label"],
            "request": request["name"] if request else None,
            "connection": connections[conn],
            "role": role,
            "verb": verb,
            "table": table_name,
        }
        if role == "service_reader" and request is not None:
            request["sql"].append(record)
        else:
            phase["auxiliary_sql"].append(record)

    def observe_effective(self, conn: Any, _cursor: Any, sql: str, _params: Any, _ctx: Any, _many: bool) -> None:
        """Sample every actual fact SELECT, even when SET READ ONLY was omitted or state is wrong."""
        phase, request = self._phase.get(), self._request.get()
        if phase is None or request is None or self._role.get() != "service_reader":
            return
        if sql.lstrip().split(maxsplit=1)[0].upper() not in {"SELECT", "SET"}:
            return
        sample = {
            "phase": phase["label"],
            "request": request["name"],
            "connection": phase["connection_ids"][conn],
            "sql_index": len(request["sql"]) - 1,
            "role": "transaction_probe",
            "probe_verbs": [],
        }
        try:
            with conn.connection.driver_connection.cursor() as cursor:
                sample["probe_verbs"].append("SHOW")
                cursor.execute("SHOW transaction_isolation")
                sample["isolation"] = cursor.fetchone()[0]
                sample["probe_verbs"].append("SHOW")
                cursor.execute("SHOW transaction_read_only")
                sample["readonly"] = cursor.fetchone()[0]
        finally:
            # A failed probe remains a sample with missing state and therefore fails closed.
            request["effective_transactions"].append(sample)

    @contextmanager
    def readonly_phase(self, label: str, *, contrast_writer: bool = False) -> Iterator[dict[str, Any]]:
        """Fresh per-request evidence, with own digest reads excluded from reader proof."""
        assert self._phase.get() is None, "observation phases cannot nest"
        phase = {
            "label": label,
            "schema": self.schema,
            "requests": [],
            "auxiliary_sql": [],
            "connection_ids": {},
            "lock": Lock(),
            "before": self.digest(),
            "contrast_writer": contrast_writer,
        }
        token = self._phase.set(phase)
        try:
            yield phase
        finally:
            try:
                phase["after"] = self.digest()
            finally:
                self._phase.reset(token)
            failures = []
            if not contrast_writer and phase["after"] != phase["before"]:
                failures.append("owned table count/content changed")
            if not phase["requests"]:
                failures.append("no measured requests")
            for request in phase["requests"]:
                sql, samples = request["sql"], request["effective_transactions"]
                selects = {(r["connection"], i) for i, r in enumerate(sql) if r["verb"] == "SELECT"}
                sampled = {(r["connection"], r["sql_index"]) for r in samples}
                if request["facts_required"]:
                    if not selects or not selects <= sampled:
                        failures.append(request["name"] + ": missing fresh facts-reader observation")
                    if any((r.get("isolation"), r.get("readonly")) != ("repeatable read", "on") for r in samples):
                        failures.append(request["name"] + ": wrong effective transaction state")
                elif sql or samples:
                    failures.append(request["name"] + ": expected no facts-reader transaction")
                if any(r["verb"] not in {"SELECT", "SET", "SHOW"} for r in sql):
                    failures.append(request["name"] + ": non-readonly service SQL")
            if any(
                r["role"] not in ({"observer_digest", "contrast_writer"} if contrast_writer else {"observer_digest"})
                for r in phase["auxiliary_sql"]
            ):
                failures.append("unattributed SQL inside measured phase")
            del phase["connection_ids"]
            del phase["lock"]
            phase["status"] = "FAIL" if failures else "PASS"
            phase["failures"] = failures
            self.phases.append(phase)
            EVIDENCE.mkdir(parents=True, exist_ok=True)
            (EVIDENCE / f"pg-{label}-{self.schema}.json").write_text(json.dumps(phase, indent=2) + "\n")
            Console().print(
                {
                    "readonly_phase": label,
                    "status": phase["status"],
                    "requests": len(phase["requests"]),
                    "failures": failures,
                }
            )
            assert not failures, "; ".join(failures)

    def digest(self) -> dict[str, dict[str, Any]]:
        """Compare content/count of all owned tables, including referenced assets."""
        result = {}
        with self.activity("observer_digest"), self.engine.connect() as connection:
            connection.execute(text("SET TRANSACTION READ ONLY"))
            names = inspect(connection).get_table_names(schema=self.schema)
            assert WORKFLOW_TABLES <= set(names)
            for name in sorted(names):
                assert re.fullmatch(r"[a-z_][a-z0-9_]*", name)
                rows = connection.execute(text(f'SELECT * FROM "{name}"')).all()  # noqa: S608 — validated owned identifier
                encoded = sorted(json.dumps(list(row), sort_keys=True, default=str) for row in rows)
                result[name] = {"count": len(rows), "sha256": hashlib.sha256(json.dumps(encoded).encode()).hexdigest()}
        return result


@pytest.fixture()
def snippet_database() -> Iterator[SnippetDatabase]:
    """Verify retained identity/public content before creating only a fresh owned schema."""
    assert os.environ.get("P6_ALLOW_PG") == "1", "dedicated PG guard is mandatory"
    url = retained_identity()
    owner = create_engine(url, hide_parameters=True)
    schema = "p6_snippet_" + uuid4().hex
    engine = None
    created = False
    before = public_digests(owner)
    structure_before = public_structure_digest(owner)
    try:
        with owner.begin() as connection:
            connection.execute(text(f'CREATE SCHEMA "{schema}"'))  # noqa: S608 — owned UUID
        created = True
        engine = create_engine(
            url, hide_parameters=True, connect_args={"options": f"-csearch_path={schema},pg_catalog"}
        )
        SQLModel.metadata.create_all(engine)
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT current_schema()")) == schema
            assert "public" not in connection.scalar(text("SHOW search_path"))
            assert connection.scalar(text("SELECT to_regclass('alembic_version')")) is None
            foreign = (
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
            assert set(foreign) <= {schema}
        database = SnippetDatabase(engine, schema)

        event.listen(engine, "before_cursor_execute", database.observe_sql)
        event.listen(engine, "after_cursor_execute", database.observe_effective)
        yield database
    finally:
        if engine is not None:
            engine.dispose()
        after = public_digests(owner)
        structure_after = public_structure_digest(owner)
        try:
            assert after == before, "retained public content changed"
            assert structure_after == structure_before, "retained public structure changed"
        finally:
            if created:
                assert re.fullmatch(r"p6_snippet_[a-f0-9]{32}", schema)
                with owner.begin() as connection:
                    connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))  # noqa: S608 — this fixture owns schema
            final = public_digests(owner)
            structure_final = public_structure_digest(owner)
            EVIDENCE.mkdir(parents=True, exist_ok=True)
            (EVIDENCE / f"public-{schema}.json").write_text(
                json.dumps(
                    {
                        "schema": schema,
                        "before": before,
                        "before_owned_drop": after,
                        "after_owned_drop": final,
                        "structure_before": structure_before,
                        "structure_before_owned_drop": structure_after,
                        "structure_after_owned_drop": structure_final,
                        "only_owned_schema_dropped": created,
                    },
                    indent=2,
                )
                + "\n"
            )
            owner.dispose()
            assert final == before
            assert structure_final == structure_before
