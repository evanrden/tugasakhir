import uuid
from datetime import datetime, date, timezone
from decimal import Decimal

from sqlalchemy import (
    Column, String, Integer, Numeric, Date, DateTime,
    ForeignKey, Text, Enum as SAEnum, UniqueConstraint, Index
)
from sqlalchemy.orm import relationship
from app.database import Base

import enum


# ── Enums ────────────────────────────────────────────────────────────────────

class ABCCategory(str, enum.Enum):
    A = "A"
    B = "B"
    C = "C"


class InboundStatus(str, enum.Enum):
    PENDING   = "PENDING"
    IN_TRANSIT = "IN_TRANSIT"
    ARRIVED   = "ARRIVED"
    CANCELLED = "CANCELLED"


class MovementType(str, enum.Enum):
    SALE       = "SALE"
    PURCHASE   = "PURCHASE"
    ADJUSTMENT = "ADJUSTMENT"


class CustomerType(str, enum.Enum):
    LANGGANAN = "LANGGANAN"  # Reseller tetap dengan portfolio konsisten
    UMUM      = "UMUM"       # Walk-in / pembeli kasual


# ── Helper ───────────────────────────────────────────────────────────────────

def gen_uuid() -> str:
    return str(uuid.uuid4())


# ── Tables ───────────────────────────────────────────────────────────────────

class Supplier(Base):
    __tablename__ = "suppliers"

    id             = Column(String(36), primary_key=True, default=gen_uuid)
    name           = Column(String(255), nullable=False)
    origin_country = Column(String(100), nullable=False)
    lead_time_avg  = Column(Integer, nullable=False, comment="Average lead time in days")

    inbound_orders    = relationship("InboundOrder", back_populates="supplier")
    product_suppliers = relationship("ProductSupplier", back_populates="supplier")


class Category(Base):
    __tablename__ = "categories"

    id          = Column(String(36), primary_key=True, default=gen_uuid)
    name        = Column(String(100), nullable=False, unique=True)
    description = Column(Text, nullable=True)

    products = relationship("Product", back_populates="category")


class Product(Base):
    __tablename__ = "products"

    id            = Column(String(36), primary_key=True, default=gen_uuid)
    sku           = Column(String(50), nullable=False, unique=True)
    name          = Column(String(255), nullable=False)
    category_id   = Column(String(36), ForeignKey("categories.id"), nullable=False)
    unit_price    = Column(Numeric(15, 2), nullable=False,
                           comment="Selling price per unit (IDR) — harga jual UD ke pengecer/reseller. "
                                   "Basis untuk perhitungan revenue, ABC analysis, dan total nilai stok.")
    cost_price    = Column(Numeric(15, 2), nullable=True,
                           comment="Cost price per unit (IDR) — harga beli/HPP dari supplier. "
                                   "Default basis untuk inbound_details.unit_cost.")
    abc_category  = Column(SAEnum(ABCCategory), nullable=True, comment="Auto-assigned by ABC analysis")
    current_stock = Column(Integer, nullable=False, default=0)
    holding_cost  = Column(Numeric(15, 2), nullable=False,
                           comment="Annual holding cost per unit (IDR)")

    # DSS defaults — override the averaged/fallback values used in EOQ and ROP
    default_ordering_cost  = Column(Numeric(15, 2), nullable=True,
                                    comment="Default S (ordering cost per PO) for EOQ. Overrides avg-from-orders.")
    default_lead_time_days = Column(Integer, nullable=True,
                                    comment="Default avg lead time in days for ROP. Overrides inbound history.")

    category         = relationship("Category", back_populates="products")
    # sales & inbound_details: NO cascade — delete produk dengan transaksi
    # bisnis harus diblok di handler (audit trail preservation)
    sales            = relationship("SalesTransaction", back_populates="product")
    inbound_details  = relationship("InboundDetail", back_populates="product")
    # dss_calculations & trends: cascade — derived data, akan di-recompute next DSS run
    dss_calculations = relationship("DSSCalculation", back_populates="product",
                                    cascade="all, delete-orphan")
    trends           = relationship("ProductTrend", back_populates="product",
                                    order_by="ProductTrend.calculated_at.desc()",
                                    cascade="all, delete-orphan")
    # movements: cascade — kalau produk dihapus, audit trail pasti tidak relevan lagi
    movements        = relationship("StockMovement", back_populates="product",
                                    order_by="StockMovement.created_at.desc()",
                                    cascade="all, delete-orphan")
    product_suppliers = relationship("ProductSupplier", back_populates="product",
                                     cascade="all, delete-orphan")


class InboundOrder(Base):
    __tablename__ = "inbound_orders"

    id            = Column(String(36), primary_key=True, default=gen_uuid)
    supplier_id   = Column(String(36), ForeignKey("suppliers.id"), nullable=False)
    order_date    = Column(Date, nullable=False, default=date.today)
    arrival_date  = Column(Date, nullable=True)
    ordering_cost = Column(Numeric(15, 2), nullable=False,
                           comment="Ordering cost for this purchase order (IDR)")
    status        = Column(SAEnum(InboundStatus), nullable=False, default=InboundStatus.PENDING)

    supplier = relationship("Supplier", back_populates="inbound_orders")
    details  = relationship("InboundDetail", back_populates="inbound_order",
                            cascade="all, delete-orphan")


class InboundDetail(Base):
    __tablename__ = "inbound_details"

    id               = Column(String(36), primary_key=True, default=gen_uuid)
    inbound_id       = Column(String(36), ForeignKey("inbound_orders.id"), nullable=False)
    product_id       = Column(String(36), ForeignKey("products.id"), nullable=False)
    quantity_ordered = Column(Integer, nullable=False)
    unit_cost        = Column(Numeric(15, 2), nullable=True,
                              comment="Harga beli per unit untuk PO ini (IDR). Snapshot saat PO "
                                      "dibuat — default mengacu ke products.cost_price.")

    inbound_order = relationship("InboundOrder", back_populates="details")
    product       = relationship("Product", back_populates="inbound_details")


class Customer(Base):
    """
    Customer (pembeli). Dua tipe:
      • LANGGANAN — reseller tetap dengan codename LGN-001 .. LGN-050
      • UMUM      — placeholder bersama untuk walk-in (UMU-000)
    """
    __tablename__ = "customers"

    id        = Column(String(36), primary_key=True, default=gen_uuid)
    code      = Column(String(20), nullable=False, unique=True,
                       comment="Codename anonim, e.g. LGN-001, UMU-000")
    name      = Column(String(255), nullable=False,
                       comment="Display name, e.g. 'LGN-001 (Toko Kelontong)'")
    type      = Column(SAEnum(CustomerType), nullable=False, default=CustomerType.UMUM)
    is_active = Column(Integer, nullable=False, default=1,
                       comment="1 = aktif, 0 = nonaktif (sembunyikan dari dropdown)")

    sales = relationship("SalesTransaction", back_populates="customer")


class SalesTransaction(Base):
    __tablename__ = "sales_transactions"

    id               = Column(String(36), primary_key=True, default=gen_uuid)
    product_id       = Column(String(36), ForeignKey("products.id"), nullable=False, index=True)
    customer_id      = Column(String(36), ForeignKey("customers.id", ondelete="SET NULL"),
                              nullable=True, index=True,
                              comment="Customer pembeli (nullable untuk data lama tanpa customer)")
    quantity         = Column(Integer, nullable=False)
    transaction_date = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), index=True)

    product  = relationship("Product", back_populates="sales")
    customer = relationship("Customer", back_populates="sales")

    __table_args__ = (
        Index("ix_sales_product_date", "product_id", "transaction_date"),
        Index("ix_sales_customer_date", "customer_id", "transaction_date"),
    )


class DSSCalculation(Base):
    """Stores the most recent DSS output per product per run."""
    __tablename__ = "dss_calculations"

    id                   = Column(String(36), primary_key=True, default=gen_uuid)
    product_id           = Column(String(36), ForeignKey("products.id"), nullable=False, index=True)
    forecast_next_period = Column(Numeric(15, 2), nullable=True,
                                  comment="Forecasted demand for next period (units)")
    eoq_value            = Column(Integer, nullable=True,
                                  comment="Economic Order Quantity (units)")
    safety_stock_value   = Column(Integer, nullable=True,
                                  comment="Safety Stock (units)")
    rop_point            = Column(Integer, nullable=True,
                                  comment="Reorder Point (units)")
    mape                 = Column(Numeric(10, 4), nullable=True,
                                  comment="Mean Absolute Percentage Error of forecast (allow >100% for slow-movers)")
    calculated_at        = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), index=True)

    product = relationship("Product", back_populates="dss_calculations")


class ProductTrend(Base):
    """Stores historical trend analysis per product, populated by DSS engine."""
    __tablename__ = "product_trends"

    id                   = Column(String(36), primary_key=True, default=gen_uuid)
    product_id           = Column(String(36), ForeignKey("products.id"), nullable=False, index=True)
    calculated_at        = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc))

    avg_monthly_demand   = Column(Numeric(12, 2), nullable=True,
                                  comment="Mean monthly demand over analysis window")
    demand_std_monthly   = Column(Numeric(12, 2), nullable=True,
                                  comment="Std dev of monthly demand (drives statistical SS)")
    demand_cv            = Column(Numeric(8, 4), nullable=True,
                                  comment="Coefficient of variation = std/mean (demand predictability)")
    yoy_growth_rate      = Column(Numeric(8, 4), nullable=True,
                                  comment="Year-over-year growth rate (decimal, e.g. 0.12 = 12%)")
    trend_direction      = Column(String(20), nullable=True,
                                  comment="GROWING / STABLE / DECLINING")
    trend_slope          = Column(Numeric(10, 4), nullable=True,
                                  comment="Linear regression slope in units/month")
    peak_month           = Column(Integer, nullable=True,
                                  comment="Calendar month (1-12) with highest avg sales")
    low_month            = Column(Integer, nullable=True,
                                  comment="Calendar month (1-12) with lowest avg sales")
    seasonality_strength = Column(Numeric(6, 4), nullable=True,
                                  comment="0-1 measure of seasonal variation strength")
    total_months         = Column(Integer, nullable=True,
                                  comment="Months of data used in analysis")

    product = relationship("Product", back_populates="trends")


class ProductSupplier(Base):
    """
    Links a product to one or more suppliers.
    is_primary=True marks the default supplier used for DSS lead-time fallback.
    """
    __tablename__ = "product_suppliers"
    __table_args__ = (UniqueConstraint("product_id", "supplier_id", name="uq_product_supplier"),)

    id          = Column(String(36), primary_key=True, default=gen_uuid)
    product_id  = Column(String(36), ForeignKey("products.id", ondelete="CASCADE"), nullable=False)
    supplier_id = Column(String(36), ForeignKey("suppliers.id", ondelete="CASCADE"), nullable=False)
    is_primary  = Column(Integer, nullable=False, default=1, comment="1 = primary supplier for this product")
    notes       = Column(String(200), nullable=True)

    product  = relationship("Product", back_populates="product_suppliers")
    supplier = relationship("Supplier", back_populates="product_suppliers")


class DSSParameters(Base):
    """
    Singleton row (id=1) storing tunable DSS buffer parameters.
    All multipliers apply on top of the base formula result.
    """
    __tablename__ = "dss_parameters"

    id                      = Column(Integer, primary_key=True, default=1)
    # Lead time buffer: extra days added to both avg and max lead time
    lead_time_buffer_days   = Column(Numeric(6, 2),  nullable=False, default=0.0)
    # Global safety stock multiplier applied after all other calculations
    safety_stock_multiplier = Column(Numeric(5, 3),  nullable=False, default=1.0)
    # Z-score for statistical SS: 1.28=90%, 1.65=95%, 2.05=98%, 2.33=99%
    service_level_z         = Column(Numeric(5, 3),  nullable=False, default=1.65)
    # Per-ABC-class SS multipliers (applied before global multiplier)
    abc_a_multiplier        = Column(Numeric(5, 3),  nullable=False, default=1.5)
    abc_b_multiplier        = Column(Numeric(5, 3),  nullable=False, default=1.2)
    abc_c_multiplier        = Column(Numeric(5, 3),  nullable=False, default=1.0)
    updated_at              = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))


class StockMovement(Base):
    """Audit log of every stock change: sales, purchases, and manual adjustments."""
    __tablename__ = "stock_movements"

    id            = Column(String(36), primary_key=True, default=gen_uuid)
    product_id    = Column(String(36), ForeignKey("products.id", ondelete="CASCADE"), nullable=False, index=True)
    movement_type = Column(SAEnum(MovementType), nullable=False)
    quantity      = Column(Integer, nullable=False, comment="Positive = in, negative = out")
    stock_before  = Column(Integer, nullable=False)
    stock_after   = Column(Integer, nullable=False)
    reference_id  = Column(String(36), nullable=True, comment="ID of the triggering transaction")
    notes         = Column(String(200), nullable=True)
    created_at    = Column(DateTime, nullable=False, default=lambda: datetime.now(timezone.utc), index=True)

    product = relationship("Product", back_populates="movements")
