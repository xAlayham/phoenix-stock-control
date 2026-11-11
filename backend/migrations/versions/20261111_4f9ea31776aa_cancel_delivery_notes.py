"""cancel delivery notes

Revision ID: 4f9ea31776aa
Revises: d213869fc57f
Create Date: 2026-11-11 13:42:30.735604

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "4f9ea31776aa"
down_revision: str | None = "d213869fc57f"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("delivery_notes", sa.Column("cancelled_at", sa.DateTime(timezone=True)))
    op.add_column("delivery_notes", sa.Column("cancellation_reason", sa.Text()))
    op.create_check_constraint(
        op.f("ck_delivery_notes_cancelled_has_reason"),
        "delivery_notes",
        "(status = 'cancelled') = (cancelled_at IS NOT NULL AND cancellation_reason IS NOT NULL)",
    )

    op.add_column("stock_ledger_entries", sa.Column("reverses_entry_id", sa.BigInteger()))
    op.create_foreign_key(
        op.f("fk_stock_ledger_entries_reverses_entry_id_stock_ledger_entries"),
        "stock_ledger_entries",
        "stock_ledger_entries",
        ["reverses_entry_id"],
        ["id"],
    )
    # Each entry can be reversed only once.
    op.create_unique_constraint(
        op.f("uq_stock_ledger_entries_reverses_entry_id"),
        "stock_ledger_entries",
        ["reverses_entry_id"],
    )
    op.create_check_constraint(
        op.f("ck_stock_ledger_entries_reversal_points_at_entry"),
        "stock_ledger_entries",
        "(entry_type = 'delivery_reversal') = (reverses_entry_id IS NOT NULL)",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_stock_ledger_entries_reversal_points_at_entry"),
        "stock_ledger_entries",
        type_="check",
    )
    op.drop_constraint(
        op.f("uq_stock_ledger_entries_reverses_entry_id"), "stock_ledger_entries", type_="unique"
    )
    op.drop_constraint(
        op.f("fk_stock_ledger_entries_reverses_entry_id_stock_ledger_entries"),
        "stock_ledger_entries",
        type_="foreignkey",
    )
    op.drop_column("stock_ledger_entries", "reverses_entry_id")
    op.drop_constraint(
        op.f("ck_delivery_notes_cancelled_has_reason"), "delivery_notes", type_="check"
    )
    op.drop_column("delivery_notes", "cancellation_reason")
    op.drop_column("delivery_notes", "cancelled_at")
