"""customers + stock_movements + sales.customer_id + mape widening + hot-path indexes

Revision ID: 0002
Revises: 0001
Create Date: 2026-06-07

Brings schema fresh-from-0001 up to current state:

  • New ``customers`` table dengan enum CustomerType (LANGGANAN/UMUM).
  • New ``stock_movements`` audit-trail table.
  • ``sales_transactions.customer_id`` FK column.
  • Widen ``dss_calculations.mape`` dari Numeric(6,4) → Numeric(10,4)
    (sebelumnya overflow untuk produk slow-mover dengan MAPE > 99.99%).
  • Composite indexes pada hot paths (sales by product/customer × date,
    movements by product, dss by product/calculated_at).

Migration ini idempotent — aman dijalankan terhadap database yang
sudah dibikin lewat ``Base.metadata.create_all`` (development).
"""
from alembic import op
import sqlalchemy as sa


revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


# ── helpers ────────────────────────────────────────────────────────────────

def _table_exists(conn, name: str) -> bool:
    return conn.execute(sa.text(
        "SELECT EXISTS (SELECT 1 FROM information_schema.tables "
        "WHERE table_schema='public' AND table_name=:n)"
    ), {"n": name}).scalar()


def _column_exists(conn, table: str, column: str) -> bool:
    return conn.execute(sa.text(
        "SELECT EXISTS (SELECT 1 FROM information_schema.columns "
        "WHERE table_name=:t AND column_name=:c)"
    ), {"t": table, "c": column}).scalar()


def _index_exists(conn, name: str) -> bool:
    return conn.execute(sa.text(
        "SELECT EXISTS (SELECT 1 FROM pg_indexes WHERE indexname=:n)"
    ), {"n": name}).scalar()


def _type_exists(conn, name: str) -> bool:
    return conn.execute(sa.text(
        "SELECT EXISTS (SELECT 1 FROM pg_type WHERE typname=:n)"
    ), {"n": name}).scalar()


# ── upgrade ────────────────────────────────────────────────────────────────

def upgrade() -> None:
    conn = op.get_bind()

    # 1) CustomerType enum + customers table
    if not _type_exists(conn, "customertype"):
        op.execute("CREATE TYPE customertype AS ENUM ('LANGGANAN', 'UMUM')")

    if not _table_exists(conn, "customers"):
        op.create_table(
            "customers",
            sa.Column("id",         sa.String(36), primary_key=True),
            sa.Column("code",       sa.String(20), nullable=False, unique=True),
            sa.Column("name",       sa.String(150), nullable=False),
            sa.Column("type",       sa.Enum("LANGGANAN", "UMUM", name="customertype"), nullable=False),
            sa.Column("phone",      sa.String(30),  nullable=True),
            sa.Column("address",    sa.String(300), nullable=True),
            sa.Column("notes",      sa.String(500), nullable=True),
            sa.Column("is_active",  sa.Integer(),   nullable=False, server_default="1"),
            sa.Column("created_at", sa.DateTime(),  nullable=False, server_default=sa.func.now()),
        )

    # 2) sales_transactions.customer_id (FK ke customers.id)
    if not _column_exists(conn, "sales_transactions", "customer_id"):
        op.add_column("sales_transactions",
            sa.Column("customer_id", sa.String(36),
                      sa.ForeignKey("customers.id"), nullable=True))

    # 3) stock_movements audit table
    if not _table_exists(conn, "stock_movements"):
        op.create_table(
            "stock_movements",
            sa.Column("id",             sa.String(36),  primary_key=True),
            sa.Column("product_id",     sa.String(36),  sa.ForeignKey("products.id"), nullable=False),
            sa.Column("movement_type",  sa.Enum("SALE", "PURCHASE", "ADJUSTMENT", name="movementtype"), nullable=False),
            sa.Column("quantity",       sa.Integer(),   nullable=False),
            sa.Column("stock_before",   sa.Integer(),   nullable=False),
            sa.Column("stock_after",    sa.Integer(),   nullable=False),
            sa.Column("reference_id",   sa.String(36),  nullable=True),
            sa.Column("notes",          sa.String(500), nullable=True),
            sa.Column("created_at",     sa.DateTime(),  nullable=False, server_default=sa.func.now()),
        )

    # 4) Widen mape — Numeric(6,4) tidak cukup untuk MAPE > 99.99%
    conn.execute(sa.text(
        "ALTER TABLE dss_calculations ALTER COLUMN mape TYPE NUMERIC(10, 4)"
    ))

    # 5) Hot-path indexes (idempotent)
    indexes = [
        ("ix_sales_transactions_customer_id",    "sales_transactions",  ["customer_id"]),
        ("ix_sales_transactions_product_id",     "sales_transactions",  ["product_id"]),
        ("ix_sales_transactions_transaction_date","sales_transactions", ["transaction_date"]),
        ("ix_sales_product_date",                "sales_transactions",  ["product_id", "transaction_date"]),
        ("ix_sales_customer_date",               "sales_transactions",  ["customer_id", "transaction_date"]),
        ("ix_stock_movements_product_id",        "stock_movements",     ["product_id"]),
        ("ix_stock_movements_created_at",        "stock_movements",     ["created_at"]),
        ("ix_dss_calculations_product_id",       "dss_calculations",    ["product_id"]),
        ("ix_dss_calculations_calculated_at",    "dss_calculations",    ["calculated_at"]),
        ("ix_product_trends_product_id",         "product_trends",      ["product_id"]),
    ]
    for idx_name, table, cols in indexes:
        if _table_exists(conn, table) and not _index_exists(conn, idx_name):
            op.create_index(idx_name, table, cols)


# ── downgrade ──────────────────────────────────────────────────────────────

def downgrade() -> None:
    conn = op.get_bind()

    # Drop indexes (terbalik dari upgrade)
    for idx_name in [
        "ix_product_trends_product_id",
        "ix_dss_calculations_calculated_at",
        "ix_dss_calculations_product_id",
        "ix_stock_movements_created_at",
        "ix_stock_movements_product_id",
        "ix_sales_customer_date",
        "ix_sales_product_date",
        "ix_sales_transactions_transaction_date",
        "ix_sales_transactions_product_id",
        "ix_sales_transactions_customer_id",
    ]:
        if _index_exists(conn, idx_name):
            op.drop_index(idx_name)

    # Revert mape
    conn.execute(sa.text(
        "ALTER TABLE dss_calculations ALTER COLUMN mape TYPE NUMERIC(6, 4)"
    ))

    if _table_exists(conn, "stock_movements"):
        op.drop_table("stock_movements")
        op.execute("DROP TYPE IF EXISTS movementtype")

    if _column_exists(conn, "sales_transactions", "customer_id"):
        op.drop_column("sales_transactions", "customer_id")

    if _table_exists(conn, "customers"):
        op.drop_table("customers")
        op.execute("DROP TYPE IF EXISTS customertype")
