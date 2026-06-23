"""
Stock Adjustment testing — PATCH /products/{id}/adjust-stock
─────────────────────────────────────────────────────────────
Endpoint untuk manual stock adjustment (positive = add, negative = reduce).
Use case: koreksi opname fisik, kerugian/loss, penambahan stok return, dll.

Cek:
  - Happy path: +N → stock naik, ADJUSTMENT movement record
  - Reduce: -N → stock turun
  - Edge: adjustment yang bikin stock negatif → 400 (TIDAK boleh crash)
  - Edge: zero adjustment (no-op)
  - Edge: very large +/- adjustment
  - Invalid product_id → 404
  - Edge: reason oversize, special chars, null
  - Integrity: stock_before + adjustment = stock_after, dan match current_stock
"""
import os
import sys

os.environ["DEV_AUTO_CREATE"] = "0"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

_reconfigure = getattr(sys.stdout, "reconfigure", None)
if _reconfigure:
    try:
        _reconfigure(encoding="utf-8")
    except Exception:
        pass

from fastapi.testclient import TestClient
from app.main import app

PASS, FAIL, WARN = "[PASS]", "[FAIL]", "[WARN]"
results = []


def step(name, ok, detail="", sev="FAIL"):
    s = PASS if ok else (WARN if sev == "WARN" else FAIL)
    results.append((s, name, detail))
    pre = f"  {s} {name}"
    if detail:
        pre += f"  | {detail}"
    print(pre)


def main():
    with TestClient(app) as client:
        # Setup
        prod_r = client.get("/products/?limit=5")
        products = prod_r.json()
        if not products:
            print("[ABORT] No products")
            return 1
        prod = products[0]
        prod_id = prod["id"]
        baseline_stock = prod["current_stock"]
        print(f"  [SETUP] Using product {prod['sku']} (stock={baseline_stock})\n")

        # Track total adjustment supaya bisa cleanup di akhir
        net_change = 0

        print("=== A. HAPPY PATH: ADD STOCK ===")
        r = client.patch(f"/products/{prod_id}/adjust-stock", json={
            "adjustment": 100,
            "reason": "Test add stock — opname kelebihan",
        })
        step("PATCH +100 stock -> 200", r.status_code == 200,
             f"status={r.status_code}, body={r.text[:200]}")
        if r.status_code == 200:
            net_change += 100
            d = r.json()
            step(f"Stock baru = baseline + 100",
                 d["current_stock"] == baseline_stock + 100,
                 f"expected={baseline_stock+100}, actual={d['current_stock']}")

            # Cek movement record
            r_mov = client.get(f"/stock-movements/?product_id={prod_id}&limit=1")
            if r_mov.status_code == 200:
                movs = r_mov.json().get("items", [])
                if movs:
                    latest = movs[0]
                    step("Movement type = ADJUSTMENT",
                         latest.get("movement_type") == "ADJUSTMENT")
                    step("Movement quantity = +100",
                         latest.get("quantity") == 100)
                    step("Movement reason saved",
                         "opname" in str(latest.get("notes", "")).lower())

        print()
        print("=== B. HAPPY PATH: REDUCE STOCK ===")
        r = client.patch(f"/products/{prod_id}/adjust-stock", json={
            "adjustment": -30,
            "reason": "Test reduce stock — barang rusak",
        })
        step("PATCH -30 stock -> 200", r.status_code == 200,
             f"status={r.status_code}")
        if r.status_code == 200:
            net_change -= 30
            expected = baseline_stock + net_change
            d = r.json()
            step(f"Stock = baseline + net_change",
                 d["current_stock"] == expected,
                 f"expected={expected}, actual={d['current_stock']}")

        print()
        print("=== C. EDGE: STOCK NEGATIF (rejected) ===")
        # Ambil current stock
        r_p = client.get(f"/products/{prod_id}")
        cur = r_p.json()["current_stock"]
        r = client.patch(f"/products/{prod_id}/adjust-stock", json={
            "adjustment": -(cur + 9999999),
            "reason": "Should fail",
        })
        step("Adjustment yang bikin stock negatif -> 400",
             r.status_code == 400, f"status={r.status_code}")

        # Verify stock TIDAK berubah karena gagal
        r_p2 = client.get(f"/products/{prod_id}")
        step("Stock tidak berubah setelah 400",
             r_p2.json()["current_stock"] == cur,
             f"before={cur}, after={r_p2.json()['current_stock']}")

        print()
        print("=== D. EDGE: ZERO ADJUSTMENT ===")
        r = client.patch(f"/products/{prod_id}/adjust-stock", json={
            "adjustment": 0,
            "reason": "No-op test",
        })
        step("Zero adjustment -> 200 atau 422",
             r.status_code in (200, 422),
             f"status={r.status_code}",
             sev="WARN" if r.status_code == 200 else "FAIL")
        if r.status_code == 200:
            # Verify stock tidak berubah
            r_p = client.get(f"/products/{prod_id}")
            step("Stock tidak berubah dengan adjustment=0",
                 r_p.json()["current_stock"] == cur)

        print()
        print("=== E. EDGE: VERY LARGE ADJUSTMENT ===")
        r = client.patch(f"/products/{prod_id}/adjust-stock", json={
            "adjustment": 999999,
            "reason": "Massive add test",
        })
        step("Adjustment +999999 -> 200",
             r.status_code == 200, f"status={r.status_code}")
        if r.status_code == 200:
            net_change += 999999

        print()
        print("=== F. INVALID PAYLOAD ===")
        # Missing adjustment
        r = client.patch(f"/products/{prod_id}/adjust-stock", json={
            "reason": "No adjustment field"
        })
        step("Missing adjustment -> 422", r.status_code == 422)

        # Wrong type
        r = client.patch(f"/products/{prod_id}/adjust-stock", json={
            "adjustment": "not_a_number"
        })
        step("Adjustment string -> 422", r.status_code == 422)

        # Float instead of int
        r = client.patch(f"/products/{prod_id}/adjust-stock", json={
            "adjustment": 5.5
        })
        step("Adjustment float -> 422 or coerced",
             r.status_code in (200, 422),
             f"status={r.status_code}",
             sev="WARN" if r.status_code == 200 else "FAIL")
        if r.status_code == 200:
            net_change += 5

        # Null adjustment
        r = client.patch(f"/products/{prod_id}/adjust-stock", json={
            "adjustment": None
        })
        step("Adjustment null -> 422", r.status_code == 422)

        # Reason oversize (>200)
        r = client.patch(f"/products/{prod_id}/adjust-stock", json={
            "adjustment": 1,
            "reason": "X" * 500,
        })
        step("Reason oversize -> 422", r.status_code == 422)

        # Reason dengan special chars
        r = client.patch(f"/products/{prod_id}/adjust-stock", json={
            "adjustment": 1,
            "reason": "<script>alert(1)</script>",
        })
        step("Reason XSS payload accepted (DB literal)",
             r.status_code == 200, f"status={r.status_code}")
        if r.status_code == 200:
            net_change += 1

        # Reason SQLi
        r = client.patch(f"/products/{prod_id}/adjust-stock", json={
            "adjustment": 1,
            "reason": "'; DROP TABLE products; --",
        })
        step("Reason SQLi payload accepted (DB literal)",
             r.status_code == 200, f"status={r.status_code}")
        if r.status_code == 200:
            net_change += 1
            # Verify tidak drop table
            r_check = client.get("/products/?limit=1")
            step("Tabel products tidak hilang setelah SQLi",
                 r_check.status_code == 200 and len(r_check.json()) > 0)

        # Reason emoji
        r = client.patch(f"/products/{prod_id}/adjust-stock", json={
            "adjustment": 1,
            "reason": "Barang masuk 🔥📦",
        })
        step("Reason dengan emoji unicode -> 200",
             r.status_code == 200, f"status={r.status_code}")
        if r.status_code == 200:
            net_change += 1

        # Reason None
        r = client.patch(f"/products/{prod_id}/adjust-stock", json={
            "adjustment": 1,
            "reason": None,
        })
        # None tidak diizinkan kalau field type adalah str (default "" tapi None != "")
        step("Reason null -> 200 atau 422",
             r.status_code in (200, 422),
             f"status={r.status_code}",
             sev="WARN" if r.status_code == 422 else "FAIL")
        if r.status_code == 200:
            net_change += 1

        # Reason default (kosong)
        r = client.patch(f"/products/{prod_id}/adjust-stock", json={
            "adjustment": 1,
        })
        step("Tanpa reason (default) -> 200", r.status_code == 200)
        if r.status_code == 200:
            net_change += 1

        print()
        print("=== G. INVALID PRODUCT ===")
        r = client.patch("/products/non-existent-xxx/adjust-stock", json={
            "adjustment": 1, "reason": "test",
        })
        step("Invalid product_id -> 404", r.status_code == 404,
             f"status={r.status_code}")

        # NUL byte injection (sudah ditangani global handler)
        r = client.patch("/products/%00null/adjust-stock", json={
            "adjustment": 1, "reason": "test",
        })
        step("NUL byte path -> 400 (global handler)",
             r.status_code == 400, f"status={r.status_code}")

        print()
        print("=== H. INTEGRITY CHECK ===")
        # Stock current = baseline + net_change
        r_p = client.get(f"/products/{prod_id}")
        actual = r_p.json()["current_stock"]
        expected = baseline_stock + net_change
        step(f"current_stock = baseline + total adjustments",
             actual == expected,
             f"baseline={baseline_stock}, net_change={net_change:+d}, "
             f"expected={expected}, actual={actual}")

        # Latest movement.stock_after = current_stock
        r_mov = client.get(f"/stock-movements/?product_id={prod_id}&limit=1")
        if r_mov.status_code == 200 and r_mov.json().get("items"):
            latest = r_mov.json()["items"][0]
            step("Latest movement.stock_after = current_stock",
                 latest.get("stock_after") == actual,
                 f"stock_after={latest.get('stock_after')}, current={actual}")

        print()
        print("=== I. CLEANUP (restore stock ke baseline) ===")
        # Reverse net_change supaya tidak mengotori DB
        if net_change != 0:
            r = client.patch(f"/products/{prod_id}/adjust-stock", json={
                "adjustment": -net_change,
                "reason": "Test cleanup — reverse",
            })
            if r.status_code == 200:
                print(f"  Cleanup: reverse {net_change:+d} -> {-net_change:+d}")
                r_final = client.get(f"/products/{prod_id}")
                final = r_final.json()["current_stock"]
                step(f"Stock kembali ke baseline ({baseline_stock})",
                     final == baseline_stock,
                     f"baseline={baseline_stock}, final={final}")

        print()
        print("=== SUMMARY ===")
        n_pass = sum(1 for s, _, _ in results if s == PASS)
        n_fail = sum(1 for s, _, _ in results if s == FAIL)
        n_warn = sum(1 for s, _, _ in results if s == WARN)
        print(f"PASS: {n_pass}, FAIL: {n_fail}, WARN: {n_warn}, TOTAL: {len(results)}")

        if n_fail > 0:
            print()
            print("FAILED:")
            for s, name, detail in results:
                if s == FAIL:
                    print(f"  X {name}: {detail}")
        if n_warn > 0:
            print()
            print("WARNINGS:")
            for s, name, detail in results:
                if s == WARN:
                    print(f"  ! {name}: {detail}")

        return n_fail


if __name__ == "__main__":
    sys.exit(0 if main() == 0 else 1)
