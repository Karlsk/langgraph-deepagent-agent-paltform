"""AgentApp business orchestration (G2 service layer, spec-g2-workspace v3.3).

Implements the service contracts of spec §4 (copy-timing flows) and §9.3:
publish (two-stage validation + Global -> Agent materialization + workspace
hash), user association / disassociation ((Global + Agent) -> User layer),
the PATCH interpretation-B state machine (§5.1), delete with workspace
cascade (§3.4) and the v3.3 dynamic expected-fingerprint lazy check (§4.3).

Layering: the API layer only validates parameters and forwards here; this
module orchestrates multi-table state changes and filesystem access on top
of ``skills_store`` (copy/hash primitives), ``agents_service`` (sub-agent
resolution/visibility), ``db_service`` (association CRUD) and the existing
``assembly``/``runtime`` publish validation and fingerprint loaders.
"""

import asyncio
import shutil

from anyio.to_thread import run_sync
from sqlalchemy import text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.orm import SessionTransactionOrigin
from sqlmodel import Session, select

from app.api.v1.providers import build_model_catalog
from app.core.logging import logger
from app.models.agent_assets import (
    AgentApp,
    SkillAsset,
    SubAgentConfig,
    UserAgentAppAssociation,
)
from app.models.session import Session as ChatSession
from app.models.user import User
from app.schemas.agent_apps import AgentAppUpdate
from app.services import db_service
from app.services.agents import agents_service, assembly, runtime, skills_store
from app.services.agents.mcp_manager import build_tool_catalog
from app.services.agents.workflow_bridge import (
    _load_published_chat_snapshot,
    _validate_published_chat_snapshot,
    _workflow_pin_fingerprint,
    assert_bindable_chat_workflow,
    require_workflow_ready,
)
from app.workflow.store import _workflow_lock

# System default AgentApp name (bootstrap-seeded; delete-protected like the
# default provider/model pair). Mirrors the API-layer constant; the API layer
# re-exports nothing from here yet (Phase 3 wires the endpoints up).
_DEFAULT_AGENT_APP_NAME = "default"


class AgentAppServiceError(Exception):
    """Base class for agent app service-layer business errors."""


class AgentAppNotFoundError(AgentAppServiceError):
    """The referenced AgentApp row does not exist (API: 404)."""


class AgentAppNotPublishedError(AgentAppServiceError):
    """The operation requires a published AgentApp (API: 422)."""


class UserNotFoundError(AgentAppServiceError):
    """The referenced user row does not exist (API: 404)."""


class AssociationNotFoundError(AgentAppServiceError):
    """The referenced (user, app) association does not exist (API: 404)."""


def _skill_content_hash(session: Session, skill_name: str) -> str:
    """Return the content hash of a SkillAsset, 422-style error when missing."""
    asset = session.get(SkillAsset, skill_name)
    if asset is None:
        raise ValueError(f"referenced skill '{skill_name}' does not exist")
    return asset.content_hash


def validate_workflow_binding(session: Session, *, engine: str, workflow_id: str | None) -> None:
    """Enforce the chatflow binding rule; deepagents apps ignore workflow_id.

    Raises:
        ValueError: On a blank, missing, non-chat or unpublished target (API: 422).
    """
    if engine != "workflow":
        return
    require_workflow_ready()
    target = (workflow_id or "").strip()
    if not target:
        raise ValueError("workflow_id must name a published chat workflow; it cannot be blank")
    assert_bindable_chat_workflow(session, target)


async def _validate_publish_prerequisites(
    session: Session, app_cfg: AgentApp
) -> tuple[list[SubAgentConfig], dict[str, str]]:
    """Two-stage publish validation migrated from the API layer (spec §4.1).

    Stage 1 — referential integrity: every bound sub-agent and every skill
    referenced by the app or by an explicit sub-agent whitelist resolves to a
    real row.

    Stage 2 — live configuration: ``assembly.validate_publish`` checks the
    ``allowed_tools`` entries against the live tool catalog and the model
    references against the live provider/model catalog.

    Returns:
        The bound SubAgentConfig rows and the skill name -> content hash
        mapping (app skills plus sub-agent-only whitelist skills) that the
        publish fingerprint consumes.

    Raises:
        ValueError: On any dangling reference or catalog violation (API: 422).
    """
    subagent_cfgs: list[SubAgentConfig] = []
    for subagent_name in app_cfg.subagent_names:
        cfg = session.get(SubAgentConfig, subagent_name)
        if cfg is None:
            raise ValueError(f"referenced subagent '{subagent_name}' does not exist")
        subagent_cfgs.append(cfg)

    skill_hashes: dict[str, str] = {}
    for skill_name in app_cfg.skill_names:
        skill_hashes[skill_name] = _skill_content_hash(session, skill_name)

    # Sub-agent explicit whitelists (the inherit ``None`` case contributes
    # nothing because the sub-agent resolves to the app's set, already
    # covered above) also have to resolve to a real SkillAsset; otherwise a
    # dangling subagent-only skill would silently skip recompilation.
    await agents_service.validate_subagent_skill_visibility(
        session, app_cfg=app_cfg, subagent_cfgs=subagent_cfgs
    )
    for cfg in subagent_cfgs:
        for skill_name in cfg.skill_names or []:
            if skill_name not in skill_hashes:
                skill_hashes[skill_name] = _skill_content_hash(session, skill_name)

    catalog = await build_tool_catalog(session)
    model_catalog = build_model_catalog(session)
    assembly.validate_publish(app_cfg, subagent_cfgs, catalog, model_catalog)
    return subagent_cfgs, skill_hashes


async def _publish_workflow_app(session: Session, *, app_cfg: AgentApp) -> AgentApp:
    """Hand off the request Session serially, then publish on a worker-owned Session."""
    require_workflow_ready()
    published = await run_sync(_publish_workflow_app_worker, session, app_cfg, abandon_on_cancel=False)
    # The request Session may hold the old row; expire it without another DB read.
    session.expire(app_cfg)
    return published


def _publish_workflow_app_worker(session: Session, app_cfg: AgentApp) -> AgentApp:
    """Check and release the request transaction before taking the worker lock."""
    workflow_id = (app_cfg.workflow_id or "").strip()
    app_id = app_cfg.id
    if not workflow_id:
        raise AgentAppNotPublishedError(f"agent app '{app_cfg.name}' has engine='workflow' but no workflow_id binding")
    if session.new or session.dirty or session.deleted:
        raise RuntimeError("workflow operation requires a session without pending writes")
    bind = session.get_bind()
    if isinstance(bind, Connection) and bind.in_transaction():
        raise RuntimeError("workflow operation cannot own an external transaction")
    transaction = session.get_transaction()
    if transaction is not None:
        if transaction.origin != SessionTransactionOrigin.AUTOBEGIN:
            raise RuntimeError("workflow operation cannot own an explicit transaction")
        if bind.dialect.name == "postgresql":
            assigned = session.connection().execute(text("SELECT pg_current_xact_id_if_assigned()")).scalar_one()
            if assigned is not None:
                raise RuntimeError("workflow operation cannot discard an active write transaction")
        session.rollback()
    return _publish_workflow_app_locked(bind.engine if isinstance(bind, Connection) else bind, app_id, workflow_id)


def _publish_workflow_app_locked(bind: Engine, app_id: int, workflow_id: str) -> AgentApp:
    """Own selection, validation, lock wait, and pin commit in one worker."""
    with Session(bind) as session:
        return _publish_workflow_app_committed(session, app_id, workflow_id)


def _publish_workflow_app_committed(session: Session, app_id: int, workflow_id: str) -> AgentApp:
    """Choose and commit the immutable chat pin under the workflow write lock."""
    with _workflow_lock(session, workflow_id):
        locked_app = session.get(AgentApp, app_id)
        if locked_app is None:
            raise AgentAppNotFoundError(f"agent app {app_id} not found")
        if locked_app.engine != "workflow" or locked_app.workflow_id != workflow_id:
            raise AgentAppNotPublishedError("workflow binding changed; retry AgentApp publication")
        try:
            definition, body_hash = _load_published_chat_snapshot(session, workflow_id)
            report = _validate_published_chat_snapshot(session, definition)
            if not report.ok:
                issues = report.to_http_422()
                raise ValueError(
                    "; ".join(f"{issue['code']} {issue['field']}: {issue['message']}" for issue in issues)
                )
        except ValueError as exc:
            raise AgentAppNotPublishedError(str(exc)) from exc
        locked_app.workflow_version = definition.version
        locked_app.status = "published"
        locked_app.published_hash = _workflow_pin_fingerprint(workflow_id, definition.version, body_hash)
        locked_app.agent_dir = None
        locked_app.workspace_hash = None
        locked_app.version += 1
        for association in session.exec(
            select(UserAgentAppAssociation).where(UserAgentAppAssociation.agent_app_id == app_id)
        ).all():
            association.last_synced_workspace_hash = None
            session.add(association)
        session.add(locked_app)
        session.commit()
        session.refresh(locked_app)
    logger.info(
        "agent_app_published",
        app_id=app_id,
        engine="workflow",
        workflow_id=workflow_id,
        version=locked_app.version,
        workflow_version=locked_app.workflow_version,
    )
    return locked_app


async def publish_agent_app(
    session: Session, *, app_cfg: AgentApp, current_user_id: int
) -> AgentApp:
    """Publish an AgentApp (spec §4.1): validation + Global -> Agent + hashes.

    Orchestrates: two-stage validation, Global -> Agent materialization
    (hash-compared), workspace_hash computation over the Agent skills dir,
    skeleton ``agent_dir`` stamping, the preserved published fingerprint /
    status / version transition, and user-layer cache invalidation.

    An engine='workflow' app takes a separate branch (D7): it has no skills
    workspace, so it pins the latest immutable published chat snapshot.

    Args:
        session: SQLModel database session.
        app_cfg: The AgentApp row to publish.
        current_user_id: Acting admin user id (audit context).

    Returns:
        The published AgentApp row.
    """
    if app_cfg.engine == "workflow":
        return await _publish_workflow_app(session, app_cfg=app_cfg)

    subagent_cfgs, skill_hashes = await _validate_publish_prerequisites(session, app_cfg)

    # Global -> Agent copy (hash-compared, idempotent).
    if app_cfg.skill_names:
        await skills_store.materialize_for_agent(
            session,
            app_id=app_cfg.id,
            skill_names=list(app_cfg.skill_names),
        )

    # Workspace hash over the Agent skills dir (never _agent_dir: that would
    # include the nested users/ subtree) + skeleton dir stamping.
    agent_dir = skills_store._agent_dir(app_cfg.id)
    agent_dir.mkdir(parents=True, exist_ok=True)
    app_cfg.agent_dir = str(agent_dir)
    app_cfg.workspace_hash = skills_store.compute_workspace_hash(
        skills_store._agent_skill_dir(app_cfg.id)
    )
    app_cfg.agent_workspace_status = "active"

    # Preserved legacy transition: status + publish fingerprint + version.
    app_cfg.status = "published"
    mcp_fingerprint = await runtime._load_mcp_fingerprint(session)
    model_fingerprint, _ = await runtime._load_model_fingerprint(
        session, app_cfg, subagent_cfgs
    )
    app_cfg.published_hash = assembly.compute_fingerprint(
        app_cfg, subagent_cfgs, skill_hashes, mcp_fingerprint, model_fingerprint
    )
    app_cfg.version += 1

    # Invalidate every association's last-synced hash (spec §5.2).
    await db_service._invalidate_user_layer_cache(session, app_cfg=app_cfg)

    session.add(app_cfg)
    session.commit()
    session.refresh(app_cfg)
    logger.info(
        "agent_app_published",
        app_id=app_cfg.id,
        workspace_hash=app_cfg.workspace_hash,
        skill_count=len(app_cfg.skill_names or []),
        version=app_cfg.version,
    )
    return app_cfg


async def associate_user_with_app(
    session: Session, *, user_id: int, app_id: int, current_user_id: int
) -> None:
    """Associate a user with a published app (spec §4.2): combined User layer.

    Validates the app/user pair, upserts the association (idempotent — a
    repeated call refreshes the User layer) and materializes the combined
    (Global + Agent) -> User layer, then stamps the association's sync hash.

    Raises:
        AgentAppNotFoundError: The app does not exist.
        AgentAppNotPublishedError: The app is not in the published state.
        UserNotFoundError: The user does not exist.
    """
    app_cfg = session.get(AgentApp, app_id)
    if app_cfg is None:
        raise AgentAppNotFoundError(f"agent app '{app_id}' not found")
    if app_cfg.status != "published":
        raise AgentAppNotPublishedError(f"agent app '{app_id}' is not published")
    user = session.get(User, user_id)
    if user is None:
        raise UserNotFoundError(f"user '{user_id}' not found")

    assoc = await db_service._get_or_create_association(
        session, user_id=user_id, app_id=app_id
    )

    if app_cfg.engine == "workflow":
        # A workflow app has no skills workspace: the association is recorded
        # but no (Global + Agent) -> User layer is materialized (D7).
        assoc.last_synced_workspace_hash = None
        session.add(assoc)
        session.commit()
        logger.info("user_app_associated", user_id=user_id, app_id=app_id, engine="workflow")
        return

    subagent_cfgs = await agents_service.list_subagent_cfgs(
        session, app_id=app_id, skill_names=app_cfg.skill_names or []
    )
    await skills_store.materialize_to_user_combined(
        session=session,
        app_cfg=app_cfg,
        user_id=user_id,
        subagent_cfgs=subagent_cfgs,
    )

    assoc.last_synced_workspace_hash = app_cfg.workspace_hash
    session.add(assoc)
    session.commit()

    logger.info(
        "user_app_associated",
        user_id=user_id,
        app_id=app_id,
        workspace_hash=app_cfg.workspace_hash,
    )


async def disassociate_user_from_app(
    session: Session, *, user_id: int, app_id: int, current_user_id: int
) -> None:
    """Disassociate a user: drop the association row + the User workspace dir.

    Raises:
        AssociationNotFoundError: No association exists for the pair.
    """
    assoc = await db_service._get_association(session, user_id=user_id, app_id=app_id)
    if assoc is None:
        raise AssociationNotFoundError(
            f"user '{user_id}' is not associated with app '{app_id}'"
        )

    session.delete(assoc)
    session.commit()

    user_dir = skills_store._agent_dir(app_id) / "users" / str(user_id)
    if user_dir.exists():
        await asyncio.to_thread(shutil.rmtree, user_dir)

    logger.info("user_app_disassociated", user_id=user_id, app_id=app_id)


async def patch_agent_app(
    session: Session,
    *,
    app_cfg: AgentApp,
    patch_data: AgentAppUpdate,
    current_user_id: int,
) -> AgentApp:
    """Apply a partial update under the PATCH interpretation-B machine (§5.1).

    Whole-replacement semantics per field; a published app demotes to draft
    (re-publish required to go live again), the workspace hash is NULLed,
    the workspace status returns to pending and every association's sync
    hash is invalidated — the four P0-3/R3 steps.

    Args:
        session: SQLModel database session.
        app_cfg: The AgentApp row to update.
        patch_data: Validated partial update (current Pydantic schema).
        current_user_id: Acting user id (audit context).

    Returns:
        The updated AgentApp row with bumped version.

    Raises:
        ValueError: On an empty payload, a null list/dict field, or a workflow
            target that is missing, not kind=chat, or not published.
    """
    updates = patch_data.model_dump(exclude_unset=True)
    if not updates:
        raise ValueError("nothing to update")

    for field in ("skill_names", "subagent_names", "interrupt_on", "mcp_server_names"):
        if field in updates and updates[field] is None:
            kind = "dict" if field == "interrupt_on" else "list"
            raise ValueError(
                f"{field} must not be null; pass an empty {kind} to clear it"
            )

    if "workflow_id" in updates:
        validate_workflow_binding(session, engine=app_cfg.engine, workflow_id=updates["workflow_id"])

    for field, value in updates.items():
        setattr(app_cfg, field, value)

    if app_cfg.status == "published":
        # Content edits invalidate the published fingerprint: demote back to
        # draft so a broken config cannot keep serving live sessions.
        app_cfg.status = "draft"
        logger.info("agent_app_unpublished_on_edit", app_id=app_cfg.id)

    app_cfg.workspace_hash = None
    app_cfg.agent_workspace_status = "pending"
    await db_service._invalidate_user_layer_cache(session, app_cfg=app_cfg)

    app_cfg.version += 1
    session.add(app_cfg)
    session.commit()
    session.refresh(app_cfg)
    logger.info("agent_app_updated", app_id=app_cfg.id, version=app_cfg.version)
    return app_cfg


async def delete_agent_app(
    session: Session, *, app_id: int, current_user_id: int
) -> None:
    """Delete an AgentApp: checkpoints, DB rows + workspace dir (§3.4/§11.5.2).

    G3 order-sensitive cascade: the session thread ids must be collected
    BEFORE the Session rows are deleted (the weak agent_app_id link has no
    FK — once the rows are gone the checkpoints are unreachable); each
    checkpoint is then cleared best-effort (logged, never blocking), and
    finally the association + Session + app rows go in one commit followed
    by the workspace rmtree (which cascades the L2 JSONL files).

    Raises:
        AgentAppNotFoundError: The app does not exist.
        ValueError: When targeting the delete-protected system default app.
    """
    app_cfg = session.get(AgentApp, app_id)
    if app_cfg is None:
        raise AgentAppNotFoundError(f"agent app '{app_id}' not found")
    if app_cfg.name == _DEFAULT_AGENT_APP_NAME:
        logger.warning(
            "agent_app_delete_rejected", app_id=app_id, reason="default_protected"
        )
        raise ValueError(
            "the system default agent app is protected and cannot be deleted"
        )

    # (1) Collect thread ids first — after the row delete they are gone.
    thread_ids = [
        row.id
        for row in session.exec(
            select(ChatSession).where(ChatSession.agent_app_id == app_id)
        ).all()
    ]

    # (2) Best-effort checkpoint cleanup (admin op, low frequency; failures
    # are logged and never block the DB delete, §11.5.2).
    for tid in thread_ids:
        try:
            await runtime.delete_thread_checkpoint(tid)
        except Exception:  # noqa: BLE001 — best-effort: log, never block
            logger.exception(
                "app_delete_checkpoint_cleanup_failed", thread_id=tid, app_id=app_id
            )

    # (3) One transaction: associations + Session rows + the app itself.
    for assoc in session.exec(
        select(UserAgentAppAssociation).where(
            UserAgentAppAssociation.agent_app_id == app_id
        )
    ).all():
        session.delete(assoc)
    for row in session.exec(
        select(ChatSession).where(ChatSession.agent_app_id == app_id)
    ).all():
        session.delete(row)
    session.delete(app_cfg)
    session.commit()

    # (4) Workspace rmtree cascades the nested User layers + L2 JSONL.
    agent_dir = skills_store._agent_dir(app_id)
    if agent_dir.exists():
        await asyncio.to_thread(shutil.rmtree, agent_dir)

    logger.info(
        "agent_app_deleted",
        app_id=app_id,
        session_threads_cleaned=len(thread_ids),
    )


async def ensure_user_workspace_up_to_date(
    session: Session, *, user_id: int, app_id: int
) -> bool:
    """Lazy workspace check with the v3.3 dynamic expected fingerprint (§4.3).

    Computes the expected fingerprint by resolving each effective skill name
    against the Agent layer first (falling back to Global) — the User file
    set is the effective union (app + sub-agents) and can be larger than the
    Agent-layer snapshot, so the stored ``workspace_hash`` is never compared
    directly. A mismatch triggers an idempotent incremental re-materialization.

    Args:
        session: SQLModel database session.
        user_id: End user id (from the API layer's get_current_user).
        app_id: AgentApp primary key.

    Returns:
        True when a re-materialization ran; False on hash hit or when the
        app/association is missing (silent skip, never raises).
    """
    app_cfg = session.get(AgentApp, app_id)
    if app_cfg is None:
        logger.warning("lazy_validate_app_not_found", app_id=app_id)
        return False

    if app_cfg.engine == "workflow":
        # No skills workspace to keep in sync for a workflow app (D7).
        return False

    assoc = await db_service._get_association(session, user_id=user_id, app_id=app_id)
    if assoc is None:
        # Unassociated user: no User layer exists yet — the first copy is the
        # associate-user endpoint's job.
        logger.debug("lazy_validate_assoc_not_found", user_id=user_id, app_id=app_id)
        return False

    subagent_cfgs = await agents_service.list_subagent_cfgs(
        session, app_id=app_id, skill_names=app_cfg.skill_names or []
    )
    effective_skill_names = sorted(
        set(app_cfg.skill_names or [])
        | {n for cfg in subagent_cfgs for n in (cfg.skill_names or [])}
    )

    expected_hash = skills_store._compute_effective_workspace_hash(
        app_id, effective_skill_names
    )
    current_hash = skills_store._compute_user_workspace_hash(
        skills_store._user_skill_dir(app_id, user_id)
    )

    if current_hash == expected_hash:
        return False

    # Drifted: incremental re-sync (idempotent — hash-compared writes plus
    # pruning of stale subdirectories).
    await skills_store.materialize_to_user_combined(
        session=session,
        app_cfg=app_cfg,
        user_id=user_id,
        subagent_cfgs=subagent_cfgs,
    )
    assoc.last_synced_workspace_hash = app_cfg.workspace_hash
    session.add(assoc)
    session.commit()
    logger.info(
        "user_workspace_lazy_synced",
        user_id=user_id,
        app_id=app_id,
        workspace_hash=app_cfg.workspace_hash,
    )
    return True


async def get_app_status(session: Session, app_id: int) -> str:
    """Return the agent app's status string (lightweight pre-flight check).

    Used by the SSE route handler to reject draft/archived apps with a proper
    HTTP error *before* the 200 response is committed.  Only fetches the
    status column — no workspace validation, no fingerprint computation.

    Raises:
        AgentAppNotFoundError: If no AgentApp row exists for *app_id*.
    """
    app_cfg = session.get(AgentApp, app_id)
    if app_cfg is None:
        raise AgentAppNotFoundError(f"agent app id={app_id} not found")
    return app_cfg.status
