"""Test endpoint dashboard yang belum di-cover di test_dashboard.py."""


def test_dashboard_recommendations(client):
    """Tabel rekomendasi DSS lengkap dengan status A/B/C."""
    r = client.get("/dashboard/recommendations")
    assert r.status_code == 200
    items = r.json()
    assert len(items) > 0
    sample = items[0]
    # Wajib ada field utama
    for field in ("sku", "name", "current_stock", "safety_stock", "rop", "eoq", "status"):
        assert field in sample
    assert sample["status"] in ("CRITICAL", "WARNING", "OK")


def test_dashboard_forecast_per_product(client, sample_product_id):
    """Forecast chart data untuk product spesifik (12 bulan history + forecast)."""
    r = client.get(f"/dashboard/forecast/{sample_product_id}")
    assert r.status_code == 200
    data = r.json()
    assert "history" in data
    assert "forecast_next_period" in data
    # History harus list (boleh kosong kalau produk tidak punya sales)
    assert isinstance(data["history"], list)


def test_dashboard_activity_default(client):
    """Default tanpa parameter = 30 hari terakhir."""
    r = client.get("/dashboard/activity")
    assert r.status_code == 200
    data = r.json()
    assert "kpi" in data
    assert "top_products" in data
    assert data["kpi"]["total_revenue"] >= 0
    assert "30 hari" in data["label"]


def test_dashboard_activity_days_presets(client):
    """Preset 1/7/90/365 hari harus semua return label yang sesuai."""
    for days, expect in [(1, "Hari ini"), (7, "7 hari"), (90, "90 hari"), (365, "365 hari")]:
        r = client.get(f"/dashboard/activity?days={days}")
        assert r.status_code == 200
        assert expect in r.json()["label"], f"days={days}: label={r.json()['label']}"


def test_dashboard_activity_custom_range(client):
    """date_from + date_to harus return label berformat tanggal."""
    r = client.get("/dashboard/activity?date_from=2025-01-01T00:00:00&date_to=2025-12-31T23:59:59")
    assert r.status_code == 200
    data = r.json()
    assert "Jan 2025" in data["label"]
    assert "Des 2025" in data["label"] or "Dec 2025" in data["label"]


def test_dashboard_activity_days_validation(client):
    """days < 1 atau > 730 harus 422."""
    assert client.get("/dashboard/activity?days=0").status_code == 422
    assert client.get("/dashboard/activity?days=1000").status_code == 422
