from datetime import date, timedelta
from decimal import Decimal
from typing import List
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db
from app.services.dss_engine import run_full_dss, run_dss_for_product, apply_growth_adjustment
from app.services.forecasting import forecast_product
from app.services.eoq import calculate_eoq
from app.services.rop_safety_stock import calculate_rop_and_ss, _demand_stats, _lead_time_stats
from app.services.historical_analysis import analyze_product
from app.models.models import DSSCalculation, Product, DSSParameters, SalesTransaction
from app.schemas.schemas import DSSOutputSchema, DSSCalculationOut, DSSParametersOut, DSSParametersUpdate

router = APIRouter(prefix="/dss", tags=["DSS"])


@router.post("/run", response_model=List[DSSOutputSchema])
def trigger_full_dss(db: Session = Depends(get_db)):
    """
    Run the complete DSS pipeline for all products:
    ABC → Forecasting → EOQ → ROP/SS.
    Results are saved to dss_calculations.
    """
    results = run_full_dss(db)
    return [r.__dict__ for r in results]


@router.post("/run/{product_id}", response_model=DSSOutputSchema)
def trigger_dss_for_product(product_id: str, db: Session = Depends(get_db)):
    """Run the DSS pipeline for a single product."""
    try:
        result = run_dss_for_product(db, product_id)
        return result.__dict__
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/calculations", response_model=List[DSSCalculationOut])
def get_latest_calculations(db: Session = Depends(get_db)):
    """Return the most recent DSS calculation for each product."""
    subq = (
        db.query(
            DSSCalculation.product_id,
            func.max(DSSCalculation.calculated_at).label("max_ts"),
        )
        .group_by(DSSCalculation.product_id)
        .subquery()
    )
    latest = (
        db.query(DSSCalculation)
        .join(
            subq,
            (DSSCalculation.product_id == subq.c.product_id)
            & (DSSCalculation.calculated_at == subq.c.max_ts),
        )
        .all()
    )
    return latest


@router.get("/calculations/{product_id}", response_model=List[DSSCalculationOut])
def get_product_calculations(
    product_id: str, limit: int = 10, db: Session = Depends(get_db)
):
    """Return the calculation history for a specific product."""
    calcs = (
        db.query(DSSCalculation)
        .filter(DSSCalculation.product_id == product_id)
        .order_by(DSSCalculation.calculated_at.desc())
        .limit(limit)
        .all()
    )
    return calcs


@router.get("/detail/{product_id}", summary="Full DSS calculation breakdown for one product")
def get_dss_detail(product_id: str, db: Session = Depends(get_db)):
    from app.models.models import ProductTrend

    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    # ── ABC — read stored category; compute usage value inline (no DB writes) ──
    one_year_ago = date.today() - timedelta(days=365)
    annual_qty = (
        db.query(func.coalesce(func.sum(SalesTransaction.quantity), 0))
        .filter(
            SalesTransaction.product_id == product_id,
            SalesTransaction.transaction_date >= one_year_ago,
        )
        .scalar() or 0
    )
    annual_usage_value = float(annual_qty) * float(product.unit_price)  # type: ignore[arg-type]

    # ── Forecast ─────────────────────────────────────────────────────────────
    fc = forecast_product(db, product_id)

    # ── Historical trend ─────────────────────────────────────────────────────
    hist = analyze_product(db, product_id)
    data_months  = hist.total_months if hist and hist.total_months else 0
    insufficient = data_months < 3  # MIN_HISTORY_MONTHS

    monthly_forecast = apply_growth_adjustment(fc.forecast_next_period, hist, insufficient)

    # ── EOQ — use historical average annual demand (matches engine logic) ─────
    if hist and hist.avg_monthly_demand > 0:
        annual_demand = hist.avg_monthly_demand * 12
        if not insufficient and hist.trend_direction == "GROWING" and hist.yoy_growth_rate:
            annual_demand *= (1 + hist.yoy_growth_rate)
    else:
        annual_demand = monthly_forecast * 12

    eoq_result = calculate_eoq(db, product_id, annual_demand)

    # ── ROP & SS ─────────────────────────────────────────────────────────────
    std_monthly = hist.demand_std_monthly if hist else None
    rop_result  = calculate_rop_and_ss(db, product_id, monthly_forecast, demand_std_monthly=std_monthly)

    # ── Lead times & daily demand ────────────────────────────────────────────
    avg_lt,    max_lt    = _lead_time_stats(db, product_id)
    avg_daily, max_daily = _demand_stats(db, product_id, monthly_forecast)

    # ── WMA weights description ───────────────────────────────────────────────
    window_map = {"Seasonal-WMA": 6, "WMA": 4, "SMA": 6}
    method_key = "Seasonal-WMA" if "Seasonal" in fc.method_used else fc.method_used.split("-")[0]
    window  = window_map.get(method_key, 6)
    weights = list(range(1, min(window, len(fc.monthly_history)) + 1))

    ss_formula = "statistical" if (std_monthly is not None and std_monthly > 0) else "minmax"

    return {
        "product": {
            "id": product.id,
            "sku": product.sku,
            "name": product.name,
            "abc_category": product.abc_category.value if product.abc_category else None,
            "unit_price": float(product.unit_price),  # type: ignore[arg-type]
            "holding_cost": float(product.holding_cost),  # type: ignore[arg-type]
            "current_stock": product.current_stock,
        },
        "abc": {
            "category": product.abc_category.value if product.abc_category else "–",
            "annual_usage_value": annual_usage_value,
            "cumulative_pct": None,  # only computed during full DSS run
        },
        "forecast": {
            "method": fc.method_used,
            "forecast_next_period": round(fc.forecast_next_period, 2),
            "forecast_adjusted": round(monthly_forecast, 2),
            "mape": round(fc.mape, 4) if fc.mape is not None else None,
            "history_12m": fc.monthly_history[-12:],
            "wma_weights": weights,
        },
        "eoq": {
            "annual_demand": round(annual_demand, 2),
            "ordering_cost": round(eoq_result.ordering_cost, 2),
            "holding_cost": round(eoq_result.holding_cost, 2),
            "eoq": eoq_result.eoq,
            "orders_per_year": round(eoq_result.orders_per_year, 2),
            "total_annual_cost": round(eoq_result.total_annual_cost, 2),
        },
        "safety_stock": {
            "avg_daily_demand": round(avg_daily, 4),
            "max_daily_demand": round(max_daily, 4),
            "avg_lead_time": round(avg_lt, 1),
            "max_lead_time": round(max_lt, 1),
            "demand_std_monthly": round(std_monthly, 2) if std_monthly else None,
            "safety_stock": rop_result.safety_stock,
            "formula_used": ss_formula,
        },
        "rop": {
            "rop": rop_result.rop,
            "avg_daily_demand": round(avg_daily, 4),
            "avg_lead_time": round(avg_lt, 1),
            "safety_stock": rop_result.safety_stock,
        },
        "trend": {
            "direction": hist.trend_direction if hist else None,
            "yoy_growth_rate": hist.yoy_growth_rate if hist else None,
            "demand_cv": hist.demand_cv if hist else None,
            "peak_month": hist.peak_month if hist else None,
            "low_month": hist.low_month if hist else None,
            "avg_monthly_demand": hist.avg_monthly_demand if hist else None,
            "demand_std_monthly": hist.demand_std_monthly if hist else None,
            "total_months": hist.total_months if hist else None,
        } if hist else None,
        "status": rop_result.status,
        "insufficient_data": insufficient,
        "data_months": data_months,
    }


@router.get("/parameters", response_model=DSSParametersOut, summary="Get DSS buffer parameters")
def get_parameters(db: Session = Depends(get_db)):
    row = db.query(DSSParameters).filter(DSSParameters.id == 1).first()
    if row is None:
        row = DSSParameters(id=1)
        db.add(row)
        db.commit()
        db.refresh(row)
    return row


@router.patch("/parameters", response_model=DSSParametersOut, summary="Update DSS buffer parameters")
def update_parameters(payload: DSSParametersUpdate, db: Session = Depends(get_db)):
    row = db.query(DSSParameters).filter(DSSParameters.id == 1).first()
    if row is None:
        row = DSSParameters(id=1)
        db.add(row)
        db.flush()

    # Validasi upper bound: kolom DB pakai Numeric(5,3) untuk multiplier
    # (max 99.999) dan Numeric(6,2) untuk lead_time_buffer_days (max 9999.99).
    # Tanpa guard ini, nilai >99.999 akan crash sebagai NumericValueOutOfRange.
    if payload.lead_time_buffer_days is not None:
        if not (0 <= payload.lead_time_buffer_days <= 365):
            raise HTTPException(
                status_code=422,
                detail="lead_time_buffer_days must be between 0 and 365",
            )
        row.lead_time_buffer_days = Decimal(str(payload.lead_time_buffer_days))  # type: ignore[assignment]
    if payload.safety_stock_multiplier is not None:
        if not (0 < payload.safety_stock_multiplier <= 50):
            raise HTTPException(
                status_code=422,
                detail="safety_stock_multiplier must be between 0 (exclusive) and 50",
            )
        row.safety_stock_multiplier = Decimal(str(payload.safety_stock_multiplier))  # type: ignore[assignment]
    if payload.service_level_z is not None:
        if not (0.5 <= payload.service_level_z <= 3.5):
            raise HTTPException(status_code=422, detail="service_level_z must be between 0.5 and 3.5")
        row.service_level_z = Decimal(str(payload.service_level_z))  # type: ignore[assignment]
    for field_name in ("abc_a_multiplier", "abc_b_multiplier", "abc_c_multiplier"):
        val = getattr(payload, field_name)
        if val is not None:
            if not (0 < val <= 50):
                raise HTTPException(
                    status_code=422,
                    detail=f"{field_name} must be between 0 (exclusive) and 50",
                )
            setattr(row, field_name, Decimal(str(val)))

    db.commit()
    db.refresh(row)
    return row


@router.get("/reorder-suggestions", summary="Products at or below ROP with suggested order qty and primary supplier")
def reorder_suggestions(db: Session = Depends(get_db)):
    from app.models.models import ProductSupplier, Supplier, ProductTrend
    from sqlalchemy import and_

    # Latest DSS calc per product
    subq = (
        db.query(
            DSSCalculation.product_id,
            func.max(DSSCalculation.calculated_at).label("max_ts"),
        )
        .group_by(DSSCalculation.product_id)
        .subquery()
    )
    calcs = (
        db.query(DSSCalculation)
        .join(subq, and_(
            DSSCalculation.product_id == subq.c.product_id,
            DSSCalculation.calculated_at == subq.c.max_ts,
        ))
        .all()
    )

    product_ids = [c.product_id for c in calcs]
    products_map = {p.id: p for p in db.query(Product).filter(Product.id.in_(product_ids)).all()}

    # Primary supplier per product (batch)
    ps_rows = (
        db.query(ProductSupplier)
        .filter(ProductSupplier.product_id.in_(product_ids), ProductSupplier.is_primary == 1)
        .all()
    )
    supplier_ids = [ps.supplier_id for ps in ps_rows]
    suppliers_map = {s.id: s for s in db.query(Supplier).filter(Supplier.id.in_(supplier_ids)).all()}
    primary_supplier_map = {ps.product_id: suppliers_map.get(ps.supplier_id) for ps in ps_rows}

    suggestions = []
    for calc in calcs:
        product = products_map.get(calc.product_id)
        if not product or not calc.rop_point or not calc.eoq_value:
            continue
        if product.current_stock > calc.rop_point:  # type: ignore[operator]
            continue

        # Coalesce SS=None ke 0 supaya perbandingan stok aman (lihat audit note).
        ss_threshold = calc.safety_stock_value or 0
        supplier = primary_supplier_map.get(calc.product_id)
        suggestions.append({
            "product_id": product.id,
            "sku": product.sku,
            "name": product.name,
            "abc_category": product.abc_category.value if product.abc_category else None,
            "current_stock": product.current_stock,
            "rop": calc.rop_point,
            "safety_stock": calc.safety_stock_value,
            "suggested_order_qty": calc.eoq_value,
            "status": "CRITICAL" if product.current_stock <= ss_threshold else "WARNING",
            "primary_supplier": {
                "id": supplier.id,
                "name": supplier.name,
                "lead_time_avg": supplier.lead_time_avg,
            } if supplier else None,
        })

    suggestions.sort(key=lambda x: (x["status"] != "CRITICAL", x["current_stock"]))
    return suggestions


@router.post("/abc", summary="Re-run ABC classification only")
def run_abc(db: Session = Depends(get_db)):
    from app.services.abc_analysis import run_abc_analysis
    results = run_abc_analysis(db)
    return [
        {
            "product_id": r.product_id,
            "sku": r.sku,
            "name": r.name,
            "annual_usage_value": float(r.annual_usage_value),
            "cumulative_pct": float(r.cumulative_pct),
            "category": r.category.value,
        }
        for r in results
    ]
