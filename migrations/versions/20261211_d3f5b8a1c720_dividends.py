"""dividends

Revision ID: d3f5b8a1c720
Revises: c9d2a7e4f016
Create Date: 2026-12-11 10:30:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d3f5b8a1c720"
down_revision: str | Sequence[str] | None = "c9d2a7e4f016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Cash dividends for total-return forward returns (audit correction, 2026-12-11)."""
    op.create_table(
        "dividends",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("isin", sa.String(length=12), nullable=False),
        sa.Column("ex_date", sa.Date(), nullable=False),
        sa.Column("amount", sa.Double(), nullable=False),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("source", sa.String(length=32), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount > 0", name=op.f("ck_dividends_amount_positive")),
        sa.ForeignKeyConstraint(["isin"], ["securities.isin"],
                                name=op.f("fk_dividends_isin_securities")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_dividends")),
        sa.UniqueConstraint("isin", "ex_date", "subject",
                            name=op.f("uq_dividends_isin_ex_date_subject")),
    )
    with op.batch_alter_table("dividends", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_dividends_ex_date"), ["ex_date"], unique=False)
        batch_op.create_index(batch_op.f("ix_dividends_isin"), ["isin"], unique=False)


def downgrade() -> None:
    with op.batch_alter_table("dividends", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_dividends_isin"))
        batch_op.drop_index(batch_op.f("ix_dividends_ex_date"))
    op.drop_table("dividends")
