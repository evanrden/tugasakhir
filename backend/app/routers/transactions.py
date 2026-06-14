from datetime import date
from typing import Optional
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.database import get_db
from app.models.models import SalesTransaction, Product, InboundOrder, InboundDetail, MovementType
from app.schemas.schemas import (
    SalesTransactionCreate, SalesTransactionOut, SalesTransactionUpdate,
    InboundOrderCreate, InboundOrderOut, InboundOrderUpdate, InboundOrderEdit,
    Page,
)
from app.routers.utils import record_movement
from app.services.dss_engine import run_dss_background

router = APIRouter(tags=["Transactions"])


# ── Sales ─────────────────────────────────────────────────────────────────────

sales_router = APIRouter(prefix="/sales", tags=["Sales"])


@sales_router.get("/", response_model=Page[SalesTransactionOut])
def list_sales(
    product_id: Optional[str] = None,
    date_from: Optional[date] = Query(None),
    date_to: Optional[date] = Query(None),
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
):
    q = db.query(SalesTransaction)
    if product_id:
        q = q.filter(SalesTransaction.product_id == product_id)
    if date_from:
        q = q.filter(SalesTransaction.transaction_date >= date_from)
    if date_to:
        q = q.filter(SalesTransaction.transaction_date <= date_to)
    q = q.order_by(SalesTransaction.transaction_date.desc())
    total = q.count()
    items = q.offset(skip).limit(limit).all()
    return Page(items=items, total=total, skip=skip, limit=limit)


@sales_router.delete("/{sale_id}", status_code=204)
def delete_sale(sale_id: str, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    tx = db.query(SalesTransaction).filter(SalesTransaction.id == sale_id).first()
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")

    product = db.query(Product).filter(Product.id == tx.product_id).first()
    if product:
        stock_before = product.current_stock
        product.current_stock += tx.quantity  # type: ignore[assignment]
        record_movement(
            db,
            product_id=product.id,
            movement_type=MovementType.ADJUSTMENT,
            quantity=tx.quantity,           # type: ignore[arg-type]
            stock_before=stock_before,      # type: ignore[arg-type]
            stock_after=product.current_stock,  # type: ignore[arg-type]
            reference_id=tx.id,
            notes=f"Pembatalan penjualan {tx.quantity} unit (audit ref: tx {tx.id})",
        )

    # PENTING: tidak menghapus StockMovement original (tipe SALE) — kita BIARKAN
    # sebagai jejak audit. Kalau dihapus, pembaca audit log hanya melihat
    # ADJUSTMENT +qty tanpa pasangan SALE -qty, sehingga net stok tampak tidak
    # konsisten (padahal sebenarnya saling membatalkan). Dengan keep, audit log
    # secara visual self-explanatory: SALE -qty → ADJUSTMENT +qty = net 0.

    db.delete(tx)
    db.commit()
    if product:
        background_tasks.add_task(run_dss_background, [str(product.id)])


@sales_router.patch("/{sale_id}", response_model=SalesTransactionOut)
def update_sale(sale_id: str, payload: SalesTransactionUpdate, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    tx = db.query(SalesTransaction).filter(SalesTransaction.id == sale_id).first()
    if not tx:
        raise HTTPException(status_code=404, detail="Transaction not found")

    if payload.quantity is not None and payload.quantity != tx.quantity:
        product = db.query(Product).filter(Product.id == tx.product_id).first()
        if not product:
            raise HTTPException(status_code=404, detail="Product not found")
        stock_after_reverse = product.current_stock + tx.quantity
        new_stock = stock_after_reverse - payload.quantity
        if new_stock < 0:
            raise HTTPException(status_code=400, detail="Insufficient stock for new quantity")
        stock_before = product.current_stock
        product.current_stock = new_stock  # type: ignore[assignment]
        record_movement(
            db,
            product_id=product.id,
            movement_type=MovementType.ADJUSTMENT,
            quantity=tx.quantity - payload.quantity,  # type: ignore[arg-type]
            stock_before=stock_before,  # type: ignore[arg-type]
            stock_after=new_stock,      # type: ignore[arg-type]
            reference_id=tx.id,
            notes=f"Koreksi penjualan: {tx.quantity} -> {payload.quantity} unit",
        )
        tx.quantity = payload.quantity  # type: ignore[assignment]
        background_tasks.add_task(run_dss_background, [str(product.id)])

    if payload.transaction_date is not None:
        tx.transaction_date = payload.transaction_date  # type: ignore[assignment]

    if payload.customer_id is not None:
        from app.models.models import Customer
        if not db.query(Customer).filter(Customer.id == payload.customer_id).first():
            raise HTTPException(status_code=404, detail="Customer tidak ditemukan")
        tx.customer_id = payload.customer_id  # type: ignore[assignment]

    db.commit()
    db.refresh(tx)
    return tx


@sales_router.post("/", response_model=SalesTransactionOut, status_code=201)
def record_sale(payload: SalesTransactionCreate, background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    product = db.query(Product).filter(Product.id == payload.product_id).first()
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    if product.current_stock < payload.quantity:
        raise HTTPException(status_code=400, detail="Insufficient stock")

    # Validasi customer_id jika diberikan (boleh null untuk legacy/walk-in)
    if payload.customer_id is not None:
        from app.models.models import Customer
        if not db.query(Customer).filter(Customer.id == payload.customer_id).first():
            raise HTTPException(status_code=404, detail="Customer tidak ditemukan")

    stock_before = product.current_stock
    product.current_stock -= payload.quantity  # type: ignore[assignment]

    tx = SalesTransaction(**payload.model_dump())
    db.add(tx)
    db.flush()

    record_movement(
        db,
        product_id=product.id,
        movement_type=MovementType.SALE,
        quantity=-payload.quantity,
        stock_before=stock_before,          # type: ignore[arg-type]
        stock_after=product.current_stock,  # type: ignore[arg-type]
        reference_id=tx.id,
        notes=f"Penjualan {payload.quantity} unit",
    )

    db.commit()
    db.refresh(tx)
    background_tasks.add_task(run_dss_background, [str(product.id)])
    return tx


# ── Inbound Orders ────────────────────────────────────────────────────────────

inbound_router = APIRouter(prefix="/inbound", tags=["Inbound"])


@inbound_router.get("/", response_model=Page[InboundOrderOut])
def list_inbound(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
):
    q = db.query(InboundOrder).order_by(InboundOrder.order_date.desc())
    total = q.count()
    items = q.offset(skip).limit(limit).all()
    return Page(items=items, total=total, skip=skip, limit=limit)


@inbound_router.get("/{order_id}", response_model=InboundOrderOut)
def get_inbound(order_id: str, db: Session = Depends(get_db)):
    o = db.query(InboundOrder).filter(InboundOrder.id == order_id).first()
    if not o:
        raise HTTPException(status_code=404, detail="Order not found")
    return o


@inbound_router.post("/", response_model=InboundOrderOut, status_code=201)
def create_inbound_order(payload: InboundOrderCreate, db: Session = Depends(get_db)):
    order = InboundOrder(
        supplier_id=payload.supplier_id,
        order_date=payload.order_date,
        ordering_cost=payload.ordering_cost,
        status=payload.status,
    )
    db.add(order)
    db.flush()

    for d in payload.details:
        detail = InboundDetail(
            inbound_id=order.id,
            product_id=d.product_id,
            quantity_ordered=d.quantity_ordered,
        )
        db.add(detail)

    db.commit()
    db.refresh(order)
    return order


@inbound_router.put("/{order_id}", response_model=InboundOrderOut)
def edit_inbound_order(order_id: str, payload: InboundOrderEdit, db: Session = Depends(get_db)):
    order = db.query(InboundOrder).filter(InboundOrder.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status != "PENDING":
        raise HTTPException(status_code=400, detail="Hanya purchase order berstatus PENDING yang bisa diedit")

    order.supplier_id = payload.supplier_id    # type: ignore[assignment]
    order.order_date = payload.order_date      # type: ignore[assignment]
    order.ordering_cost = payload.ordering_cost  # type: ignore[assignment]

    for d in list(order.details):  # type: ignore[arg-type]
        db.delete(d)
    db.flush()
    for d in payload.details:
        db.add(InboundDetail(inbound_id=order.id, product_id=d.product_id, quantity_ordered=d.quantity_ordered))

    db.commit()
    db.refresh(order)
    return order


@inbound_router.delete("/{order_id}", status_code=204)
def delete_inbound_order(order_id: str, db: Session = Depends(get_db)):
    """Delete a PENDING or CANCELLED inbound order. ARRIVED orders cannot be deleted."""
    order = db.query(InboundOrder).filter(InboundOrder.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")
    if order.status == "ARRIVED":
        raise HTTPException(
            status_code=400,
            detail="Purchase order yang sudah tiba tidak dapat dihapus karena stok sudah diperbarui",
        )
    for detail in list(order.details):  # type: ignore[arg-type]
        db.delete(detail)
    db.delete(order)
    db.commit()


@inbound_router.patch("/{order_id}", response_model=InboundOrderOut)
def update_inbound_order(
    order_id: str, payload: InboundOrderUpdate, background_tasks: BackgroundTasks, db: Session = Depends(get_db)
):
    order = db.query(InboundOrder).filter(InboundOrder.id == order_id).first()
    if not order:
        raise HTTPException(status_code=404, detail="Order not found")

    affected_product_ids: list[str] = []
    if payload.status == "ARRIVED" and order.status != "ARRIVED":
        for detail in order.details:
            product = db.query(Product).filter(Product.id == detail.product_id).first()
            if product:
                stock_before = product.current_stock
                product.current_stock += detail.quantity_ordered  # type: ignore[assignment]
                record_movement(
                    db,
                    product_id=product.id,
                    movement_type=MovementType.PURCHASE,
                    quantity=detail.quantity_ordered,
                    stock_before=stock_before,          # type: ignore[arg-type]
                    stock_after=product.current_stock,  # type: ignore[arg-type]
                    reference_id=order.id,
                    notes=f"Pembelian PO {str(order.id)[:8]}",
                )
                affected_product_ids.append(str(product.id))

    if payload.status:
        order.status = payload.status        # type: ignore[assignment]
    if payload.arrival_date:
        order.arrival_date = payload.arrival_date  # type: ignore[assignment]

    db.commit()
    db.refresh(order)
    if affected_product_ids:
        background_tasks.add_task(run_dss_background, affected_product_ids)
    return order
