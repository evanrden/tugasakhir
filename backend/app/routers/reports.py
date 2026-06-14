import csv
import io
from typing import List, Optional
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse, Response
from sqlalchemy.orm import Session
from sqlalchemy import extract, func, and_
from pydantic import BaseModel

from app.database import get_db
from app.models.models import SalesTransaction, Product, DSSCalculation, Category, Customer, CustomerType
from app.services.pdf_export import (
    render_sales_recap, render_stock_balance, render_overstock,
)

router = APIRouter(prefix="/reports", tags=["Reports"])


# ── Sales Recap ───────────────────────────────────────────────────────────────

class SalesRecapRow(BaseModel):
    product_id: str
    sku: str
    name: str
    abc_category: Optional[str] = None
    monthly: List[float]           # 12 elements: index 0 = Jan, 11 = Dec (qty)
    total: float                   # total qty
    monthly_revenue: List[float]   # 12 elements: monthly revenue (IDR)
    total_revenue: float           # total revenue (IDR)
    unit_price: float
    # YoY fields (populated jika ?compare=true dan tahun sebelumnya tersedia)
    prev_total: Optional[float] = None
    prev_total_revenue: Optional[float] = None
    growth_pct: Optional[float] = None      # ((curr - prev) / prev) × 100


class SalesRecapResponse(BaseModel):
    year: int
    available_years: List[int]
    products: List[SalesRecapRow]
    compare_year: Optional[int] = None      # tahun pembanding (year-1), null jika compare=false


def _aggregate_monthly_qty(db: Session, year: int) -> dict:
    """Return {product_id: [qty_jan, qty_feb, ..., qty_dec]} untuk tahun tertentu."""
    rows = db.query(
        SalesTransaction.product_id,
        extract("month", SalesTransaction.transaction_date).label("mo"),
        func.sum(SalesTransaction.quantity).label("qty"),
    ).filter(
        extract("year", SalesTransaction.transaction_date) == year
    ).group_by(SalesTransaction.product_id, "mo").all()

    agg: dict = {}
    for r in rows:
        pid = r.product_id
        if pid not in agg:
            agg[pid] = [0.0] * 12
        agg[pid][int(r.mo) - 1] += float(r.qty)
    return agg


@router.get("/sales-recap", response_model=SalesRecapResponse)
def sales_recap(
    year: Optional[int] = Query(None),
    compare: bool = Query(False, description="Sertakan kolom YoY (tahun-1) untuk perbandingan growth"),
    db: Session = Depends(get_db),
):
    years_rows = db.query(
        extract("year", SalesTransaction.transaction_date).label("yr")
    ).distinct().order_by("yr").all()
    available_years = sorted(int(r.yr) for r in years_rows)

    if not available_years:
        return SalesRecapResponse(year=year or 2026, available_years=[], products=[])

    selected_year = year or max(available_years)
    compare_year = selected_year - 1 if compare and (selected_year - 1) in available_years else None

    agg = _aggregate_monthly_qty(db, selected_year)
    prev_agg = _aggregate_monthly_qty(db, compare_year) if compare_year else {}

    # Union of product IDs (saat YoY, produk yang hanya muncul tahun lalu juga relevan)
    all_pids = set(agg.keys()) | set(prev_agg.keys())
    products = {p.id: p for p in db.query(Product).filter(Product.id.in_(list(all_pids))).all()}

    result = []
    for pid in all_pids:
        p = products.get(pid)
        if not p:
            continue
        monthly = agg.get(pid, [0.0] * 12)
        price = float(p.unit_price)  # type: ignore[arg-type]
        monthly_rev = [qty * price for qty in monthly]
        total_qty = sum(monthly)
        total_rev = sum(monthly_rev)

        prev_total_qty = sum(prev_agg.get(pid, [])) if compare_year else None
        prev_total_rev = (prev_total_qty * price) if prev_total_qty is not None else None
        growth_pct: Optional[float] = None
        if compare_year and prev_total_qty is not None:
            if prev_total_qty > 0:
                growth_pct = (total_qty - prev_total_qty) / prev_total_qty * 100.0
            elif total_qty > 0:
                growth_pct = 100.0  # naik dari 0 — tidak benar-benar infinity, cap di 100
            else:
                growth_pct = 0.0

        result.append(SalesRecapRow(
            product_id=pid,
            sku=p.sku,  # type: ignore[arg-type]
            name=p.name,  # type: ignore[arg-type]
            abc_category=p.abc_category.value if p.abc_category else None,
            monthly=monthly,
            total=total_qty,
            monthly_revenue=monthly_rev,
            total_revenue=total_rev,
            unit_price=price,
            prev_total=prev_total_qty,
            prev_total_revenue=prev_total_rev,
            growth_pct=growth_pct,
        ))

    result.sort(key=lambda x: -x.total)
    return SalesRecapResponse(
        year=selected_year,
        available_years=available_years,
        products=result,
        compare_year=compare_year,
    )


@router.get("/sales-recap/export")
def sales_recap_export(year: Optional[int] = Query(None), db: Session = Depends(get_db)):
    """Download the sales recap as a CSV file."""
    recap = sales_recap(year=year, db=db)

    buf = io.StringIO()
    writer = csv.writer(buf)

    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
              "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    header = ["SKU", "Name", "ABC"] + months + ["Total Qty"] + \
             [f"{m} Revenue" for m in months] + ["Total Revenue", "Unit Price"]
    writer.writerow(header)

    for p in recap.products:
        row = [p.sku, p.name, p.abc_category or ""] + \
              [round(q, 2) for q in p.monthly] + [round(p.total, 2)] + \
              [round(r, 2) for r in p.monthly_revenue] + \
              [round(p.total_revenue, 2), round(p.unit_price, 2)]
        writer.writerow(row)

    buf.seek(0)
    filename = f"sales_recap_{recap.year}.csv"
    return StreamingResponse(
        iter([buf.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/sales-recap/pdf")
def sales_recap_pdf(year: Optional[int] = Query(None), db: Session = Depends(get_db)):
    """Download the sales recap as a PDF file (siap cetak)."""
    recap = sales_recap(year=year, db=db)
    products_payload = [
        {
            "sku": p.sku, "name": p.name,
            "abc_category": p.abc_category,
            "monthly": p.monthly, "total": p.total,
        }
        for p in recap.products
    ]
    pdf_bytes = render_sales_recap(recap.year, products_payload)
    filename = f"Rekap-Penjualan-{recap.year}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# ── Stock Balance ─────────────────────────────────────────────────────────────

class StockBalanceProduct(BaseModel):
    product_id: str
    sku: str
    name: str
    abc_category: Optional[str] = None
    current_stock: int
    unit_price: float
    stock_value: float


class StockBalanceCategory(BaseModel):
    category_id: str
    category_name: str
    products: List[StockBalanceProduct]
    total_stock_value: float
    total_products: int


@router.get("/stock-balance", response_model=List[StockBalanceCategory])
def stock_balance(db: Session = Depends(get_db)):
    # Fetch all categories and all products in two queries, then group in Python
    categories = {cat.id: cat for cat in db.query(Category).all()}
    all_products = db.query(Product).all()

    by_cat: dict = {}
    for p in all_products:
        by_cat.setdefault(p.category_id, []).append(p)

    result = []
    for cat_id, cat in categories.items():
        prods = by_cat.get(cat_id, [])
        if not prods:
            continue

        items = []
        cat_total = 0.0
        for p in prods:
            value = float(p.unit_price) * p.current_stock  # type: ignore[arg-type,operator]
            cat_total += value
            items.append(StockBalanceProduct(
                product_id=p.id,
                sku=p.sku,
                name=p.name,
                abc_category=p.abc_category.value if p.abc_category else None,
                current_stock=p.current_stock,  # type: ignore[arg-type]
                unit_price=float(p.unit_price),  # type: ignore[arg-type]
                stock_value=value,
            ))

        items.sort(key=lambda x: -x.stock_value)
        result.append(StockBalanceCategory(
            category_id=cat.id,  # type: ignore[arg-type]
            category_name=cat.name,  # type: ignore[arg-type]
            products=items,
            total_stock_value=cat_total,
            total_products=len(items),
        ))

    result.sort(key=lambda x: -x.total_stock_value)
    return result


@router.get("/stock-balance/pdf")
def stock_balance_pdf(db: Session = Depends(get_db)):
    """Download laporan saldo stok per kategori sebagai PDF."""
    categories = stock_balance(db=db)
    payload = [
        {
            "category_name": c.category_name,
            "total_products": c.total_products,
            "total_stock_value": c.total_stock_value,
            "products": [
                {
                    "sku": p.sku, "name": p.name,
                    "abc_category": p.abc_category,
                    "current_stock": p.current_stock,
                    "unit_price": p.unit_price,
                    "stock_value": p.stock_value,
                }
                for p in c.products
            ],
        }
        for c in categories
    ]
    pdf_bytes = render_stock_balance(payload)
    from datetime import datetime
    filename = f"Saldo-Stok-{datetime.now().strftime('%Y%m%d')}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# ── Overstock ─────────────────────────────────────────────────────────────────

class OverstockItem(BaseModel):
    product_id: str
    sku: str
    name: str
    abc_category: Optional[str] = None
    current_stock: int
    eoq: int
    threshold: int
    excess_qty: int
    unit_price: float
    excess_value: float


@router.get("/overstock", response_model=List[OverstockItem])
def overstock(
    threshold_multiplier: float = Query(2.0, ge=1.0, le=10.0),
    db: Session = Depends(get_db),
):
    latest_subq = db.query(
        DSSCalculation.product_id,
        func.max(DSSCalculation.calculated_at).label("max_calc"),
    ).group_by(DSSCalculation.product_id).subquery()

    dss_rows = db.query(DSSCalculation).join(
        latest_subq,
        and_(
            DSSCalculation.product_id == latest_subq.c.product_id,
            DSSCalculation.calculated_at == latest_subq.c.max_calc,
        ),
    ).all()

    # Batch-fetch all products in one query instead of one query per DSS row
    product_ids = [d.product_id for d in dss_rows]
    products_map = {
        p.id: p for p in db.query(Product).filter(Product.id.in_(product_ids)).all()
    }

    result = []
    for dss in dss_rows:
        if not dss.eoq_value or dss.eoq_value <= 0:
            continue
        product = products_map.get(dss.product_id)
        if not product:
            continue

        threshold = int(dss.eoq_value * threshold_multiplier)  # type: ignore[operator]
        if product.current_stock <= threshold:  # type: ignore[operator]
            continue

        excess_qty = product.current_stock - threshold  # type: ignore[operator]
        result.append(OverstockItem(
            product_id=product.id,  # type: ignore[arg-type]
            sku=product.sku,  # type: ignore[arg-type]
            name=product.name,  # type: ignore[arg-type]
            abc_category=product.abc_category.value if product.abc_category else None,
            current_stock=product.current_stock,  # type: ignore[arg-type]
            eoq=dss.eoq_value,  # type: ignore[arg-type]
            threshold=threshold,
            excess_qty=excess_qty,  # type: ignore[arg-type]
            unit_price=float(product.unit_price),  # type: ignore[arg-type]
            excess_value=excess_qty * float(product.unit_price),  # type: ignore[arg-type]
        ))

    result.sort(key=lambda x: -x.excess_value)
    return result


@router.get("/overstock/pdf")
def overstock_pdf(
    threshold_multiplier: float = Query(2.0, ge=1.0, le=10.0),
    db: Session = Depends(get_db),
):
    """Download laporan overstock sebagai PDF."""
    items = overstock(threshold_multiplier=threshold_multiplier, db=db)
    payload = [
        {
            "sku": i.sku, "name": i.name,
            "abc_category": i.abc_category,
            "current_stock": i.current_stock,
            "eoq": i.eoq, "threshold": i.threshold,
            "excess_qty": i.excess_qty,
            "unit_price": i.unit_price,
            "excess_value": i.excess_value,
        }
        for i in items
    ]
    pdf_bytes = render_overstock(payload, threshold_multiplier)
    from datetime import datetime
    filename = f"Overstock-{datetime.now().strftime('%Y%m%d')}.pdf"
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


# ── Sales by Customer ─────────────────────────────────────────────────────────

class CustomerTypeBreakdown(BaseModel):
    type: str                       # "LANGGANAN" | "UMUM"
    n_customers: int                # jumlah customer dalam kelompok ini
    n_transactions: int
    total_quantity: int
    total_revenue: float
    revenue_pct: float              # persentase terhadap grand total revenue


class TopCustomerRow(BaseModel):
    customer_id: str
    code: str
    name: str
    type: str
    n_transactions: int
    total_quantity: int
    total_revenue: float


class SalesByCustomerResponse(BaseModel):
    year: Optional[int]
    available_years: List[int]
    breakdown: List[CustomerTypeBreakdown]
    top_customers: List[TopCustomerRow]    # top 20 by revenue (langganan only)
    grand_total_revenue: float


@router.get("/sales-by-customer", response_model=SalesByCustomerResponse)
def sales_by_customer(year: Optional[int] = Query(None), db: Session = Depends(get_db)):
    """Breakdown penjualan per tipe customer + top 20 langganan."""
    years_rows = db.query(
        extract("year", SalesTransaction.transaction_date).label("yr")
    ).distinct().order_by("yr").all()
    available_years = sorted(int(r.yr) for r in years_rows if r.yr is not None)

    # Filter base query by year if provided. PENTING: kita hanya hitung transaksi
    # yang punya customer_id (non-null). Transaksi lama tanpa customer_id tidak
    # masuk breakdown maupun grand_total — supaya jumlah persen tetap 100%.
    base = db.query(SalesTransaction) \
        .join(Product, SalesTransaction.product_id == Product.id) \
        .filter(SalesTransaction.customer_id.isnot(None))
    if year is not None:
        base = base.filter(extract("year", SalesTransaction.transaction_date) == year)

    # Grand total revenue dari transaksi yang ter-attribute ke customer
    grand_total = base.with_entities(
        func.coalesce(func.sum(SalesTransaction.quantity * Product.unit_price), 0)
    ).scalar() or 0
    grand_total_f = float(grand_total)

    # Breakdown per tipe (LANGGANAN vs UMUM, ignore null customer_id)
    breakdown_rows = base.join(Customer, SalesTransaction.customer_id == Customer.id) \
        .with_entities(
            Customer.type.label("ctype"),
            func.count(func.distinct(Customer.id)).label("n_cust"),
            func.count(SalesTransaction.id).label("n_tx"),
            func.coalesce(func.sum(SalesTransaction.quantity), 0).label("qty"),
            func.coalesce(func.sum(SalesTransaction.quantity * Product.unit_price), 0).label("rev"),
        ) \
        .group_by(Customer.type) \
        .all()

    breakdown = [
        CustomerTypeBreakdown(
            type=r.ctype.value if hasattr(r.ctype, "value") else str(r.ctype),
            n_customers=int(r.n_cust),
            n_transactions=int(r.n_tx),
            total_quantity=int(r.qty),
            total_revenue=float(r.rev),
            revenue_pct=(float(r.rev) / grand_total_f * 100) if grand_total_f > 0 else 0.0,
        )
        for r in breakdown_rows
    ]

    # Top 20 langganan by revenue
    top_rows = base.join(Customer, SalesTransaction.customer_id == Customer.id) \
        .filter(Customer.type == CustomerType.LANGGANAN) \
        .with_entities(
            Customer.id.label("cid"),
            Customer.code.label("code"),
            Customer.name.label("name"),
            Customer.type.label("ctype"),
            func.count(SalesTransaction.id).label("n_tx"),
            func.coalesce(func.sum(SalesTransaction.quantity), 0).label("qty"),
            func.coalesce(func.sum(SalesTransaction.quantity * Product.unit_price), 0).label("rev"),
        ) \
        .group_by(Customer.id, Customer.code, Customer.name, Customer.type) \
        .order_by(func.sum(SalesTransaction.quantity * Product.unit_price).desc()) \
        .limit(20) \
        .all()

    top_customers = [
        TopCustomerRow(
            customer_id=r.cid,
            code=r.code,
            name=r.name,
            type=r.ctype.value if hasattr(r.ctype, "value") else str(r.ctype),
            n_transactions=int(r.n_tx),
            total_quantity=int(r.qty),
            total_revenue=float(r.rev),
        )
        for r in top_rows
    ]

    return SalesByCustomerResponse(
        year=year,
        available_years=available_years,
        breakdown=breakdown,
        top_customers=top_customers,
        grand_total_revenue=grand_total_f,
    )
