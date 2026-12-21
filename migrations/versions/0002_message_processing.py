"""Order work, delay retries, bound dispatch and deduplicate delivery notifications."""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("inbox", "outbox"):
        op.add_column(table, sa.Column("ordinal", sa.BigInteger(), sa.Identity(), nullable=False))
        op.create_unique_constraint(f"uq_{table}_ordinal", table, ["ordinal"])
        op.add_column(
            table,
            sa.Column(
                "next_attempt_at",
                sa.DateTime(timezone=True),
                nullable=False,
                server_default=sa.func.now(),
            ),
        )
    op.add_column("outbox", sa.Column("dispatch_until", sa.DateTime(timezone=True)))
    op.create_table(
        "status_receipts",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column("business_id", sa.String(128), nullable=False),
        sa.Column("provider_message_id", sa.String(256), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.UniqueConstraint("business_id", "provider_message_id", "status"),
        sa.CheckConstraint("status IN ('sent', 'delivered', 'read', 'failed')", name="status"),
    )


def downgrade() -> None:
    op.drop_table("status_receipts")
    op.drop_column("outbox", "dispatch_until")
    for table in ("outbox", "inbox"):
        op.drop_column(table, "next_attempt_at")
        op.drop_constraint(op.f(f"uq_{table}_ordinal"), table, type_="unique")
        op.drop_column(table, "ordinal")
