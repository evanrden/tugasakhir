"""Test endpoint /suppliers."""


def test_list_suppliers_returns_5(client):
    r = client.get("/suppliers/")
    assert r.status_code == 200
    suppliers = r.json()
    assert len(suppliers) == 5
    codes = sorted(s["name"] for s in suppliers)
    assert "Supplier CN-01 (Manufacturer)" in codes
    assert "Supplier CN-03 (Agent)" in codes


def test_get_supplier_by_id(client, sample_supplier_id):
    r = client.get(f"/suppliers/{sample_supplier_id}")
    assert r.status_code == 200
    s = r.json()
    assert s["id"] == sample_supplier_id
    assert "lead_time_avg" in s


def test_get_supplier_nonexistent_returns_404(client):
    r = client.get("/suppliers/00000000-0000-0000-0000-000000000000")
    assert r.status_code == 404


def test_create_and_delete_supplier(client):
    payload = {
        "name": "Test Supplier Pytest",
        "origin_country": "Test Country",
        "lead_time_avg": 30,
    }
    r = client.post("/suppliers/", json=payload)
    assert r.status_code == 201, r.text
    new_id = r.json()["id"]

    r = client.get(f"/suppliers/{new_id}")
    assert r.status_code == 200

    r = client.delete(f"/suppliers/{new_id}")
    assert r.status_code == 204
