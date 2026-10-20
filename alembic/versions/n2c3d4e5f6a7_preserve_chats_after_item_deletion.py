"""Preserve chats after listing deletion and mark deleted message images.

Revision ID: n2c3d4e5f6a7
Revises: m1b2c3d4e5f6
"""

import sqlalchemy as sa

from alembic import op

revision = "n2c3d4e5f6a7"
down_revision = "m1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("chat_rooms_item_id_fkey", "chat_rooms", type_="foreignkey")
    op.alter_column("chat_rooms", "item_id", existing_type=sa.UUID(), nullable=True)
    op.create_foreign_key(
        "chat_rooms_item_id_fkey", "chat_rooms", "items", ["item_id"], ["id"], ondelete="SET NULL"
    )
    op.add_column("messages", sa.Column("image_deleted", sa.Boolean(), server_default=sa.false(), nullable=False))


def downgrade() -> None:
    # Refuse a rollback that would require deleting preserved conversations.
    op.execute(
        "DO $$ BEGIN IF EXISTS (SELECT 1 FROM chat_rooms WHERE item_id IS NULL) THEN "
        "RAISE EXCEPTION 'Cannot downgrade while chats with deleted listings exist'; "
        "END IF; END; $$"
    )
    op.drop_column("messages", "image_deleted")
    op.drop_constraint("chat_rooms_item_id_fkey", "chat_rooms", type_="foreignkey")
    op.alter_column("chat_rooms", "item_id", existing_type=sa.UUID(), nullable=False)
    op.create_foreign_key(
        "chat_rooms_item_id_fkey", "chat_rooms", "items", ["item_id"], ["id"], ondelete="CASCADE"
    )
