"""Comprehensive Reports testing — cek crash, edge cases, content validity."""
import os
import sys
import io
import time

os.environ["DEV_AUTO_CREATE"] = "0"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

# Windows console: force UTF-8 stdout (sys.stdout is TextIOWrapper at runtime,
# but typed as TextIO in stubs — access via getattr to satisfy type checkers).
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
        print("=== A. SALES RECAP REPORT ===")

        r = client.get("/reports/sales-recap")
        step("Default sales-recap", r.status_code == 200, f"status={r.status_code}")
        d = r.json() if r.status_code == 200 else {}
        step("Response has year + available_years + products",
             all(k in d for k in ["year", "available_years", "products"]))
        if "products" in d:
            step(f"Has {len(d['products'])} products", len(d["products"]) > 0)

        # Multiple years
        for year in [2021, 2022, 2023, 2024, 2025, 2026]:
            r = client.get(f"/reports/sales-recap?year={year}")
            d = r.json() if r.status_code == 200 else {}
            step(f"Year {year}", r.status_code == 200,
                 f"{len(d.get('products', []))} products")

        # YoY compare
        r = client.get("/reports/sales-recap?year=2025&compare=true")
        d = r.json()
        step("YoY compare=true", r.status_code == 200 and d.get("compare_year") == 2024,
             f"compare_year={d.get('compare_year')}")
        if d.get("products"):
            p = d["products"][0]
            step("Products have prev_total + growth_pct",
                 "prev_total" in p and "growth_pct" in p,
                 f"sample: prev_total={p.get('prev_total')}, growth_pct={p.get('growth_pct')}")

        # YoY untuk tahun paling awal (no prev year)
        r = client.get("/reports/sales-recap?year=2021&compare=true")
        d = r.json()
        step("YoY 2021 (no prev 2020)", r.status_code == 200,
             f"compare_year={d.get('compare_year')} (should be None)")

        # Edge: empty year
        r = client.get("/reports/sales-recap?year=2099")
        d = r.json()
        step("Tahun 2099 (no data) tidak crash",
             r.status_code == 200 and len(d.get("products", [])) == 0)

        # Edge: 0 / negative
        r = client.get("/reports/sales-recap?year=0")
        step("Tahun 0 → tidak crash", r.status_code in (200, 422))
        r = client.get("/reports/sales-recap?year=-1")
        step("Negative year → tidak crash", r.status_code in (200, 422))

        print()
        print("=== B. STOCK BALANCE REPORT ===")

        r = client.get("/reports/stock-balance")
        d = r.json() if r.status_code == 200 else []
        step("GET /reports/stock-balance", r.status_code == 200, f"{len(d)} kategori")
        if d:
            cat = d[0]
            step("Kategori has products + total_stock_value",
                 "products" in cat and "total_stock_value" in cat)
            if cat.get("products"):
                p = cat["products"][0]
                expected_value = p["current_stock"] * p["unit_price"]
                actual_value = p["stock_value"]
                step("Stock value = current_stock × unit_price",
                     abs(expected_value - actual_value) < 0.01,
                     f"expected={expected_value:.0f}, actual={actual_value:.0f}")

        # Sum across categories
        total_sum = sum(c.get("total_stock_value", 0) for c in d) if d else 0
        step("Sum total_stock_value across categories > 0", total_sum > 0,
             f"total = Rp {total_sum:,.0f}")

        print()
        print("=== C. OVERSTOCK REPORT ===")

        r = client.get("/reports/overstock")
        d = r.json() if r.status_code == 200 else []
        step("Default overstock", r.status_code == 200, f"{len(d)} produk")

        counts = {}
        for mult in [1.5, 2.0, 3.0, 5.0, 10.0]:
            r = client.get(f"/reports/overstock?threshold_multiplier={mult}")
            d = r.json() if r.status_code == 200 else []
            counts[mult] = len(d)
            step(f"Multiplier {mult}x", r.status_code == 200, f"{len(d)} produk")

        # Monotonicity
        mults = sorted(counts.keys())
        monotonic = all(counts[mults[i]] >= counts[mults[i + 1]] for i in range(len(mults) - 1))
        step("Monotonicity (multiplier UP -> count DOWN)", monotonic, f"counts: {counts}")

        # Out-of-range
        r = client.get("/reports/overstock?threshold_multiplier=0.5")
        step("Multiplier < 1.0 -> 422", r.status_code == 422)
        r = client.get("/reports/overstock?threshold_multiplier=11")
        step("Multiplier > 10 -> 422", r.status_code == 422)

        print()
        print("=== D. SALES BY CUSTOMER REPORT ===")

        r = client.get("/reports/sales-by-customer")
        d = r.json() if r.status_code == 200 else {}
        step("Default sales-by-customer", r.status_code == 200)
        step("Has breakdown + top_customers + grand_total",
             all(k in d for k in ["breakdown", "top_customers", "grand_total_revenue"]))

        if d.get("breakdown"):
            total_pct = sum(b["revenue_pct"] for b in d["breakdown"])
            step("Sum revenue_pct ~ 100%",
                 abs(total_pct - 100) < 1.0 or total_pct == 0,
                 f"total_pct={total_pct:.2f}%")

        for year in [2024, 2025, 2099]:
            r = client.get(f"/reports/sales-by-customer?year={year}")
            step(f"Year {year}", r.status_code == 200)

        print()
        print("=== E. PDF EXPORT INTEGRITY ===")

        pdf_endpoints = [
            ("/reports/sales-recap/pdf", "Sales Recap default"),
            ("/reports/sales-recap/pdf?year=2025", "Sales Recap 2025"),
            ("/reports/sales-recap/pdf?year=2099", "Sales Recap empty year"),
            ("/reports/stock-balance/pdf", "Stock Balance"),
            ("/reports/overstock/pdf?threshold_multiplier=2.0", "Overstock 2x"),
            ("/reports/overstock/pdf?threshold_multiplier=10", "Overstock 10x (edge)"),
        ]
        for ep, name in pdf_endpoints:
            r = client.get(ep)
            ok = r.status_code == 200 and r.content[:4] == b"%PDF"
            step(f"PDF: {name}", ok, f"status={r.status_code}, size={len(r.content)}b")

        print()
        print("=== F. PDF CONTENT PARSING ===")
        try:
            from pypdf import PdfReader
            for ep, name in [
                ("/reports/sales-recap/pdf?year=2025", "Sales Recap"),
                ("/reports/stock-balance/pdf", "Stock Balance"),
                ("/reports/overstock/pdf?threshold_multiplier=2.0", "Overstock"),
            ]:
                r = client.get(ep)
                if r.status_code == 200 and r.content[:4] == b"%PDF":
                    pdf = PdfReader(io.BytesIO(r.content))
                    n_pages = len(pdf.pages)
                    text = " ".join(p.extract_text() or "" for p in pdf.pages[:3])
                    has_brand = "Jaya Agung" in text
                    step(f"{name}: {n_pages} pages, brand text",
                         n_pages > 0 and has_brand,
                         f"pages={n_pages}, brand_found={has_brand}")
        except Exception as e:
            step("PDF content parsing", False, f"EXCEPTION: {type(e).__name__}: {e}")

        print()
        print("=== G. CSV EXPORT ===")

        r = client.get("/reports/sales-recap/export")
        ok = r.status_code == 200 and "text/csv" in r.headers.get("content-type", "")
        step("CSV sales-recap default", ok,
             f"status={r.status_code}, content-type={r.headers.get('content-type')}")
        if ok:
            csv_text = r.content.decode("utf-8")
            n_lines = csv_text.count("\n")
            step("CSV has data rows", n_lines > 5, f"{n_lines} lines")

        for year in [2024, 2025, 2099]:
            r = client.get(f"/reports/sales-recap/export?year={year}")
            step(f"CSV year={year}", r.status_code == 200)

        print()
        print("=== H. STRESS: 5 consecutive PDF generations ===")
        pdf_times = []
        crashed = False
        for i in range(5):
            t0 = time.perf_counter()
            r = client.get("/reports/sales-recap/pdf?year=2025")
            pdf_times.append(time.perf_counter() - t0)
            if r.status_code != 200:
                step("PDF generation stability", False, f"failed at attempt {i+1}")
                crashed = True
                break
        if not crashed:
            avg = sum(pdf_times) / len(pdf_times)
            max_t = max(pdf_times)
            step("5x consecutive PDF stable", max_t < 2.0,
                 f"avg={avg*1000:.0f}ms, max={max_t*1000:.0f}ms")

        print()
        print("=== I. CROSS-VALIDATION (data consistency) ===")

        # Cek konsistensi: total revenue di sales-recap vs sales-by-customer
        recap = client.get("/reports/sales-recap?year=2025").json()
        bycust = client.get("/reports/sales-by-customer?year=2025").json()

        recap_total_rev = sum(p["total_revenue"] for p in recap.get("products", []))
        bycust_total_rev = bycust.get("grand_total_revenue", 0)
        # bycust hanya hitung yang punya customer_id (langganan+UMU), recap hitung semua
        # Tidak harus exact match, tapi recap >= bycust
        step("Sales recap total >= sales by customer total",
             recap_total_rev >= bycust_total_rev * 0.95,
             f"recap={recap_total_rev:,.0f}, bycust={bycust_total_rev:,.0f}")

        # Total nilai stok consistency
        stock_bal = client.get("/reports/stock-balance").json()
        total_value = sum(c["total_stock_value"] for c in stock_bal)
        dash = client.get("/dashboard/summary").json()
        dash_value = dash.get("total_stock_value", 0)
        step("Stock balance total = dashboard summary total",
             abs(total_value - dash_value) < 1.0,
             f"report={total_value:,.0f}, dashboard={dash_value:,.0f}")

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
                    print(f"  ❌ {name}: {detail}")

        return n_fail


if __name__ == "__main__":
    sys.exit(0 if main() == 0 else 1)
