"""Suppliers under the law on trade practices: covered or not, and the written contract with them

Revision ID: 0037
Revises: 0036
"""

import sqlalchemy as sa
from alembic import op

revision = "0037"
down_revision = "0036"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("suppliers", sa.Column("trade_law_covered", sa.Boolean()))
    op.add_column("suppliers", sa.Column("contract_signed_on", sa.Date()))
    op.add_column("suppliers", sa.Column("contract_ends_on", sa.Date()))


def downgrade() -> None:
    for name in ("contract_ends_on", "contract_signed_on", "trade_law_covered"):
        op.drop_column("suppliers", name)
