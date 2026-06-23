"""
Smoke test khusus Import/Export PDF/Excel/CSV.

Coverage:
1. Download Template Excel (untuk import)
2. Import Excel (suppliers, products, sales) — happy path + edge cases
3. Export PDF (Sales Recap, Stock Balance, Overstock) — content correctness
4. Export CSV (sales-recap)
5. PDF YoY toggle, multi-year, filtered scenarios
"""
import os
import sys
import io
import traceback

os.environ["DEV_AUTO_CREATE"] = "0"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from app.main import app

PASS = "[PASS]"
FAIL = "[FAIL]"


class Recorder:
    def __init__(self):
        self.results = []

    def step(self, name, condition, detail=""):
        status = PASS if condition else FAIL
        self.results.append((status, name, detail))
        prefix = f"  {status} {name}"
        if detail: prefix += f" | {detail}"
        print(prefix)
        return condition

    def section(self, title):
        print()
        print("=" * 70)
        print(title)
        print("=" * 70)

    def summary(self):
        n_pass = sum(1 for r in self.results if r[0] == PASS)
        n_fail = sum(1 for r in self.results if r[0] == FAIL)
        print()
        print("=" * 70)
        print(f"SUMMARY: {n_pass} pass / {n_fail} fail / {len(self.results)} total")
        print("=" * 70)
        if n_fail > 0:
            print("\nFAILED tests:")
            for status, name, detail in self.results:
                if status == FAIL:
                    print(f"  - {name}\n    → {detail}")
        return n_fail


def main():
    rec = Recorder()

    with TestClient(app) as client:
        # ────────────────────────────────────────────────
        rec.section("1. IMPORT — Download Template Excel")
        # ────────────────────────────────────────────────

        r = client.get("/import/template")
        ok = r.status_code == 200 and len(r.content) > 1000
        rec.step("GET /import/template", ok,
                 f"status={r.status_code}, size={len(r.content)}b")

        # Excel signature: PK\x03\x04 (XLSX = ZIP container)
        if r.status_code == 200:
            is_xlsx = r.content[:4] == b"PK\x03\x04"
            rec.step("Template format: XLSX (PK signature)", is_xlsx,
                     f"first 4 bytes: {r.content[:4]!r}")

            # Parse openpyxl untuk verify struktur
            try:
                from openpyxl import load_workbook
                wb = load_workbook(io.BytesIO(r.content))
                sheet_names = wb.sheetnames
                rec.step("Template punya sheet 'Suppliers'", "Suppliers" in sheet_names,
                         f"sheets: {sheet_names}")
                rec.step("Template punya sheet 'Products'", "Products" in sheet_names,
                         f"sheets: {sheet_names}")
                rec.step("Template punya sheet 'Sales History'",
                         "Sales History" in sheet_names,
                         f"sheets: {sheet_names}")

                # Cek header columns
                if "Products" in sheet_names:
                    headers = [c.value for c in wb["Products"][1]]
                    expected = {"sku", "name", "category_name", "unit_price", "holding_cost", "current_stock"}
                    has_all = all(h in (headers or []) for h in expected)
                    rec.step("Products sheet headers lengkap (lowercase, sesuai ProductRow schema)",
                             has_all, f"headers: {headers}")
            except Exception as e:
                rec.step("Parse template via openpyxl", False, f"ERROR: {type(e).__name__}: {e}")

        # ────────────────────────────────────────────────
        rec.section("2. IMPORT — POST JSON Payload")
        # ────────────────────────────────────────────────
        # Catatan: endpoint /import/* tidak menerima file upload.
        # Frontend parse Excel via xlsx lib → kirim JSON ke backend.

        # 2.1 Import suppliers (JSON)
        r = client.post("/import/suppliers", json={
            "suppliers": [
                {"name": "IO Test Supplier 1", "country": "Indonesia", "lead_time_days": 7},
                {"name": "IO Test Supplier 2", "country": "China", "lead_time_days": 21},
            ]
        })
        ok = r.status_code == 200 and r.json().get("created", 0) >= 1
        rec.step("POST /import/suppliers (JSON)", ok,
                 f"status={r.status_code}, body={r.text[:120]}")

        # Cleanup test suppliers
        for name in ["IO Test Supplier 1", "IO Test Supplier 2"]:
            sups = client.get("/suppliers/").json()
            match = [s for s in sups if s["name"] == name]
            if match:
                client.delete(f"/suppliers/{match[0]['id']}")

        # 2.2 Import products (JSON) — auto-create category
        r = client.post("/import/products", json={
            "products": [
                {"sku": "IO-IMP-001", "name": "IO Import Test Product",
                 "category_name": "IO Test Category",
                 "unit_price": 15000, "holding_cost": 2000, "current_stock": 50},
            ]
        })
        ok = r.status_code == 200 and r.json().get("created", 0) >= 1
        rec.step("POST /import/products (JSON + auto-create category)", ok,
                 f"status={r.status_code}, body={r.text[:120]}")

        # Cleanup product + auto-created category
        prods = client.get("/products/").json()
        match = [p for p in prods if p["sku"] == "IO-IMP-001"]
        if match:
            client.delete(f"/products/{match[0]['id']}")
        cats = client.get("/categories/").json()
        cat_match = [c for c in cats if c["name"] == "IO Test Category"]
        if cat_match:
            client.delete(f"/categories/{cat_match[0]['id']}")

        # ────────────────────────────────────────────────
        rec.section("3. IMPORT — Invalid Payload")
        # ────────────────────────────────────────────────

        # 3.1 POST tanpa body
        r = client.post("/import/suppliers", json={})
        rec.step("POST /import/suppliers tanpa 'suppliers' field → 422",
                 r.status_code == 422, f"status={r.status_code}")

        # 3.2 Suppliers array kosong
        r = client.post("/import/suppliers", json={"suppliers": []})
        rec.step("POST /import/suppliers empty array → 200 (created=0)",
                 r.status_code == 200 and r.json().get("created", -1) == 0,
                 f"status={r.status_code}, body={r.text[:100]}")

        # 3.3 Missing required field
        r = client.post("/import/suppliers", json={
            "suppliers": [{"name": "Incomplete"}]   # missing country, lead_time_days
        })
        rec.step("Missing required fields → 422",
                 r.status_code == 422, f"status={r.status_code}")

        # 3.4 Type salah (lead_time string bukan int)
        r = client.post("/import/suppliers", json={
            "suppliers": [{"name": "Type Err", "country": "ID", "lead_time_days": "tujuh"}]
        })
        rec.step("Field type salah (string vs int) → 422",
                 r.status_code == 422, f"status={r.status_code}")

        # ────────────────────────────────────────────────
        rec.section("4. EXPORT PDF — Sales Recap")
        # ────────────────────────────────────────────────

        # 4.1 Default (current year)
        r = client.get("/reports/sales-recap/pdf")
        ok = r.status_code == 200 and r.content[:4] == b"%PDF"
        rec.step("GET /reports/sales-recap/pdf (default)", ok,
                 f"status={r.status_code}, size={len(r.content)}b")

        # 4.2 Year explicit
        r = client.get("/reports/sales-recap/pdf?year=2025")
        ok = r.status_code == 200 and r.content[:4] == b"%PDF"
        rec.step("Sales recap PDF year=2025", ok,
                 f"status={r.status_code}, size={len(r.content)}b")

        # 4.3 Content-Disposition header (attachment)
        if r.status_code == 200:
            cd = r.headers.get("content-disposition", "")
            rec.step("PDF Content-Disposition: attachment",
                     "attachment" in cd.lower(),
                     f"header: {cd}")
            rec.step("PDF filename ada di header",
                     "Rekap" in cd or "rekap" in cd or ".pdf" in cd,
                     f"header: {cd}")

        # 4.4 Content-Type: application/pdf
        rec.step("PDF Content-Type: application/pdf",
                 "application/pdf" in r.headers.get("content-type", ""),
                 f"content-type: {r.headers.get('content-type')}")

        # 4.5 PDF validity dengan pypdf
        try:
            from pypdf import PdfReader
            pdf = PdfReader(io.BytesIO(r.content))
            n_pages = len(pdf.pages)
            rec.step(f"PDF parseable, {n_pages} halaman", n_pages > 0,
                     f"pages={n_pages}")
            # Cek content text di halaman 1
            text = pdf.pages[0].extract_text() or ""
            has_title = "Rekap" in text or "Sales" in text or "Omset" in text
            rec.step("PDF page 1 punya judul", has_title,
                     f"sample text: {text[:80]!r}")
            has_year = "2025" in text
            rec.step("PDF page 1 menampilkan tahun", has_year,
                     f"year detected: {'2025' in text}")
        except Exception as e:
            rec.step("Parse PDF dengan pypdf", False, f"ERROR: {e}")

        # 4.6 Year future tanpa data
        r = client.get("/reports/sales-recap/pdf?year=2099")
        rec.step("PDF tahun future (no data) tetap return valid PDF",
                 r.status_code == 200 and r.content[:4] == b"%PDF",
                 f"status={r.status_code}, size={len(r.content)}b")

        # ────────────────────────────────────────────────
        rec.section("5. EXPORT PDF — Stock Balance & Overstock")
        # ────────────────────────────────────────────────

        # 5.1 Stock Balance PDF
        r = client.get("/reports/stock-balance/pdf")
        ok = r.status_code == 200 and r.content[:4] == b"%PDF"
        rec.step("Stock balance PDF", ok,
                 f"status={r.status_code}, size={len(r.content)}b")
        if ok:
            try:
                from pypdf import PdfReader
                pdf = PdfReader(io.BytesIO(r.content))
                text = " ".join(p.extract_text() or "" for p in pdf.pages[:3])
                has_kategori = "Kategori" in text or "Category" in text or "Saldo" in text
                rec.step("Stock balance PDF berisi 'Kategori' / 'Saldo'",
                         has_kategori, f"pages={len(pdf.pages)}")
            except Exception as e:
                rec.step("Parse stock balance PDF", False, f"ERROR: {e}")

        # 5.2 Overstock PDF default
        r = client.get("/reports/overstock/pdf?threshold_multiplier=2.0")
        rec.step("Overstock PDF (2× EOQ)",
                 r.status_code == 200 and r.content[:4] == b"%PDF",
                 f"status={r.status_code}, size={len(r.content)}b")

        # 5.3 Overstock PDF threshold besar (sedikit produk lewat)
        r = client.get("/reports/overstock/pdf?threshold_multiplier=8.0")
        rec.step("Overstock PDF (8× EOQ — sedikit produk)",
                 r.status_code == 200 and r.content[:4] == b"%PDF",
                 f"status={r.status_code}, size={len(r.content)}b")

        # 5.4 Threshold di luar range
        r = client.get("/reports/overstock/pdf?threshold_multiplier=50")
        rec.step("Overstock PDF threshold > 10 → 422", r.status_code == 422,
                 f"status={r.status_code}")

        # ────────────────────────────────────────────────
        rec.section("6. EXPORT CSV — Sales Recap")
        # ────────────────────────────────────────────────

        r = client.get("/reports/sales-recap/export")
        ok = r.status_code == 200 and "text/csv" in r.headers.get("content-type", "")
        rec.step("GET /reports/sales-recap/export", ok,
                 f"status={r.status_code}, content-type={r.headers.get('content-type')}")

        if ok:
            csv_content = r.content.decode("utf-8")
            lines = csv_content.split("\n")
            rec.step("CSV punya header (baris pertama)",
                     "SKU" in lines[0] and "Name" in lines[0],
                     f"header: {lines[0][:100]}")
            rec.step(f"CSV punya {len(lines)-1} data rows",
                     len(lines) > 10, f"total lines: {len(lines)}")

            # Cek Content-Disposition
            cd = r.headers.get("content-disposition", "")
            rec.step("CSV Content-Disposition: attachment",
                     "attachment" in cd.lower(),
                     f"header: {cd}")

        # CSV year explicit
        r = client.get("/reports/sales-recap/export?year=2024")
        rec.step("CSV year=2024",
                 r.status_code == 200 and "text/csv" in r.headers.get("content-type", ""),
                 f"status={r.status_code}")

        # ────────────────────────────────────────────────
        rec.section("7. PDF — YoY Compare Mode")
        # ────────────────────────────────────────────────

        # 7.1 YoY compare di JSON endpoint (untuk verify backend)
        r = client.get("/reports/sales-recap?year=2025&compare=true").json()
        has_yoy = r.get("compare_year") == 2024 and len(r.get("products", [])) > 0
        rec.step("API: YoY data 2025 vs 2024", has_yoy,
                 f"compare_year={r.get('compare_year')}")
        if has_yoy and r["products"]:
            p = r["products"][0]
            has_yoy_fields = "prev_total" in p and "growth_pct" in p
            rec.step("API: setiap produk punya field prev_total + growth_pct",
                     has_yoy_fields,
                     f"sample: prev_total={p.get('prev_total')}, growth_pct={p.get('growth_pct')}")

        # ────────────────────────────────────────────────
        rec.section("8. EDGE CASES — PDF Genaration")
        # ────────────────────────────────────────────────

        # 8.1 Overstock yang return 0 produk (threshold gede)
        r = client.get("/reports/overstock/pdf?threshold_multiplier=10")
        rec.step("Overstock PDF threshold 10× (mungkin 0 produk) tetap valid",
                 r.status_code == 200 and r.content[:4] == b"%PDF",
                 f"status={r.status_code}, size={len(r.content)}b")

        # 8.2 Stock balance tetap bekerja
        r = client.get("/reports/stock-balance/pdf")
        rec.step("Stock balance PDF generation",
                 r.status_code == 200, f"status={r.status_code}")

    return rec.summary()


if __name__ == "__main__":
    try:
        n_fail = main()
        sys.exit(0 if n_fail == 0 else 1)
    except Exception:
        traceback.print_exc()
        sys.exit(2)
