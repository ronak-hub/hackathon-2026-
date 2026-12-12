"""Job matching profile and training fields

Revision ID: n4c1d9e6f710
Revises: m3b0c8d5e609
Create Date: 2026-12-12 03:20:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "n4c1d9e6f710"
down_revision: str | None = "m3b0c8d5e609"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("seeker_profiles") as batch_op:
        batch_op.add_column(sa.Column("education", sa.String(length=160), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("availability", sa.String(length=40), nullable=False, server_default="full_time"))
        batch_op.add_column(sa.Column("expected_wage", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("radius_km", sa.Float(), nullable=False, server_default="10"))
    with op.batch_alter_table("job_posts") as batch_op:
        batch_op.add_column(sa.Column("languages", sa.JSON(), nullable=False, server_default="[]"))
        batch_op.add_column(sa.Column("hours", sa.String(length=80), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("location", sa.String(length=160), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("openings", sa.Integer(), nullable=False, server_default="1"))
        batch_op.add_column(sa.Column("deadline", sa.DateTime(timezone=True), nullable=True))
        batch_op.add_column(sa.Column("fee_required", sa.Boolean(), nullable=False, server_default=sa.false()))
        batch_op.add_column(sa.Column("scam_flagged", sa.Boolean(), nullable=False, server_default=sa.false()))

    op.create_table(
        "training_resources",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=160), nullable=False),
        sa.Column("provider", sa.String(length=160), nullable=False),
        sa.Column("skills", sa.JSON(), nullable=False),
        sa.Column("url", sa.String(length=500), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )


def downgrade() -> None:
    op.drop_table("training_resources")
    with op.batch_alter_table("job_posts") as batch_op:
        batch_op.drop_column("scam_flagged")
        batch_op.drop_column("fee_required")
        batch_op.drop_column("deadline")
        batch_op.drop_column("openings")
        batch_op.drop_column("location")
        batch_op.drop_column("hours")
        batch_op.drop_column("languages")
    with op.batch_alter_table("seeker_profiles") as batch_op:
        batch_op.drop_column("radius_km")
        batch_op.drop_column("expected_wage")
        batch_op.drop_column("availability")
        batch_op.drop_column("education")
