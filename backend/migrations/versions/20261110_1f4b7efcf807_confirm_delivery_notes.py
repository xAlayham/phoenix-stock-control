"""confirm delivery notes

Revision ID: 1f4b7efcf807
Revises: 51b0f5140284
Create Date: 2026-11-10 12:31:59.161352

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "1f4b7efcf807"
down_revision: str | None = "51b0f5140284"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    counters = op.create_table(
        "document_counters",
        sa.Column("name", sa.String(length=32), nullable=False),
        sa.Column("next_value", sa.Integer(), nullable=False),
        sa.CheckConstraint("next_value > 0", name=op.f("ck_document_counters_next_value_positive")),
        sa.PrimaryKeyConstraint("name", name=op.f("pk_document_counters")),
    )
    # Delivery note numbers start at 1 (Alayham, 2026-11-10; to confirm with the client).
    op.bulk_insert(counters, [{"name": "delivery_note", "next_value": 1}])

    op.add_column("delivery_notes", sa.Column("customer_name", sa.String(length=200)))
    op.add_column("delivery_notes", sa.Column("confirmed_at", sa.DateTime(timezone=True)))
    op.create_check_constraint(
        op.f("ck_delivery_notes_confirmed_has_snapshot"),
        "delivery_notes",
        "status = 'draft' OR (customer_name IS NOT NULL AND confirmed_at IS NOT NULL)",
    )

    op.add_column(
        "stock_ledger_entries", sa.Column("delivery_note_line_id", sa.Integer(), nullable=True)
    )
    op.create_foreign_key(
        op.f("fk_stock_ledger_entries_delivery_note_line_id_delivery_note_lines"),
        "stock_ledger_entries",
        "delivery_note_lines",
        ["delivery_note_line_id"],
        ["id"],
    )
    op.create_check_constraint(
        op.f("ck_stock_ledger_entries_delivery_has_note_line"),
        "stock_ledger_entries",
        "(entry_type IN ('delivery', 'delivery_reversal')) = (delivery_note_line_id IS NOT NULL)",
    )
    op.create_index(
        "uq_stock_ledger_entries_one_delivery_per_line",
        "stock_ledger_entries",
        ["delivery_note_line_id"],
        unique=True,
        postgresql_where=sa.text("entry_type = 'delivery'"),
    )


def downgrade() -> None:
    op.drop_index(
        "uq_stock_ledger_entries_one_delivery_per_line", table_name="stock_ledger_entries"
    )
    op.drop_constraint(
        op.f("ck_stock_ledger_entries_delivery_has_note_line"),
        "stock_ledger_entries",
        type_="check",
    )
    op.drop_constraint(
        op.f("fk_stock_ledger_entries_delivery_note_line_id_delivery_note_lines"),
        "stock_ledger_entries",
        type_="foreignkey",
    )
    op.drop_column("stock_ledger_entries", "delivery_note_line_id")
    op.drop_constraint(
        op.f("ck_delivery_notes_confirmed_has_snapshot"), "delivery_notes", type_="check"
    )
    op.drop_column("delivery_notes", "confirmed_at")
    op.drop_column("delivery_notes", "customer_name")
    op.drop_table("document_counters")
