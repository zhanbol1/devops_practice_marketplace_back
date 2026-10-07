"""add item image positions

Revision ID: h6c7d8e9f0a1
Revises: g5b6c7d8e9f0
Create Date: 2026-10-07 00:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "h6c7d8e9f0a1"
down_revision = "g5b6c7d8e9f0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "items",
        sa.Column(
            "image_positions",
            sa.JSON(),
            nullable=False,
            server_default=sa.text("'[]'::json"),
        ),
    )
    op.alter_column("items", "image_positions", server_default=None)


def downgrade() -> None:
    op.drop_column("items", "image_positions")
