"""Invoice line items, public view and reminders

Revision ID: k1f8a6b3c407
Revises: j0e7f5a2b306
Create Date: 2026-12-12 02:35:00
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "k1f8a6b3c407"
down_revision: str | None = "j0e7f5a2b306"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("invoice_clients") as batch_op:
        batch_op.add_column(sa.Column("address", sa.String(length=500), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("gstin", sa.String(length=30), nullable=False, server_default=""))
    with op.batch_alter_table("invoices") as batch_op:
        batch_op.add_column(sa.Column("notes", sa.Text(), nullable=False, server_default=""))
        batch_op.add_column(sa.Column("public_token", sa.String(length=36), nullable=True))
    op.execute("UPDATE invoices SET public_token = lower(hex(randomblob(16))) WHERE public_token IS NULL")
    with op.batch_alter_table("invoices") as batch_op:
        batch_op.alter_column("public_token", existing_type=sa.String(length=36), nullable=False)
        batch_op.create_unique_constraint("uq_invoices_public_token", ["public_token"])

    op.create_table(
        "invoice_items",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("invoice_id", sa.String(length=36), nullable=False),
        sa.Column("description", sa.String(length=160), nullable=False),
        sa.Column("quantity", sa.Float(), nullable=False),
        sa.Column("unit", sa.String(length=30), nullable=False),
        sa.Column("unit_price", sa.Float(), nullable=False),
        sa.Column("line_total", sa.Float(), nullable=False),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoices.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_invoice_items_invoice_id"), "invoice_items", ["invoice_id"], unique=False)
    op.create_table(
        "invoice_reminders",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("invoice_id", sa.String(length=36), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tone", sa.String(length=20), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["invoice_id"], ["invoices.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_invoice_reminders_invoice_id"), "invoice_reminders", ["invoice_id"], unique=False)
    op.create_index(op.f("ix_invoice_reminders_status"), "invoice_reminders", ["status"], unique=False)


def downgrade() -> None:
    op.drop_index(op.f("ix_invoice_reminders_status"), table_name="invoice_reminders")
    op.drop_index(op.f("ix_invoice_reminders_invoice_id"), table_name="invoice_reminders")
    op.drop_table("invoice_reminders")
    op.drop_index(op.f("ix_invoice_items_invoice_id"), table_name="invoice_items")
    op.drop_table("invoice_items")
    with op.batch_alter_table("invoices") as batch_op:
        batch_op.drop_constraint("uq_invoices_public_token", type_="unique")
        batch_op.drop_column("public_token")
        batch_op.drop_column("notes")
    with op.batch_alter_table("invoice_clients") as batch_op:
        batch_op.drop_column("gstin")
        batch_op.drop_column("address")
