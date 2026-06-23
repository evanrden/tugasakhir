"""Comprehensive Purchase Order (Inbound) testing — CRUD + workflow + edge cases.

Cek:
  - CRUD basic (list, get, create, edit, delete)
  - Workflow: PENDING -> ARRIVED (stock auto-increment + movement record)
  - Business rules: hanya PENDING yang bisa edit/delete
  - Edge cases: invalid FK, negative qty, empty details, etc.
  - Idempotency: double ARRIVED transition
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

from datetime import date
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
        # ── Setup: ambil supplier & 2 product valid ─────────────────────
        sup_r = client.get("/suppliers/")
        suppliers = sup_r.json()
        if not suppliers:
            print("[ABORT] No suppliers in DB — cannot test PO creation")
            return 1
        supplier_id = suppliers[0]["id"]

        prod_r = client.get("/products/?limit=5")
        products = prod_r.json()
        if len(products) < 2:
            print("[ABORT] Need at least 2 products")
            return 1
        prod_a, prod_b = products[0], products[1]
        prod_a_id, prod_b_id = prod_a["id"], prod_b["id"]

        created_ids: list[str] = []  # untuk cleanup

        print("=== A. LIST ===")
        r = client.get("/inbound/")
        step("GET /inbound/", r.status_code == 200, f"status={r.status_code}")
        d = r.json() if r.status_code == 200 else {}
        step("Response has items/total/skip/limit",
             all(k in d for k in ["items", "total", "skip", "limit"]))
        baseline_total = d.get("total", 0)
        step(f"Baseline total POs", baseline_total >= 0, f"{baseline_total} PO")
        if d.get("items"):
            item = d["items"][0]
            step("PO has supplier embedded",
                 "supplier" in item and item["supplier"] is not None)
            step("PO has details array",
                 isinstance(item.get("details"), list))

        # Pagination
        r = client.get("/inbound/?skip=0&limit=5")
        step("Pagination limit=5", r.status_code == 200 and
             len(r.json().get("items", [])) <= 5)
        r = client.get("/inbound/?limit=501")
        step("limit > 500 -> 422", r.status_code == 422)
        r = client.get("/inbound/?skip=-1")
        step("skip < 0 -> 422", r.status_code == 422)

        print()
        print("=== B. CREATE: HAPPY PATH ===")
        payload = {
            "supplier_id": supplier_id,
            "order_date": "2026-01-15",
            "ordering_cost": 50000,
            "status": "PENDING",
            "details": [
                {"product_id": prod_a_id, "quantity_ordered": 20, "unit_cost": 50000},
                {"product_id": prod_b_id, "quantity_ordered": 30, "unit_cost": 75000},
            ],
        }
        r = client.post("/inbound/", json=payload)
        step("POST PO valid -> 201", r.status_code == 201,
             f"status={r.status_code}, body={r.text[:200]}")
        new_id = r.json()["id"] if r.status_code == 201 else None
        if new_id:
            created_ids.append(new_id)
            d = r.json()
            step("Status default PENDING", d["status"] == "PENDING")
            step("Has 2 details", len(d["details"]) == 2)
            step("unit_cost preserved",
                 any(float(dd["unit_cost"]) == 50000 for dd in d["details"]))

        # PO tanpa unit_cost → fallback ke product.cost_price
        payload2 = {
            "supplier_id": supplier_id,
            "order_date": "2026-01-16",
            "ordering_cost": 30000,
            "status": "PENDING",
            "details": [{"product_id": prod_a_id, "quantity_ordered": 10}],
        }
        r = client.post("/inbound/", json=payload2)
        step("POST PO tanpa unit_cost -> 201 (fallback)",
             r.status_code == 201, f"status={r.status_code}")
        if r.status_code == 201:
            fallback_id = r.json()["id"]
            created_ids.append(fallback_id)
            d = r.json()
            # Fallback nilainya tergantung product.cost_price; bisa None jika produk
            # baru tanpa cost_price. Yang penting tidak crash.
            step("Fallback tidak crash (boleh None)",
                 d["details"][0].get("unit_cost") is None or
                 float(d["details"][0]["unit_cost"]) >= 0,
                 f"unit_cost={d['details'][0].get('unit_cost')}")

        print()
        print("=== C. CREATE: EDGE CASES ===")
        # Negative quantity
        r = client.post("/inbound/", json={
            "supplier_id": supplier_id,
            "order_date": "2026-01-15",
            "ordering_cost": 10000,
            "details": [{"product_id": prod_a_id, "quantity_ordered": -5}],
        })
        step("Negative quantity -> 422", r.status_code == 422,
             f"status={r.status_code}")

        # Zero quantity
        r = client.post("/inbound/", json={
            "supplier_id": supplier_id,
            "order_date": "2026-01-15",
            "ordering_cost": 10000,
            "details": [{"product_id": prod_a_id, "quantity_ordered": 0}],
        })
        step("Zero quantity -> 422", r.status_code == 422,
             f"status={r.status_code}")

        # Zero ordering_cost
        r = client.post("/inbound/", json={
            "supplier_id": supplier_id,
            "order_date": "2026-01-15",
            "ordering_cost": 0,
            "details": [{"product_id": prod_a_id, "quantity_ordered": 5}],
        })
        step("Zero ordering_cost -> 422", r.status_code == 422,
             f"status={r.status_code}")

        # Negative unit_cost
        r = client.post("/inbound/", json={
            "supplier_id": supplier_id,
            "order_date": "2026-01-15",
            "ordering_cost": 10000,
            "details": [{"product_id": prod_a_id, "quantity_ordered": 5, "unit_cost": -100}],
        })
        step("Negative unit_cost -> 422", r.status_code == 422,
             f"status={r.status_code}")

        # Empty details
        r = client.post("/inbound/", json={
            "supplier_id": supplier_id,
            "order_date": "2026-01-15",
            "ordering_cost": 10000,
            "details": [],
        })
        step("Empty details -> 201 atau 422",
             r.status_code in (201, 422),
             f"status={r.status_code} (PO tanpa detail diperbolehkan secara teknis)",
             sev="WARN" if r.status_code == 201 else "FAIL")
        if r.status_code == 201:
            created_ids.append(r.json()["id"])

        # Invalid supplier_id (FK violation)
        r = client.post("/inbound/", json={
            "supplier_id": "non-existent-supplier-id-xxx",
            "order_date": "2026-01-15",
            "ordering_cost": 10000,
            "details": [{"product_id": prod_a_id, "quantity_ordered": 5}],
        })
        # FK violation di SQLAlchemy → IntegrityError → biasanya 500
        # Idealnya validasi dulu → 404. Kalau 500, ini bug yang perlu dicatat.
        step("Invalid supplier_id ditangani",
             r.status_code in (400, 404, 422),
             f"status={r.status_code} (500 = unhandled IntegrityError - bug!)",
             sev="FAIL" if r.status_code == 500 else "WARN")

        # Invalid product_id
        r = client.post("/inbound/", json={
            "supplier_id": supplier_id,
            "order_date": "2026-01-15",
            "ordering_cost": 10000,
            "details": [{"product_id": "non-existent-product-id-xxx", "quantity_ordered": 5}],
        })
        step("Invalid product_id ditangani",
             r.status_code in (400, 404, 422),
             f"status={r.status_code} (500 = unhandled IntegrityError - bug!)",
             sev="FAIL" if r.status_code == 500 else "WARN")

        # Missing required field
        r = client.post("/inbound/", json={"order_date": "2026-01-15"})
        step("Missing required fields -> 422", r.status_code == 422)

        # Invalid date format
        r = client.post("/inbound/", json={
            "supplier_id": supplier_id,
            "order_date": "INVALID-DATE",
            "ordering_cost": 10000,
            "details": [{"product_id": prod_a_id, "quantity_ordered": 5}],
        })
        step("Invalid date format -> 422", r.status_code == 422)

        # Very large quantity
        r = client.post("/inbound/", json={
            "supplier_id": supplier_id,
            "order_date": "2026-01-15",
            "ordering_cost": 100000,
            "details": [{"product_id": prod_a_id, "quantity_ordered": 999999999}],
        })
        step("Very large quantity (999M) accepted",
             r.status_code == 201, f"status={r.status_code}")
        if r.status_code == 201:
            created_ids.append(r.json()["id"])

        print()
        print("=== D. GET BY ID ===")
        if new_id:
            r = client.get(f"/inbound/{new_id}")
            step("GET /inbound/{id} -> 200", r.status_code == 200)
            d = r.json() if r.status_code == 200 else {}
            step("Get returns full details",
                 d.get("id") == new_id and len(d.get("details", [])) == 2)

        r = client.get("/inbound/non-existent-id-xyz")
        step("GET non-existent -> 404", r.status_code == 404)

        print()
        print("=== E. EDIT (PUT) — only PENDING ===")
        if new_id:
            edit_payload = {
                "supplier_id": supplier_id,
                "order_date": "2026-02-01",
                "ordering_cost": 75000,
                "details": [
                    {"product_id": prod_a_id, "quantity_ordered": 99, "unit_cost": 55000}
                ],
                "status": "PENDING",  # accepted but ignored by handler
            }
            r = client.put(f"/inbound/{new_id}", json=edit_payload)
            step("PUT edit PENDING PO -> 200", r.status_code == 200,
                 f"status={r.status_code}, body={r.text[:200]}")
            if r.status_code == 200:
                d = r.json()
                step("Details replaced (1 detail)", len(d["details"]) == 1)
                step("Quantity updated to 99", d["details"][0]["quantity_ordered"] == 99)
                step("Ordering cost updated", float(d["ordering_cost"]) == 75000)

        r = client.put("/inbound/non-existent-id-xyz", json={
            "supplier_id": supplier_id,
            "order_date": "2026-01-15",
            "ordering_cost": 10000,
            "details": [{"product_id": prod_a_id, "quantity_ordered": 5}],
        })
        step("PUT non-existent -> 404", r.status_code == 404)

        print()
        print("=== F. PATCH: PENDING -> ARRIVED workflow ===")
        # Buat fresh PO baru untuk workflow test
        wf_payload = {
            "supplier_id": supplier_id,
            "order_date": "2026-02-10",
            "ordering_cost": 25000,
            "details": [
                {"product_id": prod_a_id, "quantity_ordered": 7, "unit_cost": 50000}
            ],
        }
        r = client.post("/inbound/", json=wf_payload)
        wf_id = r.json()["id"] if r.status_code == 201 else None
        if wf_id:
            created_ids.append(wf_id)

            # Stok sebelum ARRIVED
            r_prod = client.get(f"/products/{prod_a_id}")
            stock_before = r_prod.json()["current_stock"]

            # PATCH status -> ARRIVED
            r = client.patch(f"/inbound/{wf_id}", json={
                "status": "ARRIVED",
                "arrival_date": "2026-02-12",
            })
            step("PATCH ARRIVED -> 200", r.status_code == 200,
                 f"status={r.status_code}")

            # Stok sesudah ARRIVED
            r_prod = client.get(f"/products/{prod_a_id}")
            stock_after = r_prod.json()["current_stock"]
            step(f"Stock incremented by 7", stock_after == stock_before + 7,
                 f"before={stock_before}, after={stock_after}")

            # Cek stock_movement record created
            r_mov = client.get(f"/stock-movements/?product_id={prod_a_id}&limit=5")
            if r_mov.status_code == 200:
                movs = r_mov.json().get("items", [])
                purchase_mov = next((m for m in movs if m.get("reference_id") == wf_id), None)
                step("Stock movement record dibuat",
                     purchase_mov is not None,
                     f"movement_type={purchase_mov.get('movement_type') if purchase_mov else None}")

            # Double PATCH ARRIVED — idempotency check
            r = client.patch(f"/inbound/{wf_id}", json={"status": "ARRIVED"})
            step("Double PATCH ARRIVED tidak crash", r.status_code == 200,
                 f"status={r.status_code}")
            r_prod = client.get(f"/products/{prod_a_id}")
            stock_after_double = r_prod.json()["current_stock"]
            step("Stock TIDAK double-increment (idempotent)",
                 stock_after_double == stock_after,
                 f"after_double={stock_after_double}, expected={stock_after}")

            # Edit ARRIVED PO -> 400
            r = client.put(f"/inbound/{wf_id}", json={
                "supplier_id": supplier_id,
                "order_date": "2026-02-10",
                "ordering_cost": 99999,
                "details": [{"product_id": prod_a_id, "quantity_ordered": 5}],
            })
            step("PUT edit ARRIVED PO -> 400", r.status_code == 400,
                 f"status={r.status_code}")

            # Delete ARRIVED -> 400
            r = client.delete(f"/inbound/{wf_id}")
            step("DELETE ARRIVED PO -> 400", r.status_code == 400,
                 f"status={r.status_code}")

        print()
        print("=== G. PATCH: invalid status string ===")
        if new_id:
            r = client.patch(f"/inbound/{new_id}", json={"status": "INVALID_STATUS"})
            # Bisa 200 (accepted as raw string) atau 422 (validated)
            # Idealnya 422 atau 400. Kalau 200 dan status berubah jadi "INVALID_STATUS",
            # itu bug.
            step("Invalid status string ditangani",
                 r.status_code in (200, 400, 422),
                 f"status={r.status_code}",
                 sev="WARN" if r.status_code == 200 else "FAIL")
            if r.status_code == 200:
                r2 = client.get(f"/inbound/{new_id}")
                step("Status tidak corrupt (rollback ke valid)",
                     r2.json()["status"] in ("PENDING", "ARRIVED", "CANCELLED"),
                     f"actual_status={r2.json()['status']}",
                     sev="WARN")

        print()
        print("=== H. DELETE: PENDING ===")
        # Buat PO khusus untuk delete test
        r = client.post("/inbound/", json={
            "supplier_id": supplier_id,
            "order_date": "2026-03-01",
            "ordering_cost": 10000,
            "details": [{"product_id": prod_a_id, "quantity_ordered": 3, "unit_cost": 50000}],
        })
        if r.status_code == 201:
            del_id = r.json()["id"]
            r = client.delete(f"/inbound/{del_id}")
            step("DELETE PENDING -> 204", r.status_code == 204,
                 f"status={r.status_code}")
            r = client.get(f"/inbound/{del_id}")
            step("After delete -> 404", r.status_code == 404)

        r = client.delete("/inbound/non-existent-id-xyz")
        step("DELETE non-existent -> 404", r.status_code == 404)

        print()
        print("=== I. INTEGRITY: stock = sum movements ===")
        # Bandingkan product.current_stock dengan delta movements
        r_prod = client.get(f"/products/{prod_a_id}")
        prod_stock = r_prod.json()["current_stock"]
        # All movements for prod_a
        r_mov = client.get(f"/stock-movements/?product_id={prod_a_id}&limit=1000")
        if r_mov.status_code == 200:
            movs = r_mov.json().get("items", [])
            # current_stock harus konsisten dengan stock_after dari movement terakhir
            if movs:
                latest = sorted(movs, key=lambda m: m.get("created_at", ""))[-1]
                step("current_stock = stock_after movement terakhir",
                     latest.get("stock_after") == prod_stock,
                     f"stock={prod_stock}, latest_after={latest.get('stock_after')}")

        print()
        print("=== J. CLEANUP ===")
        # Hapus PO yang masih PENDING
        cleanup_count = 0
        for pid in created_ids:
            r = client.delete(f"/inbound/{pid}")
            if r.status_code == 204:
                cleanup_count += 1
        print(f"  Cleaned up {cleanup_count}/{len(created_ids)} test POs")
        # Note: wf_id (ARRIVED) tak bisa di-delete via API by design,
        # tapi mengotori data — sebut sebagai warning
        leftover = len(created_ids) - cleanup_count
        if leftover > 0:
            print(f"  ! {leftover} PO ARRIVED tidak bisa di-delete via API (by design)")
            print(f"  ! Note: stok prod_a sudah ditambah {7} unit oleh wf_id ARRIVED")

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
