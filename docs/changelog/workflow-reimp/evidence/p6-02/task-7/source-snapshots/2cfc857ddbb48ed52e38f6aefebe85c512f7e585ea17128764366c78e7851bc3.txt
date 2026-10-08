"""Align workflow-owned creation timestamps without rebuilding tables or resetting history.

Revision ID: s6b9d3f0a5c2
Revises: r5a8c2e9d4f1
"""

import sqlalchemy as sa
from alembic import op

revision = "s6b9d3f0a5c2"
down_revision = "r5a8c2e9d4f1"
branch_labels = None
depends_on = None

# updated_at and node started_at/finished_at are already TIMESTAMPTZ at the parent revision.
_TABLES = ("workflows", "workflow_version", "workflow_runs", "workflow_node_runs")


def upgrade() -> None:
    """Interpret legacy naive values as UTC; existing defaults and rows are retained."""
    for table in _TABLES:
        op.alter_column(
            table,
            "created_at",
            existing_type=sa.DateTime(timezone=False),
            type_=sa.DateTime(timezone=True),
            existing_nullable=False,
            existing_server_default=sa.text("now()"),
            postgresql_using="created_at AT TIME ZONE 'UTC'",
        )


def downgrade() -> None:
    """Return to UTC-naive storage without dropping any rows or the existing column."""
    for table in reversed(_TABLES):
        op.alter_column(
            table,
            "created_at",
            existing_type=sa.DateTime(timezone=True),
            type_=sa.DateTime(timezone=False),
            existing_nullable=False,
            existing_server_default=sa.text("now()"),
            postgresql_using="created_at AT TIME ZONE 'UTC'",
        )
