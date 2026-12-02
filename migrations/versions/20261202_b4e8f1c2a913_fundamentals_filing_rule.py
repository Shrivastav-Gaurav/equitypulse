"""fundamentals filing_rule

Revision ID: b4e8f1c2a913
Revises: 7a1c5e9b2d40
Create Date: 2026-12-02 15:30:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b4e8f1c2a913"
down_revision: str | Sequence[str] | None = "7a1c5e9b2d40"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Which rule set each fundamentals filing_date: reported / deadline / covid_deadline."""
    with op.batch_alter_table("fundamentals", schema=None) as batch_op:
        batch_op.add_column(sa.Column("filing_rule", sa.String(length=16), nullable=False,
                                      server_default="reported"))


def downgrade() -> None:
    with op.batch_alter_table("fundamentals", schema=None) as batch_op:
        batch_op.drop_column("filing_rule")
