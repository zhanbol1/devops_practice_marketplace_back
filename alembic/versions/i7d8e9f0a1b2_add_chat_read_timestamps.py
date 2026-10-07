"""add chat read timestamps

Revision ID: i7d8e9f0a1b2
Revises: h6c7d8e9f0a1
Create Date: 2026-10-07 00:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "i7d8e9f0a1b2"
down_revision = "h6c7d8e9f0a1"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("chat_rooms", sa.Column("buyer_last_read_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("chat_rooms", sa.Column("seller_last_read_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("chat_rooms", "seller_last_read_at")
    op.drop_column("chat_rooms", "buyer_last_read_at")
