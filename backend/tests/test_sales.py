"""Test endpoint /sales (transactions)."""


def test_list_sales_pagination(client):
    r = client.get("/sales/?limit=10")
    assert r.status_code == 200
    data = r.json()
    assert "items" in data
    assert "total" in data
    assert data["total"] > 100_000  # ~119k tx ter-seed
    assert len(data["items"]) <= 10


def test_filter_sales_by_date_range(client):
    """Endpoint /sales/ menerima date_from/date_to dalam format YYYY-MM-DD."""
    r = client.get("/sales/?date_from=2025-01-01&date_to=2025-01-31&limit=5")
    assert r.status_code == 200
    items = r.json()["items"]
    for tx in items:
        assert tx["transaction_date"].startswith("2025-01")


def test_create_sale_invalid_customer_returns_404(client, sample_product_id):
    """Customer_id yang tidak exist harus tolak 404."""
    r = client.post("/sales/", json={
        "product_id": sample_product_id,
        "customer_id": "00000000-0000-0000-0000-000000000000",
        "quantity": 1,
        "transaction_date": "2026-01-01T00:00:00",
    })
    assert r.status_code == 404


def test_create_sale_invalid_product_returns_404(client, umu_customer_id):
    r = client.post("/sales/", json={
        "product_id": "00000000-0000-0000-0000-000000000000",
        "customer_id": umu_customer_id,
        "quantity": 1,
        "transaction_date": "2026-01-01T00:00:00",
    })
    assert r.status_code == 404


def test_create_and_delete_sale_with_customer(client, sample_product_id, sample_customer_id):
    """Create sale dengan customer_id, verify stock movement, lalu cleanup."""
    # Get current stock
    r0 = client.get(f"/products/{sample_product_id}")
    stock_before = r0.json()["current_stock"]
    if stock_before < 1:
        # Skip kalau produk kebetulan stoknya 0 (tidak bisa jual)
        return

    # Create sale
    r = client.post("/sales/", json={
        "product_id": sample_product_id,
        "customer_id": sample_customer_id,
        "quantity": 1,
        "transaction_date": "2026-01-01T10:00:00",
    })
    assert r.status_code == 201, r.text
    sale_id = r.json()["id"]
    assert r.json()["customer_id"] == sample_customer_id

    # Stock berkurang
    r2 = client.get(f"/products/{sample_product_id}")
    assert r2.json()["current_stock"] == stock_before - 1

    # Cleanup: delete sale (stok harusnya restored)
    r3 = client.delete(f"/sales/{sale_id}")
    assert r3.status_code in (200, 204)

    r4 = client.get(f"/products/{sample_product_id}")
    assert r4.json()["current_stock"] == stock_before  # restored
