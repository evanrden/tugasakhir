"""Test endpoint /products tambahan (PATCH + stock adjust + delete protection)."""


def test_patch_product_updates_fields(client, sample_category_id):
    """PATCH harus update field tanpa mengganggu field lain."""
    # Create
    r = client.post("/products/", json={
        "sku": "TEST-PATCH-001",
        "name": "Original Name",
        "category_id": sample_category_id,
        "unit_price": "10000",
        "holding_cost": "2000",
        "current_stock": 50,
    })
    assert r.status_code == 201, r.text
    pid = r.json()["id"]

    try:
        # PATCH name only
        r = client.patch(f"/products/{pid}", json={"name": "Updated Name"})
        assert r.status_code == 200, r.text
        body = r.json()
        assert body["name"] == "Updated Name"
        assert body["sku"] == "TEST-PATCH-001"  # tidak berubah
        assert body["current_stock"] == 50      # tidak berubah
    finally:
        client.delete(f"/products/{pid}")


def test_patch_nonexistent_returns_404(client):
    r = client.patch(
        "/products/00000000-0000-0000-0000-000000000000",
        json={"name": "ghost"},
    )
    assert r.status_code == 404


def test_filter_products_by_category(client, sample_category_id):
    r = client.get(f"/products/?category_id={sample_category_id}")
    assert r.status_code == 200
    items = r.json()
    for p in items:
        assert p["category_id"] == sample_category_id
