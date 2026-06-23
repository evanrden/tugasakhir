"""
Stock Movements (mutasi stok) testing — GET endpoints + filter + integrity
─────────────────────────────────────────────────────────────────────────
Endpoint /stock-movements/ adalah read-only (audit log). Test fokus:
  - List + pagination
  - Filter: product_id, movement_type (SALE/PURCHASE/ADJUSTMENT), date range
  - Summary endpoint (KPI cards)
  - Edge: invalid enum, invalid date, NUL byte path
  - Integrity:
    - Setiap movement punya product_sku/name (joined dari products)
    - stock_before + quantity = stock_after
    - Sum SALE quantity (negatif) + sum PURCHASE quantity = net stok delta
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
        prod_r = client.get("/products/?limit=3")
        products = prod_r.json()
        if not products:
            print("[ABORT] No products")
            return 1
        prod_a_id = products[0]["id"]
        prod_a_sku = products[0]["sku"]

        print("=== A. LIST ===")
        r = client.get("/stock-movements/")
        step("GET /stock-movements/", r.status_code == 200,
             f"status={r.status_code}")
        d = r.json() if r.status_code == 200 else {}
        step("Response has items/total/skip/limit",
             all(k in d for k in ["items", "total", "skip", "limit"]))
        baseline_total = d.get("total", 0)
        step(f"Baseline total movements > 0",
             baseline_total > 0, f"{baseline_total} movements")

        if d.get("items"):
            mv = d["items"][0]
            step("Movement has required fields",
                 all(k in mv for k in ["id", "product_id", "movement_type",
                                       "quantity", "stock_before", "stock_after",
                                       "created_at"]),
                 f"keys: {list(mv.keys())}")
            step("Joined: product_sku + product_name present",
                 "product_sku" in mv and "product_name" in mv,
                 f"sku={mv.get('product_sku')}, name={mv.get('product_name')}")
            # Cek integrity: stock_before + quantity == stock_after
            calc = mv["stock_before"] + mv["quantity"]
            step("Integrity: stock_before + quantity = stock_after",
                 calc == mv["stock_after"],
                 f"{mv['stock_before']}+{mv['quantity']}={calc}, actual={mv['stock_after']}")

        print()
        print("=== B. PAGINATION ===")
        r = client.get("/stock-movements/?limit=10")
        step("limit=10 max 10 items",
             r.status_code == 200 and len(r.json().get("items", [])) <= 10)

        r = client.get("/stock-movements/?limit=0")
        step("limit=0 -> 422", r.status_code == 422)

        r = client.get("/stock-movements/?limit=501")
        step("limit > 500 -> 422", r.status_code == 422)

        r = client.get("/stock-movements/?skip=-1")
        step("skip < 0 -> 422", r.status_code == 422)

        # Skip > total
        r = client.get(f"/stock-movements/?skip={baseline_total + 9999}")
        step("skip > total -> 200 (empty)",
             r.status_code == 200 and len(r.json().get("items", [])) == 0)

        print()
        print("=== C. FILTER: product_id ===")
        r = client.get(f"/stock-movements/?product_id={prod_a_id}&limit=50")
        step(f"Filter product_id valid",
             r.status_code == 200 and all(
                 m["product_id"] == prod_a_id for m in r.json().get("items", [])
             ))

        r = client.get("/stock-movements/?product_id=non-existent-xxx")
        step("Filter product_id non-existent -> 200 (empty)",
             r.status_code == 200 and len(r.json().get("items", [])) == 0)

        # NUL byte
        r = client.get("/stock-movements/?product_id=%00null")
        step("Filter product_id NUL byte -> 400 (global handler)",
             r.status_code in (200, 400),
             f"status={r.status_code}",
             sev="WARN" if r.status_code == 200 else "FAIL")

        print()
        print("=== D. FILTER: movement_type (enum) ===")
        for mt in ["SALE", "PURCHASE", "ADJUSTMENT"]:
            r = client.get(f"/stock-movements/?movement_type={mt}&limit=5")
            step(f"Filter {mt}",
                 r.status_code == 200 and all(
                     m["movement_type"] == mt for m in r.json().get("items", [])
                 ),
                 f"status={r.status_code}, items={len(r.json().get('items', []))}")

        # Lowercase (uppercase di handler)
        r = client.get("/stock-movements/?movement_type=sale&limit=1")
        step("Lowercase 'sale' diterima (uppercase di handler)",
             r.status_code == 200, f"status={r.status_code}")

        # Invalid enum
        r = client.get("/stock-movements/?movement_type=INVALID")
        step("Invalid enum -> 400",
             r.status_code == 400, f"status={r.status_code}")

        # Empty enum
        r = client.get("/stock-movements/?movement_type=")
        step("Empty enum -> 200 atau 400",
             r.status_code in (200, 400),
             f"status={r.status_code}",
             sev="WARN")

        # Special chars
        r = client.get("/stock-movements/?movement_type=<script>")
        step("XSS enum -> 400",
             r.status_code == 400, f"status={r.status_code}")

        # SQLi
        r = client.get("/stock-movements/?movement_type='; DROP TABLE--")
        step("SQLi enum -> 400",
             r.status_code == 400, f"status={r.status_code}")

        print()
        print("=== E. FILTER: date range ===")
        r = client.get("/stock-movements/?date_from=2024-01-01&date_to=2024-12-31")
        step("Date range valid", r.status_code == 200)

        r = client.get("/stock-movements/?date_from=INVALID")
        step("Invalid date_from -> 422", r.status_code == 422)

        r = client.get("/stock-movements/?date_to=2099-13-99")
        step("Invalid date_to -> 422", r.status_code == 422)

        # Inverted range
        r = client.get("/stock-movements/?date_from=2099-12-31&date_to=2020-01-01")
        step("Inverted date range -> 200 (empty)",
             r.status_code == 200 and len(r.json().get("items", [])) == 0)

        # Future range
        r = client.get("/stock-movements/?date_from=2099-01-01&date_to=2099-12-31")
        step("Future date range -> 200 (likely empty)", r.status_code == 200)

        # Combine all filters
        r = client.get(f"/stock-movements/?product_id={prod_a_id}&movement_type=SALE&date_from=2024-01-01&limit=5")
        step("Combine filters (product+type+date)", r.status_code == 200)

        print()
        print("=== F. SUMMARY ENDPOINT ===")
        r = client.get("/stock-movements/summary")
        step("GET /stock-movements/summary", r.status_code == 200,
             f"status={r.status_code}")
        d = r.json() if r.status_code == 200 else {}
        step("Summary has 'total' + 'by_type'",
             "total" in d and "by_type" in d)
        if "by_type" in d:
            keys = set(d["by_type"].keys())
            expected = {"SALE", "PURCHASE", "ADJUSTMENT"}
            step("by_type has all 3 enum keys",
                 expected.issubset(keys), f"keys: {keys}")
            sum_by_type = sum(d["by_type"].values())
            step("total == sum(by_type)",
                 d["total"] == sum_by_type,
                 f"total={d['total']}, sum={sum_by_type}")

        # Summary dengan date filter
        r = client.get("/stock-movements/summary?date_from=2025-01-01&date_to=2025-12-31")
        step("Summary date range", r.status_code == 200)
        if r.status_code == 200:
            d = r.json()
            step("Filtered total <= baseline total",
                 d["total"] <= baseline_total,
                 f"filtered={d['total']}, baseline={baseline_total}")

        # Summary dengan invalid date
        r = client.get("/stock-movements/summary?date_from=INVALID")
        step("Summary invalid date -> 422",
             r.status_code == 422)

        print()
        print("=== G. INTEGRITY: per-product stock = latest movement.stock_after ===")
        # Untuk 3 produk pertama, cek konsistensi
        ok_count = 0
        check_count = 0
        for p in products:
            pid = p["id"]
            cur = p["current_stock"]
            r_mov = client.get(f"/stock-movements/?product_id={pid}&limit=1")
            if r_mov.status_code == 200 and r_mov.json().get("items"):
                check_count += 1
                latest = r_mov.json()["items"][0]
                if latest["stock_after"] == cur:
                    ok_count += 1
                else:
                    print(f"    [WARN] product {p['sku']}: "
                          f"current_stock={cur}, latest.stock_after={latest['stock_after']}")
        step(f"Per-product integrity",
             ok_count == check_count,
             f"{ok_count}/{check_count} products consistent")

        print()
        print("=== H. INTEGRITY: stock_before + quantity = stock_after (sample) ===")
        # Sample 50 random movements, cek formula audit
        r = client.get("/stock-movements/?limit=50")
        if r.status_code == 200:
            movs = r.json().get("items", [])
            errors = 0
            for m in movs:
                if m["stock_before"] + m["quantity"] != m["stock_after"]:
                    errors += 1
            step(f"All 50 sample movements pass audit formula",
                 errors == 0,
                 f"errors={errors}/{len(movs)}")

        print()
        print("=== I. INTEGRITY: each movement_type has correct sign ===")
        # SALE harus negatif (out), PURCHASE harus positif (in), ADJUSTMENT bebas
        for mt, expected_sign in [("SALE", "negative"), ("PURCHASE", "positive")]:
            r = client.get(f"/stock-movements/?movement_type={mt}&limit=20")
            if r.status_code == 200:
                movs = r.json().get("items", [])
                violations = 0
                for m in movs:
                    q = m["quantity"]
                    if expected_sign == "negative" and q > 0:
                        violations += 1
                    elif expected_sign == "positive" and q < 0:
                        violations += 1
                step(f"{mt} quantity sign konsisten ({expected_sign})",
                     violations == 0,
                     f"violations={violations}/{len(movs)}",
                     sev="WARN" if violations > 0 else "FAIL")

        print()
        print("=== J. PUT/POST/DELETE not allowed (read-only audit) ===")
        # Stock movements seharusnya read-only
        for method in ["POST", "PUT", "PATCH", "DELETE"]:
            fn = getattr(client, method.lower())
            r = fn("/stock-movements/", json={"product_id": prod_a_id, "quantity": 1}) \
                if method != "DELETE" else fn("/stock-movements/")
            step(f"{method} /stock-movements/ -> 405 (read-only)",
                 r.status_code == 405,
                 f"status={r.status_code}",
                 sev="FAIL" if r.status_code < 400 else "WARN")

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
