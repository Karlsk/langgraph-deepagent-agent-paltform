"""Dual-store persistence for workflow definitions (DB + YAML disk).

DB is the source of truth; disk is the runtime copy consumed by the engine.
Every save writes both stores; startup sync restores disk from DB when the
file is missing or stale (content_hash mismatch).

The YAML disk layer uses atomic write (tmp + os.replace) with filename
whitelist validation (path traversal prevention) and yaml.safe_dump (S16).
"""

from __future__ import annotations

import hashlib
import os
import re
import tempfile
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import structlog
import yaml
from sqlalchemy import func
from sqlmodel import Session, select

from app.models.workflow_definition import (
    WorkflowDefinitionAsset,
    WorkflowEdgeAsset,
    WorkflowNodeAsset,
    WorkflowVersionAsset,
)
from app.workflow import dsl
from app.workflow.models import (
    EdgeDefinition,
    NodeDefinition,
    WorkflowDefinition,
)

if TYPE_CHECKING:
    pass

logger = structlog.get_logger(__name__)

_WORKFLOW_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _validate_workflow_id(workflow_id: str) -> None:
    """Validate workflow_id against whitelist (path traversal guard)."""
    if not _WORKFLOW_ID_RE.match(workflow_id):
        msg = f"invalid workflow_id: {workflow_id!r} (must match {_WORKFLOW_ID_RE.pattern})"
        raise ValueError(msg)


def user_workflow_dir() -> Path:
    """Return the user workflow directory: app/workflow/config/user/."""
    return Path(__file__).parent / "config" / "user"


# ---------------------------------------------------------------------------
# Low-level utilities
# ---------------------------------------------------------------------------


def _sha256(content: str) -> str:
    """Return the sha256 hex digest of a UTF-8 encoded string."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _atomic_write(path: Path, content: str) -> None:
    """Atomically write text content to ``path`` via temp file + os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except OSError:
        try:
            os.unlink(tmp_path)
        except OSError:
            pass
        raise


def _render_yaml_body(definition: WorkflowDefinition) -> str:
    """Render the full YAML body from a WorkflowDefinition (same format as disk files)."""
    dump_dict = definition.model_dump(mode="json", exclude={"execution_history", "operator_logs"})
    return yaml.safe_dump(dump_dict, allow_unicode=True, sort_keys=False)


# ---------------------------------------------------------------------------
# Disk-only functions (original spec-17 API, kept for backward compat)
# ---------------------------------------------------------------------------


def save_definition_yaml(definition: WorkflowDefinition, *, session: Session | None = None) -> Path:
    """Save workflow definition to YAML with atomic write + optional DB sync.

    When ``session`` is provided, the definition is also upserted into the DB
    (3-table normalized schema) in the same call.

    Args:
        definition: WorkflowDefinition to persist.
        session: Optional DB session for dual-write.

    Returns:
        Path to the written YAML file.

    Raises:
        ValueError: If workflow_id fails whitelist validation.
    """
    _validate_workflow_id(definition.workflow_id)

    body = _render_yaml_body(definition)
    target = user_workflow_dir() / f"{definition.workflow_id}.yaml"
    _atomic_write(target, body)

    if session is not None:
        save_definition_to_db(session, definition, body=body)

    return target


def delete_definition_yaml(workflow_id: str, *, session: Session | None = None) -> bool:
    """Delete workflow YAML file + optional DB row.

    Args:
        workflow_id: Workflow ID to delete.
        session: Optional DB session for dual-delete.

    Returns:
        True if the disk file existed and was deleted, False otherwise.

    Raises:
        ValueError: If workflow_id fails whitelist validation.
    """
    _validate_workflow_id(workflow_id)
    path = user_workflow_dir() / f"{workflow_id}.yaml"
    deleted = False
    if path.exists():
        path.unlink()
        deleted = True

    if session is not None:
        delete_definition_from_db(session, workflow_id)

    return deleted


# ---------------------------------------------------------------------------
# DB CRUD
# ---------------------------------------------------------------------------


def save_definition_to_db(
    session: Session,
    definition: WorkflowDefinition,
    *,
    body: str | None = None,
) -> WorkflowDefinitionAsset:
    """Upsert a workflow definition into the 3-table DB schema.

    Renders the YAML body (if not provided), computes content_hash, upserts
    the parent row, then delete/reinserts child node and edge rows.

    Args:
        session: SQLModel DB session.
        definition: The workflow definition to persist.
        body: Pre-rendered YAML body (avoids double rendering when called
              from save_definition_yaml which already rendered it).

    Returns:
        The upserted WorkflowDefinitionAsset row.
    """
    _validate_workflow_id(definition.workflow_id)

    if body is None:
        body = _render_yaml_body(definition)
    content_hash = _sha256(body)

    existing = session.get(WorkflowDefinitionAsset, definition.workflow_id)
    if existing is not None:
        existing.entry_point = definition.entry_point
        existing.body = body
        existing.content_hash = content_hash
        existing.version += 1
        asset = existing
    else:
        asset = WorkflowDefinitionAsset(
            workflow_id=definition.workflow_id,
            entry_point=definition.entry_point,
            body=body,
            content_hash=content_hash,
        )
        session.add(asset)

    session.flush()

    for old_node in list(asset.nodes):
        session.delete(old_node)
    session.flush()

    for node_def in definition.nodes:
        node_row = WorkflowNodeAsset(
            workflow_id=definition.workflow_id,
            name=node_def.name,
            type=node_def.type,
            config=node_def.config,
        )
        session.add(node_row)

    for old_edge in list(asset.edges):
        session.delete(old_edge)
    session.flush()

    for edge_def in definition.edges:
        edge_row = WorkflowEdgeAsset(
            workflow_id=definition.workflow_id,
            source=edge_def.source,
            target=edge_def.target,
            # Transitional: legacy v1 condition strings ride in the JSON column
            # until the v2 store rewrite replaces this code path.
            condition=cast(dict[str, Any] | None, edge_def.condition),
        )
        session.add(edge_row)

    session.commit()
    session.refresh(asset)
    logger.info("workflow_definition_saved_to_db", workflow_id=definition.workflow_id, version=asset.version)
    return asset


def load_definition_from_db(session: Session, workflow_id: str) -> WorkflowDefinition | None:
    """Load a workflow definition from DB, assembling the Pydantic model.

    Args:
        session: SQLModel DB session.
        workflow_id: Workflow ID to load.

    Returns:
        The reconstructed WorkflowDefinition, or None if not found.
    """
    asset = session.get(WorkflowDefinitionAsset, workflow_id)
    if asset is None:
        return None
    return _asset_to_definition(asset)


def load_all_definitions_from_db(session: Session) -> list[WorkflowDefinition]:
    """Load all workflow definitions from DB.

    Args:
        session: SQLModel DB session.

    Returns:
        List of reconstructed WorkflowDefinition instances.
    """
    assets = session.exec(select(WorkflowDefinitionAsset)).all()
    return [_asset_to_definition(asset) for asset in assets]


def delete_definition_from_db(session: Session, workflow_id: str) -> bool:
    """Delete a workflow definition from DB (CASCADE removes nodes/edges).

    Args:
        session: SQLModel DB session.
        workflow_id: Workflow ID to delete.

    Returns:
        True if the row existed and was deleted, False otherwise.
    """
    asset = session.get(WorkflowDefinitionAsset, workflow_id)
    if asset is None:
        return False
    session.delete(asset)
    session.commit()
    logger.info("workflow_definition_deleted_from_db", workflow_id=workflow_id)
    return True


def _asset_to_definition(asset: WorkflowDefinitionAsset) -> WorkflowDefinition:
    """Reconstruct a Pydantic WorkflowDefinition from a DB asset row."""
    nodes = [
        NodeDefinition(name=n.name, type=n.type, config=n.config or {})
        for n in sorted(asset.nodes, key=lambda n: n.id or 0)
    ]
    edges = [
        EdgeDefinition(source=e.source, target=e.target, condition=cast(str | None, e.condition))
        for e in sorted(asset.edges, key=lambda e: e.id or 0)
    ]
    return WorkflowDefinition(
        workflow_id=asset.workflow_id,
        entry_point=asset.entry_point,
        nodes=nodes,
        edges=edges,
        state_schema={},
    )


# ---------------------------------------------------------------------------
# DSL (schema 2) store: three-table truth + version snapshots
# ---------------------------------------------------------------------------


def _render_dsl_body(definition: dsl.WorkflowDefinition) -> str:
    """Render the YAML body of a schema-2 DSL definition."""
    return yaml.safe_dump(definition.model_dump(mode="json"), allow_unicode=True, sort_keys=False)


def _dsl_parent_values(definition: dsl.WorkflowDefinition, *, body: str, content_hash: str) -> dict[str, Any]:
    """Column values shared by the insert and update paths of the parent row."""
    return {
        "schema_version": definition.schema_version,
        "kind": definition.kind,
        "name": definition.name,
        "description": definition.description,
        "status": definition.status,
        "entry_point": definition.entry_point,
        "inputs": [f.model_dump(mode="json") for f in definition.inputs],
        "outputs": [f.model_dump(mode="json") for f in definition.outputs],
        "features": definition.features.model_dump(mode="json"),
        "config": definition.config,
        "secrets": {k: s.model_dump(mode="json") for k, s in definition.secrets.items()},
        "state": {k: v.model_dump(mode="json") for k, v in definition.state.items()},
        "ui_layout": definition.ui_layout,
        "max_cycles": definition.max_cycles,
        "body": body,
        "content_hash": content_hash,
    }


def save_definition(definition: dsl.WorkflowDefinition, *, session: Session | None = None) -> Path:
    """Persist a schema-2 DSL definition: disk mirror + 3-table upsert + snapshot.

    Args:
        definition: DSL definition to persist.
        session: Optional DB session; when given, the definition is upserted
            into the three definition tables and a version snapshot row is
            inserted at the new parent version.

    Returns:
        Path to the written YAML mirror file.

    Raises:
        ValueError: If workflow_id fails whitelist validation.
    """
    _validate_workflow_id(definition.workflow_id)

    body = _render_dsl_body(definition)
    target = user_workflow_dir() / f"{definition.workflow_id}.yaml"
    _atomic_write(target, body)

    if session is not None:
        _upsert_dsl_definition(session, definition, body)

    return target


def _upsert_dsl_definition(session: Session, definition: dsl.WorkflowDefinition, body: str) -> WorkflowDefinitionAsset:
    """Upsert a DSL definition into the three tables + insert a snapshot row."""
    content_hash = _sha256(body)

    existing = session.get(WorkflowDefinitionAsset, definition.workflow_id)
    is_new = existing is None
    if is_new:
        existing = WorkflowDefinitionAsset(
            workflow_id=definition.workflow_id,
            **_dsl_parent_values(definition, body=body, content_hash=content_hash),
        )
        session.add(existing)
    else:
        for column, value in _dsl_parent_values(definition, body=body, content_hash=content_hash).items():
            setattr(existing, column, value)
    existing.version = 1 if is_new else existing.version + 1
    session.flush()

    for old_row in list(existing.nodes):
        session.delete(old_row)
    for old_row in list(existing.edges):
        session.delete(old_row)
    session.flush()

    for node in definition.nodes:
        session.add(
            WorkflowNodeAsset(
                workflow_id=definition.workflow_id,
                name=node.key,
                label=node.name,
                type=node.type,
                config=node.config,
                inputs=node.inputs,
                outputs=[f.model_dump(mode="json") for f in node.outputs],
                is_answer=node.is_answer,
            )
        )
    for edge in definition.edges:
        session.add(
            WorkflowEdgeAsset(
                workflow_id=definition.workflow_id,
                source=edge.source,
                target=edge.target,
                condition=(edge.condition.model_dump(mode="json") if edge.condition is not None else None),
                label=edge.label,
            )
        )

    session.add(
        WorkflowVersionAsset(
            workflow_id=definition.workflow_id,
            version=existing.version,
            body_hash=content_hash,
            body=body,
        )
    )

    session.commit()
    session.refresh(existing)
    logger.info("workflow_dsl_saved", workflow_id=definition.workflow_id, version=existing.version)
    return existing


def load_definition(session: Session, workflow_id: str) -> dsl.WorkflowDefinition:
    """Assemble a DSL definition from the three definition tables (fail fast).

    Args:
        session: SQLModel DB session.
        workflow_id: Workflow ID to load.

    Returns:
        The reconstructed schema-2 WorkflowDefinition.

    Raises:
        ValueError: If the workflow is unknown or its rows are corrupted
            (pydantic ValidationError is a ValueError subclass).
    """
    _validate_workflow_id(workflow_id)

    asset = session.get(WorkflowDefinitionAsset, workflow_id)
    if asset is None:
        msg = f"workflow definition not found: {workflow_id!r}"
        raise ValueError(msg)

    data = {
        "schema_version": asset.schema_version,
        "workflow_id": asset.workflow_id,
        "kind": asset.kind,
        "name": asset.name,
        "description": asset.description,
        "status": asset.status,
        "entry_point": asset.entry_point,
        "version": asset.version,
        "inputs": asset.inputs or [],
        "outputs": asset.outputs or [],
        "features": asset.features or {},
        "config": asset.config or {},
        "secrets": asset.secrets or {},
        "state": asset.state or {},
        "max_cycles": asset.max_cycles,
        "ui_layout": asset.ui_layout or {},
        "nodes": [
            {
                "key": n.name,
                "type": n.type,
                "name": n.label or "",
                "inputs": n.inputs or {},
                "config": n.config or {},
                "outputs": n.outputs or [],
                "is_answer": bool(n.is_answer),
            }
            for n in sorted(asset.nodes, key=lambda n: n.id or 0)
        ],
        "edges": [
            {
                "source": e.source,
                "target": e.target,
                "condition": e.condition,
                "label": e.label,
            }
            for e in sorted(asset.edges, key=lambda e: e.id or 0)
        ],
    }
    return dsl.WorkflowDefinition.model_validate(data)


def save_version_snapshot(
    session: Session,
    workflow_id: str,
    body: str,
    *,
    created_by: str | None = None,
    comment: str | None = None,
) -> WorkflowVersionAsset:
    """Insert an immutable version snapshot (max(version)+1), no UPDATE path.

    Also redundantly updates the parent row's version so listings stay cheap.

    Args:
        session: SQLModel DB session.
        workflow_id: Workflow the snapshot belongs to.
        body: Rendered YAML body to snapshot.
        created_by: Optional author identifier.
        comment: Optional change comment.

    Returns:
        The inserted WorkflowVersionAsset row.

    Raises:
        ValueError: If the parent workflow row does not exist.
    """
    _validate_workflow_id(workflow_id)

    asset = session.get(WorkflowDefinitionAsset, workflow_id)
    if asset is None:
        msg = f"workflow definition not found: {workflow_id!r}"
        raise ValueError(msg)

    current = session.exec(
        select(func.max(WorkflowVersionAsset.version)).where(WorkflowVersionAsset.workflow_id == workflow_id)
    ).one()
    version = (current or 0) + 1

    snapshot = WorkflowVersionAsset(
        workflow_id=workflow_id,
        version=version,
        body_hash=_sha256(body),
        body=body,
        created_by=created_by,
        comment=comment,
    )
    session.add(snapshot)
    asset.version = version
    session.commit()
    session.refresh(snapshot)
    logger.info("workflow_version_snapshot_saved", workflow_id=workflow_id, version=version)
    return snapshot


# ---------------------------------------------------------------------------
# Disk ↔ DB sync
# ---------------------------------------------------------------------------


def scan_user_workflow_dir() -> list[str]:
    """Return workflow_ids found as YAML files in the user workflow directory."""
    d = user_workflow_dir()
    if not d.is_dir():
        return []
    return sorted(p.stem for p in d.iterdir() if p.is_file() and p.suffix == ".yaml" and _WORKFLOW_ID_RE.match(p.stem))


def refresh_disk_from_db(session: Session, workflow_id: str | None = None) -> int:
    """Sync DB → disk: rewrite YAML files whose content_hash mismatches.

    Args:
        session: SQLModel DB session.
        workflow_id: If provided, sync only this workflow; otherwise sync all.

    Returns:
        Number of files rewritten.
    """
    if workflow_id is not None:
        assets = []
        asset = session.get(WorkflowDefinitionAsset, workflow_id)
        if asset is not None:
            assets.append(asset)
    else:
        assets = list(session.exec(select(WorkflowDefinitionAsset)).all())

    rewritten = 0
    for asset in assets:
        if asset.body is None:
            continue
        target = user_workflow_dir() / f"{asset.workflow_id}.yaml"
        if target.exists():
            disk_hash = _sha256(target.read_text("utf-8"))
            if disk_hash == asset.content_hash:
                continue
        _atomic_write(target, asset.body)
        rewritten += 1

    if rewritten:
        logger.info("workflow_disk_synced_from_db", count=rewritten)
    return rewritten


def backfill_workflows_from_disk(session: Session) -> int:
    """Import orphan YAML files from disk into DB (one-shot startup bootstrap).

    Only imports files whose workflow_id does not already exist in DB. Files are
    dispatched on ``schema_version``: DSL files ("2") go through the three-table
    ``save_definition``, everything else through the legacy v1 writer.

    Args:
        session: SQLModel DB session.

    Returns:
        Number of workflows imported.
    """
    disk_ids = set(scan_user_workflow_dir())
    if not disk_ids:
        return 0

    db_ids = {row[0] for row in session.exec(select(WorkflowDefinitionAsset.workflow_id)).all()}
    orphans = disk_ids - db_ids

    imported = 0
    for wf_id in sorted(orphans):
        path = user_workflow_dir() / f"{wf_id}.yaml"
        try:
            with path.open(encoding="utf-8") as f:
                data = yaml.safe_load(f)
            if not isinstance(data, dict):
                continue
            if data.get("schema_version") == "2":
                save_definition(dsl.WorkflowDefinition.model_validate(data), session=session)
            else:
                save_definition_to_db(session, WorkflowDefinition.model_validate(data))
            imported += 1
        except Exception:  # noqa: BLE001
            logger.warning("workflow_backfill_skipped", workflow_id=wf_id, exc_info=True)

    if imported:
        logger.info("workflow_backfill_completed", imported=imported)
    return imported


def apply_workspace_sync(session: Session) -> dict[str, int]:
    """Bidirectional reconciliation: DB→disk + disk→DB.

    Returns:
        Dict with ``db_to_disk`` and ``disk_to_db`` counts.
    """
    db_to_disk = refresh_disk_from_db(session)
    disk_to_db = backfill_workflows_from_disk(session)
    return {"db_to_disk": db_to_disk, "disk_to_db": disk_to_db}
