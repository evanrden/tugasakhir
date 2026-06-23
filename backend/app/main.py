import asyncio
import logging
import os
from contextlib import asynccontextmanager
from datetime import datetime, timedelta, timezone

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.database import Base, engine, SessionLocal
from app.routers.products import router as products_router
from app.routers.suppliers import router as suppliers_router
from app.routers.categories import router as categories_router
from app.routers.customers import router as customers_router
from app.routers.transactions import sales_router, inbound_router
from app.routers.dss import router as dss_router
from app.routers.dashboard import router as dashboard_router
from app.routers.import_data import router as import_router
from app.routers.stock_movements import router as stock_movements_router
from app.routers.reports import router as reports_router

logger = logging.getLogger(__name__)

# Skip startup DSS recompute if the last calculation is newer than this.
DSS_STALENESS_THRESHOLD = timedelta(hours=6)


def _run_dss_on_startup() -> None:
    """Run the full DSS pipeline. Called in a background thread so it doesn't
    block server boot (317 products × several seconds each could take minutes
    and break health checks)."""
    from app.services.dss_engine import run_full_dss
    from app.models.models import DSSCalculation
    from sqlalchemy import func

    db = SessionLocal()
    try:
        # Skip if recent results already exist.
        latest = db.query(func.max(DSSCalculation.calculated_at)).scalar()
        if latest:
            # DB-stored datetime mungkin naive (tanpa tzinfo) tergantung driver.
            # Normalisasi ke UTC-aware supaya subtraction aman.
            latest_aware = latest if latest.tzinfo else latest.replace(tzinfo=timezone.utc)
            if (datetime.now(timezone.utc) - latest_aware) < DSS_STALENESS_THRESHOLD:
                logger.info("DSS startup recompute skipped — last run at %s (< %s ago).",
                            latest.isoformat(), DSS_STALENESS_THRESHOLD)
                return
        results = run_full_dss(db)
        logger.info("DSS startup calculation complete — %d products processed.", len(results))
    except Exception:
        logger.exception("DSS startup calculation failed")
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Tabel di-create via Alembic migration. `Base.metadata.create_all()` hanya
    # dipanggil di mode development (env var DEV_AUTO_CREATE=1) untuk first-run
    # convenience. Di production, jalankan `alembic upgrade head` saja.
    if os.getenv("DEV_AUTO_CREATE") == "1":
        Base.metadata.create_all(bind=engine)
        logger.info("DEV_AUTO_CREATE=1 — created any missing tables via Base.metadata.")
    # Schedule DSS in a background thread; don't block startup.
    asyncio.create_task(asyncio.to_thread(_run_dss_on_startup))
    yield


app = FastAPI(
    title="DSS Inventory – UD. Jaya Agung Makmur",
    description=(
        "Decision Support System for kitchenware distributor inventory management. "
        "Implements ABC Analysis, WMA Forecasting, EOQ, ROP & Safety Stock."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:3000"],   # Next.js dev server
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# Global exception handler: input pathologis (NUL byte di path param, dll.)
# yang bocor sebagai 500 ValueError dari psycopg2 — kita konversi ke 400
# supaya tidak crash & memberikan response yang konsisten.
@app.exception_handler(ValueError)
async def value_error_handler(_request: Request, exc: ValueError):
    logger.warning("ValueError dikonversi ke 400: %s", exc)
    return JSONResponse(
        status_code=400,
        content={"detail": f"Input tidak valid: {str(exc)[:200]}"},
    )

app.include_router(categories_router)
app.include_router(suppliers_router)
app.include_router(products_router)
app.include_router(customers_router)
app.include_router(sales_router)
app.include_router(inbound_router)
app.include_router(dss_router)
app.include_router(dashboard_router)
app.include_router(import_router)
app.include_router(stock_movements_router)
app.include_router(reports_router)


@app.get("/", tags=["Health"])
def root():
    return {"status": "ok", "system": "DSS Inventory UD. Jaya Agung Makmur"}
