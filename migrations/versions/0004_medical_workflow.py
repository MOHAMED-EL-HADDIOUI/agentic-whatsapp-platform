"""Doctor accounts, versioned medical settings, explicit authorization states and delivery tracking.

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "doctors",
        sa.Column("username", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=150), nullable=False),
        sa.Column("token_hash", sa.LargeBinary(), nullable=False),
        sa.Column("role", sa.String(length=24), server_default="doctor", nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("octet_length(token_hash) = 32", name=op.f("ck_doctors_token_sha256")),
        sa.CheckConstraint("role IN ('doctor')", name=op.f("ck_doctors_role")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_doctors")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_doctors_token_hash")),
        sa.UniqueConstraint("username", name=op.f("uq_doctors_username")),
    )
    op.create_table(
        "medical_settings",
        sa.Column("business_id", sa.String(length=128), nullable=False),
        sa.Column("updated_by", sa.Uuid(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.CheckConstraint("version > 0", name=op.f("ck_medical_settings_positive_version")),
        sa.ForeignKeyConstraint(
            ["updated_by"], ["doctors.id"], name=op.f("fk_medical_settings_updated_by_doctors")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_medical_settings")),
        sa.UniqueConstraint("version", name=op.f("uq_medical_settings_version")),
    )
    op.create_index(
        op.f("ix_medical_settings_updated_by"), "medical_settings", ["updated_by"], unique=False
    )
    op.create_index(
        "uq_active_medical_config",
        "medical_settings",
        ["active"],
        unique=True,
        postgresql_where=sa.text("active IS TRUE"),
    )

    op.add_column("registrations", sa.Column("whatsapp_e164", sa.String(length=20), nullable=True))
    op.add_column("registrations", sa.Column("revoked_by", sa.Uuid(), nullable=True))
    op.add_column(
        "registrations", sa.Column("revocation_reason", sa.String(length=256), nullable=True)
    )
    op.create_check_constraint(
        "e164",
        "registrations",
        r"whatsapp_e164 IS NULL OR whatsapp_e164 ~ '^\+[1-9][0-9]{6,14}$'",
    )
    op.create_index(
        "uq_active_whatsapp_e164",
        "registrations",
        ["whatsapp_e164"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL AND whatsapp_e164 IS NOT NULL"),
    )
    op.create_index(
        "uq_active_patient_registration",
        "registrations",
        ["patient_id", "business_id"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.execute("DROP TRIGGER preserve_snapshot ON registrations")
    op.execute(
        "CREATE TRIGGER preserve_snapshot "
        "BEFORE UPDATE OF patient_id, business_id, sender_key, verified_by, whatsapp_e164 "
        "ON registrations FOR EACH ROW EXECUTE FUNCTION reject_snapshot_change()"
    )

    op.add_column("reports", sa.Column("byte_size", sa.Integer(), nullable=True))
    op.add_column(
        "reports", sa.Column("extracted_patient_key", sa.String(length=128), nullable=True)
    )
    op.create_check_constraint("positive_size", "reports", "byte_size IS NULL OR byte_size > 0")

    op.add_column(
        "prescriptions", sa.Column("version", sa.Integer(), server_default="1", nullable=False)
    )
    op.add_column("prescriptions", sa.Column("uploaded_by", sa.Uuid(), nullable=True))
    op.add_column("prescriptions", sa.Column("byte_size", sa.Integer(), nullable=True))
    op.create_check_constraint("positive_version", "prescriptions", "version > 0")
    op.create_check_constraint(
        "positive_size", "prescriptions", "byte_size IS NULL OR byte_size > 0"
    )
    op.create_unique_constraint(
        op.f("uq_prescriptions_patient_id_version"), "prescriptions", ["patient_id", "version"]
    )

    op.drop_constraint(
        op.f("fk_deliveries_authorization_id_authorizations"), "deliveries", type_="foreignkey"
    )
    op.drop_index(
        "uq_active_report_grant",
        table_name="authorizations",
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.alter_column("authorizations", "report_id", existing_type=sa.Uuid(), nullable=True)
    op.alter_column("authorizations", "approved_by", existing_type=sa.Uuid(), nullable=True)
    op.add_column("authorizations", sa.Column("created_by", sa.Uuid(), nullable=True))
    op.add_column(
        "authorizations",
        sa.Column("status", sa.String(length=24), server_default="authorized", nullable=False),
    )
    op.add_column(
        "authorizations", sa.Column("authorized_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("authorizations", sa.Column("revoked_by", sa.Uuid(), nullable=True))
    op.add_column(
        "authorizations", sa.Column("revocation_reason", sa.String(length=256), nullable=True)
    )
    op.add_column(
        "authorizations", sa.Column("superseded_by_prescription_id", sa.Uuid(), nullable=True)
    )
    op.create_unique_constraint(
        op.f("uq_authorizations_id_patient_id"), "authorizations", ["id", "patient_id"]
    )
    op.create_foreign_key(
        "fk_authorizations_superseded_by_prescriptions",
        "authorizations",
        "prescriptions",
        ["superseded_by_prescription_id", "patient_id"],
        ["id", "patient_id"],
    )
    op.create_check_constraint(
        "status",
        "authorizations",
        "status IN ('pending', 'authorized', 'revoked', 'superseded')",
    )
    op.create_check_constraint(
        "pending_fields",
        "authorizations",
        "status <> 'pending' OR (approved_by IS NULL AND authorized_at IS NULL "
        "AND revoked_at IS NULL)",
    )
    op.create_check_constraint(
        "approved_actor",
        "authorizations",
        "status <> 'authorized' OR approved_by IS NOT NULL",
    )
    op.create_check_constraint(
        "revoked_timestamp",
        "authorizations",
        "status NOT IN ('revoked', 'superseded') OR revoked_at IS NOT NULL",
    )
    op.create_index(
        "uq_active_report_grant",
        "authorizations",
        ["report_id"],
        unique=True,
        postgresql_where=sa.text(
            "revoked_at IS NULL AND report_id IS NOT NULL AND status = 'authorized'"
        ),
    )
    op.create_index(
        "uq_active_patient_grant",
        "authorizations",
        ["patient_id"],
        unique=True,
        postgresql_where=sa.text(
            "revoked_at IS NULL AND report_id IS NULL AND status = 'authorized'"
        ),
    )
    op.create_index(
        "uq_prescription_patient_grant",
        "authorizations",
        ["prescription_id"],
        unique=True,
        postgresql_where=sa.text("report_id IS NULL"),
    )
    op.execute("DROP TRIGGER preserve_snapshot ON authorizations")
    op.execute(
        "CREATE TRIGGER preserve_snapshot "
        "BEFORE UPDATE OF patient_id, report_id, prescription_id, created_at, expires_at "
        "ON authorizations FOR EACH ROW EXECUTE FUNCTION reject_snapshot_change()"
    )
    op.execute("""
        CREATE FUNCTION guard_authorization_transition() RETURNS trigger
        LANGUAGE plpgsql AS $$
        BEGIN
            IF OLD.approved_by IS NOT NULL AND NEW.approved_by IS DISTINCT FROM OLD.approved_by THEN
                RAISE EXCEPTION 'immutable snapshot in authorizations' USING ERRCODE = '23514';
            END IF;
            IF OLD.authorized_at IS NOT NULL
                AND NEW.authorized_at IS DISTINCT FROM OLD.authorized_at THEN
                RAISE EXCEPTION 'immutable snapshot in authorizations' USING ERRCODE = '23514';
            END IF;
            IF OLD.revoked_at IS NOT NULL AND (
                NEW.revoked_at IS DISTINCT FROM OLD.revoked_at
                OR NEW.status IS DISTINCT FROM OLD.status
                OR NEW.revoked_by IS DISTINCT FROM OLD.revoked_by
                OR NEW.revocation_reason IS DISTINCT FROM OLD.revocation_reason
                OR NEW.superseded_by_prescription_id IS DISTINCT FROM
                    OLD.superseded_by_prescription_id
            ) THEN
                RAISE EXCEPTION 'immutable snapshot in authorizations' USING ERRCODE = '23514';
            END IF;
            IF OLD.status = 'authorized' AND NEW.status = 'pending' THEN
                RAISE EXCEPTION 'immutable snapshot in authorizations' USING ERRCODE = '23514';
            END IF;
            RETURN NEW;
        END;
        $$
    """)
    op.execute(
        "CREATE TRIGGER guard_authorization_state BEFORE UPDATE ON authorizations "
        "FOR EACH ROW EXECUTE FUNCTION guard_authorization_transition()"
    )

    op.add_column("deliveries", sa.Column("prescription_id", sa.Uuid(), nullable=True))
    op.add_column("deliveries", sa.Column("registration_id", sa.Uuid(), nullable=True))
    op.add_column("deliveries", sa.Column("idempotency_key", sa.String(length=160), nullable=True))
    op.add_column(
        "deliveries",
        sa.Column("status", sa.String(length=16), server_default="PENDING", nullable=False),
    )
    op.add_column(
        "deliveries", sa.Column("attempts", sa.Integer(), server_default="0", nullable=False)
    )
    op.add_column(
        "deliveries", sa.Column("provider_message_id", sa.String(length=256), nullable=True)
    )
    op.add_column("deliveries", sa.Column("failure_reason", sa.String(length=64), nullable=True))
    op.add_column("deliveries", sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("deliveries", sa.Column("reconciled_by", sa.Uuid(), nullable=True))
    op.add_column(
        "deliveries", sa.Column("reconciled_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "deliveries", sa.Column("reconciliation_outcome", sa.String(length=32), nullable=True)
    )
    op.add_column(
        "deliveries", sa.Column("reconciliation_note", sa.String(length=256), nullable=True)
    )
    op.create_foreign_key(
        op.f("fk_deliveries_authorization_id_authorizations"),
        "deliveries",
        "authorizations",
        ["authorization_id", "patient_id"],
        ["id", "patient_id"],
    )
    op.create_foreign_key(
        "fk_deliveries_prescription_id_prescriptions",
        "deliveries",
        "prescriptions",
        ["prescription_id", "patient_id"],
        ["id", "patient_id"],
    )
    op.create_foreign_key(
        op.f("fk_deliveries_registration_id_registrations"),
        "deliveries",
        "registrations",
        ["registration_id"],
        ["id"],
    )
    op.create_unique_constraint(
        op.f("uq_deliveries_idempotency_key"), "deliveries", ["idempotency_key"]
    )
    op.create_unique_constraint(
        op.f("uq_deliveries_provider_message_id"), "deliveries", ["provider_message_id"]
    )
    op.create_check_constraint(
        "status",
        "deliveries",
        "status IN ('PENDING', 'PROCESSING', 'SENT', 'FAILED', 'UNKNOWN')",
    )
    op.create_check_constraint("attempts", "deliveries", "attempts >= 0")
    op.create_check_constraint(
        "reconciliation_outcome",
        "deliveries",
        "reconciliation_outcome IS NULL OR "
        "reconciliation_outcome IN ('confirmed_sent', 'confirmed_not_sent')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_deliveries_reconciliation_outcome"), "deliveries", type_="check")
    op.drop_constraint(op.f("ck_deliveries_attempts"), "deliveries", type_="check")
    op.drop_constraint(op.f("ck_deliveries_status"), "deliveries", type_="check")
    op.drop_constraint(op.f("uq_deliveries_provider_message_id"), "deliveries", type_="unique")
    op.drop_constraint(op.f("uq_deliveries_idempotency_key"), "deliveries", type_="unique")
    op.drop_constraint(
        op.f("fk_deliveries_registration_id_registrations"), "deliveries", type_="foreignkey"
    )
    op.drop_constraint(
        "fk_deliveries_prescription_id_prescriptions", "deliveries", type_="foreignkey"
    )
    op.drop_constraint(
        op.f("fk_deliveries_authorization_id_authorizations"), "deliveries", type_="foreignkey"
    )
    for col in (
        "reconciliation_note",
        "reconciliation_outcome",
        "reconciled_at",
        "reconciled_by",
        "sent_at",
        "failure_reason",
        "provider_message_id",
        "attempts",
        "status",
        "idempotency_key",
        "registration_id",
        "prescription_id",
    ):
        op.drop_column("deliveries", col)

    op.execute("DROP TRIGGER guard_authorization_state ON authorizations")
    op.execute("DROP FUNCTION guard_authorization_transition()")
    op.execute("DROP TRIGGER preserve_snapshot ON authorizations")
    op.execute(
        "CREATE TRIGGER preserve_snapshot "
        "BEFORE UPDATE OF patient_id, report_id, prescription_id, approved_by, "
        "created_at, expires_at ON authorizations FOR EACH ROW "
        "EXECUTE FUNCTION reject_snapshot_change()"
    )
    op.drop_index("uq_prescription_patient_grant", table_name="authorizations")
    op.drop_index("uq_active_patient_grant", table_name="authorizations")
    op.drop_index("uq_active_report_grant", table_name="authorizations")
    op.drop_constraint(op.f("ck_authorizations_revoked_timestamp"), "authorizations", type_="check")
    op.drop_constraint(op.f("ck_authorizations_approved_actor"), "authorizations", type_="check")
    op.drop_constraint(op.f("ck_authorizations_pending_fields"), "authorizations", type_="check")
    op.drop_constraint(op.f("ck_authorizations_status"), "authorizations", type_="check")
    op.drop_constraint(
        "fk_authorizations_superseded_by_prescriptions", "authorizations", type_="foreignkey"
    )
    op.drop_constraint(op.f("uq_authorizations_id_patient_id"), "authorizations", type_="unique")
    for col in (
        "superseded_by_prescription_id",
        "revocation_reason",
        "revoked_by",
        "authorized_at",
        "status",
        "created_by",
    ):
        op.drop_column("authorizations", col)
    op.alter_column("authorizations", "approved_by", existing_type=sa.Uuid(), nullable=False)
    op.alter_column("authorizations", "report_id", existing_type=sa.Uuid(), nullable=False)
    op.create_index(
        "uq_active_report_grant",
        "authorizations",
        ["report_id"],
        unique=True,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )
    op.create_foreign_key(
        op.f("fk_deliveries_authorization_id_authorizations"),
        "deliveries",
        "authorizations",
        ["authorization_id", "report_id", "patient_id"],
        ["id", "report_id", "patient_id"],
    )

    op.drop_constraint(op.f("uq_prescriptions_patient_id_version"), "prescriptions", type_="unique")
    op.drop_constraint(op.f("ck_prescriptions_positive_size"), "prescriptions", type_="check")
    op.drop_constraint(op.f("ck_prescriptions_positive_version"), "prescriptions", type_="check")
    op.drop_column("prescriptions", "byte_size")
    op.drop_column("prescriptions", "uploaded_by")
    op.drop_column("prescriptions", "version")

    op.drop_constraint(op.f("ck_reports_positive_size"), "reports", type_="check")
    op.drop_column("reports", "extracted_patient_key")
    op.drop_column("reports", "byte_size")

    op.execute("DROP TRIGGER preserve_snapshot ON registrations")
    op.execute(
        "CREATE TRIGGER preserve_snapshot "
        "BEFORE UPDATE OF patient_id, business_id, sender_key, verified_by "
        "ON registrations FOR EACH ROW EXECUTE FUNCTION reject_snapshot_change()"
    )
    op.drop_index("uq_active_patient_registration", table_name="registrations")
    op.drop_index("uq_active_whatsapp_e164", table_name="registrations")
    op.drop_constraint(op.f("ck_registrations_e164"), "registrations", type_="check")
    op.drop_column("registrations", "revocation_reason")
    op.drop_column("registrations", "revoked_by")
    op.drop_column("registrations", "whatsapp_e164")

    op.drop_index("uq_active_medical_config", table_name="medical_settings")
    op.drop_index(op.f("ix_medical_settings_updated_by"), table_name="medical_settings")
    op.drop_table("medical_settings")
    op.drop_table("doctors")
