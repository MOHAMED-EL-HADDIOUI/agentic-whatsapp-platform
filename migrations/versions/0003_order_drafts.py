"""Persist only structured clarification fields within an order conversation."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.postgresql import JSONB

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("conversations", sa.Column("draft", JSONB(none_as_null=True), nullable=True))


def downgrade() -> None:
    op.drop_column("conversations", "draft")
