"""Add doctor contact phone number separate from Meta WhatsApp Business Phone Number ID.

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "medical_settings",
        sa.Column("doctor_contact_e164", sa.String(length=20), nullable=True),
    )
    op.create_check_constraint(
        "doctor_contact_e164",
        "medical_settings",
        r"doctor_contact_e164 IS NULL OR doctor_contact_e164 ~ '^\+[1-9][0-9]{6,14}$'",
    )


def downgrade() -> None:
    op.drop_constraint("doctor_contact_e164", "medical_settings", type_="check")
    op.drop_column("medical_settings", "doctor_contact_e164")
