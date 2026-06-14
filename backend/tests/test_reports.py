"""Test endpoint /reports (sales recap, stock balance, overstock, by customer + PDF/CSV exports)."""


def test_sales_recap(client):
    r = client.get("/reports/sales-recap")
    assert r.status_code == 200
    data = r.json()
    assert "year" in data
    assert "available_years" in data
    assert "products" in data
    assert len(data["available_years"]) > 0


def test_sales_recap_csv_export(client):
    r = client.get("/reports/sales-recap/export")
    assert r.status_code == 200
    assert "text/csv" in r.headers["content-type"]
    assert "attachment" in r.headers["content-disposition"]


def test_sales_recap_pdf_export(client):
    r = client.get("/reports/sales-recap/pdf")
    assert r.status_code == 200
    assert "application/pdf" in r.headers["content-type"]
    # PDF signature: bytes diawali %PDF
    assert r.content[:4] == b"%PDF"


def test_stock_balance(client):
    r = client.get("/reports/stock-balance")
    assert r.status_code == 200
    cats = r.json()
    assert len(cats) > 0
    assert "category_name" in cats[0]
    assert "products" in cats[0]


def test_stock_balance_pdf(client):
    r = client.get("/reports/stock-balance/pdf")
    assert r.status_code == 200
    assert "application/pdf" in r.headers["content-type"]
    assert r.content[:4] == b"%PDF"


def test_overstock(client):
    r = client.get("/reports/overstock?threshold_multiplier=2.0")
    assert r.status_code == 200
    items = r.json()
    for it in items:
        assert it["excess_qty"] > 0


def test_overstock_pdf(client):
    r = client.get("/reports/overstock/pdf?threshold_multiplier=2.0")
    assert r.status_code == 200
    assert "application/pdf" in r.headers["content-type"]
    assert r.content[:4] == b"%PDF"


def test_sales_by_customer_breakdown(client):
    r = client.get("/reports/sales-by-customer")
    assert r.status_code == 200
    data = r.json()
    assert "breakdown" in data
    assert "top_customers" in data
    assert "grand_total_revenue" in data
    # breakdown harus include LANGGANAN + UMUM
    types_in_breakdown = {b["type"] for b in data["breakdown"]}
    assert "LANGGANAN" in types_in_breakdown


def test_sales_by_customer_with_year_filter(client):
    r = client.get("/reports/sales-by-customer?year=2025")
    assert r.status_code == 200
    data = r.json()
    assert data["year"] == 2025
