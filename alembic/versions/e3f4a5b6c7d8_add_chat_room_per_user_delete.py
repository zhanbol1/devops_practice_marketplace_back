"""add per-user delete timestamps to chat_rooms

Revision ID: e3f4a5b6c7d8
Revises: d2e3f4a5b6c7
Create Date: 2026-08-27 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'e3f4a5b6c7d8'
down_revision = 'd2e3f4a5b6c7'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('chat_rooms', sa.Column('buyer_deleted_at', sa.DateTime(timezone=True), nullable=True))
    op.add_column('chat_rooms', sa.Column('seller_deleted_at', sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column('chat_rooms', 'seller_deleted_at')
    op.drop_column('chat_rooms', 'buyer_deleted_at')
