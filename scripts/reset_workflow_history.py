"""Explicit workflow history rebuild; stop all workflow writers/executors before apply.

Default: dry-run. An additional apply destroys history accumulated since the last
reset. A standalone process cannot invalidate other processes' registry caches:
restart those processes after apply, before resuming workflow traffic.
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from dotenv import dotenv_values
from pydantic import BaseModel, Field, ValidationError
from rich.console import Console
from sqlalchemy import delete, func, text, update
from sqlalchemy.engine import URL
from sqlmodel import Session, col, create_engine, select

# Support the documented direct-file entrypoint in this non-packaged repository.
if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.models.agent_assets import AgentApp  # noqa: E402
from app.models.workflow_definition import (  # noqa: E402
    WorkflowDefinitionAsset,
    WorkflowEdgeAsset,
    WorkflowNodeAsset,
    WorkflowVersionAsset,
)
from app.models.workflow_run import WorkflowNodeRunAsset, WorkflowRun  # noqa: E402
from app.workflow import store  # noqa: E402
from app.workflow.dsl import WorkflowDefinition  # noqa: E402
from app.workflow.nodes.subworkflow_node import SubWorkflowNodeConfig  # noqa: E402
from app.workflow.validation import ValidationContext, validate_definition  # noqa: E402

_TABLES = (
    WorkflowDefinitionAsset,
    WorkflowNodeAsset,
    WorkflowEdgeAsset,
    WorkflowNodeRunAsset,
    WorkflowRun,
    WorkflowVersionAsset,
)
_LOCK_SQL = (
    "LOCK TABLE workflows, workflow_nodes, workflow_edges, workflow_node_runs, "
    "workflow_runs, workflow_version IN ACCESS EXCLUSIVE MODE"
)


class ResetIssue(BaseModel):
    """Safe location-only diagnostics; never include stored field values."""

    workflow_id: str
    field: str
    code: str


class Preflight(BaseModel):
    """Reconstructed truth and the maintenance impact, all from the selected database."""

    definitions: dict[str, WorkflowDefinition] = Field(default_factory=dict)
    counts: dict[str, int] = Field(default_factory=dict)
    issues: list[ResetIssue] = Field(default_factory=list)
    publications: list[dict[str, Any]] = Field(default_factory=list)


class ResetBlocked(ValueError):
    """Retain safe preflight locations when apply refuses a malformed current definition."""

    def __init__(self, report: Preflight) -> None:
        """Carry the report without rendering any business data into the exception."""
        super().__init__("workflow history reset preflight blocked")
        self.report = report


def _database_url(environment: str) -> URL:
    """Resolve the selected dotenv first, with explicit process variables taking precedence.

    Deliberately avoid host config/database imports: they construct ambient
    development settings at import time. No implicit credentials or host fallback.
    """
    root = Path(__file__).resolve().parents[1]
    values: dict[str, str | None] = {}
    for name in (f".env.{environment}.local", f".env.{environment}", ".env.local", ".env"):
        path = root / name
        if path.is_file():
            values.update(dotenv_values(path, interpolate=False))
            break
    values.update(os.environ)
    names = ("POSTGRES_HOST", "POSTGRES_PORT", "POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD")
    if any(not values.get(name) for name in names):
        raise ValueError("database configuration incomplete")
    return URL.create(
        "postgresql+psycopg2",
        host=values["POSTGRES_HOST"],
        port=int(str(values["POSTGRES_PORT"])),
        database=values["POSTGRES_DB"],
        username=values["POSTGRES_USER"],
        password=values["POSTGRES_PASSWORD"],
    )


def _preflight(session: Session) -> Preflight:
    """Rebuild every current definition, checking shape, references and historical pins."""
    session.expire_all()
    report = Preflight(
        counts={
            str(model.__tablename__): session.exec(select(func.count()).select_from(model)).one() for model in _TABLES
        }
    )
    assets = session.exec(select(WorkflowDefinitionAsset).order_by(WorkflowDefinitionAsset.workflow_id)).all()
    for asset in assets:
        key = asset.workflow_id
        try:
            store._validate_workflow_id(key)
            # The normal loader intentionally defaults falsey JSON. Maintenance
            # must not silently normalize a malformed stored row during a reset.
            for row, prefix, fields in [
                (
                    asset,
                    "",
                    {
                        "inputs": list,
                        "outputs": list,
                        "features": dict,
                        "config": dict,
                        "secrets": dict,
                        "state": dict,
                        "ui_layout": dict,
                    },
                ),
                *(
                    (node, f"nodes/{index}/", {"inputs": dict, "config": dict, "outputs": list})
                    for index, node in enumerate(asset.nodes)
                ),
            ]:
                for field, expected in fields.items():
                    if not isinstance(getattr(row, field), expected):
                        report.issues.append(ResetIssue(workflow_id=key, field=prefix + field, code="MALFORMED_ROW"))
            definition = store._load_definition(session, key)
            report.definitions[key] = definition
        except ValidationError as exc:
            for error in exc.errors(include_input=False):
                report.issues.append(
                    ResetIssue(workflow_id=key, field="/".join(map(str, error["loc"])), code="MALFORMED_ROW")
                )
        except (ValueError, TypeError):
            report.issues.append(ResetIssue(workflow_id=key, field="workflow_id", code="MALFORMED_ROW"))
    for key, definition in report.definitions.items():
        for issue in validate_definition(definition, ValidationContext()).issues:
            if issue.severity == "error":
                report.issues.append(ResetIssue(workflow_id=key, field="/".join(issue.path or ()), code=issue.code))
        for index, node in enumerate(definition.nodes):
            if node.type != "subworkflow":
                continue
            prefix = f"nodes/{index}/config/"
            try:
                child = SubWorkflowNodeConfig.model_validate(node.config)
            except ValidationError as exc:
                for error in exc.errors(include_input=False):
                    report.issues.append(
                        ResetIssue(
                            workflow_id=key, field=prefix + "/".join(map(str, error["loc"])), code="MALFORMED_ROW"
                        )
                    )
                continue
            if child.workflow_id not in report.definitions:
                report.issues.append(
                    ResetIssue(workflow_id=key, field=prefix + "workflow_id", code="UNRESOLVED_CHILD")
                )
            # Even pin=1 denotes old behavior and must never be silently rebound.
            if child.version is not None:
                report.issues.append(ResetIssue(workflow_id=key, field=prefix + "version", code="OLD_VERSION_PIN"))
    report.publications = [
        {"agent_app_id": app.id, "workflow_id": app.workflow_id, "published_hash": app.published_hash}
        for app in session.exec(select(AgentApp).where(col(AgentApp.workflow_id).is_not(None))).all()
        if app.published_hash is not None
    ]
    return report


def _verify_baseline(session: Session, before: Preflight, rebuilt_at: datetime) -> None:
    """Check transaction postconditions before the one commit can become visible."""
    session.flush()
    session.expire_all()
    for model in (WorkflowRun, WorkflowNodeRunAsset):
        if session.exec(select(func.count()).select_from(model)).one() != 0:
            raise RuntimeError("history postcondition failed")
    versions = session.exec(select(WorkflowVersionAsset)).all()
    if sorted((row.workflow_id, row.version) for row in versions) != [(key, 1) for key in sorted(before.definitions)]:
        raise RuntimeError("baseline count postcondition failed")
    for row in versions:
        current = store._load_definition(session, row.workflow_id)
        parent = session.get(WorkflowDefinitionAsset, row.workflow_id)
        body = store._render_dsl_body(current)
        if (
            current.model_dump(exclude={"version"})
            != before.definitions[row.workflow_id].model_dump(exclude={"version"})
            or current.version != 1
            or row.body != body
            or row.body_hash != store._sha256(body)
            or row.created_at != rebuilt_at
            or parent is None
            or parent.body != body
            or parent.content_hash != row.body_hash
        ):
            raise RuntimeError("baseline content postcondition failed")


def _reset_history(session: Session) -> Preflight:
    """Own a single bounded transaction: fresh preflight, deletes, baseline and verification."""
    if session.in_transaction() or session.new or session.dirty or session.deleted:
        raise RuntimeError("reset requires an idle maintenance session")
    if session.get_bind().dialect.name != "postgresql":
        raise ValueError("reset requires PostgreSQL")
    with session.begin():
        session.execute(text("SET LOCAL lock_timeout = '10s'"))
        session.execute(text(_LOCK_SQL))
        before = _preflight(session)
        if before.issues:
            raise ResetBlocked(before)
        rebuilt_at = datetime.now(UTC)
        for model in (WorkflowNodeRunAsset, WorkflowRun, WorkflowVersionAsset):
            session.exec(delete(model))
        for key, definition in before.definitions.items():
            assigned = definition.model_copy(deep=True, update={"version": 1})
            body = store._render_dsl_body(assigned)
            body_hash = store._sha256(body)
            session.execute(
                update(WorkflowDefinitionAsset)
                .where(col(WorkflowDefinitionAsset.workflow_id) == key)
                .values(version=1, body=body, content_hash=body_hash, updated_at=WorkflowDefinitionAsset.updated_at)
            )
            session.add(
                WorkflowVersionAsset(
                    workflow_id=key,
                    version=1,
                    body=body,
                    body_hash=body_hash,
                    created_at=rebuilt_at,
                    comment="reset_workflow_history: rebuilt current definition baseline",
                )
            )
        _verify_baseline(session, before, rebuilt_at)
    return before


def _show_report(console: Console, report: Preflight) -> None:
    """Render safe impact counts and field locations through Rich."""
    for table, count in report.counts.items():
        console.print(f"{table}: {count}", markup=False)
    console.print(f"expected_baselines: {len(report.definitions)}", markup=False)
    console.print(f"expected_mirrors: {len(report.definitions)}", markup=False)
    for issue in report.issues:
        console.print(f"blocked: {issue.workflow_id} field={issue.field} code={issue.code}", markup=False)
    for publication in report.publications:
        console.print(f"republish: {publication}", markup=False)


def main() -> int:
    """Resolve --env before connecting; dry-run by default, sync only after committed apply."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env", required=True, choices=("development", "staging", "production", "test"))
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true")
    mode.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    console = Console()
    engine = None
    committed = False
    try:
        url = _database_url(args.env)
        console.print(
            f"environment: {args.env}; target: {url.host}:{url.port}/{url.database}; mode: {'apply' if args.apply else 'dry-run'}",
            markup=False,
        )
        console.print(
            "Maintenance: stop workflow writers/executors before apply; restart all workers after apply before resuming traffic."
        )
        engine = create_engine(url)
        with Session(engine) as session:
            with session.begin():
                session.execute(text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ, READ ONLY"))
                report = _preflight(session)
                _show_report(console, report)
                if report.issues:
                    return 1
            if args.apply:
                report = _reset_history(session)
                committed = True
                console.print("DB baseline committed. Restart workers to invalidate external registry caches.")
                sync = store.sync_workflow_mirrors(session)
                console.print(f"mirrors: {sync.summary}", markup=False)
                if not sync.ok:
                    console.print("Mirror sync failed; DB baseline remains committed. Retry manual workflow sync.")
                    return 1
        return 0
    except ResetBlocked as exc:
        _show_report(console, exc.report)
        return 1
    except Exception:  # noqa: BLE001 — CLI boundary deliberately never prints exception credentials/payloads.
        console.print(
            "Postcommit sync failed; DB baseline remains committed. Retry manual workflow sync; restart workers."
            if committed
            else "Reset failed; no history reset committed. Check target configuration and database schema."
        )
        return 1
    finally:
        if engine is not None:
            engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
