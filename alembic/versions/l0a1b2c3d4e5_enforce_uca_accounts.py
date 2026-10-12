"""remove accounts outside the allowed email domain

Revision ID: l0a1b2c3d4e5
Revises: k9f0a1b2c3d4
Create Date: 2026-10-12 00:00:00.000000
"""

from alembic import op


revision = "l0a1b2c3d4e5"
down_revision = "k9f0a1b2c3d4"
branch_labels = None
depends_on = None

ADMIN_EMAIL = "uca_marketplace_admin@admin.com"


def upgrade() -> None:
    # Profile relationships already use ON DELETE CASCADE, so content owned by
    # removed accounts is cleaned up by the database as part of this migration.
    op.execute(
        f"DELETE FROM profiles WHERE lower(email) <> '{ADMIN_EMAIL}' AND lower(email) NOT LIKE '%@ucentralasia.org'"
    )
    op.execute(
        f"DELETE FROM email_login_challenges "
        f"WHERE lower(email) <> '{ADMIN_EMAIL}' "
        "AND lower(email) NOT LIKE '%@ucentralasia.org'"
    )


def downgrade() -> None:
    # Deleted user data cannot be reconstructed.
    pass
