"""Test endpoint /stock-movements."""


def test_list_paginated(client):
    r = client.get("/stock-movements/?limit=10")
    assert r.status_code == 200
    data = r.json()
    assert data["total"] > 100_000  # ~119k movements
    assert len(data["items"]) <= 10


def test_filter_by_sale_type(client):
    r = client.get("/stock-movements/?movement_type=SALE&limit=5")
    assert r.status_code == 200
    items = r.json()["items"]
    for m in items:
        assert m["movement_type"] == "SALE"


def test_filter_by_purchase_type(client):
    r = client.get("/stock-movements/?movement_type=PURCHASE&limit=5")
    assert r.status_code == 200
    items = r.json()["items"]
    for m in items:
        assert m["movement_type"] == "PURCHASE"


def test_invalid_movement_type_returns_400(client):
    """Bug yang sudah diperbaiki: invalid enum harus 400, bukan 500."""
    r = client.get("/stock-movements/?movement_type=INVALID")
    assert r.status_code == 400
    detail = r.json().get("detail", "")
    assert "SALE" in detail and "PURCHASE" in detail  # daftar valid values


def test_lowercase_movement_type_normalized(client):
    """Lowercase harus auto-uppercased."""
    r = client.get("/stock-movements/?movement_type=sale&limit=3")
    assert r.status_code == 200
    for m in r.json()["items"]:
        assert m["movement_type"] == "SALE"


def test_filter_by_date_range(client):
    r = client.get("/stock-movements/?date_from=2025-06-01T00:00:00&date_to=2025-06-30T23:59:59&limit=5")
    assert r.status_code == 200
    for m in r.json()["items"]:
        assert m["created_at"].startswith("2025-06")


def test_summary_endpoint(client):
    r = client.get("/stock-movements/summary")
    assert r.status_code == 200
    data = r.json()
    assert "total" in data
    assert "by_type" in data
    assert "SALE" in data["by_type"]
    assert "PURCHASE" in data["by_type"]
    assert data["by_type"]["SALE"] > 0
