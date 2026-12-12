"""Inventory catalogue metadata

Revision ID: 3c5b9f3d1a11
Revises: a7c4c1f09b31
Create Date: 2026-12-12 00:55:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "3c5b9f3d1a11"
down_revision: str | None = "a7c4c1f09b31"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("products") as batch_op:
        batch_op.add_column(sa.Column("barcode", sa.String(length=80), nullable=True))
        batch_op.add_column(sa.Column("mrp", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("cost_price", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("selling_price", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("image_url", sa.String(length=500), nullable=True))
        batch_op.add_column(sa.Column("supplier_id", sa.String(length=36), nullable=True))
        batch_op.create_foreign_key("fk_products_supplier_id_vendors", "vendors", ["supplier_id"], ["id"])


def downgrade() -> None:
    with op.batch_alter_table("products") as batch_op:
        batch_op.drop_constraint("fk_products_supplier_id_vendors", type_="foreignkey")
        batch_op.drop_column("supplier_id")
        batch_op.drop_column("image_url")
        batch_op.drop_column("selling_price")
        batch_op.drop_column("cost_price")
        batch_op.drop_column("mrp")
        batch_op.drop_column("barcode")
