"""
ROP & Safety Stock Service
──────────────────────────
Formulas (from the presentation):

  Safety Stock:
    SS = (Max Daily Sales × Max Lead Time) − (Avg Daily Sales × Avg Lead Time)

  Reorder Point:
    ROP = (Avg Daily Sales × Avg Lead Time) + Safety Stock
        = Max Daily Sales × Max Lead Time          ← simplified equivalent

Lead time comes from the supplier's `lead_time_avg` (days) and the actual
arrival_date − order_date from historical inbound orders for that product.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from statistics import quantiles
from typing import Optional, Tuple

from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models.models import (
    Product, Supplier, InboundOrder, InboundDetail, SalesTransaction, ProductSupplier,
)


# ── Config ────────────────────────────────────────────────────────────────────
DAYS_IN_PERIOD = 30          # treat one "month" as 30 days
SAFETY_STOCK_LOOKBACK = 90   # days of sales history used for max/avg daily demand


@dataclass
class BufferParams:
    """Tunable buffer parameters loaded from dss_parameters table."""
    lead_time_buffer_days: float = 0.0
    safety_stock_multiplier: float = 1.0
    service_level_z: float = 1.65
    abc_a_multiplier: float = 1.5
    abc_b_multiplier: float = 1.2
    abc_c_multiplier: float = 1.0


@dataclass
class ROPResult:
    product_id: str
    avg_daily_demand: float     # d_avg (units/day)
    max_daily_demand: float     # d_max (units/day)
    avg_lead_time: float        # LT_avg (days), after buffer
    max_lead_time: float        # LT_max (days), after buffer
    safety_stock: int           # SS (units), after all multipliers
    rop: int                    # Reorder Point (units)
    current_stock: int
    status: str                 # "CRITICAL" | "WARNING" | "OK"


def calculate_rop_and_ss(
    db: Session,
    product_id: str,
    monthly_forecast: float,                       # from forecasting service
    demand_std_monthly: Optional[float] = None,    # from historical analysis
    buffers: Optional[BufferParams] = None,
) -> ROPResult:
    """
    Calculate Safety Stock and ROP for a single product.

    Buffer application order:
      1. Lead time buffer days added to avg_lt and max_lt
      2. Base SS calculated (statistical or max-avg formula)
      3. ABC-class multiplier applied
      4. Global safety_stock_multiplier applied
    """
    if buffers is None:
        buffers = BufferParams()

    product = db.query(Product).filter(Product.id == product_id).first()
    if product is None:
        raise ValueError(f"Product {product_id} not found")

    # ── Daily demand ──────────────────────────────────────────────────────────
    avg_daily, max_daily = _demand_stats(db, product_id, monthly_forecast)

    # ── Lead time stats (+ geopolitical buffer) ───────────────────────────────
    avg_lt_raw, max_lt_raw = _lead_time_stats(db, product_id)
    avg_lt = avg_lt_raw + buffers.lead_time_buffer_days
    max_lt = max_lt_raw + buffers.lead_time_buffer_days

    # ── Base Safety Stock ─────────────────────────────────────────────────────
    # Two paths produce ss_base differently:
    #   (a) Statistical: σ × z × √LT. Service level is encoded via z_score, so
    #       the ABC multiplier is NOT applied (would double-count and push
    #       Class A from ~95% to ~99% service).
    #   (b) Max–Min fallback: raw (max·max_LT − avg·avg_LT). Has no service
    #       level dial, so ABC multiplier IS applied as the cushion knob.
    abc = (product.abc_category.value if product.abc_category else "C")
    abc_mult = {
        "A": buffers.abc_a_multiplier,
        "B": buffers.abc_b_multiplier,
        "C": buffers.abc_c_multiplier,
    }.get(abc, 1.0)

    if demand_std_monthly is not None and demand_std_monthly > 0:
        from app.services.historical_analysis import statistical_safety_stock
        ss_base = statistical_safety_stock(
            demand_std_monthly, avg_lt, z_score=buffers.service_level_z
        )
        # Statistical path: skip abc_mult (service level already encoded in z).
        ss = max(0, math.ceil(ss_base * buffers.safety_stock_multiplier))
    else:
        ss_raw  = (max_daily * max_lt) - (avg_daily * avg_lt)
        ss_base = max(0, math.ceil(ss_raw))
        # Max–Min path: apply abc_mult as the per-class cushion knob.
        ss = max(0, math.ceil(ss_base * abc_mult * buffers.safety_stock_multiplier))

    # ── ROP ───────────────────────────────────────────────────────────────────
    rop = math.ceil(avg_daily * avg_lt) + ss

    # ── Stock status ─────────────────────────────────────────────────────────
    current = product.current_stock
    if current <= ss:
        status = "CRITICAL"
    elif current <= rop:
        status = "WARNING"
    else:
        status = "OK"

    return ROPResult(
        product_id=product_id,
        avg_daily_demand=round(avg_daily, 4),
        max_daily_demand=round(max_daily, 4),
        avg_lead_time=round(avg_lt, 1),
        max_lead_time=round(max_lt, 1),
        safety_stock=ss,
        rop=rop,
        current_stock=current,  # type: ignore[arg-type]
        status=status,
    )


# ── Helpers ───────────────────────────────────────────────────────────────────

def _demand_stats(
    db: Session, product_id: str, monthly_forecast: float
) -> Tuple[float, float]:
    """
    Returns (avg_daily, max_daily) based on historical sales.
    Falls back to monthly_forecast / 30 if no history.
    """
    from datetime import timedelta
    cutoff = date.today() - timedelta(days=SAFETY_STOCK_LOOKBACK)

    # Daily totals
    rows = (
        db.query(
            func.date(SalesTransaction.transaction_date).label("day"),
            func.sum(SalesTransaction.quantity).label("qty"),
        )
        .filter(
            SalesTransaction.product_id == product_id,
            SalesTransaction.transaction_date >= cutoff,
        )
        .group_by("day")
        .all()
    )

    if not rows:
        avg = monthly_forecast / DAYS_IN_PERIOD
        return avg, avg * 1.5   # assume max = 1.5× average if no history

    daily_sales = [float(r.qty) for r in rows]
    avg_daily   = sum(daily_sales) / SAFETY_STOCK_LOOKBACK   # over full period, not just active days
    # 95th-percentile instead of absolute max to avoid spike-day inflation of SS
    max_daily   = quantiles(daily_sales, n=20)[18] if len(daily_sales) >= 4 else max(daily_sales)
    return avg_daily, max_daily


def _lead_time_stats(db: Session, product_id: str) -> Tuple[float, float]:
    """
    Returns (avg_lead_time_days, max_lead_time_days).

    Priority:
      1. product.default_lead_time_days  (set per-product via API)
      2. Actual inbound arrival dates for this product
      3. Primary supplier via ProductSupplier.lead_time_avg
      4. Any supplier that has shipped this product (via InboundOrder)
      5. Hard fallback: 45 / 60 days
    """
    # 1. Product-level default
    product = db.query(Product).filter(Product.id == product_id).first()
    if product and product.default_lead_time_days and product.default_lead_time_days > 0:
        avg_lt = float(product.default_lead_time_days)  # type: ignore[arg-type]
        return avg_lt, avg_lt * 1.5

    # 2. Actual inbound arrival dates
    rows = (
        db.query(InboundOrder.order_date, InboundOrder.arrival_date)
        .join(InboundDetail, InboundDetail.inbound_id == InboundOrder.id)
        .filter(
            InboundDetail.product_id == product_id,
            InboundOrder.arrival_date.isnot(None),
        )
        .all()
    )
    lead_times = [
        (r.arrival_date - r.order_date).days
        for r in rows
        if r.arrival_date and r.order_date
    ]
    if lead_times:
        return sum(lead_times) / len(lead_times), float(max(lead_times))

    # 3. Primary supplier via ProductSupplier join table
    ps = (
        db.query(ProductSupplier)
        .filter(ProductSupplier.product_id == product_id, ProductSupplier.is_primary == 1)
        .first()
    )
    if ps:
        supplier = db.query(Supplier).filter(Supplier.id == ps.supplier_id).first()
        if supplier:
            avg_lt = float(supplier.lead_time_avg)  # type: ignore[arg-type]
            return avg_lt, avg_lt * 1.5

    # 4. Any supplier that has fulfilled an inbound order containing this product
    supplier_lt = (
        db.query(func.avg(Supplier.lead_time_avg))
        .join(InboundOrder, InboundOrder.supplier_id == Supplier.id)
        .join(InboundDetail, InboundDetail.inbound_id == InboundOrder.id)
        .filter(InboundDetail.product_id == product_id)
        .scalar()
    )
    if supplier_lt:
        avg_lt = float(supplier_lt)
        return avg_lt, avg_lt * 1.5

    # 5. Hard fallback
    return 45.0, 60.0
