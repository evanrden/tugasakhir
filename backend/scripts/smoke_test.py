"""
End-to-end smoke test untuk semua endpoint utama.
Test create entitas baru → verify cross-link → cleanup.
Tujuan: deteksi code break sebelum sidang.

Run:  python scripts/smoke_test.py
"""
import os
import sys
import time
import traceback
from typing import Any, Dict

os.environ["DEV_AUTO_CREATE"] = "0"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi.testclient import TestClient
from app.main import app


PASS = "[PASS]"
FAIL = "[FAIL]"
SKIP = "[SKIP]"


class Recorder:
    def __init__(self):
        self.results = []
        self.created_ids: Dict[str, list] = {
            "categories": [], "suppliers": [], "products": [],
            "customers": [], "sales": [], "inbounds": [],
        }

    def step(self, name: str, condition: bool, detail: str = ""):
        status = PASS if condition else FAIL
        self.results.append((status, name, detail))
        prefix = f"  {status} {name}"
        if detail:
            prefix += f" | {detail}"
        print(prefix)
        return condition

    def safe_call(self, label: str, fn):
        """Wrap a request call so exception jadi FAIL, bukan crash."""
        try:
            return fn()
        except Exception as e:
            self.results.append((FAIL, label, f"EXCEPTION: {type(e).__name__}: {str(e)[:100]}"))
            print(f"  {FAIL} {label} | EXCEPTION: {type(e).__name__}")
            return None

    def section(self, title: str):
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
                    print(f"  - {name} ({detail})")
        return n_fail == 0


def main():
    rec = Recorder()

    with TestClient(app) as client:
        # ────────────────────────────────────────────────
        rec.section("1. MASTER DATA — CREATE & READ")
        # ────────────────────────────────────────────────

        # 1.1 Kategori
        r = client.post("/categories/", json={
            "name": "Smoke Test Kategori",
            "description": "Created by smoke_test.py",
        })
        rec.step("POST /categories/", r.status_code == 201, f"status={r.status_code}")
        if r.status_code == 201:
            cat_id = r.json()["id"]
            rec.created_ids["categories"].append(cat_id)
        else:
            print(f"  STOP: tidak bisa lanjut tanpa kategori. Detail: {r.text[:200]}")
            return rec.summary()

        # 1.2 Supplier
        r = client.post("/suppliers/", json={
            "name": "Smoke Test Supplier", "origin_country": "Indonesia", "lead_time_avg": 7,
        })
        rec.step("POST /suppliers/", r.status_code == 201, f"status={r.status_code}")
        if r.status_code == 201:
            sup_id = r.json()["id"]
            rec.created_ids["suppliers"].append(sup_id)
        else:
            print("  STOP: tidak bisa lanjut tanpa supplier.")
            return rec.summary()

        # 1.3 Produk
        r = client.post("/products/", json={
            "sku": "SMOKE-TEST-001", "name": "Smoke Test Product",
            "category_id": cat_id,
            "unit_price": "25000", "holding_cost": "5000", "current_stock": 100,
        })
        rec.step("POST /products/", r.status_code == 201, f"status={r.status_code}")
        if r.status_code == 201:
            prod_id = r.json()["id"]
            rec.created_ids["products"].append(prod_id)
        else:
            print("  STOP: tidak bisa lanjut tanpa produk.")
            return rec.summary()

        # 1.4 Link Product-Supplier
        r = client.post(f"/products/{prod_id}/suppliers", json={
            "supplier_id": sup_id, "is_primary": 1,
        })
        rec.step("POST /products/{id}/suppliers", r.status_code in (200, 201),
                 f"status={r.status_code}")

        # 1.5 Customer
        r = client.post("/customers/", json={
            "code": "LGN-SMOKE-001", "name": "Smoke Test Customer",
            "type": "LANGGANAN", "is_active": 1,
        })
        rec.step("POST /customers/", r.status_code == 201, f"status={r.status_code}")
        if r.status_code == 201:
            cust_id = r.json()["id"]
            rec.created_ids["customers"].append(cust_id)

        # 1.6 Read back semua
        for path, name in [
            ("/products/", "GET /products/"),
            ("/suppliers/", "GET /suppliers/"),
            ("/customers/", "GET /customers/"),
            ("/categories/", "GET /categories/"),
        ]:
            r = client.get(path)
            rec.step(name, r.status_code == 200,
                     f"status={r.status_code}, count={len(r.json()) if r.status_code==200 else 'n/a'}")

        # 1.7 Filter products by supplier_id (FITUR BARU)
        r = client.get(f"/products/?supplier_id={sup_id}")
        items = r.json() if r.status_code == 200 else []
        rec.step("GET /products/?supplier_id=X", r.status_code == 200,
                 f"smoke product muncul: {any(p['id']==prod_id for p in items)}")

        # ────────────────────────────────────────────────
        rec.section("2. TRANSAKSI — Sale & PO")
        # ────────────────────────────────────────────────

        # 2.1 Record sale
        prod_before = client.get(f"/products/{prod_id}").json()
        stock_before = prod_before["current_stock"]
        r = client.post("/sales/", json={
            "product_id": prod_id, "customer_id": cust_id,
            "quantity": 5, "transaction_date": "2026-06-15T10:00:00",
        })
        rec.step("POST /sales/", r.status_code == 201, f"status={r.status_code}")
        if r.status_code == 201:
            sale_id = r.json()["id"]
            rec.created_ids["sales"].append(sale_id)

            # 2.2 Verify stok berkurang
            prod_after = client.get(f"/products/{prod_id}").json()
            rec.step("Stok produk turun setelah sale",
                     prod_after["current_stock"] == stock_before - 5,
                     f"{stock_before} -> {prod_after['current_stock']}")

            # 2.3 Verify stock movement tercatat
            mov = client.get(f"/stock-movements/?product_id={prod_id}&limit=1").json()
            has = any(m['reference_id'] == sale_id and m['movement_type'] == 'SALE'
                      for m in mov['items'])
            rec.step("Mutasi stok SALE tercatat", has,
                     f"latest movement type: {mov['items'][0]['movement_type'] if mov['items'] else 'none'}")

            # 2.4 Verify customer stats updated
            cs = client.get(f"/customers/{cust_id}/stats").json()
            rec.step("Customer stats menampilkan transaksi baru",
                     cs["summary"]["total_transactions"] >= 1,
                     f"total_tx = {cs['summary']['total_transactions']}")

        # 2.5 Create PO
        r = client.post("/inbound/", json={
            "supplier_id": sup_id, "order_date": "2026-06-15",
            "ordering_cost": "500000", "status": "PENDING",
            "details": [{"product_id": prod_id, "quantity_ordered": 50, "unit_cost": "20000"}],
        })
        rec.step("POST /inbound/", r.status_code == 201,
                 f"status={r.status_code} body={r.text[:100] if r.status_code != 201 else ''}")
        if r.status_code == 201:
            po_id = r.json()["id"]
            rec.created_ids["inbounds"].append(po_id)

        # ────────────────────────────────────────────────
        rec.section("3. DSS & DASHBOARD")
        # ────────────────────────────────────────────────

        for path, name in [
            ("/dss/calculations", "GET /dss/calculations"),
            ("/dss/reorder-suggestions", "GET /dss/reorder-suggestions"),
            ("/dss/parameters", "GET /dss/parameters"),
            ("/dashboard/summary", "GET /dashboard/summary"),
            ("/dashboard/abc", "GET /dashboard/abc"),
            ("/dashboard/alerts", "GET /dashboard/alerts"),
            ("/dashboard/activity?days=7", "GET /dashboard/activity?days=7"),
            ("/dashboard/activity?days=30", "GET /dashboard/activity?days=30"),
            ("/dashboard/recommendations", "GET /dashboard/recommendations"),
        ]:
            r = client.get(path)
            rec.step(name, r.status_code == 200, f"status={r.status_code}")

        # DSS detail untuk smoke product (mungkin belum ada, OK)
        r = client.get(f"/dss/detail/{prod_id}")
        rec.step("GET /dss/detail/{prod_id}", r.status_code in (200, 404),
                 f"status={r.status_code} (404 OK kalau DSS belum di-run)")

        # ────────────────────────────────────────────────
        rec.section("4. REPORTS & STOCK MOVEMENTS")
        # ────────────────────────────────────────────────

        for path, name in [
            ("/reports/sales-recap", "GET /reports/sales-recap"),
            ("/reports/sales-recap?compare=true", "GET /reports/sales-recap (YoY)"),
            ("/reports/stock-balance", "GET /reports/stock-balance"),
            ("/reports/overstock?threshold_multiplier=2.0", "GET /reports/overstock"),
            ("/reports/sales-by-customer", "GET /reports/sales-by-customer"),
            ("/stock-movements/?limit=10", "GET /stock-movements/"),
            ("/stock-movements/summary", "GET /stock-movements/summary"),
        ]:
            r = client.get(path)
            rec.step(name, r.status_code == 200, f"status={r.status_code}")

        # PDF exports (cek byte signature %PDF)
        for path, name in [
            ("/reports/sales-recap/pdf", "GET /reports/sales-recap/pdf"),
            ("/reports/stock-balance/pdf", "GET /reports/stock-balance/pdf"),
            ("/reports/overstock/pdf", "GET /reports/overstock/pdf"),
        ]:
            r = client.get(path)
            ok = r.status_code == 200 and r.content[:4] == b"%PDF"
            rec.step(name, ok,
                     f"status={r.status_code}, size={len(r.content) if r.status_code==200 else 'n/a'}b")

        # ────────────────────────────────────────────────
        rec.section("5. EDGE CASES & VALIDATION")
        # ────────────────────────────────────────────────

        # 5.1 SKU duplikat → reject
        r = client.post("/products/", json={
            "sku": "SMOKE-TEST-001", "name": "Duplicate",
            "category_id": cat_id, "unit_price": "1000",
            "holding_cost": "100", "current_stock": 0,
        })
        rec.step("Duplicate SKU ditolak", r.status_code == 409,
                 f"status={r.status_code}")

        # 5.2 Customer code duplikat → reject
        r = client.post("/customers/", json={
            "code": "LGN-SMOKE-001", "name": "Duplicate",
            "type": "LANGGANAN", "is_active": 1,
        })
        rec.step("Duplicate customer code ditolak", r.status_code == 409,
                 f"status={r.status_code}")

        # 5.3 Invalid movement_type → 400 (regression dari bug yang sudah diperbaiki)
        r = client.get("/stock-movements/?movement_type=INVALID")
        rec.step("Invalid movement_type → 400", r.status_code == 400,
                 f"status={r.status_code}")

        # 5.4 UMU-000 protected from delete
        umu = client.get("/customers/?search=UMU-000").json()
        if umu:
            r = client.delete(f"/customers/{umu[0]['id']}")
            rec.step("UMU-000 protected (delete ditolak)", r.status_code == 400,
                     f"status={r.status_code}")

        # 5.5 Customer dengan transaksi → tidak bisa delete
        r = client.delete(f"/customers/{cust_id}")
        rec.step("Customer dengan tx protected (delete ditolak)",
                 r.status_code == 400, f"status={r.status_code}")

        # 5.6 Insufficient stock saat input sale
        r = client.post("/sales/", json={
            "product_id": prod_id, "customer_id": cust_id,
            "quantity": 999999, "transaction_date": "2026-06-15T10:00:00",
        })
        rec.step("Insufficient stock → 400", r.status_code == 400,
                 f"status={r.status_code}")

        # 5.7 Nonexistent product GET → 404
        r = client.get("/products/00000000-0000-0000-0000-000000000000")
        rec.step("Nonexistent product → 404", r.status_code == 404,
                 f"status={r.status_code}")

        # ────────────────────────────────────────────────
        rec.section("6. CLEANUP")
        # ────────────────────────────────────────────────

        # Order: sale → po → product link → product → customer → supplier → category
        for sale_id in rec.created_ids["sales"]:
            r = client.delete(f"/sales/{sale_id}")
            rec.step(f"DELETE /sales/{sale_id[:8]}...", r.status_code in (200, 204),
                     f"status={r.status_code}")

        # Hapus PO (mungkin tidak ada DELETE endpoint, skip kalau 404)
        for po_id in rec.created_ids["inbounds"]:
            r = client.delete(f"/inbound/{po_id}")
            rec.step(f"DELETE /inbound/{po_id[:8]}...", r.status_code in (200, 204, 404, 405),
                     f"status={r.status_code}")

        # Hapus product-supplier link
        try:
            client.delete(f"/products/{prod_id}/suppliers/{sup_id}")
        except Exception:
            pass

        # Hapus product (mungkin masih ada link movement, OK kalau fail)
        for prod_id in rec.created_ids["products"]:
            r = rec.safe_call(f"DELETE /products/{prod_id[:8]}",
                              lambda: client.delete(f"/products/{prod_id}"))
            if r is not None:
                rec.step(f"DELETE /products/{prod_id[:8]}...",
                         r.status_code in (200, 204, 400, 409),
                         f"status={r.status_code}")

        # Hapus customer
        for cust_id in rec.created_ids["customers"]:
            r = client.delete(f"/customers/{cust_id}")
            rec.step(f"DELETE /customers/{cust_id[:8]}...",
                     r.status_code in (200, 204, 400),
                     f"status={r.status_code}")

        # Hapus supplier
        for sup_id in rec.created_ids["suppliers"]:
            r = client.delete(f"/suppliers/{sup_id}")
            rec.step(f"DELETE /suppliers/{sup_id[:8]}...",
                     r.status_code in (200, 204, 400),
                     f"status={r.status_code}")

        # Hapus kategori
        for cat_id in rec.created_ids["categories"]:
            r = client.delete(f"/categories/{cat_id}")
            rec.step(f"DELETE /categories/{cat_id[:8]}...",
                     r.status_code in (200, 204, 400),
                     f"status={r.status_code}")

    return rec.summary()


if __name__ == "__main__":
    try:
        success = main()
        sys.exit(0 if success else 1)
    except Exception:
        traceback.print_exc()
        sys.exit(2)
