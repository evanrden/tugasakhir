from typing import Optional
from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.models import StockMovement, MovementType
from app.schemas.schemas import StockMovementOut, Page

router = APIRouter(prefix="/stock-movements", tags=["Stock Movements"])


@router.get("/", response_model=Page[StockMovementOut])
def list_movements(
    product_id: Optional[str] = Query(None),
    movement_type: Optional[str] = Query(None),
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
):
    q = db.query(StockMovement).options(joinedload(StockMovement.product))

    if product_id:
        q = q.filter(StockMovement.product_id == product_id)
    if movement_type:
        # Validasi terhadap enum sebelum query — supaya invalid value
        # kembali 400 Bad Request, bukan 500 dari psycopg2.
        try:
            mt = MovementType(movement_type.upper())
        except ValueError:
            valid = [m.value for m in MovementType]
            raise HTTPException(
                status_code=400,
                detail=f"movement_type tidak valid. Pilih salah satu: {valid}"
            )
        q = q.filter(StockMovement.movement_type == mt)
    if date_from:
        q = q.filter(StockMovement.created_at >= date_from)
    if date_to:
        q = q.filter(StockMovement.created_at <= date_to)

    # Secondary sort by id untuk tie-breaking deterministik: banyak nota
    # multi-item punya created_at identik. Tanpa secondary sort, ordering
    # antar movement di timestamp sama = undefined (PostgreSQL-dependent).
    q = q.order_by(StockMovement.created_at.desc(), StockMovement.id.desc())
    total = q.count()
    rows = q.offset(skip).limit(limit).all()

    items = [
        StockMovementOut.model_validate(m).model_copy(update={
            "product_sku": m.product.sku if m.product else None,
            "product_name": m.product.name if m.product else None,
        })
        for m in rows
    ]
    return Page(items=items, total=total, skip=skip, limit=limit)


@router.get("/summary")
def get_summary(
    date_from: Optional[datetime] = Query(None),
    date_to: Optional[datetime] = Query(None),
    db: Session = Depends(get_db),
):
    """Ringkasan jumlah mutasi per tipe untuk at-a-glance KPI cards."""
    from sqlalchemy import func
    q = db.query(StockMovement.movement_type, func.count(StockMovement.id))
    if date_from:
        q = q.filter(StockMovement.created_at >= date_from)
    if date_to:
        q = q.filter(StockMovement.created_at <= date_to)
    rows = q.group_by(StockMovement.movement_type).all()

    by_type: dict[str, int] = {m.value: 0 for m in MovementType}
    for typ, count in rows:
        key = typ.value if hasattr(typ, "value") else str(typ)
        by_type[key] = int(count)

    return {
        "total": sum(by_type.values()),
        "by_type": by_type,
    }
