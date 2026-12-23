"""The text of the order and invoice letters as it was sent

Revision ID: 0035
Revises: 0034
"""

import sqlalchemy as sa
from alembic import op

revision = "0035"
down_revision = "0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for name in ("letter", "invoice"):
        op.add_column("purchase_orders", sa.Column(f"{name}_subject", sa.String(998)))
        op.add_column("purchase_orders", sa.Column(f"{name}_body", sa.Text()))


def downgrade() -> None:
    for name in ("letter", "invoice"):
        op.drop_column("purchase_orders", f"{name}_body")
        op.drop_column("purchase_orders", f"{name}_subject")
