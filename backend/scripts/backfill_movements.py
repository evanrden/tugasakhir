"""
Backfill Stock Movements
─────────────────────────
Reconstructs StockMovement audit-log records from existing
SalesTransaction and ARRIVED InboundOrder data.

The script is idempotent — running it multiple times will not
create duplicates (it skips movements whose reference_id already
exists for the given product + movement_type combination).

For each product:
  1. Collect all sales (SALE, negative quantity) and arrived PO
     details (PURCHASE, positive quantity).
  2. Sort chronologically.
  3. Compute the initial stock at the earliest event:
        initial = current_stock - Σ(net_changes)
  4. Walk forward; for each event compute stock_before / stock_after
     and insert a StockMovement row.

Run from backend/ directory:
    python -m scripts.backfill_movements
"""

from __future__ import annotations

import os
import sys
from datetime import datetime
from typing import List, Tuple

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.orm import Session

from app.database import SessionLocal
from app.models.models import (
    InboundDetail,
    InboundOrder,
    InboundStatus,
    MovementType,
    Product,
    SalesTransaction,
    StockMovement,
)


def backfill_for_product(db: Session, product: Product) -> Tuple[int, int]:
    """
    Backfill stock movements for a single product.

    Returns:
        (created_count, skipped_count)
    """
    # ── 1. Collect events ────────────────────────────────────────────
    sales = (
        db.query(SalesTransaction)
        .filter(SalesTransaction.product_id == product.id)
        .all()
    )

    arrived = (
        db.query(InboundDetail, InboundOrder)
        .join(InboundOrder, InboundDetail.inbound_id == InboundOrder.id)
        .filter(
            InboundDetail.product_id == product.id,
            InboundOrder.status == InboundStatus.ARRIVED,
            InboundOrder.arrival_date.isnot(None),
        )
        .all()
    )

    events: List[dict] = []

    for s in sales:
        events.append({
            "ts": s.transaction_date,
            "type": MovementType.SALE,
            "qty": -int(s.quantity),
            "ref": str(s.id),
        })

    for detail, order in arrived:
        # arrival_date is a Date; combine with midnight for ordering consistency
        ts = datetime.combine(order.arrival_date, datetime.min.time())
        events.append({
            "ts": ts,
            "type": MovementType.PURCHASE,
            "qty": int(detail.quantity_ordered),
            "ref": str(order.id),
        })

    if not events:
        return 0, 0

    # ── 2. Determine which references already exist ──────────────────
    existing = {
        (m.reference_id, m.movement_type)
        for m in db.query(StockMovement)
        .filter(StockMovement.product_id == product.id)
        .all()
        if m.reference_id is not None
    }

    # ── 3. Sort chronologically and compute initial stock ────────────
    events.sort(key=lambda e: e["ts"])
    net_change = sum(e["qty"] for e in events)
    running_stock = int(product.current_stock) - net_change

    # ── 4. Walk forward and create movements ─────────────────────────
    created = 0
    skipped = 0

    for e in events:
        key = (e["ref"], e["type"])
        stock_before = running_stock
        running_stock += e["qty"]
        stock_after = running_stock

        if key in existing:
            skipped += 1
            continue

        # Notes sengaja dibiarkan kosong: kolom movement_type sudah
        # menyampaikan tipe mutasi (SALE/PURCHASE), sehingga "Backfilled from
        # SALE" di kolom keterangan hanya redundan di tampilan pemilik.
        # Notes lebih bermakna untuk reservasi konteks tambahan seperti
        # alasan adjustment manual atau referensi pembatalan transaksi.
        db.add(StockMovement(
            product_id=product.id,
            movement_type=e["type"],
            quantity=e["qty"],
            stock_before=stock_before,
            stock_after=stock_after,
            reference_id=e["ref"],
            notes=None,
            created_at=e["ts"],
        ))
        created += 1

    return created, skipped


def backfill_all() -> None:
    db: Session = SessionLocal()
    try:
        products = db.query(Product).all()
        print(f"Found {len(products)} products. Processing...\n")

        total_created = 0
        total_skipped = 0
        products_with_movements = 0

        for product in products:
            created, skipped = backfill_for_product(db, product)
            if created > 0 or skipped > 0:
                products_with_movements += 1
            if created > 0:
                name_short = (product.name[:38] + "..") if len(product.name) > 40 else product.name
                print(f"  {product.sku:<10} | {name_short:<42} | +{created} created, {skipped} skipped")
            total_created += created
            total_skipped += skipped

        db.commit()

        print("\n" + "=" * 70)
        print(f"Summary:")
        print(f"  Products processed       : {len(products)}")
        print(f"  Products with movements  : {products_with_movements}")
        print(f"  StockMovement created    : {total_created}")
        print(f"  StockMovement skipped    : {total_skipped} (already existed)")
        print("=" * 70)
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


if __name__ == "__main__":
    print("Backfilling stock movements from existing data...")
    print("=" * 70)
    backfill_all()
    print("\nDone.")
