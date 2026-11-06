"""add value to stock ledger

Revision ID: b7e4c19a2d53
Revises: 43856bcf0d4d
Create Date: 2026-11-06 15:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b7e4c19a2d53"
down_revision: str | None = "43856bcf0d4d"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("stock_ledger_entries", sa.Column("value", sa.Numeric(precision=24, scale=7)))

    # Existing rows are all stock in, where value = quantity * unit_cost exactly.
    # Filling in a new column is the one legitimate change to old ledger rows, so
    # the append-only trigger is switched off for this statement only.
    op.execute("ALTER TABLE stock_ledger_entries DISABLE TRIGGER stock_ledger_entries_append_only")
    op.execute("UPDATE stock_ledger_entries SET value = quantity * unit_cost")
    op.execute("ALTER TABLE stock_ledger_entries ENABLE TRIGGER stock_ledger_entries_append_only")

    op.alter_column("stock_ledger_entries", "value", nullable=False)
    op.create_check_constraint(
        op.f("ck_stock_ledger_entries_value_sign_matches_quantity"),
        "stock_ledger_entries",
        "(quantity > 0 AND value >= 0) OR (quantity < 0 AND value <= 0)",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_stock_ledger_entries_value_sign_matches_quantity"),
        "stock_ledger_entries",
        type_="check",
    )
    op.drop_column("stock_ledger_entries", "value")
