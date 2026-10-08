"""Add structured node audit metadata without replacing existing audit rows.

Revision ID: u7c3a9e4b2d1
Revises: s6b9d3f0a5c2
"""

import sqlalchemy as sa
from alembic import op

revision = "u7c3a9e4b2d1"
down_revision = "s6b9d3f0a5c2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Give existing node rows an empty JSON object while retaining their data."""
    op.add_column("workflow_node_runs", sa.Column("meta", sa.JSON(), nullable=False, server_default="{}"))


def downgrade() -> None:
    """Remove only the P3 metadata column."""
    op.drop_column("workflow_node_runs", "meta")
