"""Test endpoint /customers."""


def test_list_customers_returns_at_least_51(client):
    """Baseline seed = 1 UMU + 50 LGN. Toleran terhadap tambahan customer manual
    setelah seed (mis. testing oleh pemilik)."""
    r = client.get("/customers/")
    assert r.status_code == 200
    customers = r.json()
    assert len(customers) >= 51  # 1 UMU + 50 LGN minimum


def test_filter_langganan_only(client):
    r = client.get("/customers/?type=LANGGANAN")
    assert r.status_code == 200
    customers = r.json()
    assert len(customers) >= 50  # baseline 50, mungkin ada penambahan manual
    for c in customers:
        assert c["type"] == "LANGGANAN"
        assert c["code"].startswith("LGN-")


def test_filter_umum_only(client):
    r = client.get("/customers/?type=UMUM")
    assert r.status_code == 200
    customers = r.json()
    assert len(customers) == 1
    assert customers[0]["code"] == "UMU-000"


def test_search_customer_by_code(client):
    r = client.get("/customers/?search=LGN-007")
    assert r.status_code == 200
    results = r.json()
    assert any(c["code"] == "LGN-007" for c in results)


def test_get_customer_stats(client, sample_customer_id):
    r = client.get(f"/customers/{sample_customer_id}/stats")
    assert r.status_code == 200
    data = r.json()
    assert "customer" in data
    assert "summary" in data
    assert "favorite_products" in data
    assert data["summary"]["total_transactions"] > 0


def test_create_duplicate_code_returns_409(client):
    """Duplicate customer code harus tolak dengan 409 Conflict."""
    r = client.post("/customers/", json={
        "code": "LGN-001",  # already exists
        "name": "Duplicate Test",
        "type": "LANGGANAN",
        "is_active": 1,
    })
    assert r.status_code == 409


def test_cannot_delete_umu_000(client, umu_customer_id):
    """UMU-000 dilindungi tidak boleh dihapus."""
    r = client.delete(f"/customers/{umu_customer_id}")
    assert r.status_code == 400


def test_cannot_delete_langganan_with_transactions(client, sample_customer_id):
    """Langganan dengan transaksi existing tidak boleh dihapus."""
    r = client.delete(f"/customers/{sample_customer_id}")
    assert r.status_code == 400


def test_create_update_delete_customer_lifecycle(client):
    """Create new customer → update → delete."""
    r = client.post("/customers/", json={
        "code": "LGN-PYTEST-999",
        "name": "Pytest Customer",
        "type": "LANGGANAN",
        "is_active": 1,
    })
    assert r.status_code == 201, r.text
    new_id = r.json()["id"]

    r = client.patch(f"/customers/{new_id}", json={"name": "Pytest Updated"})
    assert r.status_code == 200
    assert r.json()["name"] == "Pytest Updated"

    r = client.delete(f"/customers/{new_id}")
    assert r.status_code == 204
