"""Quote PDF: the VAT rate of a quote and the copy of the PDF that was sent

Revision ID: 0032
Revises: 0031
"""

import sqlalchemy as sa
from alembic import op

revision = "0032"
down_revision = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("customer_quotes", sa.Column("vat_rate", sa.Float(), nullable=True))
    op.create_table(
        "quote_files",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("quote_id", sa.Integer(), sa.ForeignKey("customer_quotes.id"), nullable=False, unique=True),
        sa.Column("filename", sa.String(120), nullable=False),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now()),
    )


def downgrade() -> None:
    op.drop_table("quote_files")
    op.drop_column("customer_quotes", "vat_rate")
