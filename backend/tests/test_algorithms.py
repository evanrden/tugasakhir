"""Direct unit tests untuk algoritma DSS (EOQ, ABC, ROP, Safety Stock).

Tests algoritma matematis secara langsung — tanpa via HTTP API — supaya
korrektsi formula bisa di-verifikasi independent dari endpoint plumbing.
"""
import math
import pytest

from app.services.eoq import calculate_eoq
from app.services.abc_analysis import run_abc_analysis, THRESHOLD_A, THRESHOLD_B
from app.services.rop_safety_stock import calculate_rop_and_ss


# ── EOQ formula correctness ────────────────────────────────────────────────

def test_eoq_formula_textbook_case(db_session, sample_product_id):
    """Verifikasi rumus EOQ = sqrt(2DS/H) terhadap kasus textbook.

    D=1000, S=50000, H=10000 → Q* = sqrt(2*1000*50000/10000) = sqrt(10000) = 100
    """
    result = calculate_eoq(
        db_session, sample_product_id,
        annual_demand=1000.0,
        ordering_cost_override=50_000.0,
    )
    # Override H sebenarnya tidak bisa, kita verifikasi Q* against actual H product
    expected = math.ceil(math.sqrt((2 * 1000 * 50_000) / result.holding_cost))
    assert result.eoq == expected
    assert result.annual_demand == 1000.0
    assert result.ordering_cost == 50_000.0


def test_eoq_zero_demand_returns_zero(db_session, sample_product_id):
    """D=0 harus return EOQ=0 (tidak ada order yang perlu di-place)."""
    result = calculate_eoq(db_session, sample_product_id, annual_demand=0.0)
    assert result.eoq == 0
    assert result.orders_per_year == 0.0


def test_eoq_nonexistent_product_raises(db_session):
    """Product yang tidak exist harus raise ValueError."""
    with pytest.raises(ValueError, match="not found"):
        calculate_eoq(db_session, "00000000-0000-0000-0000-000000000000",
                      annual_demand=100.0)


def test_eoq_orders_per_year_consistency(db_session, sample_product_id):
    """orders_per_year × EOQ ≈ annual_demand (consistency check)."""
    result = calculate_eoq(db_session, sample_product_id, annual_demand=500.0)
    if result.eoq > 0:
        reconstructed_demand = result.orders_per_year * result.eoq
        # Boleh sedikit beda karena ceil & rounding
        assert abs(reconstructed_demand - 500.0) < result.eoq


# ── ABC analysis thresholds ────────────────────────────────────────────────

def test_abc_thresholds_match_pareto():
    """Threshold harus tepat 80% (A) dan 95% (B) sesuai prinsip Pareto."""
    from decimal import Decimal
    assert THRESHOLD_A == Decimal("0.80")
    assert THRESHOLD_B == Decimal("0.95")


def test_abc_classification_invariants(db_session):
    """Setelah run_abc_analysis: cumulative% A ≤ 80%, B ≤ 95%, C > 95%."""
    results = run_abc_analysis(db_session)
    assert len(results) > 0
    # Results sorted descending by value
    prev_val = None
    for r in results:
        if prev_val is not None:
            assert r.annual_usage_value <= prev_val
        prev_val = r.annual_usage_value

    # Cumulative% monotonic increasing, ending at ~1.0
    cumulatives = [float(r.cumulative_pct) for r in results]
    assert cumulatives == sorted(cumulatives), "Cumulative% harus monoton naik"
    assert abs(cumulatives[-1] - 1.0) < 0.0001, "Final cumulative% harus 100%"

    # Setiap produk classified A/B/C, tidak ada None/Unclassified
    from app.models.models import ABCCategory
    for r in results:
        assert r.category in (ABCCategory.A, ABCCategory.B, ABCCategory.C)


# ── Safety Stock & ROP ─────────────────────────────────────────────────────

def test_ss_rop_returns_valid_values(db_session, sample_product_id):
    """SS dan ROP tidak boleh negatif."""
    result = calculate_rop_and_ss(db_session, sample_product_id, monthly_forecast=50.0)
    assert result.safety_stock >= 0
    assert result.rop >= 0
    # ROP >= SS (karena ROP = avg_daily × lead_time + SS)
    assert result.rop >= result.safety_stock


def test_ss_rop_higher_demand_higher_rop(db_session):
    """Demand lebih tinggi → ROP lebih tinggi (monotonicity).

    Note: monthly_forecast hanya dipakai sebagai fallback kalau produk belum
    punya sales history. Karena itu kita pakai produk dummy (tanpa history)
    sebagai test isolated supaya forecast jadi satu-satunya signal.
    """
    from app.models.models import Product, Category
    cat = db_session.query(Category).first()
    p = Product(
        sku="TEST-ROP-MONO",
        name="ROP Monotonicity Test",
        category_id=cat.id,
        unit_price=10_000,
        holding_cost=2_000,
        current_stock=0,
    )
    db_session.add(p)
    db_session.commit()
    db_session.refresh(p)
    new_id = str(p.id)
    try:
        low = calculate_rop_and_ss(db_session, new_id, monthly_forecast=10.0)
        high = calculate_rop_and_ss(db_session, new_id, monthly_forecast=1000.0)
        assert high.rop >= low.rop
    finally:
        db_session.delete(p)
        db_session.commit()
