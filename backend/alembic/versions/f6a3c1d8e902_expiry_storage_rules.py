"""Expiry storage and rule tables

Revision ID: f6a3c1d8e902
Revises: d4e7b2f8c901
Create Date: 2026-12-12 01:25:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f6a3c1d8e902"
down_revision: str | None = "d4e7b2f8c901"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("stock_batches") as batch_op:
        batch_op.add_column(sa.Column("storage_type", sa.String(length=20), nullable=False, server_default="ambient"))
        batch_op.add_column(sa.Column("opened_on", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("opened_shelf_life_days", sa.Integer(), nullable=True))

    op.create_table(
        "expiry_rules",
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("warning_days", sa.Integer(), nullable=False),
        sa.Column("use_today_days", sa.Integer(), nullable=False),
        sa.Column("opened_shelf_life_days", sa.Integer(), nullable=True),
        sa.PrimaryKeyConstraint("category"),
    )
    op.create_table(
        "expiry_digests",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("owner_id", sa.String(length=36), nullable=False),
        sa.Column("digest_date", sa.Date(), nullable=False),
        sa.Column("batch_ids", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("owner_id", "digest_date", name="uq_expiry_digest_owner_date"),
    )
    op.create_index(op.f("ix_expiry_digests_owner_id"), "expiry_digests", ["owner_id"], unique=False)
    op.create_index(op.f("ix_expiry_digests_digest_date"), "expiry_digests", ["digest_date"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_expiry_digests_digest_date"), table_name="expiry_digests")
    op.drop_index(op.f("ix_expiry_digests_owner_id"), table_name="expiry_digests")
    op.drop_table("expiry_digests")
    op.drop_table("expiry_rules")
    with op.batch_alter_table("stock_batches") as batch_op:
        batch_op.drop_column("opened_shelf_life_days")
        batch_op.drop_column("opened_on")
        batch_op.drop_column("storage_type")
