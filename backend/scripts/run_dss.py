"""
Quick CLI to trigger the full DSS pipeline.
Run from backend/ directory:
    python -m scripts.run_dss
"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import SessionLocal
from app.services.dss_engine import run_full_dss

if __name__ == "__main__":
    db = SessionLocal()
    try:
        results = run_full_dss(db)
        print(f"\n{'SKU':<10} {'Name':<28} {'Cat':>3} {'Forecast':>9} {'EOQ':>6} {'SS':>6} {'ROP':>6} {'Status'}")
        print("-" * 90)
        for r in results:
            print(
                f"{r.sku:<10} {r.name[:27]:<28} {r.abc_category:>3} "
                f"{r.forecast_next_period:>9.1f} {r.eoq:>6} {r.safety_stock:>6} "
                f"{r.rop:>6} {r.status}"
            )
        print(f"\n✓ DSS completed for {len(results)} products")
    finally:
        db.close()
