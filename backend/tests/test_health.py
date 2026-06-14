"""Test endpoint root health-check."""


def test_root_health(client):
    r = client.get("/")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "ok"
    assert "UD. Jaya Agung Makmur" in body["system"]


def test_openapi_schema_available(client):
    """FastAPI auto-docs harus ter-generate."""
    r = client.get("/openapi.json")
    assert r.status_code == 200
    schema = r.json()
    assert "paths" in schema
    # Pastikan beberapa router utama ter-registrasi
    assert "/products/" in schema["paths"]
    assert "/customers/" in schema["paths"]
    assert "/dss/run" in schema["paths"]


def test_docs_page_available(client):
    """Swagger UI HTML harus aksesibel."""
    r = client.get("/docs")
    assert r.status_code == 200
    assert "swagger" in r.text.lower()
