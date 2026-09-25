"""add password hash for local authentication

Revision ID: f4a5b6c7d8e9
Revises: e3f4a5b6c7d8
"""

import sqlalchemy as sa
from alembic import op

revision = "f4a5b6c7d8e9"
down_revision = "e3f4a5b6c7d8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column("profiles", "firebase_uid", new_column_name="auth_id")
    op.add_column("profiles", sa.Column("password_hash", sa.String(length=255), nullable=True))


def downgrade() -> None:
    op.drop_column("profiles", "password_hash")
    op.alter_column("profiles", "auth_id", new_column_name="firebase_uid")
