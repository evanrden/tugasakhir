"""
Regenerate inbound_orders + backfill cost_price/unit_cost.

Target: 342 PO total dalam 5 tahun (~68/tahun, ~5-6/bulan).
Harga beli per produk KONSISTEN: cost_price disimpan sekali per produk
(deterministic via hash(SKU) supaya re-runnable & reproducible).
Tiap inbound_details.unit_cost = product.cost_price (sama semua PO).

Sales tidak diapa-apakan. Stock movements PURCHASE di-rebuild.

Run sekali: python scripts/regenerate_pos.py
"""
import os
import sys
import math
import random
import hashlib
from datetime import date, datetime, timedelta
from decimal import Decimal
from collections import defaultdict

os.environ["DEV_AUTO_CREATE"] = "0"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import SessionLocal
from app.models.models import (
    Supplier, Product, ProductSupplier, InboundOrder, InboundDetail,
    StockMovement, MovementType, InboundStatus,
)
from sqlalchemy import text


TARGET_PO_COUNT = 342
HISTORY_YEARS = 5


def _backfill_cost_prices(db):
    """
    Set cost_price untuk semua produk: 60-72% dari unit_price.
    Deterministic via hash(SKU) supaya re-runnable produce hasil yang sama.
    Markup distributor B2B typically 40-65% (cost ≈ 60-72% selling price).
    """
    products = db.query(Product).all()
    updated = 0
    for p in products:
        # Hash SKU → angka 0.0–1.0, lalu skala ke range 0.60–0.72
        h = int(hashlib.md5(p.sku.encode()).hexdigest(), 16)
        ratio = 0.60 + (h % 1000) / 1000 * 0.12   # 60% – 72%
        cost = float(p.unit_price) * ratio
        # Bulatkan ke ratusan rupiah supaya angka lebih realistis
        cost = round(cost / 100) * 100
        p.cost_price = Decimal(str(cost))   # type: ignore[assignment]
        updated += 1
    db.commit()
    return updated


def _calc_interval(target_count: int, days: int) -> tuple[int, int]:
    """Hitung range interval (min, max) supaya rata-rata target_count PO dalam range hari."""
    avg = days / target_count
    # Variance ±35% supaya tidak terlalu uniform
    lo = max(1, int(avg * 0.65))
    hi = max(lo + 1, int(avg * 1.35))
    return lo, hi


def _regenerate_pos(db):
    """Regenerate 342 PO over 5 years, distribute by supplier portfolio."""
    suppliers = db.query(Supplier).all()
    products = db.query(Product).all()
    product_by_id = {str(p.id): p for p in products}

    # Group product → primary supplier
    products_by_supplier: dict = {str(s.id): [] for s in suppliers}
    ps_rows = db.query(ProductSupplier).filter(ProductSupplier.is_primary == 1).all()
    for ps in ps_rows:
        sid = str(ps.supplier_id)
        if sid in products_by_supplier:
            products_by_supplier[sid].append(str(ps.product_id))

    # Weighted probability: sqrt(portfolio_size) — supplier besar lebih sering tapi
    # supplier kecil tetap dapat porsi cukup.
    weights = [math.sqrt(len(products_by_supplier[str(s.id)])) for s in suppliers]

    today = date.today()
    start_date = today - timedelta(days=HISTORY_YEARS * 365)
    total_days = (today - start_date).days

    # Pre-sample TARGET_PO_COUNT tanggal random dalam periode, lalu sort.
    # Approach ini menjamin total PO tepat = TARGET_PO_COUNT dan distribusi
    # natural mencakup seluruh periode (tidak biased ke awal/akhir).
    sampled_offsets = sorted(random.sample(range(total_days + 1), TARGET_PO_COUNT))
    po_dates = [start_date + timedelta(days=off) for off in sampled_offsets]

    orders = []
    for order_dt in po_dates:
        supplier = random.choices(suppliers, weights=weights, k=1)[0]
        supplier_pids = products_by_supplier[str(supplier.id)]
        if not supplier_pids:
            # Skip kalau supplier kebetulan tidak punya produk (rare)
            continue

        lt = supplier.lead_time_avg + random.randint(-5, 10)
        arrival_dt = order_dt + timedelta(days=lt)

        order = InboundOrder(
            supplier_id=supplier.id,
            order_date=order_dt,
            arrival_date=arrival_dt if arrival_dt <= today else None,
            ordering_cost=Decimal(str(random.randint(200_000, 500_000))),
            status=InboundStatus.ARRIVED if arrival_dt <= today else InboundStatus.IN_TRANSIT,
        )
        db.add(order)
        db.flush()

        # 5-15 produk per PO, unit_cost = product.cost_price (KONSISTEN)
        k = min(random.randint(5, 15), len(supplier_pids))
        for pid in random.sample(supplier_pids, k=k):
            prod = product_by_id.get(pid)
            if not prod:
                continue
            db.add(InboundDetail(
                inbound_id=order.id,
                product_id=prod.id,
                quantity_ordered=random.randint(50, 300),
                unit_cost=prod.cost_price,   # ← konsisten per produk
            ))

        orders.append(order)

    db.commit()
    return orders


def _rebuild_purchase_movements(db):
    """Rebuild PURCHASE stock_movements dari new POs ARRIVED."""
    details = (
        db.query(InboundDetail, InboundOrder)
        .join(InboundOrder, InboundDetail.inbound_id == InboundOrder.id)
        .filter(InboundOrder.status == InboundStatus.ARRIVED)
        .all()
    )

    product_events: dict = defaultdict(list)
    for d, po in details:
        product_events[str(d.product_id)].append({
            "ts": po.arrival_date,
            "qty": int(d.quantity_ordered),
            "ref": str(po.id),
        })

    n_created = 0
    for pid, events in product_events.items():
        events.sort(key=lambda e: e["ts"])
        product = db.query(Product).filter(Product.id == pid).first()
        if not product:
            continue
        running = int(product.current_stock) - sum(e["qty"] for e in events)
        for e in events:
            stock_before = running
            running += e["qty"]
            stock_after = running
            ts = e["ts"]
            created_at = ts if hasattr(ts, "hour") else datetime.combine(ts, datetime.min.time())
            db.add(StockMovement(
                product_id=pid,
                movement_type=MovementType.PURCHASE,
                quantity=e["qty"],
                stock_before=stock_before,
                stock_after=stock_after,
                reference_id=str(e["ref"]),
                notes=None,
                created_at=created_at,
            ))
            n_created += 1
    db.commit()
    return n_created


def main():
    db = SessionLocal()
    try:
        # ── Step 1: Backfill cost_price untuk semua produk ──
        print("Step 1: Backfill cost_price per produk (60-72% dari unit_price)...")
        n_p = _backfill_cost_prices(db)
        print(f"  Updated cost_price untuk {n_p} produk")

        # Show sample
        rs = db.execute(text("""
            SELECT sku, name, unit_price, cost_price,
                   ROUND((cost_price / unit_price * 100)::numeric, 1) AS pct
            FROM products
            ORDER BY random() LIMIT 5
        """))
        print()
        print("  Sample harga jual vs harga beli:")
        print(f"  {'SKU':<18} {'Name':<35} {'Jual':>10} {'Beli':>10} {'Beli/Jual':>10}")
        for r in rs:
            print(f"  {r[0]:<18} {r[1][:33]:<35} Rp{float(r[2]):>9,.0f} Rp{float(r[3]):>9,.0f} {float(r[4]):>8.1f}%")

        # ── Step 2: Cleanup PO existing ──
        print()
        print("Step 2: Cleanup PO existing...")
        n_mov = db.query(StockMovement).filter(
            StockMovement.movement_type == MovementType.PURCHASE
        ).delete(synchronize_session=False)
        n_det = db.query(InboundDetail).delete(synchronize_session=False)
        n_po = db.query(InboundOrder).delete(synchronize_session=False)
        db.commit()
        print(f"  Hapus {n_po} PO, {n_det} detail lines, {n_mov} PURCHASE movements")

        # ── Step 3: Regenerate 342 PO ──
        print()
        print(f"Step 3: Generate {TARGET_PO_COUNT} PO...")
        new_orders = _regenerate_pos(db)
        n_new_det = db.query(InboundDetail).count()
        print(f"  Created {len(new_orders)} PO, {n_new_det} detail lines")

        # ── Step 4: Rebuild PURCHASE movements ──
        print()
        print("Step 4: Rebuild PURCHASE stock movements...")
        n_mov_new = _rebuild_purchase_movements(db)
        print(f"  Created {n_mov_new} PURCHASE movements")

        # ── Step 5: Verify ──
        print()
        print("=== VERIFIKASI ===")
        total_po = db.query(InboundOrder).count()
        print(f"Total PO: {total_po}")

        # Konsistensi unit_cost vs cost_price
        bad = db.execute(text("""
            SELECT COUNT(*) FROM inbound_details d
            JOIN products p ON d.product_id = p.id
            WHERE d.unit_cost <> p.cost_price
        """)).scalar()
        print(f"Detail dengan unit_cost ≠ product.cost_price: {bad} (should be 0)")

        rs = db.execute(text("""
            SELECT EXTRACT(YEAR FROM order_date)::int as yr, COUNT(*)
            FROM inbound_orders GROUP BY yr ORDER BY yr
        """))
        print()
        print("Per tahun:")
        for r in rs:
            print(f"  {r[0]}: {r[1]:>4d} PO")

        rs = db.execute(text("""
            SELECT s.name, COUNT(io.id) as n
            FROM suppliers s LEFT JOIN inbound_orders io ON io.supplier_id = s.id
            GROUP BY s.id, s.name ORDER BY n DESC
        """))
        print()
        print("Per supplier:")
        for r in rs:
            print(f"  {r[0]:<40s} {r[1]:>4d} PO")

    finally:
        db.close()


if __name__ == "__main__":
    main()
