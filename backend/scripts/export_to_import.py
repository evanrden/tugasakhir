"""
Export Current DB → Import-Compatible XLSX
──────────────────────────────────────────
Tujuan: snapshot seluruh state DB sekarang (suppliers, products, sales) ke file
Excel yang struktur sheet-nya identik dengan template Import — supaya bisa
dipakai sebagai backup atau material defensif demo sidang.

CATATAN PENTING:
  - Script ini READ-ONLY (hanya SELECT, tidak modifikasi DB).
  - Output: backend/backup_jaya_agung_<YYYYMMDD>.xlsx
  - File ini bisa di-upload balik via halaman /import (suppliers + products
    upsert by name/SKU = aman idempotent; sales akan DUPLIKAT karena import_sales
    belum punya dedup).

Format file mengikuti scripts/../app/routers/import_data.py — 3 sheet:
  Suppliers     : name, country, lead_time_days
  Products      : sku, name, category_name, unit_price, holding_cost, current_stock
  Sales History : sku, date, quantity
"""
from __future__ import annotations

import os
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_reconfigure = getattr(sys.stdout, "reconfigure", None)
if _reconfigure:
    try:
        _reconfigure(encoding="utf-8")
    except Exception:
        pass

from openpyxl import Workbook  # type: ignore[import-untyped]
from openpyxl.styles import Alignment, Font, PatternFill, Border, Side  # type: ignore[import-untyped]
from openpyxl.utils import get_column_letter  # type: ignore[import-untyped]

from app.database import SessionLocal
from app.models.models import Category, Product, SalesTransaction, Supplier


def _style_header(ws, headers: list[str]) -> None:
    """Header biru tebal, kolom auto-width 22."""
    header_fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")
    thin = Side(border_style="thin", color="BFBFBF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    for col_idx, h in enumerate(headers, 1):
        cell = ws.cell(row=1, column=col_idx, value=h)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = border
        ws.column_dimensions[get_column_letter(col_idx)].width = 22


def export_suppliers(wb: Workbook, db) -> int:
    ws = wb.active
    if ws is None:
        ws = wb.create_sheet("Suppliers", 0)
    else:
        ws.title = "Suppliers"
    _style_header(ws, ["name", "country", "lead_time_days"])

    suppliers = db.query(Supplier).order_by(Supplier.name).all()
    for s in suppliers:
        ws.append([s.name, s.origin_country, s.lead_time_avg])
    return len(suppliers)


def export_products(wb: Workbook, db) -> int:
    ws = wb.create_sheet("Products")
    _style_header(ws, ["sku", "name", "category_name", "unit_price",
                       "holding_cost", "current_stock"])

    rows = (
        db.query(Product, Category.name)
        .join(Category, Product.category_id == Category.id)
        .order_by(Product.sku)
        .all()
    )
    for p, cat_name in rows:
        ws.append([
            p.sku,
            p.name,
            cat_name,
            float(p.unit_price),
            float(p.holding_cost),
            int(p.current_stock),
        ])
    return len(rows)


def export_sales(wb: Workbook, db) -> int:
    ws = wb.create_sheet("Sales History")
    _style_header(ws, ["sku", "date", "quantity"])

    rows = (
        db.query(SalesTransaction, Product.sku)
        .join(Product, SalesTransaction.product_id == Product.id)
        .order_by(SalesTransaction.transaction_date, Product.sku)
        .all()
    )
    for sale, sku in rows:
        ws.append([
            sku,
            sale.transaction_date.strftime("%Y-%m-%d %H:%M:%S"),
            int(sale.quantity),
        ])
    return len(rows)


def main() -> int:
    db = SessionLocal()
    try:
        wb = Workbook()

        print("=== EXPORT DB → IMPORT-COMPATIBLE XLSX ===")
        n_sup = export_suppliers(wb, db)
        print(f"  Suppliers      : {n_sup} baris")

        n_prod = export_products(wb, db)
        print(f"  Products       : {n_prod} baris")

        n_sales = export_sales(wb, db)
        print(f"  Sales History  : {n_sales} baris")

        out_dir = Path(__file__).parent.parent
        stamp = datetime.now().strftime("%Y%m%d")
        out_path = out_dir / f"backup_jaya_agung_{stamp}.xlsx"
        wb.save(out_path)

        size_kb = out_path.stat().st_size / 1024
        print()
        print(f"  Output: {out_path}")
        print(f"  Size  : {size_kb:.1f} KB")
        print()
        print("File siap di-upload balik via /import (suppliers + products idempotent).")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
