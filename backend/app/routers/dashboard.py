"""
Dashboard Router
─────────────────
Aggregated endpoints that power the analytics UI:
  GET /dashboard/summary       → KPI cards
  GET /dashboard/abc           → ABC distribution for pie/donut chart
  GET /dashboard/alerts        → Items needing immediate action
  GET /dashboard/forecast/{id} → Monthly sales history + forecast line
  GET /dashboard/recommendations → EOQ/ROP recommendation table
"""

from typing import List, Optional
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload
from sqlalchemy import func, extract

from app.database import get_db
from app.models.models import (
    Product, SalesTransaction, InboundOrder,
    DSSCalculation, ProductTrend,
)
from app.schemas.schemas import DashboardSummary, ABCDistribution, AlertItem, ProductTrendOut

router = APIRouter(prefix="/dashboard", tags=["Dashboard"])


def _latest_calcs_query(db: Session):
    """Subquery that returns the most recent DSSCalculation per product, with product eager-loaded."""
    subq = (
        db.query(
            DSSCalculation.product_id,
            func.max(DSSCalculation.calculated_at).label("max_ts"),
        )
        .group_by(DSSCalculation.product_id)
        .subquery()
    )
    return (
        db.query(DSSCalculation)
        .join(
            subq,
            (DSSCalculation.product_id == subq.c.product_id)
            & (DSSCalculation.calculated_at == subq.c.max_ts),
        )
        .options(joinedload(DSSCalculation.product))
    )


def _latest_trends_map(db: Session, product_ids: list) -> dict:
    """Return {product_id: ProductTrend} for the latest trend per product in one query."""
    if not product_ids:
        return {}
    trend_subq = (
        db.query(
            ProductTrend.product_id,
            func.max(ProductTrend.calculated_at).label("max_ts"),
        )
        .filter(ProductTrend.product_id.in_(product_ids))
        .group_by(ProductTrend.product_id)
        .subquery()
    )
    trends = (
        db.query(ProductTrend)
        .join(
            trend_subq,
            (ProductTrend.product_id == trend_subq.c.product_id)
            & (ProductTrend.calculated_at == trend_subq.c.max_ts),
        )
        .all()
    )
    return {t.product_id: t for t in trends}


@router.get("/summary", response_model=DashboardSummary)
def get_summary(db: Session = Depends(get_db)):
    total_products = db.query(Product).count()

    total_stock_value = (
        db.query(func.sum(Product.current_stock * Product.unit_price)).scalar() or 0.0
    )

    # Count critical products using a JOIN — no per-product loop
    latest_calcs = _latest_calcs_query(db).all()
    critical = sum(
        1 for calc in latest_calcs
        if calc.product
        and calc.safety_stock_value is not None
        and calc.product.current_stock <= calc.safety_stock_value  # type: ignore[operator]
    )

    pending_orders = (
        db.query(InboundOrder)
        .filter(InboundOrder.status.in_(["PENDING", "IN_TRANSIT"]))
        .count()
    )

    return DashboardSummary(
        total_products=total_products,
        total_stock_value=float(total_stock_value),
        critical_alerts=critical,
        pending_orders=pending_orders,
    )


@router.get("/activity")
def get_activity(
    days: Optional[int] = Query(None, ge=1, le=730, description="Quick filter: 1=hari ini, 7, 30, 90, 365"),
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    db: Session = Depends(get_db),
):
    """Aktivitas penjualan dalam rentang waktu (KPI cards yang time-aware).

    Tiga cara pakai (eksklusif):
      • `?days=7`             — 7 hari terakhir, anchor ke transaksi terbaru
      • `?date_from&date_to`  — range custom
      • (tanpa parameter)     — default 30 hari terakhir

    Periode di-anchor ke tanggal transaksi terbaru di database, BUKAN ke
    `now()` — supaya seed data (yang berhenti di Mei 2026) tetap menunjukkan
    hasil yang masuk akal.
    """
    # Anchor: transaksi terbaru di DB (fallback ke now)
    latest_tx_date = db.query(func.max(SalesTransaction.transaction_date)).scalar()
    anchor = latest_tx_date or datetime.now()

    if date_from and date_to:
        period_from = date_from
        period_to = date_to
        label = f"{date_from.strftime('%d %b %Y')} – {date_to.strftime('%d %b %Y')}"
    else:
        d = days or 30
        period_to = anchor
        period_from = anchor - timedelta(days=d - 1)
        if d == 1:
            label = "Hari ini"
        else:
            label = f"{d} hari terakhir"

    base = db.query(SalesTransaction) \
        .join(Product, SalesTransaction.product_id == Product.id) \
        .filter(SalesTransaction.transaction_date >= period_from) \
        .filter(SalesTransaction.transaction_date <= period_to)

    total_revenue = base.with_entities(
        func.coalesce(func.sum(SalesTransaction.quantity * Product.unit_price), 0)
    ).scalar() or 0
    total_qty = base.with_entities(
        func.coalesce(func.sum(SalesTransaction.quantity), 0)
    ).scalar() or 0
    total_tx = base.count()
    active_customers = base.filter(SalesTransaction.customer_id.isnot(None)) \
        .with_entities(func.count(func.distinct(SalesTransaction.customer_id))).scalar() or 0

    # Top 5 produk by qty pada rentang ini
    top_products = base.with_entities(
        Product.id.label("pid"),
        Product.sku.label("sku"),
        Product.name.label("name"),
        func.sum(SalesTransaction.quantity).label("qty"),
        func.sum(SalesTransaction.quantity * Product.unit_price).label("rev"),
    ).group_by(Product.id, Product.sku, Product.name) \
     .order_by(func.sum(SalesTransaction.quantity).desc()) \
     .limit(5).all()

    return {
        "label": label,
        "period_from": period_from.isoformat(),
        "period_to": period_to.isoformat(),
        "anchor_date": anchor.isoformat(),
        "kpi": {
            "total_revenue":   float(total_revenue),
            "total_quantity":  int(total_qty),
            "total_transactions": int(total_tx),
            "active_customers":   int(active_customers),
        },
        "top_products": [
            {
                "product_id": str(r.pid),
                "sku": r.sku,
                "name": r.name,
                "quantity": int(r.qty),
                "revenue": float(r.rev),
            }
            for r in top_products
        ],
    }


@router.get("/abc", response_model=List[ABCDistribution])
def get_abc_distribution(db: Session = Depends(get_db)):
    rows = (
        db.query(
            Product.abc_category,
            func.count(Product.id).label("cnt"),
            func.sum(Product.current_stock * Product.unit_price).label("val"),
        )
        .group_by(Product.abc_category)
        .all()
    )
    return [
        ABCDistribution(
            category=r.abc_category.value if r.abc_category else "Unclassified",
            count=r.cnt,
            total_value=float(r.val or 0),
        )
        for r in rows
    ]


@router.get("/alerts", response_model=List[AlertItem])
def get_alerts(db: Session = Depends(get_db)):
    latest = _latest_calcs_query(db).all()

    alerts: List[AlertItem] = []
    for calc in latest:
        product = calc.product
        if not product:
            continue

        ss  = calc.safety_stock_value or 0
        rop = calc.rop_point or 0

        if product.current_stock <= ss:  # type: ignore[operator]
            status = "CRITICAL"
            action = "Order Now"
        elif product.current_stock <= rop:  # type: ignore[operator]
            status = "WARNING"
            action = "Review Order"
        else:
            continue   # OK – not an alert

        alerts.append(
            AlertItem(
                sku=product.sku,
                name=product.name,
                current_stock=product.current_stock,  # type: ignore[arg-type]
                safety_stock=int(ss),  # type: ignore[arg-type]
                rop=int(rop),  # type: ignore[arg-type]
                status=status,
                action_label=action,
            )
        )

    alerts.sort(key=lambda x: 0 if x.status == "CRITICAL" else 1)
    return alerts


@router.get("/forecast/{product_id}")
def get_forecast_chart(product_id: str, db: Session = Depends(get_db)):
    """
    Returns last 12 months of actual sales + the latest forecast value
    for chart rendering.
    """
    # Validate product exists supaya client tahu kalau produk salah,
    # bukan silently return empty history.
    if not db.query(Product).filter(Product.id == product_id).first():
        raise HTTPException(status_code=404, detail="Product not found")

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

    history = [{"year": int(r.yr), "month": int(r.mo), "actual": float(r.qty)} for r in rows]

    latest_calc = (
        db.query(DSSCalculation)
        .filter(DSSCalculation.product_id == product_id)
        .order_by(DSSCalculation.calculated_at.desc())
        .first()
    )

    forecast_val = float(latest_calc.forecast_next_period) if latest_calc else None  # type: ignore[arg-type]

    latest_trend = (
        db.query(ProductTrend)
        .filter(ProductTrend.product_id == product_id)
        .order_by(ProductTrend.calculated_at.desc())
        .first()
    )

    trend = ProductTrendOut.model_validate(latest_trend) if latest_trend else None

    return {"history": history, "forecast_next_period": forecast_val, "trend": trend}


@router.get("/recommendations")
def get_recommendations(db: Session = Depends(get_db)):
    """
    Returns the recommendation table: each product with its latest
    EOQ, ROP, Safety Stock, and action status.
    All product and trend data is fetched in batch — no per-row queries.
    """
    latest = _latest_calcs_query(db).all()
    if not latest:
        return []

    product_ids = [c.product_id for c in latest]
    trend_map   = _latest_trends_map(db, product_ids)

    result = []
    for calc in latest:
        product = calc.product
        if not product:
            continue

        ss    = calc.safety_stock_value or 0
        rop   = calc.rop_point or 0
        stock = product.current_stock

        if stock <= ss:  # type: ignore[operator]
            status = "CRITICAL"
        elif stock <= rop:  # type: ignore[operator]
            status = "WARNING"
        else:
            status = "OK"

        t = trend_map.get(str(product.id))

        result.append({
            "product_id": product.id,
            "sku": product.sku,
            "name": product.name,
            "abc_category": product.abc_category.value if product.abc_category else None,
            "current_stock": stock,
            "safety_stock": ss,
            "rop": rop,
            "eoq": calc.eoq_value,
            "forecast_next_period": float(calc.forecast_next_period or 0),  # type: ignore[arg-type]
            "mape": float(calc.mape) if calc.mape is not None else None,  # type: ignore[arg-type]
            "status": status,
            "calculated_at": calc.calculated_at.isoformat(),
            "trend_direction": t.trend_direction if t else None,
            "yoy_growth_rate": float(t.yoy_growth_rate) if t and t.yoy_growth_rate is not None else None,
            "demand_cv": float(t.demand_cv) if t and t.demand_cv is not None else None,
        })

    return result
