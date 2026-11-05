"""add units

Revision ID: 3d26092bfc7e
Revises:
Create Date: 2026-11-05 20:19:20.716075

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "3d26092bfc7e"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    units = op.create_table(
        "units",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=16), nullable=False),
        sa.Column("name_ar", sa.String(length=64), nullable=False),
        sa.Column("name_en", sa.String(length=64), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_units")),
        sa.UniqueConstraint("code", name=op.f("uq_units_code")),
    )

    # The units on the client's requirements sheet.
    op.bulk_insert(
        units,
        [
            {"code": "KG", "name_ar": "كيلوغرام", "name_en": "Kilogram"},
            {"code": "PCS", "name_ar": "حبة", "name_en": "Piece"},
            {"code": "MTR", "name_ar": "متر", "name_en": "Metre"},
            {"code": "SET", "name_ar": "طقم", "name_en": "Set"},
        ],
    )


def downgrade() -> None:
    op.drop_table("units")
