"""Test endpoint /products (CRUD + filter)."""


def test_list_products(client):
    """/products/ mengembalikan list (bukan Page). Default tanpa limit
    mengembalikan seluruh 317 produk."""
    r = client.get("/products/")
    assert r.status_code == 200
    items = r.json()
    assert isinstance(items, list)
    assert len(items) >= 317


def test_filter_products_by_abc(client):
    """Filter ABC harus return hanya produk dengan kelas tersebut."""
    r = client.get("/products/?abc_category=A")
    assert r.status_code == 200
    items = r.json()
    assert len(items) > 0
    for p in items:
        assert p["abc_category"] == "A"


def test_filter_products_by_search(client):
    """Filter via parameter q (search SKU/name)."""
    r = client.get("/products/?q=gelas")
    assert r.status_code == 200
    items = r.json()
    # Beberapa produk pasti match "gelas"
    assert len(items) > 0


def test_get_product_by_id(client, sample_product_id):
    r = client.get(f"/products/{sample_product_id}")
    assert r.status_code == 200
    p = r.json()
    assert p["id"] == sample_product_id
    assert "sku" in p
    assert "name" in p


def test_get_product_nonexistent_returns_404(client):
    r = client.get("/products/00000000-0000-0000-0000-000000000000")
    assert r.status_code == 404


def test_create_and_delete_product(client, sample_category_id):
    """Lifecycle test: create → verify → delete."""
    payload = {
        "sku": "TEST-PYTEST-001",
        "name": "Pytest Test Product",
        "category_id": sample_category_id,
        "unit_price": "10000",
        "holding_cost": "2000",
        "current_stock": 100,
    }
    r = client.post("/products/", json=payload)
    assert r.status_code == 201, r.text
    new_id = r.json()["id"]

    # Verify it exists
    r = client.get(f"/products/{new_id}")
    assert r.status_code == 200
    assert r.json()["sku"] == "TEST-PYTEST-001"

    # Cleanup
    r = client.delete(f"/products/{new_id}")
    assert r.status_code == 204
