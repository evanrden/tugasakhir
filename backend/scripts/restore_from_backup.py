"""
Restore Database from Backup XLSX
─────────────────────────────────
Membaca file backup .xlsx yang di-generate oleh export_to_import.py dan
me-load semua data kembali ke database.

PROPERTI PENTING — IDEMPOTENT:
  Re-run script berkali-kali dengan file yang sama TIDAK akan menghasilkan
  duplikat. Aman dipakai sebagai mekanisme backup-restore.

Strategi per-sheet:
  Suppliers  : UPSERT by 'name' (existing diupdate, baru ditambah)
  Products   : UPSERT by 'sku' (auto-buat kategori jika belum ada)
  Sales      : SKIP jika tuple (sku, transaction_date, quantity) sudah ada
                — jadi re-import file sama = 0 sales baru.

Cara pakai:
  python scripts/restore_from_backup.py backup_jaya_agung_20260617.xlsx
  python scripts/restore_from_backup.py backup_jaya_agung_20260617.xlsx --dry-run
"""
from __future__ import annotations

import os
import sys
from datetime import datetime
from pathlib import Path

os.environ['DEV_AUTO_CREATE'] = '0'
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_reconfigure = getattr(sys.stdout, "reconfigure", None)
if _reconfigure:
    try:
        _reconfigure(encoding="utf-8")
    except Exception:
        pass

from openpyxl import load_workbook  # type: ignore[import-untyped]

from app.database import SessionLocal
from app.models.models import (
    Category, Product, SalesTransaction, Supplier,
)


def _parse_date(raw) -> datetime | None:
    """Excel cell bisa datetime native, atau string ISO/format custom."""
    if raw is None or raw == "":
        return None
    if isinstance(raw, datetime):
        return raw
    s = str(raw).strip()
    # Try ISO first
    try:
        return datetime.fromisoformat(s)
    except ValueError:
        pass
    # Try common formats
    for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y"):
        try:
            return datetime.strptime(s, fmt)
        except ValueError:
            continue
    return None


def _read_sheet_rows(ws):
    """Yield dict per data row (header di row 1)."""
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return
    headers = [str(h).strip() if h is not None else "" for h in rows[0]]
    for row in rows[1:]:
        if all(c is None or c == "" for c in row):
            continue  # empty line
        yield dict(zip(headers, row))


def restore_suppliers(wb, db, dry_run: bool) -> dict:
    if "Suppliers" not in wb.sheetnames:
        return {"created": 0, "updated": 0, "skipped": 0}
    created = updated = skipped = 0
    for r in _read_sheet_rows(wb["Suppliers"]):
        name = (r.get("name") or "").strip()
        if not name:
            skipped += 1
            continue
        country = (r.get("country") or "").strip()
        try:
            lead_time = int(r.get("lead_time_days") or 0)
        except (TypeError, ValueError):
            lead_time = 0
        if lead_time <= 0:
            skipped += 1
            continue
        existing = db.query(Supplier).filter(Supplier.name == name).first()
        if existing:
            if not dry_run:
                existing.origin_country = country
                existing.lead_time_avg = lead_time
            updated += 1
        else:
            if not dry_run:
                db.add(Supplier(
                    name=name,
                    origin_country=country,
                    lead_time_avg=lead_time,
                ))
            created += 1
    if not dry_run:
        db.commit()
    return {"created": created, "updated": updated, "skipped": skipped}


def restore_products(wb, db, dry_run: bool) -> dict:
    if "Products" not in wb.sheetnames:
        return {"created": 0, "updated": 0, "skipped": 0, "new_categories": 0}
    created = updated = skipped = new_cats = 0
    for r in _read_sheet_rows(wb["Products"]):
        # SKU case-sensitive: pakai apa yang ditulis di xlsx. Kalau di-upper
        # otomatis, SKU mixed-case di DB (mis. 'Garpu') akan dianggap baru.
        sku = (r.get("sku") or "").strip()
        name = (r.get("name") or "").strip()
        if not sku or not name:
            skipped += 1
            continue

        # Cari/buat kategori
        cat_name = (r.get("category_name") or "Lainnya").strip()
        category = db.query(Category).filter(Category.name == cat_name).first()
        if not category:
            if not dry_run:
                category = Category(name=cat_name)
                db.add(category)
                db.flush()
            new_cats += 1
            if dry_run:
                # Dry run: skip product yang butuh kategori baru
                skipped += 1
                continue

        try:
            unit_price = float(r.get("unit_price") or 0)
            holding_cost = float(r.get("holding_cost") or 0)
            stock = int(r.get("current_stock") or 0)
        except (TypeError, ValueError):
            skipped += 1
            continue
        if unit_price <= 0:
            skipped += 1
            continue

        existing = db.query(Product).filter(Product.sku == sku).first()
        if existing:
            if not dry_run:
                existing.name = name
                existing.category_id = category.id
                existing.unit_price = unit_price
                existing.holding_cost = holding_cost
                existing.current_stock = stock
            updated += 1
        else:
            if not dry_run:
                db.add(Product(
                    sku=sku,
                    name=name,
                    category_id=category.id,
                    unit_price=unit_price,
                    holding_cost=holding_cost,
                    current_stock=stock,
                ))
            created += 1
    if not dry_run:
        db.commit()
    return {"created": created, "updated": updated, "skipped": skipped, "new_categories": new_cats}


def restore_sales(wb, db, dry_run: bool) -> dict:
    if "Sales History" not in wb.sheetnames:
        return {"inserted": 0, "already_exists": 0, "skipped": 0}
    inserted = already_exists = skipped = 0
    errors = 0

    # Build sku→id map once (fast lookup)
    sku_map = {p.sku: p.id for p in db.query(Product.sku, Product.id).all()}

    # Pre-load existing sales tuple set untuk idempotency check
    # Tuple: (product_id, transaction_date_iso, quantity)
    print("  Loading existing sales index (untuk idempotency check)...")
    existing_set = set()
    for tx in db.query(
        SalesTransaction.product_id,
        SalesTransaction.transaction_date,
        SalesTransaction.quantity,
    ).all():
        existing_set.add((tx[0], tx[1], tx[2]))
    print(f"  Loaded {len(existing_set)} existing sales tuples")

    # Count existing per-tuple supaya bisa preserve duplicate sales (mis. DB
    # punya 2 sales dengan tuple identik karena 2 customer beda — keduanya
    # valid dan harus dipertahankan saat restore).
    from collections import Counter
    existing_counter: Counter = Counter(existing_set)
    # Note: existing_set adalah set — di-load ulang sebagai Counter di bawah.
    # Reload sebagai counter yang sesungguhnya:
    existing_counter = Counter()
    for tx in db.query(
        SalesTransaction.product_id,
        SalesTransaction.transaction_date,
        SalesTransaction.quantity,
    ).all():
        existing_counter[(tx[0], tx[1], tx[2])] += 1

    seen_in_file: Counter = Counter()
    batch = []
    for r in _read_sheet_rows(wb["Sales History"]):
        # SKU di sales sengaja tidak di-upper supaya konsisten dengan SKU
        # case-sensitive di tabel products.
        sku = (r.get("sku") or "").strip()
        product_id = sku_map.get(sku)
        if not product_id:
            errors += 1
            continue

        date_raw = r.get("date")
        tx_date = _parse_date(date_raw)
        if tx_date is None:
            errors += 1
            continue

        try:
            qty = int(r.get("quantity") or 0)
        except (TypeError, ValueError):
            skipped += 1
            continue
        if qty <= 0:
            skipped += 1
            continue

        key = (product_id, tx_date, qty)
        seen_in_file[key] += 1
        # Kalau jumlah occurrence di file <= jumlah existing di DB → skip
        # (already exists). Kalau lebih → insert sebanyak selisihnya.
        if seen_in_file[key] <= existing_counter[key]:
            already_exists += 1
            continue

        if not dry_run:
            batch.append(SalesTransaction(
                product_id=product_id,
                quantity=qty,
                transaction_date=tx_date,
            ))
        inserted += 1

        # Flush per 5000 untuk hindari memory blow
        if not dry_run and len(batch) >= 5000:
            db.add_all(batch)
            db.commit()
            batch.clear()
            print(f"    Progress: {inserted} sales inserted...")

    if not dry_run and batch:
        db.add_all(batch)
        db.commit()

    return {
        "inserted": inserted,
        "already_exists": already_exists,
        "skipped": skipped,
        "errors": errors,
    }


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python scripts/restore_from_backup.py <file.xlsx> [--dry-run]")
        return 1
    file_path = Path(sys.argv[1])
    dry_run = "--dry-run" in sys.argv

    if not file_path.exists():
        print(f"File tidak ditemukan: {file_path}")
        return 1

    print(f"=== RESTORE FROM BACKUP ===")
    print(f"  File   : {file_path}")
    print(f"  Mode   : {'DRY RUN (no DB writes)' if dry_run else 'APPLY (akan modify DB)'}")
    print()

    try:
        wb = load_workbook(file_path, read_only=True)
    except Exception as e:
        print(f"Gagal load workbook: {e}")
        return 1

    print(f"  Sheets: {wb.sheetnames}")
    print()

    db = SessionLocal()
    try:
        print("=== 1. SUPPLIERS ===")
        sup = restore_suppliers(wb, db, dry_run)
        print(f"  created={sup['created']}, updated={sup['updated']}, skipped={sup['skipped']}")

        print("=== 2. PRODUCTS ===")
        prod = restore_products(wb, db, dry_run)
        print(f"  created={prod['created']}, updated={prod['updated']}, "
              f"skipped={prod['skipped']}, new_categories={prod['new_categories']}")

        print("=== 3. SALES HISTORY ===")
        sales = restore_sales(wb, db, dry_run)
        print(f"  inserted={sales['inserted']}, already_exists={sales['already_exists']}, "
              f"skipped={sales['skipped']}, errors={sales['errors']}")

        print()
        if dry_run:
            print("(DRY RUN — tidak ada perubahan DB.)")
        else:
            print("Selesai. Database state sudah match backup file.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
