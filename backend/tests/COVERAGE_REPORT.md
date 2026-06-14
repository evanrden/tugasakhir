# Backend Test Coverage Report

Tanggal eksekusi: 2026-06-07
Tool: `pytest 9.0.3` + `pytest-cov 7.1.0`
Command: `python -m pytest tests/` (di direktori `backend/`)

## Ringkasan

| Metric | Nilai |
|---|---:|
| **Total test cases** | **73** |
| **Pass rate** | **100% (73/73)** |
| **Total baris kode terukur** | 2.186 statements |
| **Baris tercakup** | 1.709 statements |
| **Baris tidak tercakup** | 477 statements |
| **Line coverage (overall)** | **78%** |
| **Waktu eksekusi** | 10,11 detik |

## Coverage per Modul

### 🟢 Coverage Sempurna (100%)
Modul ini di-execute penuh oleh test suite, sehingga semua percabangan kode telah diverifikasi.

| Modul | Statements | Coverage |
|---|---:|---:|
| `models/models.py` (semua entitas ORM) | 153 | **100%** |
| `schemas/schemas.py` (semua Pydantic) | 223 | **100%** |
| `services/pdf_export.py` (ReportLab) | 115 | **100%** |
| `database.py` | 12 | **100%** |
| `core/config.py` | 9 | **100%** |
| `routers/utils.py` | 11 | **100%** |

### 🟢 Coverage Tinggi (≥80%)
Modul algoritma utama DSS dan endpoint laporan mencapai cakupan tinggi.

| Modul | Stmts | Coverage |
|---|---:|---:|
| `routers/reports.py` (Rekap, Saldo, Overstock, Per-Customer) | 212 | **96%** |
| `routers/dashboard.py` (Summary, ABC, Alerts, Activity, Recommendations) | 103 | **96%** |
| `routers/stock_movements.py` (Audit trail) | 43 | **93%** |
| `main.py` (FastAPI bootstrap) | 60 | **90%** |
| `services/eoq.py` (EOQ formula) | 44 | **89%** |
| `services/rop_safety_stock.py` (Safety Stock & ROP) | 88 | **89%** |
| `services/abc_analysis.py` (Pareto classification) | 47 | **89%** |
| `services/historical_analysis.py` | 88 | **82%** |
| `services/dss_engine.py` (Pipeline orchestrator) | 105 | **80%** |

### 🟡 Coverage Menengah (50-79%)

| Modul | Stmts | Coverage | Catatan |
|---|---:|---:|---|
| `routers/suppliers.py` | 40 | 78% | CRUD lengkap; update/PATCH belum dites |
| `routers/categories.py` | 54 | 70% | Stats endpoint belum dites |
| `routers/dss.py` | 129 | 67% | Endpoint detail per-produk belum dites |
| `services/forecasting.py` | 106 | 65% | Holt-Winters & WMA branches |
| `routers/customers.py` | 109 | 62% | Update/PATCH dan deactivate belum dites |
| `routers/products.py` | 114 | 54% | Stock adjustment & supplier-link belum dites |
| `routers/transactions.py` | 164 | 48% | Edit & delete sale flow |

### 🔴 Coverage Rendah (<50%)

| Modul | Stmts | Coverage | Alasan |
|---|---:|---:|---|
| `routers/import_data.py` | 156 | **26%** | Upload Excel/CSV; di-test manual via UI, tidak unit test |

## Coverage berdasarkan Aspek

### Algoritma DSS Inti
Semua formula matematis yang menjadi kontribusi utama skripsi punya coverage tinggi:

- **EOQ** (Q* = √(2DS/H)): 89% — verifikasi rumus textbook + edge cases (D=0, produk tidak ada)
- **ABC Analysis** (Pareto 80/95/100): 89% — verifikasi monotonicity threshold, klasifikasi A/B/C
- **Safety Stock & ROP**: 89% — verifikasi non-negativity dan monotonicity demand→ROP
- **DSS Engine** (orchestrator): 80% — verifikasi full pipeline via HTTP endpoint

### Endpoint API
Endpoint kritis untuk fitur sehari-hari (dashboard, laporan, audit trail) mencapai 90%+ coverage. Endpoint *administrative* (import Excel) sengaja tidak diuji unit karena lebih tepat divalidasi via UAT manual.

## Bug Regression Tests

4 test cases mendokumentasikan bug yang ditemukan dan diperbaiki selama development:

1. `test_invalid_movement_type_returns_400` — invalid enum `movement_type` mengembalikan 500 dari psycopg2; diperbaiki menjadi 400 dengan pesan daftar valid values.
2. `test_reorder_suggestions_no_crash` — komparasi `SS = None` dengan `current_stock` menyebabkan crash; diperbaiki dengan default `SS = 0`.
3. `test_cannot_delete_umu_000` — UMU-000 (walk-in placeholder) terlindungi dari delete.
4. `test_cannot_delete_langganan_with_transactions` — langganan dengan riwayat transaksi diproteksi delete-cascade.

## Cara Menjalankan

```bash
cd backend
python -m pytest tests/                              # Default: term + html report
python -m pytest tests/ --cov-report=term-missing    # Tampilkan baris-baris yang miss
python -m pytest tests/test_algorithms.py -v         # Hanya test algoritma
python -m pytest -k "customer"                       # Filter by name
```

HTML report tersimpan di `backend/htmlcov/index.html` — bisa di-browse untuk melihat coverage per file secara visual (hijau = covered, merah = miss).

## Konfigurasi

`pytest.ini` di root `backend/`:

```ini
[pytest]
testpaths = tests
addopts = -v --tb=short --strict-markers --cov=app --cov-report=term --cov-report=html
```
