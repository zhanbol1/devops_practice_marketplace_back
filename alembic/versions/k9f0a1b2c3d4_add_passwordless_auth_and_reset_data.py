"""add passwordless authentication and reset application data

Revision ID: k9f0a1b2c3d4
Revises: j8e9f0a1b2c3
Create Date: 2026-10-10 00:00:00.000000
"""

import os

from alembic import context, op
from minio import Minio
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "k9f0a1b2c3d4"
down_revision = "j8e9f0a1b2c3"
branch_labels = None
depends_on = None


def _clear_marketplace_storage() -> None:
    if context.is_offline_mode():
        return
    bucket = os.getenv("S3_BUCKET", "marketplace")
    client = Minio(
        os.getenv("S3_ENDPOINT", "storage:8333"),
        access_key=os.getenv("S3_ACCESS_KEY", "localaccess"),
        secret_key=os.getenv("S3_SECRET_KEY", "localsecret"),
        secure=os.getenv("S3_SECURE", "false").lower() in ("1", "true", "yes"),
    )
    if client.bucket_exists(bucket):
        for stored_object in client.list_objects(bucket, recursive=True):
            client.remove_object(bucket, stored_object.object_name)


def upgrade() -> None:
    op.create_table(
        "email_login_challenges",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("attempts_remaining", sa.Integer(), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_email_login_challenges_email", "email_login_challenges", ["email"])
    # This release intentionally starts the passwordless marketplace with no
    # legacy accounts or user-owned data. Foreign-key cascades remove listings,
    # favorites, chats, and messages.
    op.execute("TRUNCATE TABLE profiles CASCADE")
    _clear_marketplace_storage()


def downgrade() -> None:
    op.drop_index("ix_email_login_challenges_email", table_name="email_login_challenges")
    op.drop_table("email_login_challenges")
