"""Fair price source and location fields

Revision ID: l2a9b7c4d508
Revises: k1f8a6b3c407
Create Date: 2026-12-12 02:50:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "l2a9b7c4d508"
down_revision: str | None = "k1f8a6b3c407"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("price_listings") as batch_op:
        batch_op.add_column(sa.Column("lat", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("lng", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("source", sa.String(length=20), nullable=False, server_default="shop"))
        batch_op.add_column(sa.Column("is_community", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch_op.add_column(sa.Column("is_verified", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    with op.batch_alter_table("price_listings") as batch_op:
        batch_op.drop_column("is_verified")
        batch_op.drop_column("is_community")
        batch_op.drop_column("source")
        batch_op.drop_column("lng")
        batch_op.drop_column("lat")
