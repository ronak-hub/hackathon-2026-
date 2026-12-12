"""Group order tiers, payments and transparency

Revision ID: m3b0c8d5e609
Revises: l2a9b7c4d508
Create Date: 2026-12-12 03:05:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "m3b0c8d5e609"
down_revision: str | None = "l2a9b7c4d508"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("group_orders") as batch_op:
        batch_op.add_column(sa.Column("delivery_date", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("delivery_location", sa.String(length=160), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("supplier_name", sa.String(length=160), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("refund_terms", sa.String(length=500), nullable=False, server_default=""))

    op.create_table(
        "group_order_tiers",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("order_id", sa.String(length=36), nullable=False),
        sa.Column("min_qty", sa.Float(), nullable=False),
        sa.Column("unit_price", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(["order_id"], ["group_orders.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_group_order_tiers_order_id"), "group_order_tiers", ["order_id"], unique=False)
    op.create_table(
        "group_order_payments",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("order_id", sa.String(length=36), nullable=False),
        sa.Column("member_id", sa.String(length=36), nullable=False),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("mode", sa.String(length=20), nullable=False),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["order_id"], ["group_orders.id"]),
        sa.ForeignKeyConstraint(["member_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_group_order_payments_order_id"), "group_order_payments", ["order_id"], unique=False)
    op.create_index(op.f("ix_group_order_payments_member_id"), "group_order_payments", ["member_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_group_order_payments_member_id"), table_name="group_order_payments")
    op.drop_index(op.f("ix_group_order_payments_order_id"), table_name="group_order_payments")
    op.drop_table("group_order_payments")
    op.drop_index(op.f("ix_group_order_tiers_order_id"), table_name="group_order_tiers")
    op.drop_table("group_order_tiers")
    with op.batch_alter_table("group_orders") as batch_op:
        batch_op.drop_column("refund_terms")
        batch_op.drop_column("supplier_name")
        batch_op.drop_column("delivery_location")
        batch_op.drop_column("delivery_date")
