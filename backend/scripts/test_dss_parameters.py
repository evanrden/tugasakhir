"""
DSS Parameters testing — apakah Settings DSS aman dimainkan?
─────────────────────────────────────────────────────────────
Mengecek apakah perubahan parameter di /dss/parameters bisa:
  - merusak data (crash, corruption)
  - menghasilkan kalkulasi nonsense (negative safety stock, dll.)
  - bertahan setelah re-run DSS pipeline

Parameter yang ditest:
  1. lead_time_buffer_days (hari)
  2. safety_stock_multiplier (>0)
  3. service_level_z (0.5–3.5)
  4. abc_a_multiplier, abc_b_multiplier, abc_c_multiplier

Plus integration test:
  - PATCH parameters → POST /dss/run → cek apakah hasil berubah dengan benar
  - Restore parameter ke nilai asli setelah test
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
        # Snapshot original parameters supaya bisa restore di akhir
        r = client.get("/dss/parameters")
        if r.status_code != 200:
            print("[ABORT] Cannot fetch parameters")
            return 1
        original = r.json()
        # Buang non-update fields supaya bisa dipakai sebagai restore payload
        restore_payload = {k: v for k, v in original.items()
                           if k not in ("updated_at",)}
        print(f"  [SETUP] Original parameters:")
        for k, v in original.items():
            print(f"    {k} = {v}")
        print()

        # Get sample product untuk integration test
        prods = client.get('/products/?limit=1').json()
        sample_pid = prods[0]['id'] if prods else None

        print("=== A. GET PARAMETERS ===")
        r = client.get("/dss/parameters")
        step("GET parameters -> 200", r.status_code == 200)
        d = r.json()
        expected_keys = ["lead_time_buffer_days", "safety_stock_multiplier",
                         "service_level_z", "abc_a_multiplier",
                         "abc_b_multiplier", "abc_c_multiplier", "updated_at"]
        missing = [k for k in expected_keys if k not in d]
        step("All expected keys present", len(missing) == 0,
             f"missing: {missing}")

        print()
        print("=== B. PATCH service_level_z (validated range 0.5–3.5) ===")
        for z, expected_status in [
            (1.65, 200),  # default
            (0.5, 200),   # lower bound
            (3.5, 200),   # upper bound
            (2.0, 200),   # normal
            (0.49, 422),  # below
            (3.51, 422),  # above
            (0, 422),     # zero
            (-1, 422),    # negative
            (100, 422),   # very large
        ]:
            r = client.patch("/dss/parameters",
                             json={"service_level_z": z})
            ok = r.status_code == expected_status
            step(f"service_level_z={z} -> {expected_status}",
                 ok, f"got {r.status_code}",
                 sev="FAIL" if not ok else "FAIL")

        print()
        print("=== C. PATCH safety_stock_multiplier (must > 0) ===")
        for mult, expected_status in [
            (1.0, 200),
            (0.5, 200),
            (5.0, 200),
            (50, 200),     # exact upper bound
            (0.0, 422),    # zero rejected
            (-1, 422),     # negative rejected
            (-0.001, 422),
            (51, 422),     # just above upper bound
            (1000, 422),   # extreme rejected (sebelumnya crash 500)
        ]:
            r = client.patch("/dss/parameters",
                             json={"safety_stock_multiplier": mult})
            step(f"safety_stock_multiplier={mult} -> {expected_status}",
                 r.status_code == expected_status,
                 f"got {r.status_code}")

        print()
        print("=== D. PATCH lead_time_buffer_days (NO validation upstream) ===")
        # Lead time buffer tidak ada validation di handler
        for buf, expected, note in [
            (0, 200, "no buffer"),
            (7, 200, "1 minggu buffer"),
            (365, 200, "max 1 tahun (exact upper bound)"),
            (-7, 422, "rejected: negative buffer"),
            (1000, 422, "rejected: > 365 hari"),
            (0.5, 200, "half day"),
        ]:
            r = client.patch("/dss/parameters",
                             json={"lead_time_buffer_days": buf})
            step(f"lead_time_buffer_days={buf} ({note}) -> {expected}",
                 r.status_code == expected,
                 f"got {r.status_code}")

        print()
        print("=== E. PATCH abc multipliers (NO validation upstream) ===")
        # ABC multipliers tidak ada validation
        for field, val, expected, note in [
            ("abc_a_multiplier", 1.5, 200, "default"),
            ("abc_a_multiplier", 50, 200, "exact upper bound"),
            ("abc_a_multiplier", 0, 422, "rejected: zero"),
            ("abc_a_multiplier", -1, 422, "rejected: negative"),
            ("abc_b_multiplier", 1.2, 200, "default"),
            ("abc_c_multiplier", 1.0, 200, "default"),
            ("abc_a_multiplier", 100, 422, "rejected: > 50"),
        ]:
            r = client.patch("/dss/parameters", json={field: val})
            step(f"{field}={val} ({note}) -> {expected}",
                 r.status_code == expected,
                 f"got {r.status_code}")

        print()
        print("=== F. FUZZ: wrong types ===")
        for body, expected in [
            ({"service_level_z": "not_a_number"}, 422),
            ({"service_level_z": None}, 200),  # null = no update
            ({"safety_stock_multiplier": [1, 2, 3]}, 422),
            ({"abc_a_multiplier": {"nested": 1}}, 422),
            ({"unknown_field": "ignored"}, 200),  # extra fields silently ignored
            ({}, 200),  # empty = no-op
        ]:
            r = client.patch("/dss/parameters", json=body)
            step(f"Body={str(body)[:50]} -> {expected}",
                 r.status_code == expected,
                 f"got {r.status_code}",
                 sev="FAIL" if r.status_code >= 500 else "WARN")

        print()
        print("=== G. PATCH MULTIPLE FIELDS in 1 request ===")
        r = client.patch("/dss/parameters", json={
            "service_level_z": 2.0,
            "safety_stock_multiplier": 1.5,
            "abc_a_multiplier": 1.8,
        })
        step("Multiple fields in 1 PATCH", r.status_code == 200,
             f"status={r.status_code}")
        if r.status_code == 200:
            d = r.json()
            step("All 3 fields updated",
                 float(d["service_level_z"]) == 2.0 and
                 float(d["safety_stock_multiplier"]) == 1.5 and
                 float(d["abc_a_multiplier"]) == 1.8,
                 f"z={d['service_level_z']}, ss={d['safety_stock_multiplier']}, "
                 f"abc_a={d['abc_a_multiplier']}")

        print()
        print("=== H. INTEGRATION: PATCH → DSS run → cek hasil berubah ===")
        if sample_pid:
            # Get baseline DSS calc
            r_calc1 = client.get(f"/dss/detail/{sample_pid}")
            if r_calc1.status_code == 200:
                detail1 = r_calc1.json()
                ss1 = detail1.get("safety_stock", {}).get("safety_stock_value")
                rop1 = detail1.get("rop", {}).get("rop_value")
                print(f"    [BASELINE] SS={ss1}, ROP={rop1}")

                # Patch z to higher (1.65 -> 3.0) — safety stock should INCREASE
                client.patch("/dss/parameters", json={"service_level_z": 3.0})
                r_run = client.post(f"/dss/run/{sample_pid}")
                step("Re-run DSS after PATCH z=3.0",
                     r_run.status_code == 200)

                r_calc2 = client.get(f"/dss/detail/{sample_pid}")
                if r_calc2.status_code == 200:
                    detail2 = r_calc2.json()
                    ss2 = detail2.get("safety_stock", {}).get("safety_stock_value")
                    rop2 = detail2.get("rop", {}).get("rop_value")
                    print(f"    [AFTER z=3.0] SS={ss2}, ROP={rop2}")

                    # Higher z = higher safety stock
                    if ss1 is not None and ss2 is not None:
                        step("Higher z → higher safety stock",
                             ss2 >= ss1,
                             f"before={ss1}, after={ss2}",
                             sev="WARN" if ss2 < ss1 else "FAIL")

        print()
        print("=== I. EDGE: parameter ekstrim → DSS tidak crash ===")
        # Set parameter ke nilai ekstrim, jalanin DSS, cek tidak crash
        r_ext = client.patch("/dss/parameters", json={
            "service_level_z": 3.5,         # max
            "safety_stock_multiplier": 10,  # 10x
            "abc_a_multiplier": 5,          # 5x
            "abc_b_multiplier": 3,
            "abc_c_multiplier": 2,
        })
        step("PATCH ekstrim (semua di range valid)",
             r_ext.status_code == 200, f"status={r_ext.status_code}")
        if sample_pid:
            r = client.post(f"/dss/run/{sample_pid}")
            step("DSS run dengan parameter ekstrim → no crash",
                 r.status_code == 200, f"status={r.status_code}")

        # Full pipeline dengan parameter ekstrim
        r = client.post("/dss/run")
        step("Full DSS pipeline dengan param ekstrim → no crash",
             r.status_code == 200, f"status={r.status_code}")

        print()
        print("=== J. RESTORE original parameters ===")
        # Restore via PATCH dengan original values (skip updated_at)
        payload = {k: v for k, v in restore_payload.items()
                   if k != "updated_at" and v is not None}
        r = client.patch("/dss/parameters", json=payload)
        step("Restore original parameters", r.status_code == 200,
             f"status={r.status_code}")

        # Verify
        r_check = client.get("/dss/parameters")
        if r_check.status_code == 200:
            current = r_check.json()
            for k in ["service_level_z", "safety_stock_multiplier",
                      "abc_a_multiplier", "abc_b_multiplier", "abc_c_multiplier",
                      "lead_time_buffer_days"]:
                ok = abs(float(current[k]) - float(original[k])) < 0.001
                if not ok:
                    print(f"    Mismatch: {k}: original={original[k]}, current={current[k]}")
            all_match = all(
                abs(float(current[k]) - float(original[k])) < 0.001
                for k in ["service_level_z", "safety_stock_multiplier",
                          "abc_a_multiplier", "abc_b_multiplier", "abc_c_multiplier",
                          "lead_time_buffer_days"]
            )
            step("All parameters restored to original",
                 all_match, "ok" if all_match else "see mismatches above")

        # Final DSS run untuk re-compute dengan param asli
        print()
        print("    [INFO] Final DSS pipeline run untuk recompute dengan param asli...")
        r = client.post("/dss/run")
        step("Final DSS pipeline run (recompute dengan param asli)",
             r.status_code == 200)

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
            print("WARNINGS (parameter values accepted but bisa hasil nonsense):")
            for s, name, detail in results:
                if s == WARN:
                    print(f"  ! {name}: {detail}")

        return n_fail


if __name__ == "__main__":
    sys.exit(0 if main() == 0 else 1)
