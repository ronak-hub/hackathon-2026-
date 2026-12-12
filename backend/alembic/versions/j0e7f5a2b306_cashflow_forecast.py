"""Cash-flow recurring bills and forecasts

Revision ID: j0e7f5a2b306
Revises: i9d6e4f1a205
Create Date: 2026-12-12 02:20:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "j0e7f5a2b306"
down_revision: str | None = "i9d6e4f1a205"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "cashflow_recurring_items",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("owner_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("type", sa.String(length=20), nullable=False),
        sa.Column("amount", sa.Float(), nullable=False),
        sa.Column("category", sa.String(length=80), nullable=False),
        sa.Column("next_due", sa.DateTime(timezone=True), nullable=False),
        sa.Column("frequency_days", sa.Integer(), nullable=False),
        sa.Column("active", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_cashflow_recurring_items_owner_id"), "cashflow_recurring_items", ["owner_id"], unique=False)
    op.create_table(
        "cashflow_forecast_snapshots",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("owner_id", sa.String(length=36), nullable=False),
        sa.Column("days", sa.Integer(), nullable=False),
        sa.Column("opening_balance", sa.Float(), nullable=False),
        sa.Column("projected_balance", sa.Float(), nullable=False),
        sa.Column("gap_days", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_cashflow_forecast_snapshots_owner_id"), "cashflow_forecast_snapshots", ["owner_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_cashflow_forecast_snapshots_owner_id"), table_name="cashflow_forecast_snapshots")
    op.drop_table("cashflow_forecast_snapshots")
    op.drop_index(op.f("ix_cashflow_recurring_items_owner_id"), table_name="cashflow_recurring_items")
    op.drop_table("cashflow_recurring_items")
