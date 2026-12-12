"""Tourism service details, availability and reviews

Revision ID: p6e3f1a8b912
Revises: o5d2e0f7a811
Create Date: 2026-12-12 03:50:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "p6e3f1a8b912"
down_revision: str | None = "o5d2e0f7a811"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("tour_services") as batch_op:
        batch_op.add_column(sa.Column("duration", sa.String(length=80), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("inclusions", sa.JSON(), nullable=False, server_default="[]"))
        batch_op.add_column(sa.Column("exclusions", sa.JSON(), nullable=False, server_default="[]"))
        batch_op.add_column(sa.Column("languages", sa.JSON(), nullable=False, server_default="[]"))
        batch_op.add_column(sa.Column("meeting_point", sa.String(length=160), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("cancellation_policy", sa.String(length=500), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("photos", sa.JSON(), nullable=False, server_default="[]"))

    op.create_table(
        "tour_availability",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("service_id", sa.String(length=36), nullable=False),
        sa.Column("date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("capacity", sa.Integer(), nullable=False),
        sa.Column("blackout", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["service_id"], ["tour_services.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("service_id", "date", name="uq_tour_availability_service_date"),
    )
    op.create_index(op.f("ix_tour_availability_service_id"), "tour_availability", ["service_id"], unique=False)
    op.create_table(
        "tour_reviews",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("booking_id", sa.String(length=36), nullable=False),
        sa.Column("tourist_id", sa.String(length=36), nullable=False),
        sa.Column("stars", sa.Integer(), nullable=False),
        sa.Column("comment", sa.String(length=1000), nullable=False),
        sa.ForeignKeyConstraint(["booking_id"], ["tour_bookings.id"]),
        sa.ForeignKeyConstraint(["tourist_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_tour_reviews_booking_id"), "tour_reviews", ["booking_id"], unique=False)
    op.create_index(op.f("ix_tour_reviews_tourist_id"), "tour_reviews", ["tourist_id"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_tour_reviews_tourist_id"), table_name="tour_reviews")
    op.drop_index(op.f("ix_tour_reviews_booking_id"), table_name="tour_reviews")
    op.drop_table("tour_reviews")
    op.drop_index(op.f("ix_tour_availability_service_id"), table_name="tour_availability")
    op.drop_table("tour_availability")
    with op.batch_alter_table("tour_services") as batch_op:
        batch_op.drop_column("photos")
        batch_op.drop_column("cancellation_policy")
        batch_op.drop_column("meeting_point")
        batch_op.drop_column("languages")
        batch_op.drop_column("exclusions")
        batch_op.drop_column("inclusions")
        batch_op.drop_column("duration")
