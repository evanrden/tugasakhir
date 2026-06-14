"""Test endpoint /dss (DSS calculations + parameters)."""


def test_list_calculations(client):
    """/dss/calculations mengembalikan list dari hasil DSS run terakhir."""
    r = client.get("/dss/calculations")
    assert r.status_code == 200
    items = r.json()
    assert isinstance(items, list)
    assert len(items) > 0
    # Setiap kalkulasi punya komponen utama pipeline
    sample = items[0]
    assert "forecast_next_period" in sample
    assert "eoq_value" in sample
    assert "calculated_at" in sample


def test_reorder_suggestions_no_crash(client):
    """Latent bug: SS=None comparison sudah diperbaiki."""
    r = client.get("/dss/reorder-suggestions")
    assert r.status_code == 200
    items = r.json()
    for item in items:
        assert item["status"] in ("CRITICAL", "WARNING")


def test_reorder_suggestions_have_supplier_info(client):
    """Saran pemesanan sekarang harus include primary_supplier (bukan kosong)."""
    r = client.get("/dss/reorder-suggestions")
    items = r.json()
    if items:
        with_supplier = [i for i in items if i.get("primary_supplier")]
        # >=80% saran punya primary supplier (ada minoritas yang belum di-link)
        assert len(with_supplier) / len(items) > 0.8


def test_get_dss_parameters(client):
    r = client.get("/dss/parameters")
    assert r.status_code == 200
    params = r.json()
    assert "service_level_z" in params
    assert "safety_stock_multiplier" in params
    assert "abc_a_multiplier" in params


def test_dss_detail_endpoint(client, sample_product_id):
    """Endpoint detail per produk untuk modal DSS."""
    r = client.get(f"/dss/detail/{sample_product_id}")
    assert r.status_code == 200
    data = r.json()
    assert "abc" in data
    assert "forecast" in data
    assert "eoq" in data
