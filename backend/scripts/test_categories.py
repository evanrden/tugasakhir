"""Comprehensive Categories testing — CRUD, edge cases, integrity, race conditions."""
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
        print("=== A. LIST + READ ===")
        r = client.get("/categories/")
        step("GET /categories/", r.status_code == 200, f"status={r.status_code}")
        cats = r.json() if r.status_code == 200 else []
        step("Baseline >= 19 kategori", len(cats) >= 19, f"{len(cats)} kategori")

        # Check structure
        if cats:
            c = cats[0]
            step("Category has id + name + description fields",
                 all(k in c for k in ["id", "name", "description"]))
            step("Category id non-empty string",
                 isinstance(c["id"], str) and len(c["id"]) > 0)

        # Unique names
        names = [c["name"] for c in cats]
        step("Semua nama unik", len(names) == len(set(names)),
             f"dup: {[n for n in set(names) if names.count(n) > 1]}")

        print()
        print("=== B. CREATE: HAPPY PATH ===")
        r = client.post("/categories/", json={
            "name": "PYTEST_TempCat_001",
            "description": "Created by test_categories.py",
        })
        step("POST kategori baru -> 201", r.status_code == 201,
             f"status={r.status_code}, body={r.text[:200]}")
        new_id = r.json()["id"] if r.status_code == 201 else None

        if new_id:
            r2 = client.get("/categories/")
            cats2 = r2.json()
            step("Total kategori bertambah", len(cats2) == len(cats) + 1,
                 f"before={len(cats)}, after={len(cats2)}")

        print()
        print("=== C. CREATE: EDGE CASES ===")
        # Duplicate name
        r = client.post("/categories/", json={
            "name": "PYTEST_TempCat_001",
            "description": "duplicate",
        })
        step("Duplicate name -> 409", r.status_code == 409,
             f"status={r.status_code}")

        # Empty name (sekarang harus tolak via min_length=1)
        r = client.post("/categories/", json={"name": "", "description": "x"})
        step("Empty name -> 422", r.status_code == 422,
             f"status={r.status_code}")
        if r.status_code == 201:
            client.delete(f"/categories/{r.json()['id']}")

        # Missing name
        r = client.post("/categories/", json={"description": "no name"})
        step("Missing name -> 422", r.status_code == 422,
             f"status={r.status_code}")

        # Null name
        r = client.post("/categories/", json={"name": None})
        step("Null name -> 422", r.status_code == 422,
             f"status={r.status_code}")

        # Extra unknown field
        r = client.post("/categories/", json={
            "name": "PYTEST_ExtraField",
            "description": "x",
            "extra_field": "hacker",
        })
        # Pydantic default: ignores extra; either 201 or 422 acceptable
        step("Extra field handling", r.status_code in (201, 422),
             f"status={r.status_code}")
        if r.status_code == 201:
            client.delete(f"/categories/{r.json()['id']}")

        # Very long name
        long_name = "A" * 500
        r = client.post("/categories/", json={"name": long_name})
        step("Very long name (500 chars) -> 422 or 201",
             r.status_code in (422, 201),
             f"status={r.status_code}",
             sev="WARN" if r.status_code == 201 else "FAIL")
        if r.status_code == 201:
            client.delete(f"/categories/{r.json()['id']}")

        # SQL injection attempt
        r = client.post("/categories/", json={
            "name": "PYTEST'; DROP TABLE categories; --",
            "description": "sqli test",
        })
        step("SQL injection in name handled safely",
             r.status_code in (201, 409),
             f"status={r.status_code}")
        if r.status_code == 201:
            sqli_id = r.json()["id"]
            r_check = client.get("/categories/")
            cats_check = r_check.json()
            step("SQLi tidak drop table",
                 len(cats_check) >= len(cats) + 1)
            client.delete(f"/categories/{sqli_id}")

        # XSS in name (stored XSS)
        r = client.post("/categories/", json={
            "name": "<script>alert(1)</script>",
            "description": "xss",
        })
        step("XSS payload accepted as raw string",
             r.status_code == 201,
             f"status={r.status_code} (frontend must escape)")
        if r.status_code == 201:
            xss_id = r.json()["id"]
            r_back = client.get("/categories/")
            stored = next((c for c in r_back.json() if c["id"] == xss_id), None)
            step("XSS stored as literal (not interpreted by DB)",
                 stored and stored["name"] == "<script>alert(1)</script>")
            client.delete(f"/categories/{xss_id}")

        # Unicode + emoji
        r = client.post("/categories/", json={
            "name": "Pisau Dapur 🔪 中文",
            "description": "Unicode test",
        })
        step("Unicode + emoji accepted", r.status_code == 201,
             f"status={r.status_code}")
        if r.status_code == 201:
            client.delete(f"/categories/{r.json()['id']}")

        print()
        print("=== D. UPDATE (PATCH) ===")
        if new_id:
            # Update name only
            r = client.patch(f"/categories/{new_id}", json={
                "name": "PYTEST_TempCat_001_Updated",
            })
            step("PATCH name only -> 200", r.status_code == 200,
                 f"status={r.status_code}")
            step("Name updated", r.json().get("name") == "PYTEST_TempCat_001_Updated")

            # Update description only
            r = client.patch(f"/categories/{new_id}", json={
                "description": "Updated desc only",
            })
            step("PATCH description only -> 200", r.status_code == 200)
            step("Description updated", r.json().get("description") == "Updated desc only")
            step("Name preserved (not blanked)",
                 r.json().get("name") == "PYTEST_TempCat_001_Updated")

            # Empty body PATCH (no changes)
            r = client.patch(f"/categories/{new_id}", json={})
            step("Empty PATCH body -> 200 (no-op)", r.status_code == 200,
                 f"status={r.status_code}")

            # PATCH non-existent
            r = client.patch("/categories/nonexistent-id-xyz", json={"name": "X"})
            step("PATCH non-existent -> 404", r.status_code == 404,
                 f"status={r.status_code}")

            # PATCH to duplicate existing name
            if cats:
                existing_name = cats[0]["name"]
                r = client.patch(f"/categories/{new_id}", json={"name": existing_name})
                step("PATCH to existing name -> 409", r.status_code == 409,
                     f"status={r.status_code}")

            # PATCH to same name (no change)
            r = client.patch(f"/categories/{new_id}", json={
                "name": "PYTEST_TempCat_001_Updated"
            })
            step("PATCH to same name (no change) -> 200", r.status_code == 200,
                 f"status={r.status_code}")

        print()
        print("=== E. CATEGORY STATS ===")
        if cats:
            sample = cats[0]
            r = client.get(f"/categories/{sample['id']}/stats")
            step("GET /categories/{id}/stats -> 200", r.status_code == 200,
                 f"status={r.status_code}")
            d = r.json() if r.status_code == 200 else {}
            step("Stats has all expected keys",
                 all(k in d for k in ["category_id", "category_name",
                                      "total_products", "total_stock_value",
                                      "abc_distribution"]))
            step("ABC distribution has A/B/C/Unclassified",
                 d.get("abc_distribution") and
                 all(k in d["abc_distribution"] for k in ["A", "B", "C", "Unclassified"]))
            sum_abc = sum(d["abc_distribution"].values()) if d.get("abc_distribution") else 0
            step("Sum ABC == total_products", sum_abc == d.get("total_products", -1),
                 f"sum_abc={sum_abc}, total={d.get('total_products')}")
            step("total_stock_value >= 0", d.get("total_stock_value", -1) >= 0,
                 f"value={d.get('total_stock_value')}")

        # Stats for empty category (new_id)
        if new_id:
            r = client.get(f"/categories/{new_id}/stats")
            step("Stats for empty kategori -> 200", r.status_code == 200)
            d = r.json() if r.status_code == 200 else {}
            step("Empty kategori has 0 products + 0 value",
                 d.get("total_products") == 0 and d.get("total_stock_value") == 0)

        # Stats for non-existent
        r = client.get("/categories/nonexistent-xyz/stats")
        step("Stats non-existent -> 404", r.status_code == 404,
             f"status={r.status_code}")

        print()
        print("=== F. DELETE ===")
        # Delete non-existent
        r = client.delete("/categories/nonexistent-id-xyz")
        step("DELETE non-existent -> 404", r.status_code == 404,
             f"status={r.status_code}")

        # Delete kategori dengan produk (cari kategori yg punya produk)
        cat_with_products = None
        for c in cats:
            stats_r = client.get(f"/categories/{c['id']}/stats")
            if stats_r.status_code == 200 and stats_r.json().get("total_products", 0) > 0:
                cat_with_products = c
                break
        if cat_with_products:
            r = client.delete(f"/categories/{cat_with_products['id']}")
            step("DELETE kategori dengan produk -> 409", r.status_code == 409,
                 f"status={r.status_code}")

        # Delete kategori kosong (new_id)
        if new_id:
            r = client.delete(f"/categories/{new_id}")
            step("DELETE kategori kosong -> 204", r.status_code == 204,
                 f"status={r.status_code}")
            r_verify = client.get("/categories/")
            cats_after = r_verify.json()
            step("Total kategori kembali ke baseline",
                 len(cats_after) == len(cats),
                 f"baseline={len(cats)}, after_delete={len(cats_after)}")

        print()
        print("=== G. CONCURRENT CREATE (race condition) ===")
        # Race: dua request dengan nama sama berurutan
        r1 = client.post("/categories/", json={"name": "PYTEST_Race001"})
        r2 = client.post("/categories/", json={"name": "PYTEST_Race001"})
        step("Race: pertama berhasil, kedua tolak",
             r1.status_code == 201 and r2.status_code == 409,
             f"r1={r1.status_code}, r2={r2.status_code}")
        if r1.status_code == 201:
            client.delete(f"/categories/{r1.json()['id']}")

        print()
        print("=== H. INTEGRITY: produk per kategori ===")
        # Setiap product harus punya category_id yg ada
        prod_r = client.get("/products/?limit=1000")
        prods: list = []
        if prod_r.status_code == 200:
            prods = prod_r.json()
            cat_ids = {c["id"] for c in cats}
            orphan = [p for p in prods if p.get("category_id") not in cat_ids]
            step("Tidak ada produk dengan category_id orphan",
                 len(orphan) == 0,
                 f"orphan count={len(orphan)}")

            # Tiap kategori muncul minimal sekali di stats sum
            total_stats_products = 0
            for c in cats:
                r = client.get(f"/categories/{c['id']}/stats")
                if r.status_code == 200:
                    total_stats_products += r.json().get("total_products", 0)
            step("Sum produk per kategori == total produk",
                 total_stats_products == len(prods),
                 f"sum_stats={total_stats_products}, total_products={len(prods)}")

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
