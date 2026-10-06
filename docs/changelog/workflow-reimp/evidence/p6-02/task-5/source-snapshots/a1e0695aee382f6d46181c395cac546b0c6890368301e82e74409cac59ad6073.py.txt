"""Explicit PostgreSQL maintenance for completed debug audit trees.

No scheduler calls this helper. Operators must drain audit producers first and
must not later resume/backfill the deleted run IDs: ancestry has no foreign key.
"""

from datetime import UTC, datetime, timedelta

import structlog
from sqlalchemy import delete, text
from sqlmodel import Session, col

from app.models.workflow_run import WorkflowRun

logger = structlog.get_logger(__name__)

# UNION (not UNION ALL) makes malformed parent/root cycles finite. Follow either
# ancestry link so partial audit writes cannot hide a recorded protected child.
_ELIGIBLE_TREE_SQL = """
WITH RECURSIVE tree(root_id, run_id, mode, status) AS (
    SELECT run_id, run_id, mode, status
    FROM workflow_runs
    WHERE mode = 'debug' AND created_at < :cutoff
      AND parent_run_id IS NULL
      AND (root_run_id = run_id OR root_run_id IS NULL)
    UNION
    SELECT tree.root_id, child.run_id, child.mode, child.status
    FROM tree JOIN workflow_runs AS child
      ON child.parent_run_id = tree.run_id OR child.root_run_id = tree.run_id
), completed AS (
    SELECT root_id FROM tree GROUP BY root_id
    HAVING bool_and(mode = 'debug' AND status IN ('success', 'failed'))
), eligible AS (
    SELECT completed.root_id FROM completed
    WHERE NOT EXISTS (
        SELECT 1 FROM tree AS member
        JOIN workflow_runs AS run_row ON run_row.run_id = member.run_id
        JOIN workflow_runs AS ancestor
          ON ancestor.run_id IN (run_row.parent_run_id, run_row.root_run_id)
        WHERE member.root_id = completed.root_id
          AND NOT EXISTS (
              SELECT 1 FROM tree AS owned
              WHERE owned.root_id = completed.root_id AND owned.run_id = ancestor.run_id
          )
    )
)
SELECT tree.root_id, tree.run_id FROM tree JOIN eligible USING (root_id)
"""


def delete_expired_debug_runs(session: Session, *, now: datetime, ttl: timedelta) -> int:
    """Commit eligible root-tree deletion and return the deleted root count.

    Requires a fresh PostgreSQL READ COMMITTED Session dedicated to maintenance.
    A table lock serializes existing and phantom run writes until commit; the
    eligibility query runs after acquiring it, so it sees writers that committed
    while we waited. Only success/failed debug trees strictly older than cutoff
    qualify. Any member referencing an existing ancestor outside its tree rejects
    the whole candidate, preserving trees with conflicting ancestry. Missing
    ancestor rows are tolerated. Descendant ages do not matter. Node rows disappear
    by FK CASCADE.
    Any database error rolls the entire transaction back and propagates.

    This sync host function belongs in a maintenance worker, never an async route.
    The lock blocks all run writers, not just the selected trees. It does not
    prohibit new orphan run INSERTs after commit; quiescing/draining and forbidding
    late replay of deleted IDs are operational preconditions, not schema guarantees.
    """
    if ttl <= timedelta(0):
        raise ValueError("ttl must be positive")
    if now.utcoffset() is None:
        raise ValueError("now must include a timezone")
    if session.in_transaction():
        raise ValueError("cleanup requires a fresh Session without an active transaction")
    cutoff = now.astimezone(UTC) - ttl
    try:
        with session.begin():
            connection = session.connection()
            if connection.dialect.name != "postgresql":
                raise ValueError("cleanup requires PostgreSQL")
            if connection.get_isolation_level() != "READ COMMITTED":
                raise ValueError("cleanup requires READ COMMITTED isolation")
            session.execute(text("LOCK TABLE workflow_runs IN SHARE ROW EXCLUSIVE MODE"))
            members = session.execute(text(_ELIGIBLE_TREE_SQL), {"cutoff": cutoff}).all()
            root_ids = {row.root_id for row in members}
            run_ids = {row.run_id for row in members}
            if run_ids:
                session.execute(delete(WorkflowRun).where(col(WorkflowRun.run_id).in_(run_ids)))
        logger.info("workflow_debug_retention_completed", deleted_root_count=len(root_ids), cutoff=cutoff.isoformat())
        return len(root_ids)
    except Exception:
        logger.exception("workflow_debug_retention_failed", cutoff=cutoff.isoformat())
        raise
