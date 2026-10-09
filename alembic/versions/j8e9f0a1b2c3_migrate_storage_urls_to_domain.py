"""migrate storage URLs from the public IP to the domain

Revision ID: j8e9f0a1b2c3
Revises: i7d8e9f0a1b2
Create Date: 2026-10-09 00:00:00.000000
"""

from alembic import op
import sqlalchemy as sa


revision = "j8e9f0a1b2c3"
down_revision = "i7d8e9f0a1b2"
branch_labels = None
depends_on = None

OLD_STORAGE_URL = "https://129.101.114.62/storage"
NEW_STORAGE_URL = "https://hassomeonesomethingtoeat.fyi/storage"


def _replace_scalar_urls(old_url: str, new_url: str) -> None:
    parameters = {"old_url": old_url, "new_url": new_url}
    for table_name, column_name in (("profiles", "avatar_url"), ("messages", "image_url")):
        op.execute(
            sa.text(
                f"""
                UPDATE {table_name}
                SET {column_name} = :new_url || substring({column_name} FROM char_length(:old_url) + 1)
                WHERE {column_name} LIKE :old_url || '/%'
                """
            ).bindparams(**parameters)
        )


def _replace_item_urls(old_url: str, new_url: str) -> None:
    op.execute(
        sa.text(
            """
            UPDATE items
            SET images = ARRAY(
                SELECT CASE
                    WHEN image_url LIKE :old_url || '/%'
                    THEN :new_url || substring(image_url FROM char_length(:old_url) + 1)
                    ELSE image_url
                END
                FROM unnest(images) WITH ORDINALITY AS image(image_url, position)
                ORDER BY position
            )
            WHERE EXISTS (
                SELECT 1
                FROM unnest(images) AS image_url
                WHERE image_url LIKE :old_url || '/%'
            )
            """
        ).bindparams(old_url=old_url, new_url=new_url)
    )


def upgrade() -> None:
    _replace_item_urls(OLD_STORAGE_URL, NEW_STORAGE_URL)
    _replace_scalar_urls(OLD_STORAGE_URL, NEW_STORAGE_URL)


def downgrade() -> None:
    _replace_item_urls(NEW_STORAGE_URL, OLD_STORAGE_URL)
    _replace_scalar_urls(NEW_STORAGE_URL, OLD_STORAGE_URL)
