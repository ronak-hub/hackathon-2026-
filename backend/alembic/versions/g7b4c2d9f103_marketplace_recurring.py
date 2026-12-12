"""Marketplace recurring listing fields

Revision ID: g7b4c2d9f103
Revises: f6a3c1d8e902
Create Date: 2026-12-12 01:40:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "g7b4c2d9f103"
down_revision: str | None = "f6a3c1d8e902"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("waste_listings") as batch_op:
        batch_op.add_column(sa.Column("recurrence", sa.String(length=20), nullable=False, server_default="none"))
        batch_op.add_column(sa.Column("next_publish_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table("waste_listings") as batch_op:
        batch_op.drop_column("next_publish_at")
        batch_op.drop_column("recurrence")
