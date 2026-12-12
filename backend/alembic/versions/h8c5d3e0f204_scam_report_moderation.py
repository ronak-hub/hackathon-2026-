"""Scam report moderation status

Revision ID: h8c5d3e0f204
Revises: g7b4c2d9f103
Create Date: 2026-12-12 01:55:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "h8c5d3e0f204"
down_revision: str | None = "g7b4c2d9f103"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("scam_reports") as batch_op:
        batch_op.add_column(sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"))
        batch_op.create_index(op.f("ix_scam_reports_status"), ["status"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("scam_reports") as batch_op:
        batch_op.drop_index(op.f("ix_scam_reports_status"))
        batch_op.drop_column("status")
