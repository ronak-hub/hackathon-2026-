"""Inventory bill scan jobs

Revision ID: d4e7b2f8c901
Revises: 3c5b9f3d1a11
Create Date: 2026-12-12 01:10:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d4e7b2f8c901"
down_revision: str | None = "3c5b9f3d1a11"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "bill_scans",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("owner_id", sa.String(length=36), nullable=False),
        sa.Column("ocr_text", sa.Text(), nullable=False),
        sa.Column("parsed_items", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_bill_scans_owner_id"), "bill_scans", ["owner_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_bill_scans_owner_id"), table_name="bill_scans")
    op.drop_table("bill_scans")
