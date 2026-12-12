"""Vendor discovery profile and lifecycle

Revision ID: i9d6e4f1a205
Revises: h8c5d3e0f204
Create Date: 2026-12-12 02:05:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "i9d6e4f1a205"
down_revision: str | None = "h8c5d3e0f204"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("vendors") as batch_op:
        batch_op.add_column(sa.Column("services", sa.JSON(), nullable=False, server_default="[]"))
        batch_op.add_column(sa.Column("price_min", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("price_max", sa.Float(), nullable=True))
        batch_op.add_column(sa.Column("area", sa.String(length=120), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("radius_km", sa.Float(), nullable=False, server_default="10"))
        batch_op.add_column(sa.Column("hours", sa.JSON(), nullable=False, server_default="{}"))
        batch_op.add_column(sa.Column("languages", sa.JSON(), nullable=False, server_default="[]"))
        batch_op.add_column(sa.Column("whatsapp", sa.String(length=20), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("social_links", sa.JSON(), nullable=False, server_default="{}"))
        batch_op.add_column(sa.Column("is_open", sa.Boolean(), nullable=False, server_default=sa.true()))
        batch_op.add_column(sa.Column("verification_status", sa.String(length=20), nullable=False, server_default="pending"))

    op.create_table(
        "vendor_favourites",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("vendor_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["vendor_id"], ["vendors.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("vendor_id", "user_id", name="uq_vendor_favourite"),
    )
    op.create_index(op.f("ix_vendor_favourites_vendor_id"), "vendor_favourites", ["vendor_id"], unique=False)
    op.create_index(op.f("ix_vendor_favourites_user_id"), "vendor_favourites", ["user_id"], unique=False)
    op.create_table(
        "vendor_leads",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("vendor_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("lead_type", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["vendor_id"], ["vendors.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_vendor_leads_vendor_id"), "vendor_leads", ["vendor_id"], unique=False)
    op.create_index(op.f("ix_vendor_leads_user_id"), "vendor_leads", ["user_id"], unique=False)
    op.create_table(
        "vendor_verifications",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("vendor_id", sa.String(length=36), nullable=False),
        sa.Column("requester_id", sa.String(length=36), nullable=False),
        sa.Column("proof_ref", sa.String(length=500), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["vendor_id"], ["vendors.id"]),
        sa.ForeignKeyConstraint(["requester_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_vendor_verifications_vendor_id"), "vendor_verifications", ["vendor_id"], unique=False)
    op.create_index(op.f("ix_vendor_verifications_requester_id"), "vendor_verifications", ["requester_id"], unique=False)
    op.create_index(op.f("ix_vendor_verifications_status"), "vendor_verifications", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_vendor_verifications_status"), table_name="vendor_verifications")
    op.drop_index(op.f("ix_vendor_verifications_requester_id"), table_name="vendor_verifications")
    op.drop_index(op.f("ix_vendor_verifications_vendor_id"), table_name="vendor_verifications")
    op.drop_table("vendor_verifications")
    op.drop_index(op.f("ix_vendor_leads_user_id"), table_name="vendor_leads")
    op.drop_index(op.f("ix_vendor_leads_vendor_id"), table_name="vendor_leads")
    op.drop_table("vendor_leads")
    op.drop_index(op.f("ix_vendor_favourites_user_id"), table_name="vendor_favourites")
    op.drop_index(op.f("ix_vendor_favourites_vendor_id"), table_name="vendor_favourites")
    op.drop_table("vendor_favourites")
    with op.batch_alter_table("vendors") as batch_op:
        batch_op.drop_column("verification_status")
        batch_op.drop_column("is_open")
        batch_op.drop_column("social_links")
        batch_op.drop_column("whatsapp")
        batch_op.drop_column("languages")
        batch_op.drop_column("hours")
        batch_op.drop_column("radius_km")
        batch_op.drop_column("area")
        batch_op.drop_column("price_max")
        batch_op.drop_column("price_min")
        batch_op.drop_column("services")
