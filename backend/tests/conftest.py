"""
Pytest Fixtures untuk DSS Inventory Test Suite
────────────────────────────────────────────────
Tests dijalankan terhadap database yang sudah ter-seed.

Asumsi data awal:
  - 5 suppliers (CN-01/02/03 Agent, IN-01/02)
  - 19 categories
  - 317 products
  - 51 customers (1 UMU-000 + 50 LGN-001..050)
  - ~119k sales transactions (5 tahun)
  - 60 inbound orders
  - ~119k stock movements

Mutating tests (CREATE/UPDATE/DELETE) di-mark dengan @pytest.mark.mutating
dan akan rollback/cleanup setelah selesai supaya tidak merusak seed data.
"""

import os
import pytest
from fastapi.testclient import TestClient

# Pastikan DEV_AUTO_CREATE off agar tidak ada side-effect saat startup
os.environ["DEV_AUTO_CREATE"] = "0"

from app.main import app
from app.database import SessionLocal


@pytest.fixture(scope="session")
def client():
    """Single TestClient instance untuk seluruh session — reuse lifespan."""
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def db_session():
    """Direct DB session (untuk inspeksi/asersi di luar API)."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ── Helper: ID dari entitas yang dipakai berulang kali ──────────────────────

@pytest.fixture(scope="session")
def sample_product_id(client):
    """ID produk pertama untuk dipakai di tests yang butuh existing product."""
    r = client.get("/products/?limit=1")
    assert r.status_code == 200
    items = r.json().get("items") if isinstance(r.json(), dict) else r.json()
    return items[0]["id"]


@pytest.fixture(scope="session")
def sample_customer_id(client):
    """ID langganan pertama (LGN-001)."""
    r = client.get("/customers/?search=LGN-001")
    assert r.status_code == 200
    return r.json()[0]["id"]


@pytest.fixture(scope="session")
def umu_customer_id(client):
    """ID UMU-000 (walk-in placeholder)."""
    r = client.get("/customers/?search=UMU-000")
    assert r.status_code == 200
    return r.json()[0]["id"]


@pytest.fixture(scope="session")
def sample_supplier_id(client):
    """ID supplier pertama (Supplier CN-01)."""
    r = client.get("/suppliers/")
    assert r.status_code == 200
    return r.json()[0]["id"]


@pytest.fixture(scope="session")
def sample_category_id(client):
    """ID category pertama."""
    r = client.get("/categories/")
    assert r.status_code == 200
    return r.json()[0]["id"]
