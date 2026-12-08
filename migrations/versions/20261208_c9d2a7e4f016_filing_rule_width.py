"""fundamentals filing_rule width

Revision ID: c9d2a7e4f016
Revises: b4e8f1c2a913
Create Date: 2026-12-08 21:30:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c9d2a7e4f016"
down_revision: str | Sequence[str] | None = "b4e8f1c2a913"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """annual_report_deadline is 22 characters; PostgreSQL would refuse it in 16."""
    with op.batch_alter_table("fundamentals", schema=None) as batch_op:
        batch_op.alter_column("filing_rule", existing_type=sa.String(length=16),
                              type_=sa.String(length=32), existing_nullable=False,
                              existing_server_default="reported")


def downgrade() -> None:
    with op.batch_alter_table("fundamentals", schema=None) as batch_op:
        batch_op.alter_column("filing_rule", existing_type=sa.String(length=32),
                              type_=sa.String(length=16), existing_nullable=False,
                              existing_server_default="reported")
