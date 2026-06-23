from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from typing import List, Optional

from pydantic import BaseModel, Field


# ── Supplier ──────────────────────────────────────────────────────────────────

class SupplierBase(BaseModel):
    name: str
    origin_country: str
    lead_time_avg: int = Field(..., gt=0, description="Average lead time in days")


class SupplierCreate(SupplierBase):
    pass


class SupplierOut(SupplierBase):
    id: str
    model_config = {"from_attributes": True}


# ── Category ──────────────────────────────────────────────────────────────────

class CategoryBase(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=2000)


class CategoryCreate(CategoryBase):
    pass


class CategoryUpdate(BaseModel):
    """Untuk PATCH — semua field optional supaya user bisa update sebagian
    field saja (misal hanya description tanpa harus kirim name lagi)."""
    name: Optional[str] = Field(default=None, min_length=1, max_length=100)
    description: Optional[str] = Field(default=None, max_length=2000)


class CategoryOut(CategoryBase):
    id: str
    model_config = {"from_attributes": True}


# ── Product ───────────────────────────────────────────────────────────────────

class ProductBase(BaseModel):
    # max_length match dengan kolom DB (lihat models.py) supaya gagal di
    # validation layer dengan pesan jelas, bukan crash 500 dari psycopg2
    # StringDataRightTruncation.
    sku: str = Field(..., min_length=1, max_length=50)
    name: str = Field(..., min_length=1, max_length=255)
    category_id: str
    unit_price: Decimal = Field(..., gt=0, description="Harga jual ke pengecer (IDR)")
    cost_price: Optional[Decimal] = Field(None, gt=0, description="Harga beli dari supplier / HPP (IDR)")
    holding_cost: Decimal = Field(..., gt=0, description="Annual holding cost per unit (IDR)")
    current_stock: int = Field(0, ge=0)


class ProductCreate(ProductBase):
    pass


class ProductUpdate(BaseModel):
    """Field-field metadata produk yang boleh di-PATCH via /products/{id}.

    `current_stock` SENGAJA TIDAK ada di sini — perubahan stok wajib lewat
    PATCH /products/{id}/adjust-stock yang menjamin audit trail (membuat
    StockMovement record) dan men-trigger recompute DSS background task.
    """
    name: Optional[str] = Field(None, min_length=1, max_length=255)
    category_id: Optional[str] = None
    unit_price: Optional[Decimal] = Field(None, gt=0)
    cost_price: Optional[Decimal] = Field(None, gt=0)
    holding_cost: Optional[Decimal] = Field(None, gt=0)


class StockAdjustPayload(BaseModel):
    adjustment: int = Field(..., description="Positive = add stock, negative = reduce")
    reason: str = Field("", max_length=200)


class ProductOut(ProductBase):
    id: str
    abc_category: Optional[str] = None
    category: Optional[CategoryOut] = None
    default_ordering_cost: Optional[Decimal] = None
    default_lead_time_days: Optional[int] = None
    model_config = {"from_attributes": True}


# ── ProductSupplier ───────────────────────────────────────────────────────────

class ProductSupplierCreate(BaseModel):
    supplier_id: str
    is_primary: int = Field(1, ge=0, le=1)
    notes: Optional[str] = Field(None, max_length=200)


class ProductSupplierOut(BaseModel):
    id: str
    product_id: str
    supplier_id: str
    is_primary: int
    notes: Optional[str] = None
    supplier: Optional[SupplierOut] = None
    model_config = {"from_attributes": True}


class ProductSupplierSetPrimary(BaseModel):
    pass  # body-less PATCH — action is fully specified by the URL


class ProductDefaultsUpdate(BaseModel):
    default_ordering_cost: Optional[Decimal] = Field(None, gt=0)
    default_lead_time_days: Optional[int] = Field(None, gt=0)


# ── Customer ──────────────────────────────────────────────────────────────────

class CustomerBase(BaseModel):
    code: str = Field(..., min_length=1, max_length=20)
    name: str
    type: str = Field(..., pattern="^(LANGGANAN|UMUM)$")
    is_active: int = 1


class CustomerCreate(CustomerBase):
    pass


class CustomerUpdate(BaseModel):
    code: Optional[str] = Field(None, min_length=1, max_length=20)
    name: Optional[str] = None
    type: Optional[str] = Field(None, pattern="^(LANGGANAN|UMUM)$")
    is_active: Optional[int] = None


class CustomerOut(CustomerBase):
    id: str
    model_config = {"from_attributes": True}


# ── Sales Transaction ─────────────────────────────────────────────────────────

class SalesTransactionBase(BaseModel):
    product_id: str
    quantity: int = Field(..., gt=0)
    transaction_date: datetime
    customer_id: Optional[str] = None


class SalesTransactionCreate(SalesTransactionBase):
    pass


class SalesTransactionOut(SalesTransactionBase):
    id: str
    model_config = {"from_attributes": True}


class SalesTransactionUpdate(BaseModel):
    quantity: Optional[int] = Field(None, gt=0)
    transaction_date: Optional[datetime] = None
    customer_id: Optional[str] = None


# ── Inbound Order ─────────────────────────────────────────────────────────────

class InboundDetailBase(BaseModel):
    product_id: str
    quantity_ordered: int = Field(..., gt=0)
    unit_cost: Optional[Decimal] = Field(None, gt=0, description="Harga beli per unit (IDR). "
                                                                 "Kosong = ambil dari products.cost_price.")


class InboundDetailCreate(InboundDetailBase):
    pass


class InboundDetailOut(InboundDetailBase):
    id: str
    model_config = {"from_attributes": True}


class InboundOrderBase(BaseModel):
    supplier_id: str
    order_date: date
    ordering_cost: Decimal = Field(..., gt=0)
    status: str = "PENDING"


class InboundOrderCreate(InboundOrderBase):
    details: List[InboundDetailCreate]


class InboundOrderUpdate(BaseModel):
    arrival_date: Optional[date] = None
    status: Optional[str] = None


class InboundOrderEdit(BaseModel):
    """Edit isi PO yang masih PENDING. Untuk update status (ARRIVED),
    gunakan endpoint PATCH dengan InboundOrderUpdate.

    Field `status` diizinkan masuk payload (frontend kadang kirim untuk
    konsistensi) tapi tidak diproses oleh handler — status change harus
    via PATCH endpoint terpisah."""
    supplier_id: str
    order_date: date
    ordering_cost: Decimal = Field(..., gt=0)
    details: List[InboundDetailCreate]
    status: Optional[str] = None       # accepted but ignored
    arrival_date: Optional[date] = None  # accepted but ignored


class InboundOrderOut(InboundOrderBase):
    id: str
    arrival_date: Optional[date] = None
    details: List[InboundDetailOut] = []
    supplier: Optional[SupplierOut] = None
    model_config = {"from_attributes": True}


# ── DSS Calculation ───────────────────────────────────────────────────────────

class DSSCalculationOut(BaseModel):
    id: str
    product_id: str
    forecast_next_period: Optional[float]
    eoq_value: Optional[int]
    safety_stock_value: Optional[int]
    rop_point: Optional[int]
    mape: Optional[float]
    calculated_at: datetime
    model_config = {"from_attributes": True}


# ── DSS Full Output (from engine) ─────────────────────────────────────────────

class DSSOutputSchema(BaseModel):
    product_id: str
    sku: str
    name: str
    abc_category: str
    current_stock: int
    forecast_next_period: float
    mape: Optional[float]
    forecast_method: str
    eoq: int
    orders_per_year: float
    total_annual_cost: float
    safety_stock: int
    rop: int
    avg_lead_time: float
    status: str
    trend_direction: Optional[str] = None
    yoy_growth_rate: Optional[float] = None
    demand_cv: Optional[float] = None
    peak_month: Optional[int] = None
    low_month: Optional[int] = None
    insufficient_data: bool = False
    data_months: int = 0


# ── Product Trend ─────────────────────────────────────────────────────────────

class ProductTrendOut(BaseModel):
    id: str
    product_id: str
    calculated_at: datetime
    avg_monthly_demand: Optional[float] = None
    demand_std_monthly: Optional[float] = None
    demand_cv: Optional[float] = None
    yoy_growth_rate: Optional[float] = None
    trend_direction: Optional[str] = None
    trend_slope: Optional[float] = None
    peak_month: Optional[int] = None
    low_month: Optional[int] = None
    seasonality_strength: Optional[float] = None
    total_months: Optional[int] = None
    model_config = {"from_attributes": True}


# ── Paginated wrapper ─────────────────────────────────────────────────────────

from typing import Generic, TypeVar
_T = TypeVar("_T")

class Page(BaseModel, Generic[_T]):
    items: List[_T]
    total: int
    skip: int
    limit: int


# ── DSS Parameters ───────────────────────────────────────────────────────────

class DSSParametersOut(BaseModel):
    lead_time_buffer_days: float
    safety_stock_multiplier: float
    service_level_z: float
    abc_a_multiplier: float
    abc_b_multiplier: float
    abc_c_multiplier: float
    updated_at: Optional[datetime] = None
    model_config = {"from_attributes": True}


class DSSParametersUpdate(BaseModel):
    lead_time_buffer_days: Optional[float] = None
    safety_stock_multiplier: Optional[float] = None
    service_level_z: Optional[float] = None
    abc_a_multiplier: Optional[float] = None
    abc_b_multiplier: Optional[float] = None
    abc_c_multiplier: Optional[float] = None




# ── Stock Movement ────────────────────────────────────────────────────────────

class StockMovementOut(BaseModel):
    id: str
    product_id: str
    movement_type: str
    quantity: int
    stock_before: int
    stock_after: int
    reference_id: Optional[str] = None
    notes: Optional[str] = None
    created_at: datetime
    product_sku: Optional[str] = None
    product_name: Optional[str] = None
    model_config = {"from_attributes": True}


# ── Dashboard ─────────────────────────────────────────────────────────────────

class DashboardSummary(BaseModel):
    total_products: int
    total_stock_value: float
    critical_alerts: int
    pending_orders: int


class ABCDistribution(BaseModel):
    category: str
    count: int
    total_value: float


class AlertItem(BaseModel):
    sku: str
    name: str
    current_stock: int
    safety_stock: int
    rop: int
    status: str
    action_label: str
