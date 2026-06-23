"""DSS + Dashboard testing — crash check, edge cases, integrity.

Modul yang ditest:
  DSS  : 9 endpoint (run full, run single, calculations, detail, parameters, abc, reorder-suggestions)
  Dashboard: 6 endpoint (summary, activity, abc, alerts, forecast, recommendations)
"""
import os
import sys
import time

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
        prods = client.get('/products/?limit=5').json()
        if not prods:
            print("[ABORT] No products")
            return 1
        sample_pid = prods[0]['id']
        sample_sku = prods[0]['sku']

        # =====================================================================
        # DSS TESTS
        # =====================================================================
        print("=" * 60)
        print("=== DSS MODULE ===")
        print("=" * 60)

        print("\n=== A. GET /dss/calculations (latest per product) ===")
        r = client.get("/dss/calculations")
        step("GET /dss/calculations", r.status_code == 200,
             f"status={r.status_code}")
        if r.status_code == 200:
            calcs = r.json()
            step(f"Returns {len(calcs)} calculations",
                 isinstance(calcs, list) and len(calcs) > 0,
                 f"count={len(calcs)}")
            if calcs:
                c = calcs[0]
                expected_keys = ["id", "product_id"]
                step("Calculation has core fields",
                     all(k in c for k in expected_keys),
                     f"keys: {list(c.keys())[:10]}")

        print("\n=== B. GET /dss/calculations/{product_id} (history) ===")
        r = client.get(f"/dss/calculations/{sample_pid}")
        step("GET history valid product", r.status_code == 200)
        r = client.get(f"/dss/calculations/{sample_pid}?limit=3")
        step("History with limit=3",
             r.status_code == 200 and len(r.json()) <= 3)
        r = client.get("/dss/calculations/non-existent-xxx")
        step("History non-existent product -> 200 (empty)",
             r.status_code == 200)
        r = client.get("/dss/calculations/%00null")
        step("NUL byte in path -> 400 (global handler)",
             r.status_code == 400, f"status={r.status_code}")

        print("\n=== C. GET /dss/detail/{product_id} ===")
        r = client.get(f"/dss/detail/{sample_pid}")
        step(f"GET detail valid product ({sample_sku})",
             r.status_code == 200, f"status={r.status_code}")
        if r.status_code == 200:
            d = r.json()
            print(f"    [INFO] Detail keys: {list(d.keys())[:15]}")
            # Common fields expected: forecast methods, EOQ, ROP, etc.
            useful_keys = ["product_id", "product_name", "abc_category",
                           "forecast", "eoq", "safety_stock", "rop",
                           "current_stock", "trend_data"]
            present = [k for k in useful_keys if k in d]
            step(f"Detail has useful keys",
                 len(present) >= 3,
                 f"present: {present}")

        r = client.get("/dss/detail/non-existent-xxx")
        step("Detail non-existent product -> 404",
             r.status_code == 404, f"status={r.status_code}")

        r = client.get("/dss/detail/%00null")
        step("NUL byte path -> 400", r.status_code == 400)

        print("\n=== D. GET /dss/parameters ===")
        r = client.get("/dss/parameters")
        step("GET parameters", r.status_code == 200,
             f"status={r.status_code}")
        if r.status_code == 200:
            p = r.json()
            print(f"    [INFO] Parameters: {p}")
            step("Parameters has expected keys",
                 isinstance(p, dict) and len(p) > 0)

        print("\n=== E. PATCH /dss/parameters (update buffer params) ===")
        # Get current first
        original = client.get("/dss/parameters").json() if r.status_code == 200 else {}

        # Valid update — try common buffer fields
        for field, value in [
            ("z_safety", 1.65),
            ("default_lead_time_days", 30),
            ("default_ordering_cost", 50000),
        ]:
            r = client.patch("/dss/parameters", json={field: value})
            step(f"PATCH {field}={value}",
                 r.status_code < 500,
                 f"status={r.status_code}",
                 sev="FAIL" if r.status_code >= 500 else "WARN")

        # Restore if changed (best-effort)
        if original:
            try:
                client.patch("/dss/parameters", json=original)
            except Exception:
                pass

        # Fuzz invalid params
        for body in [
            {"z_safety": "not_a_number"},
            {"z_safety": -1},
            {"default_lead_time_days": 0},
            {"unknown_field": "should_be_ignored"},
            {},
        ]:
            r = client.patch("/dss/parameters", json=body)
            step(f"PATCH parameters fuzz {body}",
                 r.status_code < 500,
                 f"status={r.status_code}",
                 sev="FAIL" if r.status_code >= 500 else "WARN")

        print("\n=== F. POST /dss/run/{product_id} (single product) ===")
        # Single-product DSS run — fast (~0.5-2s)
        t0 = time.perf_counter()
        r = client.post(f"/dss/run/{sample_pid}")
        elapsed = time.perf_counter() - t0
        step(f"POST /dss/run/{sample_sku} (took {elapsed*1000:.0f}ms)",
             r.status_code == 200,
             f"status={r.status_code}, body={r.text[:200]}")

        r = client.post("/dss/run/non-existent-xxx")
        step("POST run non-existent -> 404 atau 400 atau 200",
             r.status_code in (200, 400, 404, 422),
             f"status={r.status_code}",
             sev="WARN" if r.status_code != 404 else "FAIL")

        r = client.post("/dss/run/%00null")
        # 400 (global ValueError handler) atau 404 (local handler treat as 'not found')
        # keduanya valid — yang penting bukan 500.
        step("POST run NUL byte -> 400 atau 404 (no crash)",
             r.status_code in (400, 404), f"status={r.status_code}")

        print("\n=== G. POST /dss/abc (re-run ABC classification) ===")
        t0 = time.perf_counter()
        r = client.post("/dss/abc")
        elapsed = time.perf_counter() - t0
        step(f"POST /dss/abc (took {elapsed*1000:.0f}ms)",
             r.status_code == 200,
             f"status={r.status_code}, body={r.text[:200]}")

        print("\n=== H. GET /dss/reorder-suggestions ===")
        r = client.get("/dss/reorder-suggestions")
        step("GET reorder suggestions", r.status_code == 200,
             f"status={r.status_code}")
        if r.status_code == 200:
            sugg = r.json()
            print(f"    [INFO] {len(sugg) if isinstance(sugg, list) else 'N/A'} suggestions")
            if isinstance(sugg, list) and sugg:
                s = sugg[0]
                step("Suggestion has product info",
                     "product_id" in s or "sku" in s,
                     f"keys: {list(s.keys())[:10]}")

        print("\n=== I. POST /dss/run (FULL PIPELINE — heavy) ===")
        # Heavy: bisa 30-120 detik untuk 317 products
        print("    [INFO] Triggering full DSS pipeline... (bisa lama)")
        t0 = time.perf_counter()
        r = client.post("/dss/run")
        elapsed = time.perf_counter() - t0
        step(f"POST /dss/run full pipeline ({elapsed:.1f}s)",
             r.status_code == 200,
             f"status={r.status_code}",
             sev="WARN" if elapsed > 180 else "FAIL")
        if r.status_code == 200:
            results_list = r.json()
            step(f"Returns calculation for all products",
                 isinstance(results_list, list) and len(results_list) > 100,
                 f"count={len(results_list) if isinstance(results_list, list) else 'N/A'}")

        # =====================================================================
        # DASHBOARD TESTS
        # =====================================================================
        print()
        print("=" * 60)
        print("=== DASHBOARD MODULE ===")
        print("=" * 60)

        print("\n=== J. GET /dashboard/summary ===")
        r = client.get("/dashboard/summary")
        step("GET /dashboard/summary", r.status_code == 200,
             f"status={r.status_code}")
        if r.status_code == 200:
            s = r.json()
            print(f"    [INFO] Summary keys: {list(s.keys())}")
            expected = ["total_products", "total_stock_value"]
            step("Summary has core KPIs",
                 all(k in s for k in expected),
                 f"missing: {[k for k in expected if k not in s]}")

        # Repeat 3x for stability
        for i in range(3):
            r = client.get("/dashboard/summary")
            step(f"Summary stable (call #{i+1})",
                 r.status_code == 200,
                 f"status={r.status_code}")

        print("\n=== K. GET /dashboard/activity ===")
        r = client.get("/dashboard/activity")
        step("GET activity (default 30 days)", r.status_code == 200)
        if r.status_code == 200:
            a = r.json()
            print(f"    [INFO] Activity keys: {list(a.keys())}")
            expected = ["label", "period_from", "period_to", "kpi", "top_products"]
            step("Activity has expected keys",
                 all(k in a for k in expected),
                 f"keys: {list(a.keys())}")

        # Various days values
        for days in [1, 7, 30, 90, 365, 730]:
            r = client.get(f"/dashboard/activity?days={days}")
            step(f"Activity days={days}", r.status_code == 200,
                 f"status={r.status_code}")

        # Edge: days too small / too big
        for days in [0, -1, 731, 9999]:
            r = client.get(f"/dashboard/activity?days={days}")
            step(f"Activity days={days} -> 422",
                 r.status_code == 422, f"status={r.status_code}")

        # Date range
        r = client.get("/dashboard/activity?date_from=2025-01-01&date_to=2025-12-31")
        step("Activity custom date range", r.status_code == 200)

        # Invalid dates
        r = client.get("/dashboard/activity?date_from=INVALID")
        step("Activity invalid date -> 422", r.status_code == 422)

        # Inverted range
        r = client.get("/dashboard/activity?date_from=2099-12-31&date_to=2020-01-01")
        step("Activity inverted range -> 200 (empty)",
             r.status_code == 200, f"status={r.status_code}")

        print("\n=== L. GET /dashboard/abc ===")
        r = client.get("/dashboard/abc")
        step("GET ABC distribution", r.status_code == 200,
             f"status={r.status_code}")
        if r.status_code == 200:
            abc = r.json()
            step(f"Returns ABC list",
                 isinstance(abc, list) and len(abc) >= 3,
                 f"count={len(abc) if isinstance(abc, list) else 'N/A'}")

        print("\n=== M. GET /dashboard/alerts ===")
        r = client.get("/dashboard/alerts")
        step("GET alerts", r.status_code == 200,
             f"status={r.status_code}")
        if r.status_code == 200:
            alerts = r.json()
            print(f"    [INFO] Total alerts: {len(alerts)}")
            critical = [a for a in alerts if a.get("status") == "CRITICAL"]
            print(f"    [INFO] Critical alerts: {len(critical)}")

        print("\n=== N. GET /dashboard/forecast/{product_id} ===")
        r = client.get(f"/dashboard/forecast/{sample_pid}")
        step("GET forecast valid product", r.status_code == 200,
             f"status={r.status_code}")
        if r.status_code == 200:
            f = r.json()
            print(f"    [INFO] Forecast keys: {list(f.keys())}")

        r = client.get("/dashboard/forecast/non-existent-xxx")
        step("Forecast non-existent -> 404",
             r.status_code == 404, f"status={r.status_code}")

        r = client.get("/dashboard/forecast/%00null")
        step("Forecast NUL byte -> 400", r.status_code == 400)

        print("\n=== O. GET /dashboard/recommendations ===")
        r = client.get("/dashboard/recommendations")
        step("GET recommendations", r.status_code == 200,
             f"status={r.status_code}")
        if r.status_code == 200:
            rec = r.json()
            n = len(rec) if isinstance(rec, list) else "N/A"
            print(f"    [INFO] Recommendations count: {n}")

        print("\n=== P. STRESS: dashboard repeated 5x ===")
        endpoints = ["/dashboard/summary", "/dashboard/activity",
                     "/dashboard/abc", "/dashboard/alerts",
                     "/dashboard/recommendations"]
        for ep in endpoints:
            times = []
            crashed = False
            for _ in range(5):
                t0 = time.perf_counter()
                r = client.get(ep)
                times.append((time.perf_counter() - t0) * 1000)
                if r.status_code >= 500:
                    crashed = True
                    break
            avg = sum(times) / len(times) if times else 0
            step(f"{ep} 5x stable",
                 not crashed,
                 f"avg={avg:.0f}ms, max={max(times):.0f}ms")

        # =====================================================================
        # SUMMARY
        # =====================================================================
        print()
        print("=" * 60)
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
