"""Comprehensive Sales testing — CRUD + workflow + edge cases + crash check.

Cek:
  - GET list + filter (product_id, date_from, date_to) + pagination
  - GET grouped (per nota)
  - POST create dengan stock decrement + movement record
  - PATCH update (quantity adjust dengan stock recalc)
  - DELETE dengan stock reversal + audit trail preservation
  - Edge cases: insufficient stock, invalid FK, oversized, fuzz inputs
  - Integrity: stock konsisten setelah operasi
"""
import os
import sys
from datetime import datetime, timedelta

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
        # ── Setup ──────────────────────────────────────────────────
        prod_r = client.get("/products/?limit=5")
        products = prod_r.json()
        if len(products) < 2:
            print("[ABORT] Need at least 2 products")
            return 1
        prod_a, prod_b = products[0], products[1]
        prod_a_id = prod_a["id"]
        prod_b_id = prod_b["id"]
        prod_a_stock = prod_a["current_stock"]

        cust_r = client.get("/customers/")
        customers = cust_r.json()
        if not customers:
            print("[ABORT] No customers in DB")
            return 1
        customer_id = customers[0]["id"]

        created_sales: list[str] = []

        print("=== A. LIST + FILTERS ===")
        r = client.get("/sales/")
        step("GET /sales/", r.status_code == 200, f"status={r.status_code}")
        d = r.json() if r.status_code == 200 else {}
        step("Has items/total/skip/limit",
             all(k in d for k in ["items", "total", "skip", "limit"]))
        baseline_total = d.get("total", 0)
        step(f"Baseline total sales", baseline_total > 0, f"{baseline_total} transaksi")

        # Pagination
        r = client.get("/sales/?limit=5")
        step("limit=5 max 5 items",
             r.status_code == 200 and len(r.json().get("items", [])) <= 5)
        r = client.get("/sales/?limit=0")
        step("limit=0 -> 422", r.status_code == 422)
        r = client.get("/sales/?limit=501")
        step("limit > 500 -> 422", r.status_code == 422)
        r = client.get("/sales/?skip=-1")
        step("skip < 0 -> 422", r.status_code == 422)

        # Filter by product_id
        r = client.get(f"/sales/?product_id={prod_a_id}&limit=10")
        step(f"Filter product_id valid",
             r.status_code == 200 and all(
                 item["product_id"] == prod_a_id for item in r.json().get("items", [])
             ))

        # Filter by non-existent product_id
        r = client.get("/sales/?product_id=non-existent-xxx")
        step("Filter product_id non-existent -> 200 (empty)",
             r.status_code == 200 and len(r.json().get("items", [])) == 0)

        # Date filter
        r = client.get("/sales/?date_from=2024-01-01&date_to=2024-12-31")
        step("Filter date range valid", r.status_code == 200)

        # Invalid date format
        r = client.get("/sales/?date_from=INVALID")
        step("Invalid date_from -> 422", r.status_code == 422)
        r = client.get("/sales/?date_to=2099-13-99")
        step("Invalid date_to -> 422", r.status_code == 422)

        # Date range inverted (from > to)
        r = client.get("/sales/?date_from=2099-12-31&date_to=2020-01-01")
        step("Inverted date range -> 200 (empty)",
             r.status_code == 200 and len(r.json().get("items", [])) == 0)

        print()
        print("=== B. GROUPED (per nota) ===")
        r = client.get("/sales/grouped")
        step("GET /sales/grouped", r.status_code == 200, f"status={r.status_code}")
        d = r.json() if r.status_code == 200 else {}
        step("Grouped has items/total/skip/limit",
             all(k in d for k in ["items", "total", "skip", "limit"]))
        if d.get("items"):
            grp = d["items"][0]
            step("Group has customer_id/transaction_date/items",
                 all(k in grp for k in ["customer_id", "transaction_date", "items"]))
            step("Each group has 1+ items",
                 isinstance(grp["items"], list) and len(grp["items"]) >= 1)

        # Pagination grouped
        r = client.get("/sales/grouped?limit=5")
        step("Grouped limit=5", r.status_code == 200 and
             len(r.json().get("items", [])) <= 5)
        r = client.get("/sales/grouped?limit=101")
        step("Grouped limit > 100 -> 422", r.status_code == 422)

        # Grouped with filter
        r = client.get(f"/sales/grouped?product_id={prod_a_id}&limit=5")
        step("Grouped filter product_id", r.status_code == 200)

        # Grouped with date filter
        r = client.get("/sales/grouped?date_from=2024-01-01&date_to=2024-12-31&limit=5")
        step("Grouped filter date range", r.status_code == 200)

        print()
        print("=== C. CREATE: HAPPY PATH ===")
        # Stok awal prod_a
        r_before = client.get(f"/products/{prod_a_id}")
        stock_before_create = r_before.json()["current_stock"]

        payload = {
            "product_id": prod_a_id,
            "quantity": 3,
            "transaction_date": "2026-06-15T10:30:00",
            "customer_id": customer_id,
        }
        r = client.post("/sales/", json=payload)
        step("POST sale valid -> 201", r.status_code == 201,
             f"status={r.status_code}, body={r.text[:200]}")
        new_sale_id = r.json()["id"] if r.status_code == 201 else None
        if new_sale_id:
            created_sales.append(new_sale_id)
            d = r.json()
            step("Quantity matches", d["quantity"] == 3)
            step("Customer_id preserved", d.get("customer_id") == customer_id)

            # Verify stock decreased
            r_after = client.get(f"/products/{prod_a_id}")
            stock_after_create = r_after.json()["current_stock"]
            step(f"Stock decreased by 3",
                 stock_after_create == stock_before_create - 3,
                 f"before={stock_before_create}, after={stock_after_create}")

        # Without customer (walk-in)
        payload_walkin = {
            "product_id": prod_a_id,
            "quantity": 1,
            "transaction_date": "2026-06-15T11:00:00",
            "customer_id": None,
        }
        r = client.post("/sales/", json=payload_walkin)
        step("POST sale walk-in (customer_id=None) -> 201",
             r.status_code == 201, f"status={r.status_code}")
        if r.status_code == 201:
            created_sales.append(r.json()["id"])
            step("Walk-in customer_id is null",
                 r.json().get("customer_id") is None)

        print()
        print("=== D. CREATE: EDGE CASES ===")
        # Negative quantity
        r = client.post("/sales/", json={
            "product_id": prod_a_id, "quantity": -5,
            "transaction_date": "2026-06-15T10:30:00",
        })
        step("Negative quantity -> 422", r.status_code == 422)

        # Zero quantity
        r = client.post("/sales/", json={
            "product_id": prod_a_id, "quantity": 0,
            "transaction_date": "2026-06-15T10:30:00",
        })
        step("Zero quantity -> 422", r.status_code == 422)

        # Insufficient stock
        r_p = client.get(f"/products/{prod_a_id}")
        cur_stock = r_p.json()["current_stock"]
        r = client.post("/sales/", json={
            "product_id": prod_a_id, "quantity": cur_stock + 999999,
            "transaction_date": "2026-06-15T10:30:00",
        })
        step("Insufficient stock -> 400", r.status_code == 400,
             f"status={r.status_code}")

        # Invalid product_id
        r = client.post("/sales/", json={
            "product_id": "non-existent-xxx", "quantity": 1,
            "transaction_date": "2026-06-15T10:30:00",
        })
        step("Invalid product_id -> 404", r.status_code == 404,
             f"status={r.status_code}")

        # Invalid customer_id
        r = client.post("/sales/", json={
            "product_id": prod_a_id, "quantity": 1,
            "transaction_date": "2026-06-15T10:30:00",
            "customer_id": "non-existent-yyy",
        })
        step("Invalid customer_id -> 404", r.status_code == 404,
             f"status={r.status_code}")

        # Missing required field
        r = client.post("/sales/", json={"quantity": 1})
        step("Missing product_id -> 422", r.status_code == 422)

        # Invalid date format
        r = client.post("/sales/", json={
            "product_id": prod_a_id, "quantity": 1,
            "transaction_date": "INVALID-DATE",
        })
        step("Invalid transaction_date -> 422", r.status_code == 422)

        # Exact stock (boundary: order = current_stock should succeed)
        r_p = client.get(f"/products/{prod_b_id}")
        prod_b_stock = r_p.json()["current_stock"]
        if prod_b_stock > 0:
            r = client.post("/sales/", json={
                "product_id": prod_b_id, "quantity": prod_b_stock,
                "transaction_date": "2026-06-15T12:00:00",
            })
            step(f"Order exact stock ({prod_b_stock}) -> 201",
                 r.status_code == 201, f"status={r.status_code}")
            if r.status_code == 201:
                created_sales.append(r.json()["id"])
                # Verify stock 0
                r_after = client.get(f"/products/{prod_b_id}")
                step("Stock = 0 after exact-stock sale",
                     r_after.json()["current_stock"] == 0)

                # Order 1 more (stock now 0) -> 400
                r = client.post("/sales/", json={
                    "product_id": prod_b_id, "quantity": 1,
                    "transaction_date": "2026-06-15T13:00:00",
                })
                step("Order 1 when stock=0 -> 400", r.status_code == 400)

        # Future date (should be OK)
        r = client.post("/sales/", json={
            "product_id": prod_a_id, "quantity": 1,
            "transaction_date": "2099-12-31T23:59:59",
        })
        step("Future date accepted", r.status_code == 201,
             f"status={r.status_code}",
             sev="WARN" if r.status_code != 201 else "FAIL")
        if r.status_code == 201:
            created_sales.append(r.json()["id"])

        print()
        print("=== E. PATCH (update) ===")
        if new_sale_id:
            # Update quantity (lower) - should restore some stock
            r_before = client.get(f"/products/{prod_a_id}")
            stock_before_patch = r_before.json()["current_stock"]
            r = client.patch(f"/sales/{new_sale_id}", json={"quantity": 1})
            step("PATCH quantity 3 -> 1 -> 200", r.status_code == 200,
                 f"status={r.status_code}")
            if r.status_code == 200:
                # 3 -> 1: stock should increase by 2
                r_after = client.get(f"/products/{prod_a_id}")
                stock_after_patch = r_after.json()["current_stock"]
                step("Stock recalculated correctly",
                     stock_after_patch == stock_before_patch + 2,
                     f"before={stock_before_patch}, after={stock_after_patch}, delta=+2")

            # Update to same quantity (no-op)
            r = client.patch(f"/sales/{new_sale_id}", json={"quantity": 1})
            step("PATCH same quantity (no-op) -> 200", r.status_code == 200)

            # Update transaction_date only
            r = client.patch(f"/sales/{new_sale_id}", json={
                "transaction_date": "2026-06-20T15:00:00"
            })
            step("PATCH date only -> 200", r.status_code == 200)
            step("Date updated",
                 r.json().get("transaction_date", "").startswith("2026-06-20"))

            # Update customer_id
            r = client.patch(f"/sales/{new_sale_id}", json={
                "customer_id": customers[1]["id"] if len(customers) > 1 else customer_id
            })
            step("PATCH customer_id -> 200", r.status_code == 200)

            # Update qty higher (need extra stock)
            r_before = client.get(f"/products/{prod_a_id}")
            stock_before_higher = r_before.json()["current_stock"]
            new_qty = min(100, stock_before_higher)  # safe upper
            r = client.patch(f"/sales/{new_sale_id}", json={"quantity": new_qty})
            step(f"PATCH quantity 1 -> {new_qty} -> 200",
                 r.status_code == 200, f"status={r.status_code}")

            # PATCH qty more than available
            r_p = client.get(f"/products/{prod_a_id}")
            avail_stock = r_p.json()["current_stock"]
            r = client.patch(f"/sales/{new_sale_id}", json={
                "quantity": avail_stock + 999999
            })
            step("PATCH qty > available -> 400", r.status_code == 400,
                 f"status={r.status_code}")

            # PATCH non-existent
            r = client.patch("/sales/non-existent-xxx", json={"quantity": 1})
            step("PATCH non-existent -> 404", r.status_code == 404)

            # PATCH invalid customer
            r = client.patch(f"/sales/{new_sale_id}", json={
                "customer_id": "non-existent-yyy"
            })
            step("PATCH invalid customer_id -> 404", r.status_code == 404)

            # PATCH negative qty -> 422
            r = client.patch(f"/sales/{new_sale_id}", json={"quantity": -5})
            step("PATCH negative qty -> 422", r.status_code == 422)

            # PATCH zero qty -> 422
            r = client.patch(f"/sales/{new_sale_id}", json={"quantity": 0})
            step("PATCH zero qty -> 422", r.status_code == 422)

            # PATCH empty body -> 200 no-op
            r = client.patch(f"/sales/{new_sale_id}", json={})
            step("PATCH empty body -> 200 (no-op)", r.status_code == 200)

        print()
        print("=== F. DELETE (reversal + audit) ===")
        # Buat sale baru khusus untuk delete test
        r = client.post("/sales/", json={
            "product_id": prod_a_id, "quantity": 5,
            "transaction_date": "2026-06-15T14:00:00",
        })
        del_sale_id = r.json()["id"] if r.status_code == 201 else None
        if del_sale_id:
            r_p = client.get(f"/products/{prod_a_id}")
            stock_before_delete = r_p.json()["current_stock"]
            r = client.delete(f"/sales/{del_sale_id}")
            step("DELETE sale -> 204", r.status_code == 204,
                 f"status={r.status_code}")

            # Stock should be restored by 5
            r_p = client.get(f"/products/{prod_a_id}")
            stock_after_delete = r_p.json()["current_stock"]
            step("Stock restored by 5",
                 stock_after_delete == stock_before_delete + 5,
                 f"before={stock_before_delete}, after={stock_after_delete}, delta=+5")

            # After delete, GET -> 404
            r = client.get(f"/sales/?product_id={prod_a_id}&limit=500")
            found = any(s["id"] == del_sale_id for s in r.json().get("items", []))
            step("Sale removed from list", not found)

            # Audit: both SALE & ADJUSTMENT movements should exist
            r_mov = client.get(f"/stock-movements/?product_id={prod_a_id}&limit=10")
            if r_mov.status_code == 200:
                movs = r_mov.json().get("items", [])
                sale_kept = any(m.get("reference_id") == del_sale_id and
                                m.get("movement_type") == "SALE" for m in movs)
                adj_added = any(m.get("reference_id") == del_sale_id and
                                m.get("movement_type") == "ADJUSTMENT" for m in movs)
                step("Original SALE movement preserved (audit)",
                     sale_kept, f"sale_kept={sale_kept}")
                step("Reversal ADJUSTMENT movement added",
                     adj_added, f"adj_added={adj_added}")

        # DELETE non-existent
        r = client.delete("/sales/non-existent-xxx")
        step("DELETE non-existent -> 404", r.status_code == 404)

        print()
        print("=== G. FUZZ POST (resilience) ===")
        fuzz_bodies = [
            {},
            {"product_id": None, "quantity": None},
            {"product_id": "../../etc/passwd", "quantity": 1,
             "transaction_date": "2026-06-15T10:00:00"},
            {"product_id": "'; DROP TABLE sales; --", "quantity": 1,
             "transaction_date": "2026-06-15T10:00:00"},
            {"product_id": prod_a_id, "quantity": "not_a_number",
             "transaction_date": "2026-06-15T10:00:00"},
            {"product_id": prod_a_id, "quantity": 1.5,
             "transaction_date": "2026-06-15T10:00:00"},
            {"product_id": prod_a_id, "quantity": 999999999,
             "transaction_date": "2026-06-15T10:00:00"},
            {"product_id": prod_a_id, "quantity": 1,
             "transaction_date": "2026-06-15T10:00:00",
             "extra_field": "ignored"},
        ]
        for i, body in enumerate(fuzz_bodies):
            r = client.post("/sales/", json=body)
            ok = r.status_code < 500
            step(f"Fuzz #{i+1}: {str(body)[:60]}", ok,
                 f"status={r.status_code}",
                 sev="FAIL" if r.status_code >= 500 else "WARN")
            if r.status_code == 201:
                created_sales.append(r.json()["id"])

        print()
        print("=== H. INTEGRITY CHECK ===")
        # Stok prod_a setelah semua test harus konsisten dengan latest movement
        r_p = client.get(f"/products/{prod_a_id}")
        prod_stock = r_p.json()["current_stock"]
        r_mov = client.get(f"/stock-movements/?product_id={prod_a_id}&limit=1")
        if r_mov.status_code == 200:
            movs = r_mov.json().get("items", [])
            if movs:
                latest = movs[0]
                step("current_stock = stock_after movement terakhir",
                     latest.get("stock_after") == prod_stock,
                     f"stock={prod_stock}, latest_after={latest.get('stock_after')}")

        print()
        print("=== I. CLEANUP ===")
        cleanup = 0
        for sid in created_sales:
            r = client.delete(f"/sales/{sid}")
            if r.status_code == 204:
                cleanup += 1
        print(f"  Cleaned up {cleanup}/{len(created_sales)} test sales")

        # Verify stock kembali ke baseline awal (prod_a)
        r_p = client.get(f"/products/{prod_a_id}")
        final_stock = r_p.json()["current_stock"]
        step(f"Prod_a stock kembali ke baseline ({prod_a_stock})",
             final_stock == prod_a_stock,
             f"baseline={prod_a_stock}, final={final_stock}",
             sev="WARN")  # WARN karena fuzz test mungkin sukses create yg gak ke-cleanup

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
