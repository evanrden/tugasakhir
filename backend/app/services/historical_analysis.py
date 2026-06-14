from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from typing import Optional

from sqlalchemy import func, extract
from sqlalchemy.orm import Session

from app.models.models import SalesTransaction, Product


@dataclass
class HistoricalResult:
    avg_monthly_demand: float
    demand_std_monthly: float
    demand_cv: float
    yoy_growth_rate: Optional[float]
    trend_direction: str          # GROWING / STABLE / DECLINING
    trend_slope: float            # units/month from linear regression
    peak_month: Optional[int]     # 1-12
    low_month: Optional[int]      # 1-12
    seasonality_strength: float   # 0-1
    total_months: int


def analyze_product(db: Session, product_id: str) -> Optional[HistoricalResult]:
    monthly = _get_monthly_sales(db, product_id)
    if len(monthly) < 3:
        return None

    values = [v for _, v in monthly]
    total_months = len(values)

    avg = sum(values) / total_months
    if avg == 0:
        return None

    # Sample standard deviation (Bessel's correction: N-1) — population N would
    # underestimate true variability and produce a SS below the target service level.
    variance = sum((v - avg) ** 2 for v in values) / max(total_months - 1, 1)
    std = math.sqrt(variance)
    cv = std / avg

    slope = _linear_regression_slope(values)

    yoy = _calc_yoy_growth(monthly)

    if yoy is not None:
        if yoy > 0.05:
            direction = "GROWING"
        elif yoy < -0.05:
            direction = "DECLINING"
        else:
            direction = "STABLE"
    else:
        if slope > avg * 0.02:
            direction = "GROWING"
        elif slope < -avg * 0.02:
            direction = "DECLINING"
        else:
            direction = "STABLE"

    month_avgs = _monthly_averages(monthly)
    if month_avgs:
        peak_month = max(month_avgs, key=lambda k: month_avgs[k])
        low_month  = min(month_avgs, key=lambda k: month_avgs[k])
        month_vals = list(month_avgs.values())
        m_avg = sum(month_vals) / len(month_vals)
        m_var = sum((v - m_avg) ** 2 for v in month_vals) / len(month_vals)
        m_std = math.sqrt(m_var)
        seasonality_strength = min(1.0, (m_std / avg) if avg > 0 else 0.0)
    else:
        peak_month = None
        low_month = None
        seasonality_strength = 0.0

    return HistoricalResult(
        avg_monthly_demand=round(avg, 2),
        demand_std_monthly=round(std, 2),
        demand_cv=round(cv, 4),
        yoy_growth_rate=round(yoy, 4) if yoy is not None else None,
        trend_direction=direction,
        trend_slope=round(slope, 4),
        peak_month=peak_month,
        low_month=low_month,
        seasonality_strength=round(seasonality_strength, 4),
        total_months=total_months,
    )


def statistical_safety_stock(
    demand_std_monthly: float,
    avg_lead_time_days: float,
    z_score: float = 1.65,
) -> int:
    """SS = Z × σ_monthly × √(LT_months)  [95% service level default]"""
    lt_months = avg_lead_time_days / 30.0
    ss = z_score * demand_std_monthly * math.sqrt(lt_months)
    return max(0, math.ceil(ss))


# ── Private helpers ────────────────────────────────────────────────────────────

def _get_monthly_sales(db: Session, product_id: str) -> list[tuple[tuple[int, int], float]]:
    rows = (
        db.query(
            extract("year",  SalesTransaction.transaction_date).label("yr"),
            extract("month", SalesTransaction.transaction_date).label("mo"),
            func.sum(SalesTransaction.quantity).label("qty"),
        )
        .filter(SalesTransaction.product_id == product_id)
        .group_by("yr", "mo")
        .order_by("yr", "mo")
        .all()
    )
    return [((int(r.yr), int(r.mo)), float(r.qty)) for r in rows]


def _calc_yoy_growth(monthly: list[tuple[tuple[int, int], float]]) -> Optional[float]:
    """Compare last 12 months vs the 12 months before that (rolling windows)."""
    if len(monthly) < 24:
        return None
    values = [v for _, v in monthly]
    recent_12  = sum(values[-12:])
    previous_12 = sum(values[-24:-12])
    if previous_12 == 0:
        return None
    return (recent_12 - previous_12) / previous_12


def _linear_regression_slope(values: list[float]) -> float:
    n = len(values)
    if n < 2:
        return 0.0
    x_mean = (n - 1) / 2
    y_mean = sum(values) / n
    numerator = sum((i - x_mean) * (v - y_mean) for i, v in enumerate(values))
    denominator = sum((i - x_mean) ** 2 for i in range(n))
    return numerator / denominator if denominator else 0.0


def _monthly_averages(monthly: list[tuple[tuple[int, int], float]]) -> dict[int, float]:
    buckets: dict[int, list[float]] = {}
    for (_, mo), qty in monthly:
        buckets.setdefault(mo, []).append(qty)
    return {mo: sum(v) / len(v) for mo, v in buckets.items()}
