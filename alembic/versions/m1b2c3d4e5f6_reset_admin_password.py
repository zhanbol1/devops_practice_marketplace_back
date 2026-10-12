"""reset the reserved admin password once

Revision ID: m1b2c3d4e5f6
Revises: l0a1b2c3d4e5
Create Date: 2026-10-12 00:00:00.000000
"""

from alembic import op


revision = "m1b2c3d4e5f6"
down_revision = "l0a1b2c3d4e5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # A null hash puts an existing admin back into first-password setup mode.
    # The next submitted password is immediately stored as an Argon2 hash.
    op.execute("UPDATE profiles SET password_hash = NULL WHERE lower(email) = 'uca_marketplace_admin@admin.com'")


def downgrade() -> None:
    # The previous password hash cannot be reconstructed.
    pass
