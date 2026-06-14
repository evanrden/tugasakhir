"""
Shared helpers used across multiple routers.
"""
from __future__ import annotations

from fastapi import HTTPException
from sqlalchemy.orm import Session

from app.models.models import Product, StockMovement, MovementType


def get_product_or_404(db: Session, product_id: str) -> Product:
    product = db.query(Product).filter(Product.id == product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    return product


def record_movement(
    db: Session,
    product_id,
    movement_type: MovementType,
    quantity: int,
    stock_before: int,
    stock_after: int,
    reference_id=None,
    notes: str = "",
) -> None:
    """Add a StockMovement audit row. Does not commit — caller is responsible."""
    db.add(StockMovement(
        product_id=product_id,
        movement_type=movement_type,
        quantity=quantity,
        stock_before=stock_before,
        stock_after=stock_after,
        reference_id=str(reference_id) if reference_id is not None else None,
        notes=notes,
    ))
