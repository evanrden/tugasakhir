"""Test endpoint /dashboard."""


def test_dashboard_summary(client):
    r = client.get("/dashboard/summary")
    assert r.status_code == 200
    data = r.json()
    assert "total_products" in data
    assert data["total_products"] >= 317


def test_dashboard_abc(client):
    """Endpoint /dashboard/abc untuk grafik klasifikasi ABC."""
    r = client.get("/dashboard/abc")
    assert r.status_code == 200
    items = r.json()
    assert isinstance(items, list)
    # Setiap item harus punya kelas A/B/C
    if items:
        classes = {i.get("category") or i.get("abc_category") for i in items}
        assert classes & {"A", "B", "C"}


def test_dashboard_alerts(client):
    r = client.get("/dashboard/alerts")
    assert r.status_code == 200
    items = r.json()
    for a in items:
        assert a["status"] in ("CRITICAL", "WARNING")
