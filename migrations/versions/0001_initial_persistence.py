"""initial_persistence

Revision ID: 0001
Revises:
Created: 2026-12-21 15:31:31.386520
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "audit_events",
        sa.Column("correlation_id", sa.Uuid(), nullable=False),
        sa.Column("actor_id", sa.Uuid(), nullable=True),
        sa.Column("actor_role", sa.String(length=32), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("outcome", sa.String(length=32), nullable=False),
        sa.Column("reason_code", sa.String(length=64), nullable=True),
        sa.Column("resource_id", sa.Uuid(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_events")),
    )
    op.create_index(
        "ix_audit_trace", "audit_events", ["correlation_id", "created_at"], unique=False
    )
    op.create_table(
        "conversations",
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("sender_key", sa.String(length=128), nullable=False),
        sa.Column("last_version", sa.Integer(), server_default="0", nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("last_version >= 0", name=op.f("ck_conversations_nonnegative_version")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_conversations")),
        sa.UniqueConstraint(
            "business_id", "sender_key", name=op.f("uq_conversations_business_id_sender_key")
        ),
    )
    op.create_table(
        "inbox",
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("sender_key", sa.String(length=128), nullable=False),
        sa.Column("provider_message_id", sa.String(length=256), nullable=False),
        sa.Column("workflow", sa.String(length=24), nullable=False),
        sa.Column("encrypted_payload", sa.LargeBinary(), nullable=True),
        sa.Column("state", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("lease_token", sa.Uuid(), nullable=True),
        sa.Column("lease_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(state = 'processing' AND lease_token IS NOT NULL AND lease_until IS NOT NULL)"
            " OR (state <> 'processing' AND lease_token IS NULL AND lease_until IS NULL)",
            name=op.f("ck_inbox_lease"),
        ),
        sa.CheckConstraint(
            "state IN ('pending', 'processing', 'done', 'failed')", name=op.f("ck_inbox_state")
        ),
        sa.CheckConstraint(
            "workflow IN ('orders', 'prescriptions')", name=op.f("ck_inbox_workflow")
        ),
        sa.CheckConstraint("attempts >= 0", name=op.f("ck_inbox_attempts")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_inbox")),
        sa.UniqueConstraint(
            "business_id",
            "provider_message_id",
            name=op.f("uq_inbox_business_id_provider_message_id"),
        ),
        sa.UniqueConstraint(
            "id", "business_id", "sender_key", name=op.f("uq_inbox_id_business_id_sender_key")
        ),
    )
    op.create_index("ix_inbox_queue", "inbox", ["state", "lease_until", "created_at"], unique=False)
    op.create_index(
        "ix_inbox_thread", "inbox", ["business_id", "sender_key", "created_at"], unique=False
    )
    op.create_table(
        "patients",
        sa.Column("patient_key", sa.String(length=128), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_patients")),
        sa.UniqueConstraint("patient_key", name=op.f("uq_patients_patient_key")),
    )
    op.create_table(
        "products",
        sa.Column("sku", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=150), nullable=False),
        sa.Column("area_m2", sa.Numeric(precision=10, scale=4), nullable=False),
        sa.Column("price_cents", sa.Integer(), nullable=False),
        sa.CheckConstraint(
            "area_m2 > 0 AND area_m2 <> 'NaN'", name=op.f("ck_products_positive_area")
        ),
        sa.CheckConstraint("price_cents > 0", name=op.f("ck_products_positive_price")),
        sa.PrimaryKeyConstraint("sku", name=op.f("pk_products")),
    )
    op.create_table(
        "inventory",
        sa.Column("sku", sa.String(length=32), nullable=False),
        sa.Column("available", sa.Integer(), nullable=False),
        sa.CheckConstraint("available >= 0", name=op.f("ck_inventory_nonnegative_stock")),
        sa.ForeignKeyConstraint(["sku"], ["products.sku"], name=op.f("fk_inventory_sku_products")),
        sa.PrimaryKeyConstraint("sku", name=op.f("pk_inventory")),
    )
    op.create_table(
        "outbox",
        sa.Column("inbox_id", sa.Uuid(), nullable=False),
        sa.Column("action_key", sa.String(length=160), nullable=False),
        sa.Column("encrypted_payload", sa.LargeBinary(), nullable=True),
        sa.Column("state", sa.String(length=16), server_default="pending", nullable=False),
        sa.Column("attempts", sa.Integer(), server_default="0", nullable=False),
        sa.Column("provider_message_id", sa.String(length=256), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "state IN ('pending', 'dispatching', 'accepted', 'delivered', 'unknown', 'failed')",
            name=op.f("ck_outbox_state"),
        ),
        sa.CheckConstraint("attempts >= 0", name=op.f("ck_outbox_attempts")),
        sa.ForeignKeyConstraint(["inbox_id"], ["inbox.id"], name=op.f("fk_outbox_inbox_id_inbox")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outbox")),
        sa.UniqueConstraint("action_key", name=op.f("uq_outbox_action_key")),
        sa.UniqueConstraint("id", "inbox_id", name=op.f("uq_outbox_id_inbox_id")),
        sa.UniqueConstraint("provider_message_id", name=op.f("uq_outbox_provider_message_id")),
    )
    op.create_index(op.f("ix_outbox_inbox_id"), "outbox", ["inbox_id"], unique=False)
    op.create_index("ix_outbox_queue", "outbox", ["state", "created_at"], unique=False)
    op.create_table(
        "prescriptions",
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("object_key", sa.String(length=256), nullable=False),
        sa.Column("object_version", sa.String(length=128), nullable=False),
        sa.Column("digest", sa.LargeBinary(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("octet_length(digest) = 32", name=op.f("ck_prescriptions_sha256")),
        sa.ForeignKeyConstraint(
            ["patient_id"], ["patients.id"], name=op.f("fk_prescriptions_patient_id_patients")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_prescriptions")),
        sa.UniqueConstraint("digest", name=op.f("uq_prescriptions_digest")),
        sa.UniqueConstraint("id", "patient_id", name=op.f("uq_prescriptions_id_patient_id")),
        sa.UniqueConstraint(
            "object_key", "object_version", name=op.f("uq_prescriptions_object_key_object_version")
        ),
    )
    op.create_index(
        op.f("ix_prescriptions_patient_id"), "prescriptions", ["patient_id"], unique=False
    )
    op.create_table(
        "quotes",
        sa.Column("conversation_id", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("sku", sa.String(length=32), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("unit_cents", sa.Integer(), nullable=False),
        sa.Column(
            "total_cents",
            sa.BigInteger(),
            sa.Computed(
                "quantity::bigint * unit_cents",
            ),
            nullable=False,
        ),
        sa.Column("state", sa.String(length=16), server_default="open", nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "state IN ('open', 'superseded', 'cancelled', 'confirmed', 'unavailable')",
            name=op.f("ck_quotes_valid_state"),
        ),
        sa.CheckConstraint(
            "version > 0 AND quantity > 0 AND unit_cents > 0", name=op.f("ck_quotes_positive_terms")
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"],
            ["conversations.id"],
            name=op.f("fk_quotes_conversation_id_conversations"),
        ),
        sa.ForeignKeyConstraint(["sku"], ["products.sku"], name=op.f("fk_quotes_sku_products")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quotes")),
        sa.UniqueConstraint(
            "conversation_id", "version", name=op.f("uq_quotes_conversation_id_version")
        ),
    )
    op.create_index(op.f("ix_quotes_sku"), "quotes", ["sku"], unique=False)
    op.create_index(
        "uq_open_quote",
        "quotes",
        ["conversation_id"],
        unique=True,
        postgresql_where=sa.text("state = 'open'"),
    )
    op.create_table(
        "registrations",
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("sender_key", sa.String(length=128), nullable=False),
        sa.Column("verified_by", sa.Uuid(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["patient_id"], ["patients.id"], name=op.f("fk_registrations_patient_id_patients")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_registrations")),
        sa.UniqueConstraint(
            "id",
            "patient_id",
            "business_id",
            "sender_key",
            name=op.f("uq_registrations_id_patient_id_business_id_sender_key"),
        ),
    )
    op.create_index(
        op.f("ix_registrations_patient_id"), "registrations", ["patient_id"], unique=False
    )
    op.create_index(
        "uq_active_sender",
        "registrations",
        ["business_id", "sender_key"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.create_table(
        "reports",
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("digest", sa.LargeBinary(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("octet_length(digest) = 32", name=op.f("ck_reports_sha256")),
        sa.ForeignKeyConstraint(
            ["patient_id"], ["patients.id"], name=op.f("fk_reports_patient_id_patients")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reports")),
        sa.UniqueConstraint("digest", name=op.f("uq_reports_digest")),
        sa.UniqueConstraint("id", "patient_id", name=op.f("uq_reports_id_patient_id")),
    )
    op.create_index(op.f("ix_reports_patient_id"), "reports", ["patient_id"], unique=False)
    op.create_table(
        "authorizations",
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("report_id", sa.Uuid(), nullable=False),
        sa.Column("prescription_id", sa.Uuid(), nullable=False),
        sa.Column("approved_by", sa.Uuid(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "expires_at IS NULL OR expires_at > created_at", name=op.f("ck_authorizations_expiry")
        ),
        sa.ForeignKeyConstraint(
            ["prescription_id", "patient_id"],
            ["prescriptions.id", "prescriptions.patient_id"],
            name=op.f("fk_authorizations_prescription_id_prescriptions"),
        ),
        sa.ForeignKeyConstraint(
            ["report_id", "patient_id"],
            ["reports.id", "reports.patient_id"],
            name=op.f("fk_authorizations_report_id_reports"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_authorizations")),
        sa.UniqueConstraint(
            "id", "report_id", "patient_id", name=op.f("uq_authorizations_id_report_id_patient_id")
        ),
    )
    op.create_index(
        op.f("ix_authorizations_prescription_id"),
        "authorizations",
        ["prescription_id"],
        unique=False,
    )
    op.create_index(
        "uq_active_report_grant",
        "authorizations",
        ["report_id"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.create_table(
        "orders",
        sa.Column("quote_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["quote_id"], ["quotes.id"], name=op.f("fk_orders_quote_id_quotes")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_orders")),
        sa.UniqueConstraint("quote_id", name=op.f("uq_orders_quote_id")),
    )
    op.create_table(
        "report_receipts",
        sa.Column("report_id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("registration_id", sa.Uuid(), nullable=False),
        sa.Column("inbox_id", sa.Uuid(), nullable=False),
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("sender_key", sa.String(length=128), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["inbox_id", "business_id", "sender_key"],
            ["inbox.id", "inbox.business_id", "inbox.sender_key"],
            name=op.f("fk_report_receipts_inbox_id_inbox"),
        ),
        sa.ForeignKeyConstraint(
            ["registration_id", "patient_id", "business_id", "sender_key"],
            [
                "registrations.id",
                "registrations.patient_id",
                "registrations.business_id",
                "registrations.sender_key",
            ],
            name=op.f("fk_report_receipts_registration_id_registrations"),
        ),
        sa.ForeignKeyConstraint(
            ["report_id", "patient_id"],
            ["reports.id", "reports.patient_id"],
            name=op.f("fk_report_receipts_report_id_reports"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_report_receipts")),
        sa.UniqueConstraint("inbox_id", name=op.f("uq_report_receipts_inbox_id")),
        sa.UniqueConstraint(
            "report_id",
            "patient_id",
            "inbox_id",
            name=op.f("uq_report_receipts_report_id_patient_id_inbox_id"),
        ),
        sa.UniqueConstraint("report_id", name=op.f("uq_report_receipts_report_id")),
    )
    op.create_index(
        op.f("ix_report_receipts_registration_id"),
        "report_receipts",
        ["registration_id"],
        unique=False,
    )
    op.create_table(
        "deliveries",
        sa.Column("authorization_id", sa.Uuid(), nullable=False),
        sa.Column("report_id", sa.Uuid(), nullable=False),
        sa.Column("patient_id", sa.Uuid(), nullable=False),
        sa.Column("inbox_id", sa.Uuid(), nullable=False),
        sa.Column("outbox_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["authorization_id", "report_id", "patient_id"],
            ["authorizations.id", "authorizations.report_id", "authorizations.patient_id"],
            name=op.f("fk_deliveries_authorization_id_authorizations"),
        ),
        sa.ForeignKeyConstraint(
            ["outbox_id", "inbox_id"],
            ["outbox.id", "outbox.inbox_id"],
            name=op.f("fk_deliveries_outbox_id_outbox"),
        ),
        sa.ForeignKeyConstraint(
            ["report_id", "patient_id", "inbox_id"],
            ["report_receipts.report_id", "report_receipts.patient_id", "report_receipts.inbox_id"],
            name=op.f("fk_deliveries_report_id_report_receipts"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_deliveries")),
        sa.UniqueConstraint("authorization_id", name=op.f("uq_deliveries_authorization_id")),
        sa.UniqueConstraint("outbox_id", name=op.f("uq_deliveries_outbox_id")),
        sa.UniqueConstraint("report_id", name=op.f("uq_deliveries_report_id")),
    )
    op.create_table(
        "reservations",
        sa.Column("order_id", sa.Uuid(), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["order_id"], ["orders.id"], name=op.f("fk_reservations_order_id_orders")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_reservations")),
        sa.UniqueConstraint("order_id", name=op.f("uq_reservations_order_id")),
    )
    # These snapshots are also referenced by pending and completed actions.
    op.execute("""
        CREATE FUNCTION reject_snapshot_change() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'immutable snapshot in %', TG_TABLE_NAME USING ERRCODE = '23514';
        END;
        $$
    """)
    for table, events in (
        ("audit_events", "UPDATE OR DELETE"),
        ("prescriptions", "UPDATE"),
        ("reports", "UPDATE"),
        ("quotes", "UPDATE OF conversation_id, version, sku, quantity, unit_cents"),
        ("registrations", "UPDATE OF patient_id, business_id, sender_key, verified_by"),
        (
            "authorizations",
            "UPDATE OF patient_id, report_id, prescription_id, approved_by, created_at, expires_at",
        ),
    ):
        op.execute(
            f"CREATE TRIGGER preserve_snapshot BEFORE {events} ON {table} "
            "FOR EACH ROW EXECUTE FUNCTION reject_snapshot_change()"
        )
    for table in ("registrations", "authorizations"):
        op.execute(
            f"CREATE TRIGGER preserve_revocation BEFORE UPDATE OF revoked_at ON {table} "
            "FOR EACH ROW WHEN (OLD.revoked_at IS NOT NULL) "
            "EXECUTE FUNCTION reject_snapshot_change()"
        )


def downgrade() -> None:
    op.drop_table("reservations")
    op.drop_table("deliveries")
    op.drop_index(op.f("ix_report_receipts_registration_id"), table_name="report_receipts")
    op.drop_table("report_receipts")
    op.drop_table("orders")
    op.drop_index(
        "uq_active_report_grant",
        table_name="authorizations",
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.drop_index(op.f("ix_authorizations_prescription_id"), table_name="authorizations")
    op.drop_table("authorizations")
    op.drop_index(op.f("ix_reports_patient_id"), table_name="reports")
    op.drop_table("reports")
    op.drop_index(
        "uq_active_sender",
        table_name="registrations",
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.drop_index(op.f("ix_registrations_patient_id"), table_name="registrations")
    op.drop_table("registrations")
    op.drop_index("uq_open_quote", table_name="quotes", postgresql_where=sa.text("state = 'open'"))
    op.drop_index(op.f("ix_quotes_sku"), table_name="quotes")
    op.drop_table("quotes")
    op.drop_index(op.f("ix_prescriptions_patient_id"), table_name="prescriptions")
    op.drop_table("prescriptions")
    op.drop_index("ix_outbox_queue", table_name="outbox")
    op.drop_index(op.f("ix_outbox_inbox_id"), table_name="outbox")
    op.drop_table("outbox")
    op.drop_table("inventory")
    op.drop_table("products")
    op.drop_table("patients")
    op.drop_index("ix_inbox_thread", table_name="inbox")
    op.drop_index("ix_inbox_queue", table_name="inbox")
    op.drop_table("inbox")
    op.drop_table("conversations")
    op.drop_index("ix_audit_trace", table_name="audit_events")
    op.drop_table("audit_events")
    op.execute("DROP FUNCTION reject_snapshot_change()")
