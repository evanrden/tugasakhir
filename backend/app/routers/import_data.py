"""
Data Import Router
──────────────────
GET  /import/template         → Download the Excel import template
POST /import/products         → Bulk upsert products (by SKU)
POST /import/sales            → Bulk insert sales transactions
POST /import/suppliers        → Bulk upsert suppliers (by name)
"""

from __future__ import annotations

import io
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.models import (
    Category, Product, SalesTransaction, Supplier,
)

router = APIRouter(prefix="/import", tags=["Import"])


# ── Pydantic payloads ─────────────────────────────────────────────────────────

class ProductRow(BaseModel):
    sku: str
    name: str
    category_name: str
    unit_price: float
    holding_cost: float
    current_stock: int


class SaleRow(BaseModel):
    sku: str
    date: str          # ISO date string: YYYY-MM-DD or YYYY-MM-DD HH:MM:SS
    quantity: int


class SupplierRow(BaseModel):
    name: str
    country: str
    lead_time_days: int


class ImportProductsPayload(BaseModel):
    products: List[ProductRow]


class ImportSalesPayload(BaseModel):
    transactions: List[SaleRow]


class ImportSuppliersPayload(BaseModel):
    suppliers: List[SupplierRow]


# ── Template download ─────────────────────────────────────────────────────────

@router.get("/template")
def download_template():
    """Generate and return an Excel import template."""
    try:
        import openpyxl
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
        from openpyxl.utils import get_column_letter
    except ImportError:
        raise HTTPException(500, "openpyxl not installed")

    wb = openpyxl.Workbook()

    header_font  = Font(bold=True, color="FFFFFF", size=11)
    header_fill  = PatternFill("solid", fgColor="1E40AF")  # blue-800
    example_fill = PatternFill("solid", fgColor="EFF6FF")  # blue-50
    center       = Alignment(horizontal="center", vertical="center")
    thin         = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"), bottom=Side(style="thin"),
    )

    def _sheet(ws, headers: list[str], examples: list[list]):
        ws.append(headers)
        for col_idx, _ in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.font    = header_font
            cell.fill    = header_fill
            cell.alignment = center
            cell.border  = thin

        for row_data in examples:
            ws.append(row_data)
            for col_idx in range(1, len(headers) + 1):
                cell = ws.cell(row=ws.max_row, column=col_idx)
                cell.fill   = example_fill
                cell.border = thin

        for col_idx, _ in enumerate(headers, 1):
            col_letter = get_column_letter(col_idx)
            ws.column_dimensions[col_letter].width = 22

    # ── Sheet 1: Suppliers ────────────────────────────────────────────────────
    ws1 = wb.active
    ws1.title = "Suppliers"
    _sheet(ws1,
        headers=["name", "country", "lead_time_days"],
        examples=[
            ["Guangzhou Kitchenware Co.", "China", 45],
            ["Mumbai Kitchen Exports",    "India", 55],
        ],
    )

    # ── Sheet 2: Products ─────────────────────────────────────────────────────
    ws2 = wb.create_sheet("Products")
    _sheet(ws2,
        headers=["sku", "name", "category_name", "unit_price", "holding_cost", "current_stock"],
        examples=[
            ["SKU-001", "Wajan Anti Lengket 24cm", "Wajan & Penggorengan", 85000, 17000, 150],
            ["SKU-002", "Wajan Anti Lengket 28cm", "Wajan & Penggorengan", 105000, 21000, 120],
            ["SKU-016", "Rice Cooker 1.8L",        "Peralatan Listrik",    320000, 48000, 60],
        ],
    )

    # ── Sheet 3: Sales History ────────────────────────────────────────────────
    ws3 = wb.create_sheet("Sales History")
    _sheet(ws3,
        headers=["sku", "date", "quantity"],
        examples=[
            ["SKU-001", "2024-01-15", 45],
            ["SKU-001", "2024-01-22", 38],
            ["SKU-002", "2024-02-10", 30],
        ],
    )

    # ── Instructions sheet ────────────────────────────────────────────────────
    ws4 = wb.create_sheet("Instructions")
    ws4.column_dimensions["A"].width = 80
    instructions = [
        ["=== INSTRUKSI PENGISIAN DATA ==="],
        [""],
        ["Sheet 'Suppliers' — Data Pemasok"],
        ["  name         : Nama pemasok (unik)"],
        ["  country      : Negara asal pemasok"],
        ["  lead_time_days: Rata-rata lead time dalam hari"],
        [""],
        ["Sheet 'Products' — Data Produk"],
        ["  sku          : Kode produk unik (e.g. SKU-001)"],
        ["  name         : Nama produk"],
        ["  category_name: Nama kategori (akan dibuat otomatis jika belum ada)"],
        ["  unit_price   : Harga beli per unit dalam Rupiah (HPP)"],
        ["  holding_cost : Biaya simpan per unit per tahun dalam Rupiah"],
        ["                 (umumnya 15–25% dari harga beli)"],
        ["  current_stock: Stok fisik saat ini"],
        [""],
        ["Sheet 'Sales History' — Riwayat Penjualan"],
        ["  sku          : Kode produk (harus ada di sheet Products)"],
        ["  date         : Tanggal transaksi format YYYY-MM-DD atau YYYY-MM-DD HH:MM:SS"],
        ["  quantity     : Jumlah unit terjual"],
        [""],
        ["CATATAN:"],
        ["  - Baris header warna biru JANGAN dihapus atau diubah"],
        ["  - Baris contoh (warna biru muda) DAPAT dihapus"],
        ["  - Jika SKU sudah ada, data produk akan diperbarui (update)"],
        ["  - Data penjualan akan ditambahkan (tidak menimpa yang sudah ada)"],
        ["  - Sheet yang kosong akan dilewati"],
    ]
    for row in instructions:
        ws4.append(row)
        ws4.cell(row=ws4.max_row, column=1).alignment = Alignment(wrap_text=True)

    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)

    return StreamingResponse(
        buf,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": "attachment; filename=import_template.xlsx"},
    )


# ── Import endpoints ──────────────────────────────────────────────────────────

@router.post("/suppliers")
def import_suppliers(payload: ImportSuppliersPayload, db: Session = Depends(get_db)):
    created = updated = 0
    for row in payload.suppliers:
        name = row.name.strip()
        if not name:
            continue
        existing = db.query(Supplier).filter(Supplier.name == name).first()
        if existing:
            existing.origin_country = row.country.strip()
            existing.lead_time_avg  = row.lead_time_days
            updated += 1
        else:
            db.add(Supplier(
                name=name,
                origin_country=row.country.strip(),
                lead_time_avg=row.lead_time_days,
            ))
            created += 1
    db.commit()
    return {"created": created, "updated": updated}


@router.post("/products")
def import_products(payload: ImportProductsPayload, db: Session = Depends(get_db)):
    created = updated = skipped = 0
    errors: List[str] = []

    for row in payload.products:
        sku = row.sku.strip().upper()
        if not sku or not row.name.strip():
            skipped += 1
            continue

        # Auto-create category if needed
        cat_name = row.category_name.strip() or "Lainnya"
        category = db.query(Category).filter(Category.name == cat_name).first()
        if not category:
            category = Category(name=cat_name)
            db.add(category)
            db.flush()

        try:
            unit_price   = Decimal(str(row.unit_price))
            holding_cost = Decimal(str(row.holding_cost))
        except InvalidOperation:
            errors.append(f"{sku}: invalid price values")
            skipped += 1
            continue

        existing = db.query(Product).filter(Product.sku == sku).first()
        if existing:
            existing.name          = row.name.strip()
            existing.category_id   = category.id
            existing.unit_price    = unit_price
            existing.holding_cost  = holding_cost
            existing.current_stock = row.current_stock
            updated += 1
        else:
            db.add(Product(
                sku=sku,
                name=row.name.strip(),
                category_id=category.id,
                unit_price=unit_price,
                holding_cost=holding_cost,
                current_stock=row.current_stock,
            ))
            created += 1

    db.commit()
    return {"created": created, "updated": updated, "skipped": skipped, "errors": errors}


@router.post("/sales")
def import_sales(payload: ImportSalesPayload, db: Session = Depends(get_db)):
    inserted = skipped = 0
    errors: List[str] = []

    # Build SKU → product_id map once
    sku_map: dict[str, str] = {
        p.sku: p.id for p in db.query(Product.sku, Product.id).all()
    }

    for row in payload.transactions:
        sku = row.sku.strip().upper()
        product_id = sku_map.get(sku)
        if not product_id:
            errors.append(f"SKU '{sku}' not found — row skipped")
            skipped += 1
            continue

        if row.quantity <= 0:
            skipped += 1
            continue

        try:
            tx_date = datetime.fromisoformat(str(row.date).strip())
        except ValueError:
            errors.append(f"Invalid date '{row.date}' for {sku}")
            skipped += 1
            continue

        db.add(SalesTransaction(
            product_id=product_id,
            quantity=row.quantity,
            transaction_date=tx_date,
        ))
        inserted += 1

    db.commit()
    return {"inserted": inserted, "skipped": skipped, "errors": errors[:20]}
