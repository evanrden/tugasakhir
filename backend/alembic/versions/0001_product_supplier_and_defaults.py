"""product_supplier table + product default fields

Revision ID: 0001
Revises:
Create Date: 2026-04-21
"""
from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    existing_cols = {
        row[0] for row in conn.execute(
            sa.text("SELECT column_name FROM information_schema.columns WHERE table_name='products'")
        )
    }

    if "default_ordering_cost" not in existing_cols:
        op.add_column("products", sa.Column(
            "default_ordering_cost", sa.Numeric(15, 2), nullable=True,
            comment="Default S (ordering cost per PO) for EOQ. Overrides avg-from-orders.",
        ))
    if "default_lead_time_days" not in existing_cols:
        op.add_column("products", sa.Column(
            "default_lead_time_days", sa.Integer(), nullable=True,
            comment="Default avg lead time in days for ROP. Overrides inbound history.",
        ))

    # New product_suppliers join table (skip if already created by create_all)
    table_exists = conn.execute(sa.text(
        "SELECT EXISTS (SELECT 1 FROM information_schema.tables WHERE table_name='product_suppliers')"
    )).scalar()
    if not table_exists:
        op.create_table(
            "product_suppliers",
            sa.Column("id",          sa.String(36),  primary_key=True),
            sa.Column("product_id",  sa.String(36),  sa.ForeignKey("products.id",  ondelete="CASCADE"), nullable=False),
            sa.Column("supplier_id", sa.String(36),  sa.ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=False),
            sa.Column("is_primary",  sa.Integer(),   nullable=False, server_default="1"),
            sa.Column("notes",       sa.String(200), nullable=True),
            sa.UniqueConstraint("product_id", "supplier_id", name="uq_product_supplier"),
        )
        op.create_index("ix_product_suppliers_product_id",  "product_suppliers", ["product_id"])
        op.create_index("ix_product_suppliers_supplier_id", "product_suppliers", ["supplier_id"])


def downgrade() -> None:
    op.drop_table("product_suppliers")
    op.drop_column("products", "default_ordering_cost")
    op.drop_column("products", "default_lead_time_days")
