"""
Stock Movement Reconciliation
─────────────────────────────
Fix historical data integrity: untuk produk yang current_stock != latest
movement.stock_after, buat 1 ADJUSTMENT movement bertanda 'reconciliation'
yang mem-bridge gap antara audit log dan stok aktual.

Use case: seed/backfill script di masa lalu set current_stock secara langsung
tanpa membuat StockMovement record yang sesuai. Script ini menambal audit
trail supaya konsisten.

CATATAN: Script ini WRITE ke DB (insert StockMovement + no change to product).
Backup DB dulu sebelum jalanin kalau ragu.
"""
import os
import sys
from datetime import datetime, timezone

os.environ['DEV_AUTO_CREATE'] = '0'
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_reconfigure = getattr(sys.stdout, "reconfigure", None)
if _reconfigure:
    try:
        _reconfigure(encoding="utf-8")
    except Exception:
        pass

from app.database import SessionLocal
from app.models.models import Product, StockMovement, MovementType


def main():
    db = SessionLocal()
    try:
        products = db.query(Product).all()
        mismatches = []

        # Identify mismatches
        for p in products:
            # Find latest movement by created_at then id (tie-break)
            latest = (
                db.query(StockMovement)
                .filter(StockMovement.product_id == p.id)
                .order_by(StockMovement.created_at.desc(), StockMovement.id.desc())
                .first()
            )
            if latest is None:
                continue  # produk tanpa movement
            if latest.stock_after != p.current_stock:
                mismatches.append((p, latest))

        print(f"=== STOCK RECONCILIATION ===")
        print(f"Total products: {len(products)}")
        print(f"Mismatches found: {len(mismatches)}")
        print()

        if not mismatches:
            print("Sudah konsisten — tidak ada yang perlu di-reconcile.")
            return 0

        # Show what will be done
        print("Akan dibuat ADJUSTMENT movements:")
        for p, latest in mismatches:
            delta = p.current_stock - latest.stock_after
            print(f"  {p.sku:15s} | latest.after={latest.stock_after:5d}, "
                  f"current_stock={p.current_stock:5d}, delta={delta:+5d}")

        # Confirm: pass --yes/-y untuk skip prompt (CI-friendly)
        if "--yes" not in sys.argv and "-y" not in sys.argv:
            print()
            try:
                ans = input("Lanjut buat ADJUSTMENT records? [y/N]: ").strip().lower()
                if ans != 'y':
                    print("Dibatalkan.")
                    return 0
            except EOFError:
                print("(Non-interactive; gunakan --yes untuk auto-confirm.)")
                return 0

        # Apply
        now = datetime.now(timezone.utc)
        for p, latest in mismatches:
            delta = p.current_stock - latest.stock_after
            mv = StockMovement(
                product_id=p.id,
                movement_type=MovementType.ADJUSTMENT,
                quantity=delta,
                stock_before=latest.stock_after,
                stock_after=p.current_stock,
                reference_id=None,
                notes=f"Reconciliation: menambal gap audit historis ({delta:+d} unit)",
                created_at=now,
            )
            db.add(mv)
        db.commit()
        print(f"Dibuat {len(mismatches)} ADJUSTMENT records.")
        return 0
    finally:
        db.close()


if __name__ == "__main__":
    sys.exit(main())
