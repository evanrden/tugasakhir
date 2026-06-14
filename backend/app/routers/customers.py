from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session
from sqlalchemy import func

from app.database import get_db
from app.models.models import Customer, CustomerType, SalesTransaction, Product
from app.schemas.schemas import CustomerCreate, CustomerUpdate, CustomerOut

router = APIRouter(prefix="/customers", tags=["Customers"])


@router.get("/", response_model=List[CustomerOut])
def list_customers(
    type: Optional[str] = Query(None, pattern="^(LANGGANAN|UMUM)$"),
    is_active: Optional[int] = Query(None, ge=0, le=1),
    search: Optional[str] = None,
    db: Session = Depends(get_db),
):
    q = db.query(Customer)
    if type is not None:
        q = q.filter(Customer.type == CustomerType(type))
    if is_active is not None:
        q = q.filter(Customer.is_active == is_active)
    if search:
        like = f"%{search}%"
        q = q.filter((Customer.code.ilike(like)) | (Customer.name.ilike(like)))
    return q.order_by(Customer.code).all()


@router.get("/{customer_id}", response_model=CustomerOut)
def get_customer(customer_id: str, db: Session = Depends(get_db)):
    c = db.query(Customer).filter(Customer.id == customer_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer tidak ditemukan")
    return c


@router.get("/{customer_id}/stats")
def get_customer_stats(customer_id: str, db: Session = Depends(get_db)):
    """Detail customer + ringkasan riwayat transaksi + produk favorit."""
    c = db.query(Customer).filter(Customer.id == customer_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer tidak ditemukan")

    total_tx = db.query(SalesTransaction).filter(SalesTransaction.customer_id == customer_id).count()
    total_qty = db.query(func.coalesce(func.sum(SalesTransaction.quantity), 0)) \
                  .filter(SalesTransaction.customer_id == customer_id).scalar()
    total_revenue = db.query(func.coalesce(func.sum(SalesTransaction.quantity * Product.unit_price), 0)) \
                      .join(Product, SalesTransaction.product_id == Product.id) \
                      .filter(SalesTransaction.customer_id == customer_id).scalar()
    first_tx = db.query(func.min(SalesTransaction.transaction_date)) \
                 .filter(SalesTransaction.customer_id == customer_id).scalar()
    last_tx  = db.query(func.max(SalesTransaction.transaction_date)) \
                 .filter(SalesTransaction.customer_id == customer_id).scalar()

    # Top 5 produk favorit by total quantity
    fav = db.query(
        Product.sku, Product.name,
        func.sum(SalesTransaction.quantity).label("qty"),
        func.count(SalesTransaction.id).label("n_tx"),
    ).join(Product, SalesTransaction.product_id == Product.id) \
     .filter(SalesTransaction.customer_id == customer_id) \
     .group_by(Product.id, Product.sku, Product.name) \
     .order_by(func.sum(SalesTransaction.quantity).desc()) \
     .limit(5).all()

    return {
        "customer": {
            "id": c.id,
            "code": c.code,
            "name": c.name,
            "type": c.type.value,
            "is_active": c.is_active,
        },
        "summary": {
            "total_transactions": total_tx,
            "total_quantity": int(total_qty or 0),
            "total_revenue": float(total_revenue or 0),
            "first_transaction": first_tx.isoformat() if first_tx else None,
            "last_transaction":  last_tx.isoformat() if last_tx else None,
        },
        "favorite_products": [
            {"sku": s, "name": n, "total_quantity": int(q), "transactions": int(nt)}
            for s, n, q, nt in fav
        ],
    }


@router.get("/{customer_id}/monthly-trend")
def get_customer_monthly_trend(
    customer_id: str,
    months: int = Query(12, ge=3, le=36),
    db: Session = Depends(get_db),
):
    """Tren transaksi customer per bulan untuk N bulan terakhir.

    Periode di-anchor ke transaksi terakhir customer (bukan tanggal kalender)
    supaya customer non-aktif tetap menunjukkan tren historis-nya, bukan
    deretan bulan kosong.
    """
    c = db.query(Customer).filter(Customer.id == customer_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer tidak ditemukan")

    # Anchor ke transaksi terakhir; fallback ke today kalau belum ada transaksi.
    last_tx_date = db.query(func.max(SalesTransaction.transaction_date)) \
        .filter(SalesTransaction.customer_id == customer_id).scalar()

    from datetime import datetime, timezone
    anchor = last_tx_date or datetime.now(timezone.utc).replace(tzinfo=None)
    # Mulai dari awal bulan (months-1) bulan sebelumnya
    end_year, end_month = anchor.year, anchor.month
    # Hitung start month dengan modular arithmetic
    start_total = end_year * 12 + end_month - (months - 1)
    start_year, start_month = divmod(start_total - 1, 12)
    start_month += 1

    start_date = datetime(start_year, start_month, 1)

    rows = db.query(
        func.date_trunc("month", SalesTransaction.transaction_date).label("mo"),
        func.count(SalesTransaction.id).label("n_tx"),
        func.sum(SalesTransaction.quantity).label("qty"),
        func.sum(SalesTransaction.quantity * Product.unit_price).label("rev"),
    ).join(Product, SalesTransaction.product_id == Product.id) \
     .filter(SalesTransaction.customer_id == customer_id) \
     .filter(SalesTransaction.transaction_date >= start_date) \
     .group_by("mo") \
     .all()

    by_month = {
        (r.mo.year, r.mo.month): {
            "n_tx": int(r.n_tx),
            "quantity": int(r.qty or 0),
            "revenue": float(r.rev or 0),
        }
        for r in rows
    }

    # Build full 12-month series (fill 0 untuk bulan tanpa transaksi)
    series = []
    for i in range(months):
        m_total = start_total + i
        yr, mo = divmod(m_total - 1, 12)
        mo += 1
        stats = by_month.get((yr, mo), {"n_tx": 0, "quantity": 0, "revenue": 0.0})
        series.append({
            "year": yr,
            "month": mo,
            "label": f"{['Jan','Feb','Mar','Apr','Mei','Jun','Jul','Ags','Sep','Okt','Nov','Des'][mo-1]} {str(yr)[-2:]}",
            **stats,
        })

    return {
        "customer_id": customer_id,
        "anchor_date": anchor.isoformat(),
        "months": months,
        "series": series,
    }


@router.get("/{customer_id}/transactions")
def list_customer_transactions(
    customer_id: str,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
):
    """Paginated daftar transaksi customer + total + sum quantity & revenue."""
    c = db.query(Customer).filter(Customer.id == customer_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer tidak ditemukan")

    base = db.query(SalesTransaction).filter(SalesTransaction.customer_id == customer_id)
    total = base.count()
    rows = (
        base.join(Product, SalesTransaction.product_id == Product.id)
        .with_entities(
            SalesTransaction.id,
            SalesTransaction.transaction_date,
            SalesTransaction.quantity,
            Product.sku,
            Product.name.label("product_name"),
            Product.unit_price,
        )
        .order_by(SalesTransaction.transaction_date.desc())
        .offset(skip).limit(limit).all()
    )
    items = [
        {
            "id": r.id,
            "transaction_date": r.transaction_date.isoformat(),
            "quantity": r.quantity,
            "sku": r.sku,
            "product_name": r.product_name,
            "unit_price": float(r.unit_price),
            "subtotal": r.quantity * float(r.unit_price),
        }
        for r in rows
    ]
    return {"items": items, "total": total, "skip": skip, "limit": limit}


@router.post("/", response_model=CustomerOut, status_code=201)
def create_customer(payload: CustomerCreate, db: Session = Depends(get_db)):
    # Cek code unik
    exists = db.query(Customer).filter(Customer.code == payload.code).first()
    if exists:
        raise HTTPException(status_code=409, detail=f"Code '{payload.code}' sudah dipakai")
    c = Customer(
        code=payload.code,
        name=payload.name,
        type=CustomerType(payload.type),
        is_active=payload.is_active,
    )
    db.add(c)
    db.commit()
    db.refresh(c)
    return c


@router.patch("/{customer_id}", response_model=CustomerOut)
def update_customer(customer_id: str, payload: CustomerUpdate, db: Session = Depends(get_db)):
    c = db.query(Customer).filter(Customer.id == customer_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer tidak ditemukan")
    data = payload.model_dump(exclude_unset=True)
    if "code" in data and data["code"] != c.code:
        exists = db.query(Customer).filter(Customer.code == data["code"]).first()
        if exists:
            raise HTTPException(status_code=409, detail=f"Code '{data['code']}' sudah dipakai")
    if "type" in data:
        data["type"] = CustomerType(data["type"])
    for k, v in data.items():
        setattr(c, k, v)
    db.commit()
    db.refresh(c)
    return c


@router.delete("/{customer_id}", status_code=204)
def delete_customer(customer_id: str, db: Session = Depends(get_db)):
    c = db.query(Customer).filter(Customer.id == customer_id).first()
    if not c:
        raise HTTPException(status_code=404, detail="Customer tidak ditemukan")
    # Cegah hapus UMU-000 (placeholder walk-in shared)
    if c.code == "UMU-000":
        raise HTTPException(status_code=400, detail="UMU-000 (Pelanggan Umum) tidak dapat dihapus karena dipakai sebagai placeholder walk-in.")
    # Cek apakah masih ada transaksi terkait
    tx_count = db.query(SalesTransaction).filter(SalesTransaction.customer_id == customer_id).count()
    if tx_count > 0:
        raise HTTPException(
            status_code=400,
            detail=f"Customer ini masih punya {tx_count} transaksi. Non-aktifkan saja (set is_active=0)."
        )
    db.delete(c)
    db.commit()
