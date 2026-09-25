"""add image_url to messages

Revision ID: c1d2e3f4a5b6
Revises: b4c9e8d7f6a5
Create Date: 2026-08-20 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = 'c1d2e3f4a5b6'
down_revision = 'b4c9e8d7f6a5'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('messages', sa.Column('image_url', sa.String(length=1024), nullable=True))


def downgrade() -> None:
    op.drop_column('messages', 'image_url')
