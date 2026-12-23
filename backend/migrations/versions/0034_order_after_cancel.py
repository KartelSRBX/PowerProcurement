"""One order in force per request: a cancelled order makes room for a new one

Revision ID: 0034
Revises: 0033
"""

import sqlalchemy as sa
from alembic import op

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("uq_purchase_orders_request_id", "purchase_orders", type_="unique")
    op.create_index(
        "uq_purchase_orders_active_request",
        "purchase_orders",
        ["request_id"],
        unique=True,
        postgresql_where=sa.text("delivery_status <> 'cancelled'"),
    )


def downgrade() -> None:
    # Fails when a request already has a cancelled order and a new one: those rows need a person's decision.
    op.drop_index("uq_purchase_orders_active_request", table_name="purchase_orders")
    op.create_unique_constraint("uq_purchase_orders_request_id", "purchase_orders", ["request_id"])
