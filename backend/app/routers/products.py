from typing import List, Optional
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models.models import Category, MovementType, ProductSupplier, StockMovement, Supplier
from app.schemas.schemas import (
    ProductCreate, ProductOut, ProductUpdate, StockAdjustPayload,
    ProductSupplierCreate, ProductSupplierOut, ProductDefaultsUpdate,
    StockMovementOut, Page,
)
from app.routers.utils import get_product_or_404, record_movement
from app.services.dss_engine import run_dss_background

router = APIRouter(prefix="/products", tags=["Products"])


@router.get("/", response_model=List[ProductOut])
def list_products(
    category_id: Optional[str] = Query(None),
    abc_category: Optional[str] = Query(None, pattern="^[ABCabc]$"),
    q: Optional[str] = Query(None, description="Search by name or SKU (case-insensitive)"),
    supplier_id: Optional[str] = Query(
        None,
        description="Filter produk yang terhubung ke supplier ini "
                    "(via tabel product_suppliers). Dipakai oleh form PO supaya "
                    "user hanya bisa memilih produk yang memang dijual supplier yang dipilih.",
    ),
    db: Session = Depends(get_db),
):
    from app.models.models import Product, ProductSupplier
    query = db.query(Product)
    if category_id:
        query = query.filter(Product.category_id == category_id)
    if abc_category:
        query = query.filter(Product.abc_category == abc_category.upper())
    if q:
        like = f"%{q}%"
        query = query.filter(
            Product.name.ilike(like) | Product.sku.ilike(like)
        )
    if supplier_id:
        # Inner join ke product_suppliers untuk return hanya produk yang
        # terhubung ke supplier ini. distinct() supaya tidak duplikat kalau
        # ada multiple link (jarang, tapi defensive).
        query = query.join(
            ProductSupplier, ProductSupplier.product_id == Product.id
        ).filter(ProductSupplier.supplier_id == supplier_id).distinct()
    return query.all()


@router.get("/{product_id}", response_model=ProductOut)
def get_product(product_id: str, db: Session = Depends(get_db)):
    return get_product_or_404(db, product_id)


@router.post("/", response_model=ProductOut, status_code=201)
def create_product(payload: ProductCreate, db: Session = Depends(get_db)):
    from app.models.models import Product
    if not db.query(Category).filter(Category.id == payload.category_id).first():
        raise HTTPException(status_code=404, detail="Category not found")
    if db.query(Product).filter(Product.sku == payload.sku).first():
        raise HTTPException(status_code=409, detail="SKU already exists")

    product = Product(**payload.model_dump())
    db.add(product)
    db.commit()
    db.refresh(product)
    return product


@router.patch("/{product_id}", response_model=ProductOut)
def update_product(product_id: str, payload: ProductUpdate, db: Session = Depends(get_db)):
    product = get_product_or_404(db, product_id)
    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(product, field, value)
    db.commit()
    db.refresh(product)
    return product


@router.delete("/{product_id}", status_code=204)
def delete_product(product_id: str, db: Session = Depends(get_db)):
    from app.models.models import Product, SalesTransaction, InboundDetail

    product = get_product_or_404(db, product_id)

    # Proteksi: produk dengan transaksi penjualan tidak boleh di-delete keras
    # (audit trail integrity). Pemilik bisa hapus stok ke 0 sebagai workaround.
    n_sales = db.query(SalesTransaction).filter(
        SalesTransaction.product_id == product_id
    ).count()
    if n_sales > 0:
        raise HTTPException(
            status_code=400,
            detail=f"Produk ini punya {n_sales} transaksi penjualan. "
                   f"Tidak dapat dihapus untuk menjaga integritas audit trail."
        )

    n_inbound = db.query(InboundDetail).filter(
        InboundDetail.product_id == product_id
    ).count()
    if n_inbound > 0:
        raise HTTPException(
            status_code=400,
            detail=f"Produk ini punya {n_inbound} entri pesanan masuk. "
                   f"Tidak dapat dihapus untuk menjaga integritas audit trail."
        )

    # DSSCalculation, ProductTrend, StockMovement, ProductSupplier akan ikut
    # ter-cascade-delete via relationship config di model.
    db.delete(product)
    db.commit()


@router.patch("/{product_id}/defaults", response_model=ProductOut)
def update_product_defaults(
    product_id: str, payload: ProductDefaultsUpdate, db: Session = Depends(get_db)
):
    """Update per-product DSS defaults: ordering cost S and/or lead time."""
    product = get_product_or_404(db, product_id)
    for field, value in payload.model_dump(exclude_none=True).items():
        setattr(product, field, value)
    db.commit()
    db.refresh(product)
    return product


@router.get("/{product_id}/suppliers", response_model=List[ProductSupplierOut])
def list_product_suppliers(product_id: str, db: Session = Depends(get_db)):
    get_product_or_404(db, product_id)
    return db.query(ProductSupplier).filter(ProductSupplier.product_id == product_id).all()


@router.post("/{product_id}/suppliers", response_model=ProductSupplierOut, status_code=201)
def add_product_supplier(
    product_id: str, payload: ProductSupplierCreate, db: Session = Depends(get_db)
):
    get_product_or_404(db, product_id)
    if not db.query(Supplier).filter(Supplier.id == payload.supplier_id).first():
        raise HTTPException(status_code=404, detail="Supplier not found")
    existing = db.query(ProductSupplier).filter(
        ProductSupplier.product_id == product_id,
        ProductSupplier.supplier_id == payload.supplier_id,
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="Supplier already linked to this product")
    if payload.is_primary:
        db.query(ProductSupplier).filter(
            ProductSupplier.product_id == product_id,
            ProductSupplier.is_primary == 1,
        ).update({"is_primary": 0})
    link = ProductSupplier(
        product_id=product_id,
        supplier_id=payload.supplier_id,
        is_primary=payload.is_primary,
        notes=payload.notes,
    )
    db.add(link)
    db.commit()
    db.refresh(link)
    return link


@router.patch("/{product_id}/suppliers/{supplier_id}", response_model=ProductSupplierOut)
def set_supplier_primary(
    product_id: str, supplier_id: str, db: Session = Depends(get_db)
):
    """Mark a supplier as the primary supplier for this product."""
    link = db.query(ProductSupplier).filter(
        ProductSupplier.product_id == product_id,
        ProductSupplier.supplier_id == supplier_id,
    ).first()
    if not link:
        raise HTTPException(status_code=404, detail="Link not found")
    db.query(ProductSupplier).filter(
        ProductSupplier.product_id == product_id,
        ProductSupplier.is_primary == 1,
    ).update({"is_primary": 0})
    link.is_primary = 1  # type: ignore[assignment]
    db.commit()
    db.refresh(link)
    return link


@router.delete("/{product_id}/suppliers/{supplier_id}", status_code=204)
def remove_product_supplier(
    product_id: str, supplier_id: str, db: Session = Depends(get_db)
):
    link = db.query(ProductSupplier).filter(
        ProductSupplier.product_id == product_id,
        ProductSupplier.supplier_id == supplier_id,
    ).first()
    if not link:
        raise HTTPException(status_code=404, detail="Link not found")
    db.delete(link)
    db.commit()


@router.get("/{product_id}/movements", response_model=Page[StockMovementOut])
def list_product_movements(
    product_id: str,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=500),
    db: Session = Depends(get_db),
):
    get_product_or_404(db, product_id)
    q = (
        db.query(StockMovement)
        .options(joinedload(StockMovement.product))
        .filter(StockMovement.product_id == product_id)
        .order_by(StockMovement.created_at.desc())
    )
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


@router.patch("/{product_id}/adjust-stock", response_model=ProductOut)
def adjust_stock(
    product_id: str,
    payload: StockAdjustPayload,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
):
    product = get_product_or_404(db, product_id)
    new_stock = product.current_stock + payload.adjustment  # type: ignore[operator]
    if new_stock < 0:
        raise HTTPException(
            status_code=400,
            detail=f"Adjustment would result in negative stock ({new_stock})",
        )
    stock_before = product.current_stock
    product.current_stock = new_stock  # type: ignore[assignment]
    record_movement(
        db,
        product_id=product.id,
        movement_type=MovementType.ADJUSTMENT,
        quantity=payload.adjustment,
        stock_before=stock_before,  # type: ignore[arg-type]
        stock_after=new_stock,      # type: ignore[arg-type]
        notes=payload.reason or f"Penyesuaian stok {payload.adjustment:+d}",
    )
    db.commit()
    db.refresh(product)
    background_tasks.add_task(run_dss_background, [str(product.id)])
    return product
