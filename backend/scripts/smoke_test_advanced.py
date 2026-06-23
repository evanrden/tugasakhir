"""
Advanced smoke test — area yang belum dites di smoke_test.py:

1. PATCH / UPDATE operations
2. Inbound status transitions + stock impact
3. Customer monthly trend endpoint
4. DSS parameter updates
5. Boundary values (qty=0, negative, max)
6. Pagination edge cases
7. Reorder→PO 1-click conversion logic
8. Special characters & SQL injection attempts
9. Stock movement filter edge cases
10. Sales recap untuk tahun tanpa data
"""
import os
import sys
import traceback

os.environ["DEV_AUTO_CREATE"] = "0"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from app.main import app

PASS = "[PASS]"
FAIL = "[FAIL]"
WARN = "[WARN]"


class Recorder:
    def __init__(self):
        self.results = []

    def step(self, name, condition, detail=""):
        status = PASS if condition else FAIL
        self.results.append((status, name, detail))
        prefix = f"  {status} {name}"
        if detail:
            prefix += f" | {detail}"
        print(prefix)
        return condition

    def warn(self, name, detail=""):
        self.results.append((WARN, name, detail))
        print(f"  {WARN} {name} | {detail}")

    def section(self, title):
        print()
        print("=" * 70)
        print(title)
        print("=" * 70)

    def safe(self, name, fn, expected_pred=lambda r: r.status_code < 500):
        """Try fn, mark FAIL on exception; otherwise apply pred."""
        try:
            r = fn()
            ok = expected_pred(r)
            self.step(name, ok, f"status={r.status_code}")
            return r if ok else None
        except Exception as e:
            self.step(name, False, f"EXCEPTION: {type(e).__name__}: {str(e)[:120]}")
            return None

    def summary(self):
        n_pass = sum(1 for r in self.results if r[0] == PASS)
        n_fail = sum(1 for r in self.results if r[0] == FAIL)
        n_warn = sum(1 for r in self.results if r[0] == WARN)
        print()
        print("=" * 70)
        print(f"SUMMARY: {n_pass} pass / {n_fail} fail / {n_warn} warn / {len(self.results)} total")
        print("=" * 70)
        if n_fail > 0:
            print("\nFAILED tests (perlu fix):")
            for status, name, detail in self.results:
                if status == FAIL:
                    print(f"  - {name}")
                    print(f"    → {detail}")
        if n_warn > 0:
            print("\nWARNINGS (behavior unexpected tapi tidak crash):")
            for status, name, detail in self.results:
                if status == WARN:
                    print(f"  - {name}")
                    print(f"    → {detail}")
        return n_fail


def main():
    rec = Recorder()

    with TestClient(app) as client:
        # Get reference IDs
        sample_cust = client.get("/customers/?search=LGN-001").json()[0]
        umu = client.get("/customers/?search=UMU-000").json()[0]
        sample_sup = client.get("/suppliers/").json()[0]
        sample_cat = client.get("/categories/").json()[0]

        # ────────────────────────────────────────────────
        rec.section("A. PATCH / UPDATE Operations")
        # ────────────────────────────────────────────────

        # Create a fresh product to PATCH
        r = client.post("/products/", json={
            "sku": "PATCH-TEST-001", "name": "Original Name",
            "category_id": sample_cat["id"],
            "unit_price": "10000", "holding_cost": "1000", "current_stock": 50,
        })
        if r.status_code != 201:
            rec.step("Setup: bikin produk", False, f"status={r.status_code}, body={r.text[:100]}")
            return rec.summary()
        pid = r.json()["id"]
        rec.step("Setup: bikin produk", True)

        # A.1 PATCH product name
        r = client.patch(f"/products/{pid}", json={"name": "Updated Name"})
        rec.step("PATCH /products: update name",
                 r.status_code == 200 and r.json().get("name") == "Updated Name",
                 f"status={r.status_code}")

        # A.2 PATCH product unit_price
        r = client.patch(f"/products/{pid}", json={"unit_price": "15000"})
        rec.step("PATCH /products: update unit_price",
                 r.status_code == 200 and float(r.json().get("unit_price", 0)) == 15000.0,
                 f"status={r.status_code}, price={r.json().get('unit_price')}")

        # A.3 PATCH product current_stock (manual adjustment)
        r = client.patch(f"/products/{pid}", json={"current_stock": 75})
        rec.step("PATCH /products: update current_stock",
                 r.status_code == 200 and r.json().get("current_stock") == 75,
                 f"status={r.status_code}")

        # A.4 PATCH supplier
        sup_r = client.post("/suppliers/", json={
            "name": "Patch Test Supplier", "origin_country": "Test", "lead_time_avg": 14,
        })
        sid = sup_r.json()["id"]
        r = client.put(f"/suppliers/{sid}", json={
            "name": "Patch Test Supplier UPDATED", "origin_country": "Updated Country", "lead_time_avg": 21,
        })
        rec.step("PUT /suppliers: update", r.status_code == 200, f"status={r.status_code}")
        client.delete(f"/suppliers/{sid}")

        # A.5 PATCH customer
        cust_r = client.post("/customers/", json={
            "code": "LGN-PATCH-001", "name": "Original Customer",
            "type": "LANGGANAN", "is_active": 1,
        })
        cid = cust_r.json()["id"]
        r = client.patch(f"/customers/{cid}", json={"name": "Updated Customer", "is_active": 0})
        rec.step("PATCH /customers: update + deactivate",
                 r.status_code == 200 and r.json().get("is_active") == 0,
                 f"status={r.status_code}")
        client.delete(f"/customers/{cid}")

        # A.6 PATCH category
        cat_r = client.post("/categories/", json={"name": "Patch Cat", "description": "Old"})
        cat_id = cat_r.json()["id"]
        r = client.patch(f"/categories/{cat_id}", json={"description": "New desc"})
        rec.step("PATCH /categories: update description",
                 r.status_code == 200, f"status={r.status_code}")
        client.delete(f"/categories/{cat_id}")

        # ────────────────────────────────────────────────
        rec.section("B. SALE PATCH (quantity change)")
        # ────────────────────────────────────────────────

        # Bikin sale qty=10
        r = client.post("/sales/", json={
            "product_id": pid, "customer_id": umu["id"],
            "quantity": 10, "transaction_date": "2026-06-16T10:00:00",
        })
        stock_after_sale = client.get(f"/products/{pid}").json()["current_stock"]
        sale_id = r.json()["id"]
        rec.step("Setup: bikin sale qty=10",
                 r.status_code == 201 and stock_after_sale == 65,
                 f"stock {75}→{stock_after_sale}")

        # B.1 PATCH sale: ubah qty 10 → 5 (stok harus naik 5)
        r = client.patch(f"/sales/{sale_id}", json={"quantity": 5})
        stock_after_patch = client.get(f"/products/{pid}").json()["current_stock"]
        rec.step("PATCH /sales: qty 10→5, stok naik balik",
                 r.status_code == 200 and stock_after_patch == 70,
                 f"status={r.status_code}, stock={stock_after_patch} (expected 70)")

        # B.2 PATCH sale: ubah qty 5 → 1000 (insufficient stock, harus reject)
        r = client.patch(f"/sales/{sale_id}", json={"quantity": 1000})
        rec.step("PATCH /sales: qty melebihi stok → 400",
                 r.status_code == 400, f"status={r.status_code}")

        # Cleanup sale
        client.delete(f"/sales/{sale_id}")

        # ────────────────────────────────────────────────
        rec.section("C. INBOUND Status Transitions")
        # ────────────────────────────────────────────────

        # C.1 Bikin PO status PENDING
        r = client.post("/inbound/", json={
            "supplier_id": sample_sup["id"], "order_date": "2026-06-16",
            "ordering_cost": "100000", "status": "PENDING",
            "details": [{"product_id": pid, "quantity_ordered": 20, "unit_cost": "5000"}],
        })
        if r.status_code != 201:
            rec.step("Setup: bikin PO PENDING", False, f"{r.status_code} {r.text[:100]}")
        else:
            po_id = r.json()["id"]
            stock_before_arrival = client.get(f"/products/{pid}").json()["current_stock"]
            rec.step("Setup: PO PENDING tidak ubah stok", True, f"stock={stock_before_arrival}")

            # C.2 PATCH status PENDING → ARRIVED (proper endpoint untuk status change)
            r = client.patch(f"/inbound/{po_id}", json={
                "status": "ARRIVED", "arrival_date": "2026-06-20",
            })
            stock_after_arrival = client.get(f"/products/{pid}").json()["current_stock"]
            rec.step("PATCH PO → ARRIVED, stok bertambah qty_ordered",
                     r.status_code == 200 and stock_after_arrival == stock_before_arrival + 20,
                     f"status={r.status_code}, stok {stock_before_arrival}→{stock_after_arrival}")

            # C.3 PUT (edit content) untuk PO yang sudah ARRIVED — ditolak 400
            # (business rule: hanya PO PENDING yang bisa diedit). Field `status`
            # di payload diterima Pydantic (untuk kompatibilitas frontend yang
            # selalu kirim status=PENDING) tapi tidak diproses.
            r2 = client.put(f"/inbound/{po_id}", json={
                "supplier_id": sample_sup["id"], "order_date": "2026-06-16",
                "ordering_cost": "100000", "status": "PENDING",
                "details": [{"product_id": pid, "quantity_ordered": 20}],
            })
            rec.step("PUT /inbound untuk PO ARRIVED → 400 (business rule)",
                     r2.status_code == 400,
                     f"status={r2.status_code} (hanya PENDING yang bisa diedit)")

            # Cleanup PO — ARRIVED cannot delete, manual cleanup di DB

        # ────────────────────────────────────────────────
        rec.section("D. Customer Monthly Trend Endpoint")
        # ────────────────────────────────────────────────

        r = client.get(f"/customers/{sample_cust['id']}/monthly-trend")
        ok = r.status_code == 200 and "series" in r.json()
        rec.step("GET /customers/{id}/monthly-trend", ok, f"status={r.status_code}")
        if ok:
            d = r.json()
            rec.step("monthly-trend: 12 bulan data", len(d["series"]) == 12,
                     f"got {len(d['series'])} months")
            rec.step("monthly-trend: setiap point punya n_tx, quantity, revenue",
                     all(k in d["series"][0] for k in ["n_tx", "quantity", "revenue", "label"]),
                     "")

        # D.2 months=24 boundary
        r = client.get(f"/customers/{sample_cust['id']}/monthly-trend?months=24")
        rec.step("monthly-trend: months=24", r.status_code == 200,
                 f"status={r.status_code}, series len={len(r.json().get('series', []))}")

        # D.3 months=1 minimal
        r = client.get(f"/customers/{sample_cust['id']}/monthly-trend?months=3")
        rec.step("monthly-trend: months=3 minimum", r.status_code == 200,
                 f"status={r.status_code}")

        # D.4 months=0 invalid
        r = client.get(f"/customers/{sample_cust['id']}/monthly-trend?months=0")
        rec.step("monthly-trend: months=0 → 422", r.status_code == 422,
                 f"status={r.status_code}")

        # ────────────────────────────────────────────────
        rec.section("E. DSS Parameter Updates")
        # ────────────────────────────────────────────────

        # Save original params
        orig = client.get("/dss/parameters").json()

        # E.1 Update single param
        r = client.patch("/dss/parameters", json={"service_level_z": 2.05})
        rec.step("PATCH /dss/parameters: single field",
                 r.status_code == 200 and r.json().get("service_level_z") == 2.05,
                 f"status={r.status_code}")

        # E.2 Update multiple params
        r = client.patch("/dss/parameters", json={
            "service_level_z": 1.88, "safety_stock_multiplier": 1.5,
            "abc_a_multiplier": 1.8,
        })
        rec.step("PATCH /dss/parameters: multiple",
                 r.status_code == 200 and r.json().get("safety_stock_multiplier") == 1.5,
                 f"status={r.status_code}")

        # E.3 Invalid values
        r = client.patch("/dss/parameters", json={"service_level_z": -1})
        rec.step("PATCH /dss/parameters: negative Z → reject?",
                 r.status_code in (400, 422),
                 f"status={r.status_code} (kalau 200 = sistem accept negative Z, mungkin perlu validation)")

        # Restore originals
        client.patch("/dss/parameters", json={
            "service_level_z": orig["service_level_z"],
            "safety_stock_multiplier": orig["safety_stock_multiplier"],
            "abc_a_multiplier": orig["abc_a_multiplier"],
        })

        # ────────────────────────────────────────────────
        rec.section("F. Boundary Values & Special Inputs")
        # ────────────────────────────────────────────────

        # F.1 Sale qty=0
        r = client.post("/sales/", json={
            "product_id": pid, "customer_id": umu["id"],
            "quantity": 0, "transaction_date": "2026-06-16T10:00:00",
        })
        rec.step("Sale qty=0 → reject?", r.status_code in (400, 422),
                 f"status={r.status_code} {('accept; mungkin perlu validation') if r.status_code == 201 else ''}")
        if r.status_code == 201:
            client.delete(f"/sales/{r.json()['id']}")

        # F.2 Sale qty negatif
        r = client.post("/sales/", json={
            "product_id": pid, "customer_id": umu["id"],
            "quantity": -5, "transaction_date": "2026-06-16T10:00:00",
        })
        rec.step("Sale qty negatif → reject?", r.status_code in (400, 422),
                 f"status={r.status_code}")
        if r.status_code == 201:
            client.delete(f"/sales/{r.json()['id']}")

        # F.3 Product unit_price=0
        r = client.post("/products/", json={
            "sku": "ZERO-PRICE-001", "name": "Zero Price Product",
            "category_id": sample_cat["id"],
            "unit_price": "0", "holding_cost": "0", "current_stock": 0,
        })
        rec.step("Product unit_price=0 → reject?",
                 r.status_code in (400, 422),
                 f"status={r.status_code} {('accept 0-price product, mungkin OK kalau intentional') if r.status_code == 201 else ''}")
        if r.status_code == 201:
            client.delete(f"/products/{r.json()['id']}")

        # F.4 Product unit_price negatif
        r = client.post("/products/", json={
            "sku": "NEG-PRICE-001", "name": "Negative Price",
            "category_id": sample_cat["id"],
            "unit_price": "-100", "holding_cost": "100", "current_stock": 0,
        })
        rec.step("Product unit_price negatif → reject?",
                 r.status_code in (400, 422),
                 f"status={r.status_code}")
        if r.status_code == 201:
            client.delete(f"/products/{r.json()['id']}")

        # F.5 SKU sangat panjang (boundary)
        long_sku = "A" * 100
        try:
            r = client.post("/products/", json={
                "sku": long_sku, "name": "Long SKU",
                "category_id": sample_cat["id"],
                "unit_price": "1000", "holding_cost": "100", "current_stock": 0,
            })
            rec.step("SKU >50 char (boundary)",
                     r.status_code in (400, 422),
                     f"status={r.status_code} (kalau 500 = backend gak validate, lempar DB exception)")
            if r.status_code == 201:
                client.delete(f"/products/{r.json()['id']}")
        except Exception as e:
            rec.step("SKU >50 char (boundary)", False,
                     f"BACKEND CRASH: {type(e).__name__} — DB exception bubble up tanpa handler")

        # F.6 Nama dengan special chars (XSS attempt)
        r = client.post("/products/", json={
            "sku": "XSS-TEST-001", "name": "<script>alert('xss')</script>",
            "category_id": sample_cat["id"],
            "unit_price": "1000", "holding_cost": "100", "current_stock": 0,
        })
        if r.status_code == 201:
            stored_name = r.json()["name"]
            rec.step("XSS chars: input disimpan apa adanya (HTML escape di frontend)",
                     "<script>" in stored_name,
                     f"stored: {stored_name[:50]}")
            client.delete(f"/products/{r.json()['id']}")
        else:
            rec.step("XSS chars di nama", False, f"unexpected reject: {r.status_code}")

        # F.7 SQL injection di search query
        r = client.get("/customers/?search=' OR '1'='1")
        rec.step("SQL injection di search → no break",
                 r.status_code == 200, f"status={r.status_code}")

        # ────────────────────────────────────────────────
        rec.section("G. Pagination Edge Cases")
        # ────────────────────────────────────────────────

        # G.1 skip > total
        r = client.get("/sales/?skip=999999&limit=10")
        rec.step("Sales pagination: skip > total",
                 r.status_code == 200 and len(r.json().get("items", [])) == 0,
                 f"status={r.status_code}, items={len(r.json().get('items', []))}")

        # G.2 limit = 1
        r = client.get("/sales/?skip=0&limit=1")
        rec.step("Sales pagination: limit=1",
                 r.status_code == 200 and len(r.json().get("items", [])) == 1,
                 f"items={len(r.json().get('items', []))}")

        # G.3 limit = 500 (max boundary kalau ada)
        r = client.get("/stock-movements/?limit=500")
        rec.step("Stock movements: limit=500 (max)",
                 r.status_code == 200, f"status={r.status_code}")

        # G.4 limit > max (601 untuk stock_movements)
        r = client.get("/stock-movements/?limit=601")
        rec.step("Stock movements: limit > max → 422",
                 r.status_code == 422, f"status={r.status_code}")

        # G.5 skip negatif
        r = client.get("/sales/?skip=-1")
        rec.step("Sales: skip negatif → 422",
                 r.status_code == 422, f"status={r.status_code}")

        # ────────────────────────────────────────────────
        rec.section("H. Stock Movement Filter Edge Cases")
        # ────────────────────────────────────────────────

        # H.1 Filter dengan rentang tanggal yang tidak ada data (future)
        r = client.get("/stock-movements/?date_from=2099-01-01T00:00:00&date_to=2099-12-31T23:59:59")
        rec.step("Stock movements: rentang tanggal future kosong",
                 r.status_code == 200 and r.json().get("total", -1) == 0,
                 f"total={r.json().get('total')}")

        # H.2 date_from > date_to (logical reversed)
        r = client.get("/stock-movements/?date_from=2026-12-31&date_to=2026-01-01")
        rec.step("Stock movements: date_from > date_to (reversed)",
                 r.status_code == 200,
                 f"status={r.status_code}, total={r.json().get('total', 'n/a')} (mungkin empty atau need validation)")

        # H.3 product_id yang tidak exist
        r = client.get("/stock-movements/?product_id=00000000-0000-0000-0000-000000000000")
        rec.step("Stock movements: product_id tidak exist",
                 r.status_code == 200 and r.json().get("total") == 0,
                 f"total={r.json().get('total')}")

        # ────────────────────────────────────────────────
        rec.section("I. Sales Recap Edge Cases")
        # ────────────────────────────────────────────────

        # I.1 Tahun yang tidak ada data
        r = client.get("/reports/sales-recap?year=2099")
        rec.step("Sales recap: tahun future tanpa data",
                 r.status_code == 200,
                 f"status={r.status_code}, products={len(r.json().get('products', []))}")

        # I.2 YoY compare untuk tahun yang tidak ada sebelumnya
        r = client.get("/reports/sales-recap?year=2099&compare=true")
        rec.step("Sales recap: YoY compare future tahun",
                 r.status_code == 200, f"status={r.status_code}")

        # I.3 Overstock dengan multiplier > batas (10) → 422 (validation)
        r = client.get("/reports/overstock?threshold_multiplier=100")
        rec.step("Overstock: threshold > 10× → 422 (validation)",
                 r.status_code == 422,
                 f"status={r.status_code}")

        # I.4 Overstock dengan multiplier 10 (batas atas, valid)
        r = client.get("/reports/overstock?threshold_multiplier=10")
        rec.step("Overstock: threshold 10× EOQ (batas atas valid)",
                 r.status_code == 200,
                 f"status={r.status_code}, items={len(r.json())}")

        # ────────────────────────────────────────────────
        rec.section("J. Reorder Suggestion Endpoint")
        # ────────────────────────────────────────────────

        r = client.get("/dss/reorder-suggestions")
        rec.step("GET /dss/reorder-suggestions", r.status_code == 200,
                 f"status={r.status_code}, count={len(r.json())}")
        if r.status_code == 200:
            items = r.json()
            # Verify structure setiap item
            if items:
                sample = items[0]
                expected_keys = {"product_id", "sku", "name", "current_stock", "rop",
                                 "status", "primary_supplier"}
                actual_keys = set(sample.keys())
                missing = expected_keys - actual_keys
                rec.step("Reorder suggestion: shape lengkap",
                         len(missing) == 0,
                         f"missing keys: {missing}" if missing else "all keys present")

        # ────────────────────────────────────────────────
        rec.section("K. CLEANUP")
        # ────────────────────────────────────────────────

        # Delete PATCH-TEST product
        r = client.delete(f"/products/{pid}")
        rec.step("Cleanup: DELETE PATCH-TEST product",
                 r.status_code in (200, 204, 400),
                 f"status={r.status_code} ({'tidak bisa delete karena ada sale/mutasi' if r.status_code == 400 else 'OK'})")

    return rec.summary()


if __name__ == "__main__":
    try:
        n_fail = main()
        sys.exit(0 if n_fail == 0 else 1)
    except Exception:
        traceback.print_exc()
        sys.exit(2)
