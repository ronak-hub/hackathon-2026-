"""Accessible banking guide metadata and progress

Revision ID: o5d2e0f7a811
Revises: n4c1d9e6f710
Create Date: 2026-12-12 03:35:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "o5d2e0f7a811"
down_revision: str | None = "n4c1d9e6f710"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("banking_guides") as batch_op:
        batch_op.add_column(sa.Column("estimated_time", sa.String(length=40), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("documents", sa.JSON(), nullable=False, server_default="[]"))
        batch_op.add_column(sa.Column("common_mistakes", sa.JSON(), nullable=False, server_default="[]"))
        batch_op.add_column(sa.Column("safety_tips", sa.JSON(), nullable=False, server_default="[]"))
    op.create_table(
        "banking_glossary",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("term", sa.String(length=80), nullable=False),
        sa.Column("definition", sa.Text(), nullable=False),
        sa.Column("language", sa.String(length=10), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("term"),
    )
    op.create_table(
        "guide_progress",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("slug", sa.String(length=80), nullable=False),
        sa.Column("completed", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "slug", name="uq_guide_progress_user_slug"),
    )
    op.create_index(op.f("ix_guide_progress_user_id"), "guide_progress", ["user_id"], unique=False)
    op.create_index(op.f("ix_guide_progress_slug"), "guide_progress", ["slug"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_guide_progress_slug"), table_name="guide_progress")
    op.drop_index(op.f("ix_guide_progress_user_id"), table_name="guide_progress")
    op.drop_table("guide_progress")
    op.drop_table("banking_glossary")
    with op.batch_alter_table("banking_guides") as batch_op:
        batch_op.drop_column("safety_tips")
        batch_op.drop_column("common_mistakes")
        batch_op.drop_column("documents")
        batch_op.drop_column("estimated_time")
