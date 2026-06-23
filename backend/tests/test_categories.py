"""Test endpoint /categories."""


def test_list_categories_returns_at_least_19(client):
    """Baseline seed = 19 kategori. Toleran terhadap penambahan kategori manual
    setelah seed (mis. saat pemilik test UI atau add kategori produk baru)."""
    r = client.get("/categories/")
    assert r.status_code == 200
    cats = r.json()
    assert len(cats) >= 19


def test_create_update_delete_category(client):
    """Lifecycle penuh: create → update → verify → delete.

    Test ini self-cleaning: produk dummy didelete di akhir agar tidak
    mempengaruhi `test_list_categories_returns_19`.
    """
    # Create
    r = client.post("/categories/", json={
        "name": "Pytest Lifecycle Cat",
        "description": "Created by automated test",
    })
    assert r.status_code == 201, r.text
    new_id = r.json()["id"]

    try:
        # Update via PATCH
        r = client.patch(f"/categories/{new_id}", json={
            "name": "Pytest Lifecycle Cat Updated",
        })
        assert r.status_code == 200, r.text
        assert "Updated" in r.json()["name"]
        # Delete
        r = client.delete(f"/categories/{new_id}")
        assert r.status_code == 204, r.text
    finally:
        # Cleanup safety-net: kalau delete di atas gagal
        client.delete(f"/categories/{new_id}")
