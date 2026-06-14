"""
Economic Order Quantity (EOQ) Service
──────────────────────────────────────
Formula:  Q* = sqrt(2 × D × S / H)

  Q* = optimal order quantity (units)
  D  = annual demand (units), injected by caller. The DSS engine derives
       this from the historical monthly average × 12 (with optional YoY
       growth adjustment for GROWING products), and only falls back to
       monthly_forecast × 12 when no sales history is available.
       Historical average is preferred because EOQ assumes a stable annual
       baseline, while a single-month forecast is more appropriate for
       short-horizon decisions (e.g. ROP).
  S  = ordering cost per order (IDR)  — from inbound_orders.ordering_cost average
  H  = annual holding cost per unit (IDR) — from products.holding_cost

Total Annual Cost (for reference):
  TAC = (D/Q)×S + (Q/2)×H
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from sqlalchemy.orm import Session
from sqlalchemy import func

from app.models.models import Product, InboundOrder, InboundDetail


@dataclass
class EOQResult:
    product_id: str
    annual_demand: float        # D (units/year, from forecast)
    ordering_cost: float        # S (IDR per order)
    holding_cost: float         # H (IDR per unit per year)
    eoq: int                    # Q* rounded up to integer
    total_annual_cost: float    # TAC at Q*
    orders_per_year: float      # D / Q*


def calculate_eoq(
    db: Session,
    product_id: str,
    annual_demand: float,      # D — injected by the DSS engine
    ordering_cost_override: Optional[float] = None,
) -> EOQResult:
    """
    Calculate EOQ for a single product.

    `annual_demand` is injected by the caller. The DSS engine derives it
    from the historical monthly average × 12 (with optional YoY growth
    adjustment), and only falls back to monthly_forecast × 12 when the
    product has no sales history.

    `ordering_cost_override` lets callers supply a custom S; otherwise the
    average historical ordering cost across all inbound orders is used.
    """
    product = db.query(Product).filter(Product.id == product_id).first()
    if product is None:
        raise ValueError(f"Product {product_id} not found")

    H = float(product.holding_cost)  # type: ignore[arg-type]
    if H <= 0:
        raise ValueError(
            f"Product {product_id} has holding_cost ≤ 0; cannot compute EOQ."
        )

    # ── Ordering cost (S) — priority: override → product default → avg-from-orders → hardcoded
    if ordering_cost_override is not None:
        S = ordering_cost_override
    elif product.default_ordering_cost is not None:
        S = float(product.default_ordering_cost)  # type: ignore[arg-type]
    else:
        S = _avg_ordering_cost(db, product_id)

    if S <= 0:
        S = 50_000.0  # IDR 50,000 per order — last-resort fallback

    D = max(annual_demand, 0.0)

    if D == 0:
        return EOQResult(
            product_id=product_id,
            annual_demand=0.0,
            ordering_cost=S,
            holding_cost=H,
            eoq=0,
            total_annual_cost=0.0,
            orders_per_year=0.0,
        )

    # ── EOQ formula ───────────────────────────────────────────────────────────
    q_star_raw = math.sqrt((2 * D * S) / H)
    q_star     = max(1, math.ceil(q_star_raw))

    tac = (D / q_star) * S + (q_star / 2) * H

    return EOQResult(
        product_id=product_id,
        annual_demand=D,
        ordering_cost=S,
        holding_cost=H,
        eoq=q_star,
        total_annual_cost=round(tac, 2),
        orders_per_year=round(D / q_star, 2),
    )


# ── Helper ────────────────────────────────────────────────────────────────────

def _avg_ordering_cost(db: Session, product_id: str) -> float:
    """
    Average ordering_cost across all inbound orders that contain this product.
    Falls back to the global average if the product has no inbound history.
    """
    result = (
        db.query(func.avg(InboundOrder.ordering_cost))
        .join(InboundDetail, InboundDetail.inbound_id == InboundOrder.id)
        .filter(InboundDetail.product_id == product_id)
        .scalar()
    )
    if result:
        return float(result)

    # Global fallback
    global_avg = db.query(func.avg(InboundOrder.ordering_cost)).scalar()
    return float(global_avg) if global_avg else 50_000.0
