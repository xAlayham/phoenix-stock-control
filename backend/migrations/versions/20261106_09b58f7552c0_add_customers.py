"""add customers

Revision ID: 09b58f7552c0
Revises: b7e4c19a2d53
Create Date: 2026-11-06 16:01:49.485953

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "09b58f7552c0"
down_revision: str | None = "b7e4c19a2d53"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # The sequence must exist before the table, since the code column's default uses it.
    op.execute("CREATE SEQUENCE customer_code_seq")
    op.create_table(
        "customers",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column(
            "code",
            sa.Integer(),
            server_default=sa.text("nextval('customer_code_seq')"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("contact_person", sa.String(length=200), nullable=True),
        sa.Column("phone", sa.String(length=32), nullable=True),
        sa.Column("email", sa.String(length=254), nullable=True),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_customers")),
        sa.UniqueConstraint("code", name=op.f("uq_customers_code")),
    )
    # Tie the sequence to the column, so dropping the table drops the sequence too.
    op.execute("ALTER SEQUENCE customer_code_seq OWNED BY customers.code")


def downgrade() -> None:
    op.drop_table("customers")  # also drops customer_code_seq, which the column owns
