"""
ABC Analysis Service
────────────────────
Classifies products using the Pareto Principle:
  A → cumulative value  0 – 80%   (high-value, tight control)
  B → cumulative value 80 – 95%   (moderate value)
  C → cumulative value 95 – 100%  (low value, loose control)

Annual usage value = units_sold_last_12m × unit_price
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from typing import List

from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models.models import Product, SalesTransaction, ABCCategory


# ── Thresholds (configurable) ─────────────────────────────────────────────────
THRESHOLD_A = Decimal("0.80")
THRESHOLD_B = Decimal("0.95")


@dataclass
class ABCResult:
    product_id: str
    sku: str
    name: str
    annual_usage_value: Decimal
    cumulative_pct: Decimal
    category: ABCCategory


def run_abc_analysis(db: Session) -> List[ABCResult]:
    """
    Compute ABC classification for every product in the DB.
    Persists the `abc_category` field on each Product row.
    Returns a sorted list of ABCResult objects (A → B → C).

    Only the last 12 months of sales are used so that obsolete demand
    does not permanently lock a product into a high category.
    """
    # ── 1. Aggregate last-12-month sales per product ──────────────────────────
    one_year_ago = date.today() - timedelta(days=365)

    # Subquery: sum quantities in the rolling 12-month window per product
    sales_subq = (
        db.query(
            SalesTransaction.product_id,
            func.coalesce(func.sum(SalesTransaction.quantity), 0).label("total_qty"),
        )
        .filter(SalesTransaction.transaction_date >= one_year_ago)
        .group_by(SalesTransaction.product_id)
        .subquery()
    )

    rows = (
        db.query(
            Product.id,
            Product.sku,
            Product.name,
            Product.unit_price,
            func.coalesce(sales_subq.c.total_qty, 0).label("total_qty"),
        )
        .outerjoin(sales_subq, sales_subq.c.product_id == Product.id)
        .all()
    )

    if not rows:
        return []

    # ── 2. Compute annual usage value for each product ────────────────────────
    items = [
        {
            "product_id": r.id,
            "sku": r.sku,
            "name": r.name,
            "annual_usage_value": Decimal(str(r.total_qty)) * Decimal(str(r.unit_price)),
        }
        for r in rows
    ]

    # ── 3. Sort descending by value ───────────────────────────────────────────
    items.sort(key=lambda x: x["annual_usage_value"], reverse=True)

    total_value = sum(i["annual_usage_value"] for i in items)
    if total_value == 0:
        # No sales yet – assign C to everything
        for item in items:
            _persist_category(db, item["product_id"], ABCCategory.C)
        db.commit()
        return [
            ABCResult(
                product_id=i["product_id"],
                sku=i["sku"],
                name=i["name"],
                annual_usage_value=i["annual_usage_value"],
                cumulative_pct=Decimal("1.0"),
                category=ABCCategory.C,
            )
            for i in items
        ]

    # ── 4. Assign categories by cumulative % ─────────────────────────────────
    results: List[ABCResult] = []
    cumulative = Decimal("0")

    for item in items:
        cumulative += item["annual_usage_value"] / total_value

        if cumulative <= THRESHOLD_A:
            cat = ABCCategory.A
        elif cumulative <= THRESHOLD_B:
            cat = ABCCategory.B
        else:
            cat = ABCCategory.C

        _persist_category(db, item["product_id"], cat)

        results.append(
            ABCResult(
                product_id=item["product_id"],
                sku=item["sku"],
                name=item["name"],
                annual_usage_value=item["annual_usage_value"],
                cumulative_pct=cumulative,
                category=cat,
            )
        )

    db.commit()
    return results


def _persist_category(db: Session, product_id: str, category: ABCCategory) -> None:
    db.query(Product).filter(Product.id == product_id).update(
        {"abc_category": category}, synchronize_session="fetch"
    )
