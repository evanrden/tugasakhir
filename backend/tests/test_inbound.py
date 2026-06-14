"""Test endpoint /inbound (purchase orders)."""


def test_list_inbound_paginated(client):
    r = client.get("/inbound/?limit=10")
    assert r.status_code == 200
    data = r.json()
    assert "items" in data
    assert data["total"] >= 60  # ~60 PO ter-seed
    assert len(data["items"]) <= 10


def test_get_inbound_nonexistent_returns_404(client):
    r = client.get("/inbound/00000000-0000-0000-0000-000000000000")
    assert r.status_code == 404


def test_get_inbound_detail_has_supplier_and_lines(client):
    """Setiap PO punya supplier_id dan minimal 1 line item."""
    r = client.get("/inbound/?limit=1")
    assert r.status_code == 200
    po = r.json()["items"][0]
    assert "supplier_id" in po
    assert "details" in po
    assert len(po["details"]) > 0
