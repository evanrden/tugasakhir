"""
Forecasting Engine
──────────────────
Strategy per ABC zone:

  Zone A  → Holt-Winters Triple Exponential Smoothing
              Falls back to plain WMA when history < 24 months
              (i.e., new products without two full seasonal cycles).
  Zone B  → Plain WMA   (moderate items)
  Zone C  → Simple Moving Average  (low-priority items)

Steps
─────
1. Pull the last N months of sales for the product.
2. Choose method based on ABC class and data availability.
3. Apply the appropriate formula.
4. Return the forecast for the NEXT period (month) and the MAPE of the in-sample fit.

Formulas
────────
Holt-Winters (additive, monthly seasonality):
  Combines level (l_t), trend (b_t), and seasonal (s_t) components,
  each smoothed by parameters α, β, γ. Forecast F_{t+1} = l_t + b_t + s_{t+1-12}.

WMA (n periods, weights linearly increasing):
  F_t = Σ(w_i × D_i) / Σ(w_i)   where w_i = i  (i=1 oldest … n newest)

MAPE:
  MAPE = (1/n) × Σ |actual - forecast| / actual × 100
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session
from sqlalchemy import func, extract

from app.models.models import SalesTransaction, Product, ABCCategory

logger = logging.getLogger(__name__)


# ── Config ────────────────────────────────────────────────────────────────────
WMA_WINDOW_A = 6   # months look-back for Zone A fallback
WMA_WINDOW_B = 4   # months look-back for Zone B
SMA_WINDOW_C = 6   # months look-back for Zone C (6 is standard for stable demand)
HW_MIN_MONTHS = 24  # Holt-Winters needs at least 2 full seasonal cycles


@dataclass
class ForecastResult:
    product_id: str
    forecast_next_period: float   # units
    mape: Optional[float]         # percentage, None if insufficient data
    method_used: str              # "Holt-Winters", "WMA", or "SMA"
    monthly_history: List[float]  # actual values used (oldest → newest)


# ── Public entry point ────────────────────────────────────────────────────────

def forecast_product(db: Session, product_id: str) -> ForecastResult:
    """
    Forecast next month's demand for a single product.
    Automatically selects the method based on its ABC category.
    """
    product = db.query(Product).filter(Product.id == product_id).first()
    if product is None:
        raise ValueError(f"Product {product_id} not found")

    category = product.abc_category or ABCCategory.C
    history  = _get_monthly_history(db, product_id, months=60)

    if len(history) < 2:
        # Not enough data – return average or 0
        avg = sum(history) / len(history) if history else 0.0
        return ForecastResult(
            product_id=product_id,
            forecast_next_period=round(avg, 2),
            mape=None,
            method_used="Average (insufficient data)",
            monthly_history=history,
        )

    if category == ABCCategory.A:
        # Primary method: Holt-Winters requires at least 24 months (2 full seasonal cycles).
        if len(history) >= HW_MIN_MONTHS:
            return _holt_winters(product_id, history, WMA_WINDOW_A)
        # Fallback: plain WMA when the product has too little data for Holt-Winters.
        return _wma(product_id, history, WMA_WINDOW_A, method_label="WMA")
    elif category == ABCCategory.B:
        return _wma(product_id, history, WMA_WINDOW_B, method_label="WMA")
    else:
        return _sma(product_id, history, SMA_WINDOW_C)


def forecast_all_products(db: Session) -> List[ForecastResult]:
    """Run forecasting for every product in the database."""
    product_ids = [r[0] for r in db.query(Product.id).all()]
    return [forecast_product(db, pid) for pid in product_ids]


# ── Private helpers ───────────────────────────────────────────────────────────

def _get_monthly_history(db: Session, product_id: str, months: int) -> List[float]:
    """
    Returns the last `months` monthly sales totals as a list, oldest first.
    Months with no sales are filled with 0.
    """
    today = date.today()
    start = date(today.year, today.month, 1) - _month_delta(months)

    rows = (
        db.query(
            extract("year",  SalesTransaction.transaction_date).label("yr"),
            extract("month", SalesTransaction.transaction_date).label("mo"),
            func.sum(SalesTransaction.quantity).label("qty"),
        )
        .filter(
            SalesTransaction.product_id == product_id,
            SalesTransaction.transaction_date >= start,
        )
        .group_by("yr", "mo")
        .order_by("yr", "mo")
        .all()
    )

    # Build a dict year-month → qty
    sales_map: Dict[Tuple[int, int], float] = {
        (int(r.yr), int(r.mo)): float(r.qty) for r in rows
    }

    # Fill every month in range
    history: List[float] = []
    cursor = start
    for _ in range(months):
        key = (cursor.year, cursor.month)
        history.append(sales_map.get(key, 0.0))
        cursor = _next_month(cursor)

    return history


def _wma(product_id: str, history: List[float], window: int,
         method_label: str = "WMA") -> ForecastResult:
    """Weighted Moving Average with linearly increasing weights."""
    data = history[-window:] if len(history) >= window else history
    n    = len(data)
    weights = list(range(1, n + 1))          # [1, 2, 3, …, n]
    total_w = sum(weights)

    forecast = sum(w * d for w, d in zip(weights, data)) / total_w

    mape = _calc_mape(history, window, _wma_predict)

    return ForecastResult(
        product_id=product_id,
        forecast_next_period=round(forecast, 2),
        mape=mape,
        method_used=method_label,
        monthly_history=history,
    )


def _holt_winters(product_id: str, history: List[float],
                  fallback_window: int) -> ForecastResult:
    """
    Holt-Winters Triple Exponential Smoothing.

    Combines level, trend, and seasonal components, each smoothed by a
    parameter (alpha, beta, gamma) optimized automatically by statsmodels.
    Requires at least 24 months of data (2 full seasonal cycles) for a
    reliable fit. Falls back to plain WMA on any failure such as library
    import errors, numerical convergence issues, or degenerate sales
    patterns (e.g., long stretches of zeros).
    """
    try:
        import warnings
        from statsmodels.tsa.holtwinters import ExponentialSmoothing

        # statsmodels can emit convergence/ConvergenceWarning noise; suppress them.
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")

            model = ExponentialSmoothing(
                history,
                seasonal_periods=12,
                trend="add",
                seasonal="add",
                initialization_method="estimated",
            )
            fit = model.fit(optimized=True)

            # One-step-ahead forecast for the next month.
            forecast_value = float(fit.forecast(steps=1)[0])

            # In-sample MAPE based on fitted values.
            fitted = list(fit.fittedvalues)
            errors: List[float] = []
            for actual, predicted in zip(history, fitted):
                if actual != 0:
                    errors.append(abs(actual - float(predicted)) / actual)
            mape = round(sum(errors) / len(errors) * 100, 4) if errors else None

        return ForecastResult(
            product_id=product_id,
            forecast_next_period=round(max(forecast_value, 0.0), 2),
            mape=mape,
            method_used="Holt-Winters",
            monthly_history=history,
        )
    except Exception:
        # Any failure (missing library, convergence error, etc.) → fallback to WMA.
        # Log so silent degradation from HW → WMA is observable.
        logger.exception("[Forecast] Holt-Winters failed for product %s — falling back to WMA",
                         product_id)
        return _wma(product_id, history, fallback_window,
                    method_label="WMA (HW fallback)")


def _sma(product_id: str, history: List[float], window: int) -> ForecastResult:
    """Simple Moving Average."""
    data = history[-window:] if len(history) >= window else history
    forecast = sum(data) / len(data)

    mape = _calc_mape(history, window, _sma_predict)

    return ForecastResult(
        product_id=product_id,
        forecast_next_period=round(forecast, 2),
        mape=mape,
        method_used="SMA",
        monthly_history=history,
    )


# ── MAPE helpers ──────────────────────────────────────────────────────────────

def _calc_mape(history, window, predict_fn) -> Optional[float]:
    """Rolling MAPE over the last (window+1) … last observations."""
    errors = []
    for t in range(window, len(history)):
        actual    = history[t]
        lookback  = history[t - window: t]
        predicted = predict_fn(lookback)
        if actual != 0:
            errors.append(abs(actual - predicted) / actual)
    if not errors:
        return None
    return round(sum(errors) / len(errors) * 100, 4)


def _wma_predict(data: List[float]) -> float:
    n = len(data)
    weights = list(range(1, n + 1))
    return sum(w * d for w, d in zip(weights, data)) / sum(weights)


def _sma_predict(data: List[float]) -> float:
    return sum(data) / len(data) if data else 0.0


# ── Date utilities ────────────────────────────────────────────────────────────

def _month_delta(months: int) -> timedelta:
    """Approximate month delta (used only for query start date)."""
    return timedelta(days=months * 30)


def _next_month(d: date) -> date:
    if d.month == 12:
        return date(d.year + 1, 1, 1)
    return date(d.year, d.month + 1, 1)
