"""add cost_price column to products + unit_cost to inbound_details

Revision ID: 0003
Revises: 0002
Create Date: 2026-06-17

Menambahkan tracking harga beli (cost / HPP) ke sistem.

Sebelumnya:
  • `products.unit_price` adalah harga JUAL ke pengecer/reseller
  • Tidak ada record harga BELI dari supplier → tidak bisa hitung margin profit

Sesudah:
  • `products.cost_price` = harga beli standar per produk (single source of truth)
  • `inbound_details.unit_cost` = harga beli aktual saat PO dibuat. Default-nya
    mengacu ke `products.cost_price`, tapi bisa di-override per PO (untuk
    handle case promo supplier atau fluktuasi harga bahan baku).

Konvensi data:
  • cost_price umumnya 60-72% dari unit_price (markup distributor 40-65%)
  • Backfill awal: cost_price diset deterministic per produk berbasis hash
    SKU supaya hasil konsisten antar re-seed.
"""
from alembic import op
import sqlalchemy as sa


revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def _column_exists(conn, table: str, column: str) -> bool:
    return conn.execute(sa.text(
        "SELECT EXISTS (SELECT 1 FROM information_schema.columns "
        "WHERE table_name=:t AND column_name=:c)"
    ), {"t": table, "c": column}).scalar()


def upgrade() -> None:
    conn = op.get_bind()

    # 1) Tambah cost_price ke products (nullable dulu, supaya migration aman
    #    untuk DB yang sudah punya data)
    if not _column_exists(conn, "products", "cost_price"):
        op.add_column("products", sa.Column(
            "cost_price", sa.Numeric(15, 2), nullable=True,
            comment="Cost price per unit (IDR) — harga beli/HPP dari supplier. "
                    "Default basis untuk inbound_details.unit_cost.",
        ))

    # 2) Tambah unit_cost ke inbound_details
    if not _column_exists(conn, "inbound_details", "unit_cost"):
        op.add_column("inbound_details", sa.Column(
            "unit_cost", sa.Numeric(15, 2), nullable=True,
            comment="Harga beli per unit untuk PO ini (IDR). Snapshot saat PO "
                    "dibuat — default mengacu ke products.cost_price.",
        ))


def downgrade() -> None:
    conn = op.get_bind()
    if _column_exists(conn, "inbound_details", "unit_cost"):
        op.drop_column("inbound_details", "unit_cost")
    if _column_exists(conn, "products", "cost_price"):
        op.drop_column("products", "cost_price")
