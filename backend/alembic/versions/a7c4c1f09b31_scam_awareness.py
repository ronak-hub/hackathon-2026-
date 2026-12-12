"""Scam awareness lessons and reporting

Revision ID: a7c4c1f09b31
Revises: 4f5bd6cf42a4
Create Date: 2026-12-12 00:28:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a7c4c1f09b31"
down_revision: str | None = "4f5bd6cf42a4"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "scam_quiz_attempts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("lesson_slug", sa.String(length=80), nullable=False),
        sa.Column("score", sa.Integer(), nullable=False),
        sa.Column("answers", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_scam_quiz_attempts_user_id"), "scam_quiz_attempts", ["user_id"], unique=False)
    op.create_index(op.f("ix_scam_quiz_attempts_lesson_slug"), "scam_quiz_attempts", ["lesson_slug"], unique=False)

    op.create_table(
        "scam_identifiers",
        sa.Column("identifier_hash", sa.String(length=64), nullable=False),
        sa.Column("identifier_type", sa.String(length=20), nullable=False),
        sa.Column("report_count", sa.Integer(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("identifier_hash"),
    )

    op.create_table(
        "scam_reports",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("reporter_id", sa.String(length=36), nullable=False),
        sa.Column("category", sa.String(length=40), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("identifier_hash", sa.String(length=64), nullable=True),
        sa.Column("identifier_type", sa.String(length=20), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["reporter_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_scam_reports_reporter_id"), "scam_reports", ["reporter_id"], unique=False)
    op.create_index(op.f("ix_scam_reports_identifier_hash"), "scam_reports", ["identifier_hash"], unique=False)

    op.create_table(
        "scam_alerts",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("author_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("region", sa.String(length=120), nullable=False),
        sa.Column("published", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["author_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_scam_alerts_author_id"), "scam_alerts", ["author_id"], unique=False)
    op.create_index(op.f("ix_scam_alerts_published"), "scam_alerts", ["published"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_scam_alerts_published"), table_name="scam_alerts")
    op.drop_index(op.f("ix_scam_alerts_author_id"), table_name="scam_alerts")
    op.drop_table("scam_alerts")
    op.drop_index(op.f("ix_scam_reports_identifier_hash"), table_name="scam_reports")
    op.drop_index(op.f("ix_scam_reports_reporter_id"), table_name="scam_reports")
    op.drop_table("scam_reports")
    op.drop_table("scam_identifiers")
    op.drop_index(op.f("ix_scam_quiz_attempts_lesson_slug"), table_name="scam_quiz_attempts")
    op.drop_index(op.f("ix_scam_quiz_attempts_user_id"), table_name="scam_quiz_attempts")
    op.drop_table("scam_quiz_attempts")
