"""add stock ledger

Revision ID: 43856bcf0d4d
Revises: 8f1c2a7d4b90
Create Date: 2026-11-06 13:29:00.791247

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "43856bcf0d4d"
down_revision: str | None = "8f1c2a7d4b90"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "item_balances",
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column(
            "quantity", sa.Numeric(precision=14, scale=3), server_default="0", nullable=False
        ),
        sa.Column(
            "total_value", sa.Numeric(precision=24, scale=7), server_default="0", nullable=False
        ),
        sa.CheckConstraint("quantity >= 0", name=op.f("ck_item_balances_quantity_non_negative")),
        sa.ForeignKeyConstraint(
            ["item_id"], ["items.id"], name=op.f("fk_item_balances_item_id_items")
        ),
        sa.PrimaryKeyConstraint("item_id", name=op.f("pk_item_balances")),
    )
    op.create_table(
        "stock_ledger_entries",
        sa.Column("id", sa.BigInteger(), sa.Identity(always=False), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.Column("entry_type", sa.String(length=32), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("unit_cost", sa.Numeric(precision=14, scale=4), nullable=False),
        sa.Column("occurred_on", sa.Date(), nullable=False),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("note", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "entry_type IN ('opening', 'receipt', 'delivery', 'delivery_reversal', 'adjustment')",
            name=op.f("ck_stock_ledger_entries_entry_type_valid"),
        ),
        sa.CheckConstraint(
            "(entry_type IN ('opening', 'receipt', 'delivery_reversal') AND quantity > 0)"
            " OR (entry_type = 'delivery' AND quantity < 0)"
            " OR (entry_type = 'adjustment' AND quantity <> 0)",
            name=op.f("ck_stock_ledger_entries_quantity_sign_matches_type"),
        ),
        sa.CheckConstraint(
            "unit_cost >= 0", name=op.f("ck_stock_ledger_entries_unit_cost_non_negative")
        ),
        sa.ForeignKeyConstraint(
            ["item_id"], ["items.id"], name=op.f("fk_stock_ledger_entries_item_id_items")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_stock_ledger_entries")),
    )
    op.create_index("ix_stock_ledger_entries_item_id_id", "stock_ledger_entries", ["item_id", "id"])
    op.create_index(
        "uq_stock_ledger_entries_one_opening_per_item",
        "stock_ledger_entries",
        ["item_id"],
        unique=True,
        postgresql_where=sa.text("entry_type = 'opening'"),
    )

    # Append-only, enforced by the database: any UPDATE or DELETE raises an error,
    # whatever code or tool tries it. Corrections are new compensating entries.
    op.execute(
        """
        CREATE FUNCTION forbid_ledger_changes() RETURNS trigger LANGUAGE plpgsql AS $$
        BEGIN
            RAISE EXCEPTION 'stock_ledger_entries is append-only: % is not allowed', TG_OP;
        END;
        $$
        """
    )
    op.execute(
        """
        CREATE TRIGGER stock_ledger_entries_append_only
        BEFORE UPDATE OR DELETE ON stock_ledger_entries
        FOR EACH ROW EXECUTE FUNCTION forbid_ledger_changes()
        """
    )


def downgrade() -> None:
    op.execute("DROP TRIGGER stock_ledger_entries_append_only ON stock_ledger_entries")
    op.execute("DROP FUNCTION forbid_ledger_changes()")
    op.drop_index("uq_stock_ledger_entries_one_opening_per_item", table_name="stock_ledger_entries")
    op.drop_index("ix_stock_ledger_entries_item_id_id", table_name="stock_ledger_entries")
    op.drop_table("stock_ledger_entries")
    op.drop_table("item_balances")
