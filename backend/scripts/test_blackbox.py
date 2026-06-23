"""
BLACK BOX Smoke Test — 8 Module Coverage
─────────────────────────────────────────
Methodology: BLACK BOX testing.

Aturan main:
  - Hanya pakai informasi dari OpenAPI schema (/openapi.json).
  - TIDAK membuka folder app/ (router, schema, model) sama sekali.
  - Test seperti developer eksternal yang baru integrasi pertama kali.
  - Fokus: deteksi 500 crash, spec mismatch, behavior tak terduga.

Strategi seleksi test case:
  - Equivalence partitioning dari spec OpenAPI
  - Common attacker payloads (XSS, SQLi, oversize)
  - Random/fuzz input (None, empty, huge, wrong type)
  - Business assumption test (idempotency, FK, status codes)

8 modul yang ditest:
  /products, /categories, /suppliers, /customers,
  /inbound, /sales, /reports, /dss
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

PASS, FAIL, WARN, INFO = "[PASS]", "[FAIL]", "[WARN]", "[INFO]"
results: list[tuple[str, str, str]] = []
crashes: list[tuple[str, str, str, int]] = []  # method, path, scenario, status


def step(name, ok, detail="", sev="FAIL"):
    s = PASS if ok else (WARN if sev == "WARN" else FAIL)
    results.append((s, name, detail))
    pre = f"  {s} {name}"
    if detail:
        pre += f"  | {detail}"
    print(pre)


class FakeResp:
    def __init__(self, status_code=599, text=""):
        self.status_code = status_code
        self.text = text
        self._json = {}
        self.content = b""
        self.headers = {}
    def json(self):
        return self._json


def hit(client, method, path, **kwargs):
    """Hit endpoint, track if 500 occurs (= black box red flag).

    Tidak re-raise exception supaya test bisa lanjut. Exception apapun = crash bug."""
    fn = getattr(client, method.lower())
    try:
        r = fn(path, **kwargs)
        if r.status_code >= 500:
            scenario = kwargs.get("json") or kwargs.get("params") or "default"
            crashes.append((method, path, str(scenario)[:120], r.status_code))
        return r
    except Exception as e:
        scenario = kwargs.get("json") or kwargs.get("params") or "path-injection"
        crashes.append((method, path, f"EXCEPTION {type(e).__name__}: {str(e)[:120]} | scenario={str(scenario)[:80]}", 599))
        return FakeResp(status_code=599, text=str(e)[:200])


# Common fuzz payloads — bisa dipakai untuk semua endpoint POST/PUT
FUZZ_INVALID_BODIES = [
    {},                               # empty
    {"random_key": "random_value"},   # unknown structure
    {"id": None, "name": None},       # nulls
    {"name": "A" * 10000},            # oversize string
    {"name": "<script>alert(1)</script>"},  # XSS
    {"name": "'; DROP TABLE users; --"},    # SQLi
    {"name": "🔥🎉中文العربية"},       # unicode chaos
    {"name": "", "qty": -999999},     # negatives + empty
    {"qty": "not_a_number"},          # wrong type
]


def fuzz_post(client, path: str, label: str):
    """Smash endpoint with garbage; any 500 = bug."""
    for i, body in enumerate(FUZZ_INVALID_BODIES):
        r = hit(client, "POST", path, json=body)
        ok = r.status_code < 500
        step(f"{label} fuzz #{i+1}: {str(body)[:50]}", ok,
             f"status={r.status_code}",
             sev="FAIL" if r.status_code >= 500 else "WARN")


def main():
    with TestClient(app) as client:
        # ── 0. OPENAPI SPEC ────────────────────────────────────────
        print("=== 0. SPEC DISCOVERY (no source code access) ===")
        r = hit(client, "GET", "/openapi.json")
        step("OpenAPI schema reachable", r.status_code == 200,
             f"status={r.status_code}")
        if r.status_code != 200:
            print("[ABORT] cannot fetch OpenAPI spec")
            return 1
        spec = r.json()
        all_paths = list(spec.get("paths", {}).keys())
        step(f"Total documented endpoints", len(all_paths) > 0,
             f"{len(all_paths)} paths")

        # Hit healthcheck
        for hc in ["/health", "/", "/docs", "/redoc"]:
            r = hit(client, "GET", hc)
            print(f"  [INFO] GET {hc} -> {r.status_code}")

        # ─────────────────────────────────────────────────────────
        # 1. PRODUCTS
        # ─────────────────────────────────────────────────────────
        print()
        print("=== 1. /products ===")
        r = hit(client, "GET", "/products/")
        step("GET /products/", r.status_code == 200, f"status={r.status_code}")
        products = r.json() if r.status_code == 200 else []
        sample_pid = products[0]["id"] if products else None

        # Pagination fuzz
        for params in [{"limit": 0}, {"limit": -1}, {"limit": 99999},
                       {"skip": -1}, {"skip": "abc"}]:
            r = hit(client, "GET", "/products/", params=params)
            step(f"GET /products/ params={params}",
                 r.status_code < 500,
                 f"status={r.status_code}",
                 sev="FAIL" if r.status_code >= 500 else "WARN")

        if sample_pid:
            r = hit(client, "GET", f"/products/{sample_pid}")
            step(f"GET /products/{{id}}", r.status_code == 200)

        # Non-existent + path injection
        for bad_id in ["aaaaaaaa-0000-0000-0000-000000000000",
                       "../../etc/passwd",
                       "' OR '1'='1",
                       "%00null"]:
            r = hit(client, "GET", f"/products/{bad_id}")
            step(f"GET /products/{bad_id[:30]} (sanity)",
                 r.status_code in (404, 422, 400),
                 f"status={r.status_code}",
                 sev="FAIL" if r.status_code >= 500 else "WARN")

        fuzz_post(client, "/products/", "POST /products")

        # ─────────────────────────────────────────────────────────
        # 2. CATEGORIES
        # ─────────────────────────────────────────────────────────
        print()
        print("=== 2. /categories ===")
        r = hit(client, "GET", "/categories/")
        step("GET /categories/", r.status_code == 200)
        cats = r.json() if r.status_code == 200 else []
        if cats:
            cid = cats[0]["id"]
            r = hit(client, "GET", f"/categories/{cid}/stats")
            step("GET stats", r.status_code == 200)

        fuzz_post(client, "/categories/", "POST /categories")

        # ─────────────────────────────────────────────────────────
        # 3. SUPPLIERS
        # ─────────────────────────────────────────────────────────
        print()
        print("=== 3. /suppliers ===")
        r = hit(client, "GET", "/suppliers/")
        step("GET /suppliers/", r.status_code == 200)

        fuzz_post(client, "/suppliers/", "POST /suppliers")

        # ─────────────────────────────────────────────────────────
        # 4. CUSTOMERS
        # ─────────────────────────────────────────────────────────
        print()
        print("=== 4. /customers ===")
        r = hit(client, "GET", "/customers/")
        step("GET /customers/", r.status_code == 200)

        # Filter variations
        for params in [{"type": "LANGGANAN"}, {"type": "UMUM"},
                       {"type": "INVALID"}, {"search": "LGN-001"},
                       {"search": "<script>"}, {"search": "' OR 1=1"}]:
            r = hit(client, "GET", "/customers/", params=params)
            step(f"GET /customers/ params={params}",
                 r.status_code < 500,
                 f"status={r.status_code}",
                 sev="FAIL" if r.status_code >= 500 else "WARN")

        fuzz_post(client, "/customers/", "POST /customers")

        # ─────────────────────────────────────────────────────────
        # 5. INBOUND
        # ─────────────────────────────────────────────────────────
        print()
        print("=== 5. /inbound ===")
        r = hit(client, "GET", "/inbound/")
        step("GET /inbound/", r.status_code == 200)

        fuzz_post(client, "/inbound/", "POST /inbound")

        # PATCH with invalid status
        items = r.json().get("items", []) if r.status_code == 200 else []
        if items:
            po_id = items[0]["id"]
            for bad_status in [{"status": "INVALID"}, {"status": ""},
                               {"status": None}, {"status": "<script>"},
                               {"arrival_date": "not-a-date"}]:
                r = hit(client, "PATCH", f"/inbound/{po_id}", json=bad_status)
                step(f"PATCH /inbound/{{id}} {bad_status}",
                     r.status_code < 500,
                     f"status={r.status_code}",
                     sev="FAIL" if r.status_code >= 500 else "WARN")

        # ─────────────────────────────────────────────────────────
        # 6. SALES
        # ─────────────────────────────────────────────────────────
        print()
        print("=== 6. /sales ===")
        for path in ["/sales/", "/sales/grouped"]:
            r = hit(client, "GET", path)
            step(f"GET {path}", r.status_code == 200,
                 f"status={r.status_code}")

        for params in [{"limit": -1}, {"skip": -1},
                       {"start_date": "INVALID"},
                       {"end_date": "2099-13-99"},
                       {"customer_id": "../../etc/passwd"}]:
            r = hit(client, "GET", "/sales/", params=params)
            step(f"GET /sales/ params={params}",
                 r.status_code < 500,
                 f"status={r.status_code}",
                 sev="FAIL" if r.status_code >= 500 else "WARN")

        fuzz_post(client, "/sales/", "POST /sales")

        # ─────────────────────────────────────────────────────────
        # 7. REPORTS
        # ─────────────────────────────────────────────────────────
        print()
        print("=== 7. /reports ===")
        report_endpoints = [
            "/reports/sales-recap",
            "/reports/stock-balance",
            "/reports/overstock",
            "/reports/sales-by-customer",
            "/reports/sales-recap/pdf",
            "/reports/sales-recap/export",
            "/reports/stock-balance/pdf",
            "/reports/overstock/pdf",
        ]
        for ep in report_endpoints:
            r = hit(client, "GET", ep)
            step(f"GET {ep}", r.status_code == 200,
                 f"status={r.status_code}")

        # Param fuzz: extreme + invalid
        for params in [
            {"year": "INVALID"}, {"year": 999999}, {"year": -1},
            {"threshold_multiplier": "NaN"},
            {"threshold_multiplier": 100},
            {"compare": "yes"},  # spec wants bool
            {"compare": "<script>"},
        ]:
            r = hit(client, "GET", "/reports/sales-recap", params=params)
            step(f"GET sales-recap fuzz {params}",
                 r.status_code < 500,
                 f"status={r.status_code}",
                 sev="FAIL" if r.status_code >= 500 else "WARN")

        # ─────────────────────────────────────────────────────────
        # 8. DSS
        # ─────────────────────────────────────────────────────────
        print()
        print("=== 8. /dss ===")
        # Find a DSS endpoint structure from OpenAPI
        dss_paths = [p for p in all_paths if "/dss" in p.lower()]
        print(f"  [INFO] DSS endpoints discovered: {len(dss_paths)}")
        for p in dss_paths[:10]:
            print(f"    {p}")

        # Try common DSS endpoints
        for ep in ["/dss/products", "/dss/results", "/dss/summary"]:
            r = hit(client, "GET", ep)
            if r.status_code != 404:
                step(f"GET {ep}", r.status_code < 500,
                     f"status={r.status_code}")

        # Test specific product DSS results
        if sample_pid:
            for ep in [
                f"/dss/products/{sample_pid}/results",
                f"/dss/products/{sample_pid}/forecast",
                f"/dss/products/{sample_pid}",
            ]:
                r = hit(client, "GET", ep)
                if r.status_code != 404:
                    step(f"GET {ep}",
                         r.status_code < 500,
                         f"status={r.status_code}",
                         sev="FAIL" if r.status_code >= 500 else "WARN")

        # ─────────────────────────────────────────────────────────
        # 9. CROSS-CUTTING: ALL GET endpoints with no params
        # ─────────────────────────────────────────────────────────
        print()
        print("=== 9. CROSS-CUTTING: smash all GETs ===")
        get_paths = [p for p in all_paths if "{" not in p]  # no path params
        print(f"  [INFO] Testing {len(get_paths)} parameterless GETs")
        for p in get_paths:
            try:
                r = hit(client, "GET", p)
                if r.status_code >= 500:
                    step(f"GET {p}", False,
                         f"status={r.status_code} CRASH!")
            except Exception as e:
                step(f"GET {p}", False, f"EXCEPTION: {type(e).__name__}")

        # ─────────────────────────────────────────────────────────
        # 10. WRONG METHOD test (405 expected)
        # ─────────────────────────────────────────────────────────
        print()
        print("=== 10. METHOD ABUSE (HTTP method security) ===")
        for path in ["/products/", "/categories/", "/suppliers/"]:
            for method in ["DELETE", "PATCH"]:
                r = hit(client, method, path)
                # Expect 405 Method Not Allowed atau 422
                step(f"{method} {path} (no id)",
                     r.status_code in (405, 422, 404),
                     f"status={r.status_code}",
                     sev="FAIL" if r.status_code >= 500 else "WARN")

        # ─────────────────────────────────────────────────────────
        # SUMMARY
        # ─────────────────────────────────────────────────────────
        print()
        print("=" * 60)
        print("=== SUMMARY ===")
        n_pass = sum(1 for s, _, _ in results if s == PASS)
        n_fail = sum(1 for s, _, _ in results if s == FAIL)
        n_warn = sum(1 for s, _, _ in results if s == WARN)
        print(f"PASS: {n_pass}, FAIL: {n_fail}, WARN: {n_warn}, TOTAL: {len(results)}")
        print(f"500 CRASHES detected: {len(crashes)}")

        if crashes:
            print()
            print("=== CRASH REPORT (500-level bugs found in black box) ===")
            for method, path, scenario, status in crashes:
                print(f"  ! [{status}] {method} {path}")
                print(f"    scenario: {scenario}")

        if n_fail > 0:
            print()
            print("FAILED:")
            for s, name, detail in results:
                if s == FAIL:
                    print(f"  X {name}: {detail}")

        if n_warn > 0 and n_warn < 30:
            print()
            print(f"WARNINGS ({n_warn}):")
            for s, name, detail in results[:30]:
                if s == WARN:
                    print(f"  ! {name}: {detail}")

        return len(crashes)


if __name__ == "__main__":
    sys.exit(0 if main() == 0 else 1)
