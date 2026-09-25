"""remove obsolete Firebase messaging token

Revision ID: g5b6c7d8e9f0
Revises: f4a5b6c7d8e9
"""

import sqlalchemy as sa
from alembic import op

revision = "g5b6c7d8e9f0"
down_revision = "f4a5b6c7d8e9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_column("profiles", "fcm_token")


def downgrade() -> None:
    op.add_column("profiles", sa.Column("fcm_token", sa.String(length=255), nullable=True))
