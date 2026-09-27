"""Add a nullable workflow snapshot pin without backfilling existing AgentApps.

Revision ID: w9e5c1a7f3d4
Revises: v8d4b0f5c3e2
"""

import sqlalchemy as sa
from alembic import op

revision = "w9e5c1a7f3d4"
down_revision = "v8d4b0f5c3e2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Preserve existing App data; legacy workflow Apps require republishing."""
    op.add_column("agent_app", sa.Column("workflow_version", sa.Integer(), nullable=True))


def downgrade() -> None:
    """Remove only the optional pin."""
    op.drop_column("agent_app", "workflow_version")
