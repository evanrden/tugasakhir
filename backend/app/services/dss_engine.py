"""
DSS Engine – Orchestrator
──────────────────────────
Runs the full DSS pipeline for all (or a single) product(s):

  1. ABC Analysis   → classify products
  2. Forecasting    → predict next-period demand per product
  3. EOQ            → optimal order quantity
  4. ROP & SS       → reorder trigger & safety buffer

Results are persisted to `dss_calculations` and returned as a list.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from app.models.models import DSSCalculation, ProductTrend, Product, DSSParameters
from app.services.abc_analysis import run_abc_analysis
from app.services.forecasting import forecast_product, ForecastResult
from app.services.eoq import calculate_eoq, EOQResult
from app.services.rop_safety_stock import calculate_rop_and_ss, ROPResult, BufferParams
from app.services.historical_analysis import analyze_product, HistoricalResult

logger = logging.getLogger(__name__)


def run_dss_background(product_ids: list[str]) -> None:
    """
    Background task: run DSS for a list of products using its own DB session.
    FastAPI closes the request session after response — this function must own its session.
    """
    from app.database import SessionLocal
    db = SessionLocal()
    try:
        for pid in product_ids:
            try:
                run_dss_for_product(db, pid)
            except Exception:
                logger.exception("[DSS-bg] failed for product %s", pid)
    finally:
        db.close()


@dataclass
class DSSOutput:
    product_id: str
    sku: str
    name: str
    abc_category: str
    current_stock: int

    # Forecast
    forecast_next_period: float
    mape: Optional[float]
    forecast_method: str

    # EOQ
    eoq: int
    orders_per_year: float
    total_annual_cost: float

    # ROP & SS
    safety_stock: int
    rop: int
    avg_lead_time: float
    status: str          # CRITICAL / WARNING / OK

    # Historical trend
    trend_direction: Optional[str]
    yoy_growth_rate: Optional[float]
    demand_cv: Optional[float]
    peak_month: Optional[int]
    low_month: Optional[int]

    # Data quality
    insufficient_data: bool = False   # True when total_months < MIN_HISTORY_MONTHS
    data_months: int = 0              # months of sales history available


# ── Shared growth-adjustment helper (also used by dss.py router) ──────────────

def apply_growth_adjustment(
    monthly_forecast: float,
    hist: Optional[HistoricalResult],
    insufficient: bool,
) -> float:
    """
    Bump forecast upward by 50% of the YoY growth rate for GROWING products.
    Only applied when sufficient data exists.
    """
    if (
        not insufficient
        and hist is not None
        and hist.trend_direction == "GROWING"
        and hist.yoy_growth_rate
    ):
        return monthly_forecast * (1 + hist.yoy_growth_rate * 0.5)
    return monthly_forecast


def _load_buffers(db: Session) -> BufferParams:
    """Load the singleton DSSParameters row, creating defaults if absent."""
    row = db.query(DSSParameters).filter(DSSParameters.id == 1).first()
    if row is None:
        row = DSSParameters(id=1)
        db.add(row)
        db.flush()
    return BufferParams(
        lead_time_buffer_days=float(row.lead_time_buffer_days),    # type: ignore[arg-type]
        safety_stock_multiplier=float(row.safety_stock_multiplier),# type: ignore[arg-type]
        service_level_z=float(row.service_level_z),                # type: ignore[arg-type]
        abc_a_multiplier=float(row.abc_a_multiplier),              # type: ignore[arg-type]
        abc_b_multiplier=float(row.abc_b_multiplier),              # type: ignore[arg-type]
        abc_c_multiplier=float(row.abc_c_multiplier),              # type: ignore[arg-type]
    )


def run_full_dss(db: Session) -> List[DSSOutput]:
    """
    Run the complete DSS pipeline for all products.
    Persists results in dss_calculations table.
    """
    # Step 1 – ABC Classification (updates product.abc_category in place)
    run_abc_analysis(db)

    buffers  = _load_buffers(db)
    products = db.query(Product).all()
    outputs: List[DSSOutput] = []

    for product in products:
        try:
            output, hist = _run_for_product(db, product, buffers)
            _persist(db, output, hist)
            outputs.append(output)
        except Exception:
            # Log but don't abort the whole run
            logger.exception("[DSS] Skipped product %s", product.sku)

    db.commit()
    return outputs


def run_dss_for_product(db: Session, product_id: str) -> DSSOutput:
    """
    Run the DSS pipeline for a single product and persist results.
    Skips full ABC re-classification — uses the category already stored on the
    product from the last full DSS run, avoiding an expensive all-product scan.
    """
    product = db.query(Product).filter(Product.id == product_id).first()
    if product is None:
        raise ValueError(f"Product {product_id} not found")

    buffers = _load_buffers(db)
    output, hist = _run_for_product(db, product, buffers)
    _persist(db, output, hist)
    db.commit()
    return output


# ── Private ───────────────────────────────────────────────────────────────────

MIN_HISTORY_MONTHS = 3   # fewer months → results flagged as insufficient_data


def _run_for_product(
    db: Session, product: Product, buffers: BufferParams
) -> Tuple[DSSOutput, Optional[HistoricalResult]]:
    product_id = str(product.id)

    # Step 2 – Historical trend analysis (5-year window)
    hist: Optional[HistoricalResult] = analyze_product(db, product_id)

    data_months  = hist.total_months if hist and hist.total_months else 0
    insufficient = data_months < MIN_HISTORY_MONTHS

    # Step 3 – Forecast
    fc: ForecastResult = forecast_product(db, product_id)
    monthly_forecast   = apply_growth_adjustment(fc.forecast_next_period, hist, insufficient)

    # Step 4 – EOQ
    # Use historical average annual demand (more stable than single-month forecast × 12).
    # Fall back to forecast × 12 when no history is available.
    if hist and hist.avg_monthly_demand > 0:
        annual_demand_eoq = hist.avg_monthly_demand * 12
        # Scale up for consistently growing products so EOQ reflects near-future volume
        if not insufficient and hist.trend_direction == "GROWING" and hist.yoy_growth_rate:
            annual_demand_eoq *= (1 + hist.yoy_growth_rate)
    else:
        annual_demand_eoq = monthly_forecast * 12

    eoq_result: EOQResult = calculate_eoq(db, product_id, annual_demand_eoq)

    # Step 5 – ROP & Safety Stock (buffers applied inside)
    std_monthly = hist.demand_std_monthly if hist else None
    rop_result: ROPResult = calculate_rop_and_ss(
        db, product_id, monthly_forecast,
        demand_std_monthly=std_monthly,
        buffers=buffers,
    )

    output = DSSOutput(
        product_id=product.id,  # type: ignore[arg-type]
        sku=product.sku,  # type: ignore[arg-type]
        name=product.name,  # type: ignore[arg-type]
        abc_category=product.abc_category.value if product.abc_category else "C",
        current_stock=product.current_stock,  # type: ignore[arg-type]

        forecast_next_period=round(monthly_forecast, 2),
        mape=fc.mape,
        forecast_method=fc.method_used,

        eoq=eoq_result.eoq,
        orders_per_year=eoq_result.orders_per_year,
        total_annual_cost=eoq_result.total_annual_cost,

        safety_stock=rop_result.safety_stock,
        rop=rop_result.rop,
        avg_lead_time=rop_result.avg_lead_time,
        status=rop_result.status,

        trend_direction=hist.trend_direction if hist else None,
        yoy_growth_rate=hist.yoy_growth_rate if hist else None,
        demand_cv=hist.demand_cv if hist else None,
        peak_month=hist.peak_month if hist else None,
        low_month=hist.low_month if hist else None,

        insufficient_data=insufficient,
        data_months=data_months,
    )
    return output, hist


def _persist(
    db: Session, output: DSSOutput, hist: Optional[HistoricalResult]
) -> None:
    calc = DSSCalculation(
        product_id=output.product_id,
        forecast_next_period=output.forecast_next_period,
        eoq_value=output.eoq,
        safety_stock_value=output.safety_stock,
        rop_point=output.rop,
        mape=output.mape,
        calculated_at=datetime.now(timezone.utc),
    )
    db.add(calc)

    if output.trend_direction is not None:
        trend = ProductTrend(
            product_id=output.product_id,
            trend_direction=output.trend_direction,
            yoy_growth_rate=output.yoy_growth_rate,
            demand_cv=output.demand_cv,
            peak_month=output.peak_month,
            low_month=output.low_month,
            avg_monthly_demand=hist.avg_monthly_demand if hist else None,
            demand_std_monthly=hist.demand_std_monthly if hist else None,
            trend_slope=hist.trend_slope if hist else None,
            seasonality_strength=hist.seasonality_strength if hist else None,
            total_months=hist.total_months if hist else None,
            calculated_at=datetime.now(timezone.utc),
        )
        db.add(trend)
