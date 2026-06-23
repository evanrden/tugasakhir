"""
Database Seed Script
──────────────────────
Populates the database with the real product catalogue of UD. Jaya Agung Makmur
(kitchenware distributor, 317 products across 19 categories).

Run from backend/ directory:
    python -m scripts.seed

WARNING: _clear() deletes all existing data. Do not run in production without a backup.
"""

import sys
import os
import random
from datetime import date, datetime, timedelta
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app.database import SessionLocal, Base, engine
from app.models.models import (
    Supplier, Category, Product, InboundOrder, InboundDetail,
    SalesTransaction, DSSCalculation, ProductTrend, ABCCategory, InboundStatus,
    ProductSupplier, Customer, CustomerType,
)

# ── Seed config ───────────────────────────────────────────────────────────────
random.seed(42)
HISTORY_MONTHS = 60    # 5 years of sales history

def _months_ago(months: int) -> date:
    """Return the 1st of the calendar month N months before today."""
    today = date.today()
    total = today.year * 12 + (today.month - 1) - months
    y, m = divmod(total, 12)
    return date(y, m + 1, 1)

# Start at the 1st of the calendar month exactly HISTORY_MONTHS before today.
# (Previous version used days=HISTORY_MONTHS*30 which drifted by ~25 days
# and could generate future-dated transactions when cursor advanced past today.)
START_DATE = _months_ago(HISTORY_MONTHS)


def run():
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        _clear(db)
        suppliers  = _seed_suppliers(db)
        categories = _seed_categories(db)
        products   = _seed_products(db, categories)
        ps_count   = _seed_product_suppliers(db, products, suppliers)
        customers  = _seed_customers(db)
        orders     = _seed_inbound_orders(db, suppliers, products)
        _seed_sales(db, products, customers)
        db.commit()
        # Backfill stock_movements dari data sales + inbound yang baru saja
        # di-seed. Audit trail di halaman Mutasi Stok jadi terisi otomatis.
        movements_created = _backfill_movements(db, products)
        print(f"[OK] Seeded: {len(suppliers)} suppliers, {len(categories)} categories, "
              f"{len(products)} products, {ps_count} product-supplier links, "
              f"{len(customers)} customers, {len(orders)} inbound orders, "
              f"{movements_created:,} stock movements")
    finally:
        db.close()


def _backfill_movements(db, products) -> int:
    """Reconstruct stock_movements dari sales_transactions + inbound_details
    (ARRIVED). Reuse logic dari scripts/backfill_movements.py untuk konsistensi."""
    from scripts.backfill_movements import backfill_for_product
    total_created = 0
    print(f"  -> Backfilling stock movements for {len(products)} products...")
    for product in products:
        created, _ = backfill_for_product(db, product)
        total_created += created
    db.commit()
    print(f"  -> Generated {total_created:,} stock movements (SALE + PURCHASE)")
    return total_created


# ── Clear ─────────────────────────────────────────────────────────────────────

def _clear(db):
    for model in [ProductTrend, DSSCalculation, SalesTransaction, InboundDetail,
                  InboundOrder, ProductSupplier, Customer, Product, Category, Supplier]:
        db.query(model).delete()
    db.commit()
    print("[OK] Cleared existing data")


# ── Suppliers ─────────────────────────────────────────────────────────────────

def _seed_suppliers(db):
    data = [
        {"name": "Supplier CN-01 (Manufacturer)", "origin_country": "China", "lead_time_avg": 45},
        {"name": "Supplier CN-02 (Manufacturer)", "origin_country": "China", "lead_time_avg": 40},
        {"name": "Supplier CN-03 (Agent)",        "origin_country": "China", "lead_time_avg": 35},
        {"name": "Supplier IN-01 (Manufacturer)", "origin_country": "India", "lead_time_avg": 55},
        {"name": "Supplier IN-02 (Manufacturer)", "origin_country": "India", "lead_time_avg": 60},
    ]
    suppliers = []
    for d in data:
        s = Supplier(**d)
        db.add(s)
        suppliers.append(s)
    db.flush()
    return suppliers


# ── Categories ────────────────────────────────────────────────────────────────

def _seed_categories(db):
    data = [
        {"name": "Bowl & Mangkuk",           "description": "Mangkuk stainless, keramik, dan plastik"},
        {"name": "Ember & Baskom",           "description": "Ember plastik, baskom stainless, dan wash basin"},
        {"name": "Gelas & Cangkir",          "description": "Gelas minum, cangkir kopi/teh, mug"},
        {"name": "Panci & Pot",              "description": "Panci stainless, dutch oven, presto, dan enamel"},
        {"name": "Peralatan Listrik",        "description": "Rice cooker, seterika, blender, dan peralatan listrik dapur"},
        {"name": "Piring & Fast Food Dish",  "description": "Piring makan keramik, stainless, dan melamin"},
        {"name": "Saringan & Penyaring",     "description": "Saringan beras, minyak, tepung, dan teh"},
        {"name": "Sendok, Garpu & Sumpit",   "description": "Peralatan makan stainless steel dan bambu"},
        {"name": "Wadah & Tempat Makan",     "description": "Toples, food container, lunch box, wadah bumbu"},
        {"name": "Wajan & Penggorengan",     "description": "Wajan aluminium, anti lengket, dan fry pan"},
        # ── Sub-kategori hasil pemecahan "Peralatan Dapur" ──────────────────
        {"name": "Baki, Nampan & Talam",     "description": "Baki stainless, nampan, talam, dan tray hidang"},
        {"name": "Gantungan, Kapstock & Hanger", "description": "Kapstock, gantungan baju/cangkir/tisu, hanger, jemuran"},
        {"name": "Rak Penyimpanan",          "description": "Rak piring, rak aqua, rak baju, dan lemari sepatu"},
        {"name": "Talenan & Pisau Set",      "description": "Talenan kayu/plastik dan set pisau bermerek"},
        {"name": "Timbangan Dapur",          "description": "Timbangan digital dan mekanik untuk kue/dapur"},
        {"name": "Oil Pot & Ice Bucket",     "description": "Oil pot, ice bucket, ice scoop, dan gayung air"},
        {"name": "Penjepit, Tong & Sekop",   "description": "Jepit makanan, tong, salad clip, dan sekop mini"},
        {"name": "Alat Pengolahan Makanan",  "description": "Gilingan mie, perasan jeruk, peeler, rolling pin, cetakan kue/telur"},
        {"name": "Aksesori Dapur Lainnya",   "description": "Sikat, kain lap, dan aksesori dapur lain"},
    ]
    categories = []
    for d in data:
        c = Category(**d)
        db.add(c)
        categories.append(c)
    db.flush()
    return categories


# ── Products ──────────────────────────────────────────────────────────────────
# (sku, name, category_name, unit_price, holding_cost, initial_stock)

PRODUCT_DATA = [
    # ── Real products from KODE STOCK – Batch 1 (Photos 1-3) ──────────────────

    # Saringan & Penyaring (real kode stock)
    ("SB-31CM",         "Saringan Beras/Sayur SHALLOW BOYA 31Cm",      "Saringan & Penyaring",   35_000,  7_000,   18),
    ("WL1301",          "Saringan GG Warna WL-1301 US",                "Saringan & Penyaring",   15_000,  3_000,    927),
    ("SM12CM-AW",       "Saringan Mie Bulat Dalam 12 Cm AW",           "Saringan & Penyaring",   12_000,  2_400,  601),
    ("YD-556",          "Saringan Mie Bulat Dalam 12 Cm YD-556",       "Saringan & Penyaring",   12_000,  2_400,    767),
    ("YD-555",          "Saringan Mie Bulat Dalam 14 Cm YD-555",       "Saringan & Penyaring",   15_000,  3_000,  400),
    ("HT19070240",      "Saringan Minyak 10 Cm HT-19070240",           "Saringan & Penyaring",   18_000,  3_600,    918),
    ("SM-16HS",         "Saringan Minyak 16 Cm HS",                    "Saringan & Penyaring",   28_000,  5_600,    1055),
    ("SM-18HS",         "Saringan Minyak 18 Cm HS",                    "Saringan & Penyaring",   35_000,  7_000,    532),

    # Wajan & Penggorengan (real kode stock)
    ("DMGP",            "SA Panci Panggang/Multi Grillpan",             "Wajan & Penggorengan",  285_000, 57_000,   99),
    ("SHES2275MW",      "SHUMA EcoSafe CeramicCoating Mini Wok 22Cm",  "Wajan & Penggorengan",  195_000, 39_000,   109),
    ("SHES2482MW",      "SHUMA EcoSafe CeramicCoating Mini Wok 24Cm",  "Wajan & Penggorengan",  235_000, 47_000,   112),

    # Gelas & Cangkir (real kode stock)
    ("TGK-SA",          "SA Termos Gelas Karakter 500 Ml",              "Gelas & Cangkir",        75_000, 15_000,   251),
    ("TK-SA",           "SA Termos Karakter 500 Ml",                    "Gelas & Cangkir",        65_000, 13_000,   336),
    ("TM-SA",           "SA Thermos Mickey",                            "Gelas & Cangkir",        85_000, 17_000,   401),
    ("SH6TS0300",       "SHUMA 316 Ultra Light Vacuum Tumb 300 ML",     "Gelas & Cangkir",       185_000, 37_000,   236),

    # Peralatan Dapur (real kode stock)
    ("JY1144",          "Salad Tong (Food Clip) JY-1144",               "Peralatan Dapur",        35_000,  7_000, 241),
    ("A320-LL592",      "Sapu Sekop Mini LL-592 / A-320",               "Peralatan Dapur",        25_000,  5_000,   830),
    ("SHKDO2000",       "SHUMA Digital Kitchen Scale 2 Kg",             "Peralatan Dapur",       185_000, 37_000,   39),
    ("SHKDO3000",       "SHUMA Digital Kitchen Scale 3 Kg",             "Peralatan Dapur",       225_000, 45_000,   40),
    ("SESS5000CS",      "SHUMA Eco-Safe Signtre NCS 5C Set SESS5000",   "Peralatan Dapur",       750_000,150_000,   76),
    ("TIM-2KG-SHUMA",   "SHUMA Mechanical Kitchen Scale 2kg SKHC2",     "Peralatan Dapur",       125_000, 25_000,   49),
    ("TIM-3KG-SHUMA",   "SHUMA Mechanical Kitchen Scale 3kg SKHC3",     "Peralatan Dapur",       145_000, 29_000,   19),
    ("TIM-5KG-SHUMA",   "SHUMA Mechanical Kitchen Scale 5kg SKHC5",     "Peralatan Dapur",       185_000, 37_000,   24),

    # Piring & Fast Food Dish (real kode stock)
    ("SDP-10CM",        "SHORE Deep Plate s/s 10 Cm",                   "Piring & Fast Food Dish",  22_000,  4_400,   517),
    ("SDP-12CM",        "SHORE Deep Plate s/s 12 Cm",                   "Piring & Fast Food Dish",  28_000,  5_600,   339),

    # Peralatan Listrik (real kode stock)
    ("SETERIKA-108",    "Seterika 108",                                 "Peralatan Listrik",     125_000, 25_000,   30),
    ("S-1172",          "Seterika 1172",                                "Peralatan Listrik",     145_000, 29_000,   38),
    ("S-666",           "Seterika 666",                                 "Peralatan Listrik",     135_000, 27_000,   44),

    # Sendok, Garpu & Sumpit (real kode stock)
    ("YD001S303",       "Sendok Makan s/s 303 18Gr YD-001",            "Sendok, Garpu & Sumpit",  3_800,  1_000,    2215),
    ("QQ-002",          "Sendok Makan s/s 303 22Gr Dus Kado QQ-002",   "Sendok, Garpu & Sumpit",  4_500,  1_000,   41),
    ("FUJIKA-303",      "Sendok Makan s/s 303 FUJIKA",                  "Sendok, Garpu & Sumpit",  3_500,  1_000,    2512),
    ("FUJIKA-303P",     "Sendok Makan s/s 303 FUJIKA Plastik",          "Sendok, Garpu & Sumpit",  3_000,  1_000,    3782),
    ("303-NAGAKO",      "Sendok Makan s/s 303 NAGAKO",                  "Sendok, Garpu & Sumpit",  3_200,  1_000,    2350),
    ("303-NAGAKO-P16",  "Sendok Makan s/s 303 NAGAKO 16Gr Lekuk",      "Sendok, Garpu & Sumpit",  3_500,  1_000,    2263),
    ("OMIZU-303YD658S", "Sendok Makan s/s 303 OMIZU 18Gr YD-658S",     "Sendok, Garpu & Sumpit",  3_800,  1_000, 1560),
    ("SHT-303-16GR",    "Sendok Makan s/s 303 SHT 16Gr",               "Sendok, Garpu & Sumpit",  3_000,  1_000,    2792),
    ("303-SM-MA3613",   "Sendok Makan s/s 303 SM LN.MA36-13",          "Sendok, Garpu & Sumpit",  3_200,  1_000,    4182),
    ("S-303",           "Sendok Makan s/s 303 Triangle",                "Sendok, Garpu & Sumpit",  3_000,  1_000,    2471),
    ("303-SM-MA3623",   "Sendok Makan s/s 303 TPS LN.MA36-23",         "Sendok, Garpu & Sumpit",  3_200,  1_000,    2987),
    ("CORNER333",       "Sendok Makan s/s 333 CORNER 16 Gr",           "Sendok, Garpu & Sumpit",  4_000,  1_000,    3619),
    ("373HS",           "Sendok Makan s/s 373 30Gr/24Gr HS",           "Sendok, Garpu & Sumpit",  5_500,  1_100,    4611),

    # ── Batch 2: From KODE STOCK Photos (Images 4-14) ─────────────────────────

    # Bowl & Mangkuk
    ("K9BP-17CM",       "K9 Bowl Plain s/s 17 Cm",                     "Bowl & Mangkuk",          35_000,  7_000,    9),
    ("K9BP-21CM",       "K9 Bowl Plain s/s 21 Cm",                     "Bowl & Mangkuk",          42_000,  8_400,    215),
    ("K9BP-25CM",       "K9 Bowl Plain s/s 25 Cm",                     "Bowl & Mangkuk",          52_000, 10_400,    157),
    ("K9BP23/25CM",     "K9 Bowl Plain s/s 23/25 Cm",                  "Bowl & Mangkuk",          52_000, 10_400,   63),
    ("K9BP-27CM",       "K9 Bowl Plain s/s 27 Cm",                     "Bowl & Mangkuk",          65_000, 13_000,    203),
    ("DW9.5CM",         "DAISY Bowl s/s 9.5 Cm",                       "Bowl & Mangkuk",          18_000,  3_600,    641),
    ("DW10.5CM",        "DAISY Bowl s/s 10.5 Cm",                      "Bowl & Mangkuk",          22_000,  4_400,    377),
    ("DB13CM",          "DAISY Bowl s/s 13 Cm",                        "Bowl & Mangkuk",          28_000,  5_600,    667),
    ("DBWC14CM",        "DATE Bowl W/Cover s/s 14 Cm",                 "Bowl & Mangkuk",          35_000,  7_000,    366),
    ("05B-18CM",        "Deep Bowl 05B s/s 18Cm GOLDEN HORSE",         "Bowl & Mangkuk",          22_000,  4_400,    863),
    ("05B-20CM",        "Deep Bowl 05B s/s 20Cm GOLDEN HORSE",         "Bowl & Mangkuk",          26_000,  5_200,    5),
    ("05B-22CM",        "Deep Bowl 05B s/s 22Cm GOLDEN HORSE",         "Bowl & Mangkuk",          32_000,  6_400,    1),
    ("05B-24CM",        "Deep Bowl 05B s/s 24Cm GOLDEN HORSE",         "Bowl & Mangkuk",          38_000,  7_600,  283),
    ("HFB18CM-FG",      "HAMMERED Finger Bowl s/s 18 Cm",              "Bowl & Mangkuk",          45_000,  9_000,   38),
    ("HFB18CM",         "HAMMERED Footed Bowl s/s 18 Cm",              "Bowl & Mangkuk",          45_000,  9_000,    8),
    ("HFB24CM",         "HAMMERED Footed Bowl s/s 24 Cm",              "Bowl & Mangkuk",          65_000, 13_000,    202),
    ("M-BOWL-10.5CM",   "M Bowl 10.5 Cm",                              "Bowl & Mangkuk",          22_000,  4_400,    658),
    ("MBP-11CM",        "MANCHURIAN Bowl Plain s/s 11 Cm",             "Bowl & Mangkuk",          28_000,  5_600,   26),
    ("MBP-9.5CM",       "MANCHURIAN Bowl Plain s/s 9.5 Cm",            "Bowl & Mangkuk",          22_000,  4_400,    696),

    # Panci & Pot
    ("SW-1005-O",       "7 Pcs Oriental Cookware Set",                 "Panci & Pot",            850_000,170_000,    5),
    ("C20GC",           "M Casserole 20 SHINSHIKI Glass Cover",        "Panci & Pot",            185_000, 37_000,    36),
    ("C22GC",           "M Casserole 22 SHINSHIKI Glass Cover",        "Panci & Pot",            225_000, 45_000,    48),
    ("C24GC",           "M Casserole 24 SHINSHIKI Glass Cover",        "Panci & Pot",            265_000, 53_000,    25),
    ("MAGIC-SET-GH",    "Magic Set s/s GOLDEN HORSE 3In1 24 Cm",       "Panci & Pot",            350_000, 70_000,   90),
    ("MSP-YD243",       "MAGNOLIA Set 4 Pot YD-243",                   "Panci & Pot",            650_000,130_000,    1),
    ("DOS-5-PC-BIRU",   "N. Dutch Oven 5 Pc 16-24Cm (Biru)",           "Panci & Pot",            550_000,110_000,    3),
    ("NDO-CHINA",       "N. Dutch Oven Kombinasi China 18-26 Cm",      "Panci & Pot",            480_000, 96_000,    22),
    ("NDO-5-PC-BS",     "N. Dutch Oven Set 5 Pc 16-24Cm (BS)",         "Panci & Pot",            550_000,110_000,    38),
    ("DS-18-10",        "DUO Set Cookware s/s 16,20 Cm",               "Panci & Pot",            320_000, 64_000,    6),
    ("HP-CELLO-3",      "Hot Pot CELLO Susun 3",                       "Panci & Pot",            185_000, 37_000,    4),

    # Saringan & Penyaring
    ("ATS8CM",          "Accord Tea Strainer s/s 8 Cm",                "Saringan & Penyaring",     8_000,  1_600,    1397),
    ("ATS10CM",         "Accord Tea Strainer s/s 10 Cm",               "Saringan & Penyaring",    10_000,  2_000,    1328),

    # Gelas & Cangkir
    ("GBCJ-18",         "ACM Gelas Bambu Crystal Jumbo (18LSN)",        "Gelas & Cangkir",         12_000,  2_400,    851),
    ("GBCJ-20",         "ACM Gelas Bambu Crystal Jumbo (20LSN)",        "Gelas & Cangkir",         12_000,  2_400,    1954),
    ("GB3WARNA",        "ACM Gelas Bambu/Tikar 3 Warna Victory",        "Gelas & Cangkir",         12_000,  2_400,    1845),
    ("GBBU",            "ACM Gelas Bambu/Tikar Besar Ungu Victory",     "Gelas & Cangkir",         12_000,  2_400,    1306),
    ("GBG",             "ACM Gelas Bambu/Tikar Kecil Hijau Victory",    "Gelas & Cangkir",         10_000,  2_000,    1416),
    ("GBKU",            "ACM Gelas Bambu/Tikar Kecil Ungu Victory",     "Gelas & Cangkir",         10_000,  2_000,    1305),
    ("GC",              "ACM Gelas Cosmo VICTORY",                      "Gelas & Cangkir",         10_000,  2_000,    2101),
    ("GG3WARNA",        "ACM Gelas Garis 3 Warna VICTORY",              "Gelas & Cangkir",         10_000,  2_000,    1712),
    ("GGB",             "ACM Gelas Garis Bening",                       "Gelas & Cangkir",         10_000,  2_000,    1619),
    ("GGG",             "ACM Gelas Garis Green",                        "Gelas & Cangkir",         10_000,  2_000,    1807),
    ("BC",              "Baby Mug s/s 7Cm",                             "Gelas & Cangkir",         12_000,  2_400,    1284),
    ("DGL",             "DECENT Jug 2 Ltr + 3 Pc Glass Lily",           "Gelas & Cangkir",         65_000, 13_000,    474),
    ("DGF",             "DECENT Jug 2 Ltr + 3 Pcs Glass Fresca",        "Gelas & Cangkir",         65_000, 13_000,    2),
    ("DJ-2LTR-GH",      "DECENT Jug 2 Ltr s/s GOLDEN HORSE",           "Gelas & Cangkir",         85_000, 17_000,    213),
    ("HJB",             "HAMMERED Jug Big s/s",                         "Gelas & Cangkir",         85_000, 17_000,    360),

    # Peralatan Dapur
    ("JK.WT8.5CM-10LS", "J.K WATI s/s 8 Cm",                           "Peralatan Dapur",          8_000,  1_600,    974),
    ("JK.WT10.5CM",     "J.K WATI s/s 10.5 Cm Classic",                "Peralatan Dapur",         12_000,  2_400,    1),
    ("JK.WT5.5CM",      "J.K WATI s/s 5.5 Cm",                         "Peralatan Dapur",          6_000,  1_200,    1),
    ("JK.WT6.5CM",      "J.K WATI s/s 6.5 Cm",                         "Peralatan Dapur",          7_000,  1_400,    660),
    ("JK.WT7.5CM",      "J.K WATI s/s 7.5 Cm",                         "Peralatan Dapur",          8_000,  1_600,    1165),
    ("JK.WT8.5CM-14LS", "J.K WATI s/s 8.5 Cm",                         "Peralatan Dapur",          9_000,  1_800,    1),
    ("JK.WT9.5CM",      "J.K WATI s/s 9.5 Cm",                         "Peralatan Dapur",         10_000,  2_000,    1098),
    ("FDS-S100",        "Jemuran Folding Dryer s/s S-100 Large",        "Peralatan Dapur",        165_000, 33_000,   60),
    ("FDS-S110",        "Jemuran Folding Dryer s/s S-110 Medium",       "Peralatan Dapur",        135_000, 27_000,   55),
    ("JG",              "Jepit Garis/Buaya Stainless",                  "Peralatan Dapur",          8_000,  1_600,    641),
    ("JI",              "Jepit Ice",                                    "Peralatan Dapur",          8_000,  1_600,    421),
    ("JK-001",          "Jepit Kepiting s/s",                           "Peralatan Dapur",          8_000,  1_600,    583),
    ("JKK-9IN-HS",      "Jepit Kerang/Daun s/s 9 Inch HS",             "Peralatan Dapur",         12_000,  2_400,    620),
    ("JKK-12IN-HS",     "Jepit Kerang/Daun s/s 12 Inch HS",            "Peralatan Dapur",         15_000,  3_000,    796),
    ("GKV",             "ACM Gantungan Kaca VICTORY 88",                "Peralatan Dapur",         12_000,  2_400,    761),
    ("VIXION",          "Kain Lap Merk VIXION",                         "Peralatan Dapur",         15_000,  3_000,    356),
    ("KJ5K",            "Kapstock 5 Kait Jumbo KJ-SK",                  "Peralatan Dapur",         18_000,  3_600,    4),
    ("YD602",           "Kapstock 6 Kait YD-602",                       "Peralatan Dapur",         22_000,  4_400,    4),
    ("K7KAIT-PD",       "Kapstock 7 Kait HS PD",                        "Peralatan Dapur",         25_000,  5_000,    292),
    ("K7KAIT-PJ",       "Kapstock 7 Kait HS PJ",                        "Peralatan Dapur",         28_000,  5_600,    206),
    ("K8KJ",            "Kapstock 8 Kait Jumbo US",                     "Peralatan Dapur",         32_000,  6_400,    450),
    ("KLL347",          "Kapstock 8 Kait Warna LL-347",                 "Peralatan Dapur",         18_000,  3_600,    534),
    ("K6RX",            "Kapstock Jumbo 6 Kait RX",                     "Peralatan Dapur",         25_000,  5_000,    682),
    ("4855",            "Kapstok 5 Kait Jumbo 485-5/M-1030 US",         "Peralatan Dapur",         18_000,  3_600,    854),
    ("M-050",           "LB Water Tub (Gayung) M-050",                  "Peralatan Dapur",         22_000,  4_400,    455),
    ("BKSY",            "Baki Air Cheffing Dish",                       "Peralatan Dapur",         35_000,  7_000,    203),
    ("YD646",           "Baki Bulat Asli s/s 25 Cm YD-646",             "Peralatan Dapur",         45_000,  9_000,    3),
    ("YD589",           "Baki Bulat Asli s/s 30 Cm YD-589",             "Peralatan Dapur",         55_000, 11_000,    73),
    ("YD646-30CM",      "Baki Bulat Asli s/s 30 Cm YD-646 (30Cm)",      "Peralatan Dapur",         55_000, 11_000,    89),
    ("YD590",           "Baki Bulat Asli s/s 35 Cm YD-590",             "Peralatan Dapur",         65_000, 13_000,    56),
    ("YD651",           "Baki Bulat Asli s/s 40 Cm YD-651",             "Peralatan Dapur",         85_000, 17_000,    78),
    ("YD591",           "Baki Bulat Asli s/s 50 Cm YD-591",             "Peralatan Dapur",        115_000, 23_000,    52),
    ("B-TOZA",          "Baki Bulat Kembang AMR s/s 30 Cm TOZA",        "Peralatan Dapur",         55_000, 11_000,  254),
    ("BK-32CM-CEPER",   "Baki Bulat Kembang Ceper s/s 32Cm",            "Peralatan Dapur",         45_000,  9_000,   36),
    ("BK-32CM-CEPER-CN","Baki Bulat Kembang Ceper s/s 32Cm (CHINA)",    "Peralatan Dapur",         35_000,  7_000,    5),
    ("BK-32CM-DALAM-CN","Baki Bulat Kembang Dalam s/s 32Cm (CHINA)",    "Peralatan Dapur",         35_000,  7_000,    92),
    ("BK-34CM",         "Baki Bulat Kembang Dalam s/s 34Cm (CHINA)",    "Peralatan Dapur",         42_000,  8_400,    228),
    ("BK-36CM",         "Baki Bulat Kembang Dalam s/s 36Cm (CHINA)",    "Peralatan Dapur",         52_000, 10_400,    117),
    ("N705MC",          "NAGATA Perasan Jeruk Kristal 705MC",            "Peralatan Dapur",         45_000,  9_000,    71),
    ("N209",            "NAGATA Sikat Baju 209",                         "Peralatan Dapur",         12_000,  2_400,    564),
    ("N929",            "NAGATA Sikat Baju 929",                         "Peralatan Dapur",         18_000,  3_600,    451),
    ("PP-517",          "Nampan 17 Inch NP-517 HR",                      "Peralatan Dapur",         35_000,  7_000,    225),
    ("PP-517-KEMBANG",  "Nampan 17 Inch NP-517 KEMBANG",                "Peralatan Dapur",         35_000,  7_000,    1),
    ("NP-516-KB",       "Nampan 6 Inch NP-516 Kembang",                 "Peralatan Dapur",         22_000,  4_400,    297),
    ("HUP30",           "Nampan Bulat 30 Cm HUP-30 RX",                 "Peralatan Dapur",         45_000,  9_000,    91),
    ("A338-LL610",      "Hanger LL-610 / A-338",                        "Peralatan Dapur",          8_000,  1_600,    925),
    ("HLTIMB2KG",       "HOMELUX Timbangan Kue Digital 2 Kg",            "Peralatan Dapur",        125_000, 25_000,    37),
    ("HLTIMB3KG",       "HOMELUX Timbangan Kue Digital 3 Kg",            "Peralatan Dapur",        145_000, 29_000,    51),
    ("GND-P203",        "G Peeler P-203 GUNINDO",                       "Peralatan Dapur",         12_000,  2_400,    156),
    ("238-CORNER",      "Gantungan Baju 238 CORNER",                    "Peralatan Dapur",          8_000,  1_600,    423),
    ("285-CORNER",      "Gantungan Baju 285 CORNER",                    "Peralatan Dapur",          8_000,  1_600,    5),
    ("A38",             "Gantungan Baju A-38",                          "Peralatan Dapur",          8_000,  1_600,    5),
    ("HW130",           "Gantungan Baju HW-130 US",                     "Peralatan Dapur",         12_000,  2_400,    562),
    ("E411-5",          "Gantungan Cangkir E-411-5",                    "Peralatan Dapur",          8_000,  1_600,    849),
    ("181-G8857",       "Gantungan Tempel 8857-3",                      "Peralatan Dapur",         12_000,  2_400,    909),
    ("E-412-2",         "Gantungan Tissu E-412-2",                      "Peralatan Dapur",         12_000,  2_400,    616),
    ("5406P6R",         "LBG Lemari Sepatu Susun 6 5406-Putih-6R",      "Peralatan Dapur",        185_000, 37_000,    26),

    # Peralatan Listrik
    ("LAMPU-NF30RD",    "Lampu + Radio NF-30 RD",                       "Peralatan Listrik",      125_000, 25_000,    2),
    ("MC1.2L",          "Magic Com 1.2 Ltr Trisonic",                   "Peralatan Listrik",      165_000, 33_000,    19),
    ("MC1.2L-HOL",      "Magic Com H-707B/1.2 Ltr HOLMES",              "Peralatan Listrik",      185_000, 37_000,    29),
    ("MC707",           "Magic Com No.707-NF 88/1.8 Ltr",               "Peralatan Listrik",      195_000, 39_000,    1),

    # Piring & Fast Food Dish
    ("LB-P-913",        "LB Piring Bulat Dalam PET 6 Inch LB-P-913",    "Piring & Fast Food Dish", 12_000,  2_400,    376),
    ("LB-P-902",        "LB Piring Bulat Dalam PET 9 Inch LB-P-902",    "Piring & Fast Food Dish", 18_000,  3_600,    653),
    ("FCD-8818",        "Fan Shaped Dinner Set 7 Pc FCD-8818",           "Piring & Fast Food Dish",450_000, 90_000,    91),
    ("YD-624",          "Fast Food Dish Bulat W/Cover Comb YD-624",      "Piring & Fast Food Dish", 45_000,  9_000,    324),
    ("FFBHS",           "Fast Food Dish Bulat W/Glass Cover HS",         "Piring & Fast Food Dish", 55_000, 11_000,    184),
    ("FFR-TTP",         "Fast Food Dish Bulat W/Glass Cover Omizu YL-015","Piring & Fast Food Dish",55_000, 11_000,    255),
    ("FFR-KACAYL015",   "Fast Food Dish Bulat W/Glass Cover 555-GH",     "Piring & Fast Food Dish", 55_000, 11_000,    146),
    ("FFR-HS",          "Fast Food Dish Bulat W/Glass Cover Comb HS",    "Piring & Fast Food Dish", 65_000, 13_000,    7),
    ("FFR-YD100",       "Fast Food Dish Bulat W/Glass Cover Combi",      "Piring & Fast Food Dish", 55_000, 11_000,    138),
    ("GVNX003123",      "Fast Food Dish W/Glass Cover GVN-X003-1",       "Piring & Fast Food Dish", 55_000, 11_000,    124),
    ("FF-W-GLASS555",   "Fast Food Dish W/Glass Cover 555",              "Piring & Fast Food Dish", 55_000, 11_000,   13),
    ("FFK-RX",          "Fast Food Dish W/Glass Cover RX",               "Piring & Fast Food Dish", 55_000, 11_000,   24),
    ("FFTK-SA",         "Fast Food Dish W/Glass Cover SA",               "Piring & Fast Food Dish", 55_000, 11_000,    202),
    ("YD5941",          "Fast Food Dish W/Cover Stainless YD594-1",      "Piring & Fast Food Dish", 65_000, 13_000,    95),
    ("FFDYD630",        "Fast Food Dish W/Cover Stainless YD630-1",      "Piring & Fast Food Dish", 65_000, 13_000,    137),
    ("FF-KOM555",       "Fast Food Dish W/Glass Cover Komb 555",         "Piring & Fast Food Dish", 55_000, 11_000,    242),
    ("HP-13CM",         "HEXAGON Plate s/s 13 Cm",                       "Piring & Fast Food Dish", 35_000,  7_000,  370),
    ("HP-15CM",         "HEXAGON Plate s/s 15 Cm",                       "Piring & Fast Food Dish", 42_000,  8_400,  139),
    ("PR851B",          "LBG Piring Roti (Nampan) 851 Bening",           "Piring & Fast Food Dish", 18_000,  3_600,    594),

    # Sendok, Garpu & Sumpit
    ("G2000SVF",        "G2000 Garpu Besar 26 Cm Fork SVF",             "Sendok, Garpu & Sumpit",  25_000,  5_000,    1637),
    ("G2000SVS",        "G2000 Sendok Besar 26 Cm Spoon SVS",           "Sendok, Garpu & Sumpit",  25_000,  5_000,   16),
    ("G2000GLL",        "G2000 Sendok Soup Kecil 24 Cm Ladle GLL",      "Sendok, Garpu & Sumpit",  32_000,  6_400,    1314),
    ("Garpu",           "Garpu s/s 555",                                 "Sendok, Garpu & Sumpit",   3_500,  1_000,   31),
    ("SPOON-2007",      "Garpu 6034 KBB",                                "Sendok, Garpu & Sumpit",   3_200,  1_000,    7),

    # Wadah & Tempat Makan
    ("LB-1511B",        "LB 11Lt Water Dispenser LB1511 B",             "Wadah & Tempat Makan",   225_000, 45_000,    82),
    ("M-026IB",         "LB 8Lt Water Dispenser M-026",                  "Wadah & Tempat Makan",   185_000, 37_000,    109),
    ("CB841G",          "LBG Candy Box 4 Kotak Peele 841 Gold",          "Wadah & Tempat Makan",    45_000,  9_000,    1),
    ("CB841H",          "LBG Candy Box 4 Kotak Peele 841 Hijau",         "Wadah & Tempat Makan",    45_000,  9_000,    202),
    ("CB8416-MI",       "LBG Candy Box 6 Kotak Peele 841 Mix",           "Wadah & Tempat Makan",    55_000, 11_000,    177),
    ("CP82727G",        "LBG Candy Box Ssn 2 CP-827-2T Gold",            "Wadah & Tempat Makan",    55_000, 11_000,    163),
    ("CP82727B",        "LBG Candy Box Ssn 2 CP8272T Mix G,B,B",         "Wadah & Tempat Makan",    55_000, 11_000,    114),
    ("SW908",           "Nampan Limala + Pet Toples Ruby 1Kg GGSW908",   "Wadah & Tempat Makan",   125_000, 25_000,    62),
    ("SW708",           "Nampan Malibu + Pet Toples Dalina 1Kg SW708",   "Wadah & Tempat Makan",   125_000, 25_000,    78),
    ("SW808",           "Nampan Malibu + Pet Toples Diamond 1Kg SW808",  "Wadah & Tempat Makan",   125_000, 25_000,    82),
    ("NM308",           "Nampan Malibu + Pet Toples Ruby 1Kg NM-308",    "Wadah & Tempat Makan",   125_000, 25_000,    54),

    # Wajan & Penggorengan
    ("FU24",            "M Frypan Ultima 24 Cm Muliya",                  "Wajan & Penggorengan",    95_000, 19_000,    109),
    ("MM-MG33CM",       "Magic Grill 33 Cm SHINSHIKI",                   "Wajan & Penggorengan",   185_000, 37_000,    45),
    ("YD600",           "Magicpan Innovatif Cookware 36x28Cm YD600",     "Wajan & Penggorengan",   165_000, 33_000,   22),
    ("HSP40X30X7",      "Handle Square Pan 40x30x7 Cm",                  "Wajan & Penggorengan",   125_000, 25_000,    6),
    ("HSP60X40X7",      "Handle Square Pan 60x40x7 Cm",                  "Wajan & Penggorengan",   185_000, 37_000,    113),
    ("HSPL60X40",       "Handle Square Pan LID 60x40 Cm",                "Wajan & Penggorengan",    85_000, 17_000,    126),
    ("BP32CM",          "HC Bulgogi Pan W/Glass Cover 32 Cm",             "Wajan & Penggorengan",   145_000, 29_000,    100),

    # ── Batch 3: From KODE STOCK Photos (W, E, R sections) ────────────────────

    # Wajan & Penggorengan
    ("WJS32",           "Wajan 32 Cm Alumunium MULIYA",                  "Wajan & Penggorengan",    55_000, 11_000,    84),
    ("WJS35",           "Wajan 35 Cm Alumunium MULIYA",                  "Wajan & Penggorengan",    68_000, 13_600,    154),

    # Peralatan Listrik
    ("WF-1607",         "Wall Fan (Kipas Angin) 1607",                   "Peralatan Listrik",      285_000, 57_000,    15),
    ("M429JX3308",      "Electric Mixer M-429/JX-3308 US",               "Peralatan Listrik",      245_000, 49_000,    14),

    # Ember & Baskom (Wash Basin s/s series)
    ("WB-14CM",         "Wash Basin s/s 14 Cm Kobokan HZ",               "Ember & Baskom",          18_000,  3_600,    869),
    ("WB-16CM",         "Wash Basin s/s 16 Cm 0.8mm",                    "Ember & Baskom",          22_000,  4_400,    373),
    ("WB-18CM",         "Wash Basin s/s 18 Cm 0.8mm",                    "Ember & Baskom",          28_000,  5_600,    431),
    ("WB-20CM",         "Wash Basin s/s 20 Cm 0.8mm",                    "Ember & Baskom",          35_000,  7_000,    283),
    ("WB-22CM",         "Wash Basin s/s 22 Cm 0.8mm",                    "Ember & Baskom",          42_000,  8_400,    162),
    ("YD-559",          "Wash Basin s/s 22 Cm GH YD-559",                "Ember & Baskom",          42_000,  8_400,    355),
    ("WB-24CM",         "Wash Basin s/s 24 Cm 0.8mm",                    "Ember & Baskom",          52_000, 10_400,    132),
    ("YD-560",          "Wash Basin s/s 24 Cm GH YD-560",                "Ember & Baskom",          52_000, 10_400,    149),
    ("WB-26CM",         "Wash Basin s/s 26 Cm 0.8mm",                    "Ember & Baskom",          65_000, 13_000,    99),
    ("WB-28CM",         "Wash Basin s/s 28 Cm 0.8mm",                    "Ember & Baskom",          78_000, 15_600,    103),
    ("WB-40CM",         "Wash Basin s/s 40 Cm",                          "Ember & Baskom",         125_000, 25_000,  140),

    # Bowl & Mangkuk (EAGLE series)
    ("ERSB-16CM",       "EAGLE Round Deep Soup Bowl s/s 16 Cm",          "Bowl & Mangkuk",          28_000,  5_600,    1),
    ("ERSB-18CM",       "EAGLE Round Deep Soup Bowl s/s 18 Cm",          "Bowl & Mangkuk",          35_000,  7_000,    1),
    ("ERSB-20CM",       "EAGLE Round Deep Soup Bowl s/s 20 Cm",          "Bowl & Mangkuk",          42_000,  8_400,    1),

    # Peralatan Dapur (Egg Moulding, Rolling Pin, Talenan EJ, Tray, Rak)
    ("YD-564",          "Egg Moulding Flower YD-564",                    "Peralatan Dapur",         12_000,  2_400,    251),
    ("YD-562",          "Egg Moulding Heart YD-562",                     "Peralatan Dapur",         12_000,  2_400,    440),
    ("YD-563",          "Egg Moulding Round YD-563",                     "Peralatan Dapur",         12_000,  2_400,    298),
    ("YD-565",          "Egg Moulding Star YD-565",                      "Peralatan Dapur",         12_000,  2_400,    317),
    ("RP35CM",          "EJ Rolling Pin Kayu 35 Cm",                     "Peralatan Dapur",         18_000,  3_600,    294),
    ("TGBAB",           "EJ Talenan Gagang Bulat Alami Besar QM26",      "Peralatan Dapur",         35_000,  7_000,    247),
    ("TGBAK",           "EJ Talenan Gagang Bulat Alami Kecil QM27",      "Peralatan Dapur",         28_000,  5_600,    305),
    ("TTB",             "EJ Talenan Tangkai Besar QM-06",                "Peralatan Dapur",         32_000,  6_400,    351),
    ("TTK",             "EJ Talenan Tangkai Kecil QM-07",                "Peralatan Dapur",         25_000,  5_000,    401),
    ("ET2.5H32",        "Electrolytic Tray 2.5H LS32 32x22x2.5 Cm",     "Peralatan Dapur",         45_000,  9_000,    132),
    ("RA4X4",           "Rak Aqua 4x4 Stainless HOMELUX PS",             "Peralatan Dapur",         85_000, 17_000,    43),
    ("TW608M1046",      "Rak Baju 2 Tingkat TW-608/M-1046 US",           "Peralatan Dapur",        125_000, 25_000,    18),
    ("RAK-PRG",         "Rak Piring 2 Susun",                            "Peralatan Dapur",         35_000,  7_000,    79),
    ("B045",            "Rak Piring 72034B B-045",                       "Peralatan Dapur",         45_000,  9_000,    67),
    ("B003",            "Rak Piring 80518-42 B-003",                     "Peralatan Dapur",         45_000,  9_000,    57),
    ("B002",            "Rak Piring 8051S-42 B-002/QQ-109",              "Peralatan Dapur",         45_000,  9_000,    75),
    ("RPA243CF",        "Rak Piring A-243",                              "Peralatan Dapur",         55_000, 11_000,   59),
    ("RPA272CF",        "Rak Piring A-272",                              "Peralatan Dapur",         55_000, 11_000,    57),
    ("RPA281CF",        "Rak Piring A-281",                              "Peralatan Dapur",         55_000, 11_000,    35),
    ("RPA282CF",        "Rak Piring A-282",                              "Peralatan Dapur",         55_000, 11_000,    65),
    ("RPA",             "Rak Piring Anggrek",                            "Peralatan Dapur",         55_000, 11_000,    56),
    ("B004",            "Rak Piring AO1SD B-004/QQ-111",                 "Peralatan Dapur",         45_000,  9_000,    75),
    ("B047",            "Rak Piring B522-3 B-047",                       "Peralatan Dapur",         45_000,  9_000,    45),
    ("B005",            "Rak Piring QF-16 B-005/QQ-112",                 "Peralatan Dapur",         45_000,  9_000,    1),

    # ── Batch 4: From KODE STOCK Photos (Y, U, T sections) ────────────────────

    # Wajan & Penggorengan (YTI Fry Pan series)
    ("FP18CM",          "YTI Fry Pan 18 Cm",                             "Wajan & Penggorengan",    55_000, 11_000,    154),
    ("FP20CM",          "YTI Fry Pan 20 Cm",                             "Wajan & Penggorengan",    68_000, 13_600,    135),
    ("FP22CM",          "YTI Fry Pan 22 Cm",                             "Wajan & Penggorengan",    82_000, 16_400,    85),
    ("FP24CM",          "YTI Fry Pan 24 Cm",                             "Wajan & Penggorengan",    95_000, 19_000,    38),
    ("FP26CM",          "YTI Fry Pan 26 Cm",                             "Wajan & Penggorengan",   115_000, 23_000,    74),

    # Peralatan Dapur (YTI tools)
    ("CKYH03",          "YTI Cetakan Kue YH-03",                         "Peralatan Dapur",         25_000,  5_000,    135),
    ("QQMEE",           "YTI Gilingan Mie Ampia QQ MEE",                 "Peralatan Dapur",        145_000, 29_000,    67),
    ("GMY02",           "YTI Gilingan Mie CROWN Star AMPIA",             "Peralatan Dapur",        165_000, 33_000,    38),
    ("GMY01",           "YTI Gilingan Mie CROWN Star ATLAS",             "Peralatan Dapur",        165_000, 33_000,    59),
    ("GCAMPIA",         "YTI Gilingan Mie Golden Crown Ampia",           "Peralatan Dapur",        155_000, 31_000,    57),
    ("GCATLAS",         "YTI Gilingan Mie Golden Crown Atlas",           "Peralatan Dapur",        155_000, 31_000,    46),
    ("GMM",             "YTI Gilingan Mie MACATO Atlas",                 "Peralatan Dapur",        145_000, 29_000,    35),
    ("GMY02WRN",        "YTI Gilingan Mie YAHONG OZ Ampia Warna",        "Peralatan Dapur",        175_000, 35_000,    55),
    ("PJ",              "YTI Perasan Jeruk (Casa Nova Saftresse)",        "Peralatan Dapur",         35_000,  7_000,    134),

    # Gelas & Cangkir (UNICA series – variants by design H/HM/M/O)
    ("U.C-H",           "UNICA Cangkir (H)",                             "Gelas & Cangkir",         14_000,  2_800,    1787),
    ("U.C-HM",          "UNICA Cangkir (HM)",                            "Gelas & Cangkir",         14_000,  2_800,    1838),
    ("U.C-M",           "UNICA Cangkir (M)",                             "Gelas & Cangkir",         14_000,  2_800,    1491),
    ("U.C-O",           "UNICA Cangkir (O)",                             "Gelas & Cangkir",         14_000,  2_800,    1367),
    ("UM.504-M",        "UNICA Garpu UM-504 (M)",                        "Sendok, Garpu & Sumpit",   3_500,  1_000,    1808),
    ("UM.504-H",        "UNICA Garpu UM-504 (H)",                        "Sendok, Garpu & Sumpit",   3_500,  1_000,    3386),
    ("ULK06",           "UNICA Gelas Ice Cream LK.06 HM",                "Gelas & Cangkir",         12_000,  2_400,    1453),
    ("UM.230-H",        "UNICA Gelas Tanggung UM-230 H",                 "Gelas & Cangkir",         10_000,  2_000,    1111),
    ("U.250-12H",       "UNICA Gelas Tinggi U.250 (H) 12LSN",            "Gelas & Cangkir",         10_000,  2_000,    765),
    ("U.250-22H",       "UNICA Gelas Tinggi U.250 (H) 22LSN",            "Gelas & Cangkir",         10_000,  2_000,    869),
    ("U.250-HM",        "UNICA Gelas Tinggi U.250 (HM)",                 "Gelas & Cangkir",         10_000,  2_000,    1640),
    ("U.250-M",         "UNICA Gelas Tinggi U.250 (M)",                  "Gelas & Cangkir",         10_000,  2_000,    1419),
    ("U.250-O",         "UNICA Gelas Tinggi U.250 (O)",                  "Gelas & Cangkir",         10_000,  2_000,    820),
    ("UM.250-HM",       "UNICA Gelas Tinggi UM-250 (HM)",                "Gelas & Cangkir",         10_000,  2_000,    2036),

    # Peralatan Dapur (TA decorative trays, Talam, Talenan T-series)
    ("TA43KP",          "TA Emboss Panda TA-43+K",                       "Peralatan Dapur",        125_000, 25_000,    28),
    ("TA2LKBM",         "TA Lukis Bunga Matahari TA-2L+K",               "Peralatan Dapur",        145_000, 29_000,    52),
    ("TA2LKIA",         "TA Lukis Ikan Arwana TA-2L+K",                  "Peralatan Dapur",        145_000, 29_000,    68),
    ("TA2LKP",          "TA Lukis Palem TA-2L+K",                        "Peralatan Dapur",        145_000, 29_000,    51),
    ("MA-3455",         "Talam 13.5 Inch MA-3455",                       "Peralatan Dapur",         28_000,  5_600,    256),
    ("MA-3465",         "Talam 15.5 Inch MA-3465",                       "Peralatan Dapur",         35_000,  7_000,    235),
    ("TB-30",           "Talam Bulat 30 Inch",                           "Peralatan Dapur",         45_000,  9_000,    236),
    ("TB-40",           "Talam Bulat 40 Inch",                           "Peralatan Dapur",         58_000, 11_600,    121),
    ("TK-112/04",       "Talang Kue Set (Cake Tim) s/s",                 "Peralatan Dapur",         45_000,  9_000,    67),
    ("TM298",           "Talenan 29x19x0.23 Cm M-298 US",               "Peralatan Dapur",         22_000,  4_400,    420),
    ("TH-B",            "Talenan Hijau (B)",                             "Peralatan Dapur",         18_000,  3_600,    341),
    ("TH-K",            "Talenan Hijau (K)",                             "Peralatan Dapur",         15_000,  3_000,    621),
    ("TM-K",            "Talenan Merah (K)",                             "Peralatan Dapur",         15_000,  3_000,    607),
    ("TPS",             "Talenan Pisau Set HS",                          "Peralatan Dapur",         65_000, 13_000,    122),

    # ── Batch 5: From KODE STOCK Photos (O, P, I sections) ────────────────────

    # Peralatan Dapur (Oil Pot series)
    ("YD601",           "Oil Free Baking Pan 42x26.5x5.5Cm YD-601",     "Peralatan Dapur",         85_000, 17_000,    63),
    ("OILPOTM",         "Oil Pot 12 Cm/1.1 Ltr CORNER",                 "Peralatan Dapur",         18_000,  3_600,    479),
    ("OPYD105",         "Oil Pot 555 s/s 12 Cm YD-105 OMIZU",           "Peralatan Dapur",         22_000,  4_400,    323),
    ("OPP",             "Oil Pot PREMIUM s/s 12 Cm GH",                  "Peralatan Dapur",         25_000,  5_000,    155),
    ("YD596",           "Oil Pot s/s 1.2 Ltr CHN-BLK YD-596",           "Peralatan Dapur",         35_000,  7_000,    1),
    ("OPROSH",          "Oil Pot s/s 12 Cm ROSH",                        "Peralatan Dapur",         20_000,  4_000,    1),
    ("OP-11CM",         "Oil Pot W/Strainer s/s 11 Cm GH",               "Peralatan Dapur",         28_000,  5_600,    233),

    # Saringan & Penyaring (Oil Strainer)
    ("OS-22.5",         "Oil Strainer Premium Tebal 22.5 Cm",            "Saringan & Penyaring",    28_000,  5_600,    678),
    ("OS-25.5",         "Oil Strainer Premium Tebal 25.5 Cm",            "Saringan & Penyaring",    35_000,  7_000,   48),

    # Peralatan Listrik (OMICKO Blender series)
    ("BOT11GN",         "OMICKO Blender 6 Mata Pisau T 11A",             "Peralatan Listrik",      245_000, 49_000,   60),
    ("829",             "OMICKO Blender Copper 829",                     "Peralatan Listrik",      225_000, 45_000,    44),
    ("BYGG",            "OMICKO Blender Y66",                            "Peralatan Listrik",      195_000, 39_000,    32),
    ("828",             "OMICKO Copper Food 828",                        "Peralatan Listrik",      265_000, 53_000,    13),
    ("CGM",             "OMICKO Copper Grinder Merah",                   "Peralatan Listrik",      125_000, 25_000,    24),

    # Wajan & Penggorengan (Pan With Hanger series)
    ("PWH-TTP-KACA",    "Pan W/Hanger s/s Tutup Kaca 15-24 CORNER",     "Wajan & Penggorengan",   185_000, 37_000,    52),
    ("PWH-15CMGH",      "Pan With Hanger (Shabu Kecil) s/s 15 Cm",      "Wajan & Penggorengan",    65_000, 13_000,    84),
    ("PWHM15-24",       "Pan With Hanger 15-24 Cm GH (Megra)",           "Wajan & Penggorengan",   165_000, 33_000,    55),
    ("PWH-15-24CM",     "Pan With Hanger 15-24 Cm GOLDEN HORSE",         "Wajan & Penggorengan",   165_000, 33_000,    6),
    ("PWH15-CM",        "Pan With Hanger s/s 16 Cm",                     "Wajan & Penggorengan",    72_000, 14_400,    116),
    ("PWH-17CMGH",      "Pan With Hanger s/s 17 Cm GH",                  "Wajan & Penggorengan",    85_000, 17_000,    46),
    ("PWH17-CM",        "Pan With Hanger s/s 17 Cm Tutup Kaca GH",       "Wajan & Penggorengan",    95_000, 19_000,    8),
    ("X-134/17-26CM",   "Pan With Hanger s/s 17,20,23,26 Cm X-134",      "Wajan & Penggorengan",   350_000, 70_000,    94),
    ("PWH19-CM",        "Pan With Hanger s/s 19 Cm",                     "Wajan & Penggorengan",    95_000, 19_000,    110),
    ("PANWT20",         "Pan With Hanger s/s 20 Cm GH",                  "Wajan & Penggorengan",   105_000, 21_000,    81),
    ("PWH-21CMGH",      "Pan With Hanger s/s 21 Cm GH",                  "Wajan & Penggorengan",   115_000, 23_000,    63),
    ("PWH-24CMGH",      "Pan With Hanger s/s 24 Cm GH",                  "Wajan & Penggorengan",   125_000, 25_000,    3),

    # Panci & Pot
    ("PC-12BISTR",      "Panci Bistro 12 Pcs",                           "Panci & Pot",            550_000,110_000,   21),
    ("CP-4",            "Panci Coral Pot s/s 4 Pcs",                     "Panci & Pot",            350_000, 70_000,    4),
    ("IC-18-20-24CM-A", "IC Pot 3 Pc s/s 18,20,24 Cm 555 STAR",         "Panci & Pot",            185_000, 37_000,   29),
    ("IC-18-20-24CM-B", "IC Pot 3 Pc s/s 18,20,24 Cm NANFENG",          "Panci & Pot",            175_000, 35_000,    9),
    ("ICPOT-SSN8-T05A", "IC Pot Susun 8 s/s 16-32 Cm",                  "Panci & Pot",            450_000, 90_000,    31),
    ("IP-21/28",        "Ice Pot (Indian C.Pan) s/s 4 Pc 21-28 Cm",     "Panci & Pot",            285_000, 57_000,    32),
    ("HT19070046",      "Ice Pot HT-19070046",                           "Panci & Pot",            125_000, 25_000,    4),
    ("YD-551",          "Ice Pot YD-551",                                "Panci & Pot",            145_000, 29_000,    26),

    # Peralatan Dapur (Ice Bucket & Ice Scoop)
    ("IB-14CM",         "Ice Bucket s/s 14 Cm",                          "Peralatan Dapur",         25_000,  5_000,    376),
    ("IBT010",          "Ice Bucket s/s 16 Cm OMIZU T010",               "Peralatan Dapur",         32_000,  6_400,   72),
    ("IB",              "Ice Bucket s/s 2 Ltr 15.5x15.5 Cm",            "Peralatan Dapur",         45_000,  9_000,    255),
    ("SUS304",          "Ice Bucket Small 1.1Ltr 13.3x12.6 Cm",         "Peralatan Dapur",         35_000,  7_000,    132),
    ("ICYD104",         "Ice Crusher YD-104",                            "Peralatan Dapur",         35_000,  7_000,  712),
    ("ISS8",            "Ice Scoop s/s 8 Inch ISS-8",                   "Peralatan Dapur",         15_000,  3_000,    697),
    ("ISS9",            "Ice Scoop s/s 9 Inch ISS-9",                   "Peralatan Dapur",         18_000,  3_600,    284),
    ("ISS10",           "Ice Scoop s/s 10 Inch ISS-10",                 "Peralatan Dapur",         22_000,  4_400,    324),
]


# Override mapping: 127 produk yang sebelumnya di "Peralatan Dapur"
# dipecah ke 9 sub-kategori yang lebih spesifik.
SKU_CATEGORY_OVERRIDE = {
    # Baki, Nampan & Talam (28)
    "BKSY":"Baki, Nampan & Talam", "YD646":"Baki, Nampan & Talam",
    "YD589":"Baki, Nampan & Talam", "YD646-30CM":"Baki, Nampan & Talam",
    "YD590":"Baki, Nampan & Talam", "YD651":"Baki, Nampan & Talam",
    "YD591":"Baki, Nampan & Talam", "B-TOZA":"Baki, Nampan & Talam",
    "BK-32CM-CEPER":"Baki, Nampan & Talam", "BK-32CM-CEPER-CN":"Baki, Nampan & Talam",
    "BK-32CM-DALAM-CN":"Baki, Nampan & Talam", "BK-34CM":"Baki, Nampan & Talam",
    "BK-36CM":"Baki, Nampan & Talam", "ET2.5H32":"Baki, Nampan & Talam",
    "PP-517":"Baki, Nampan & Talam", "PP-517-KEMBANG":"Baki, Nampan & Talam",
    "NP-516-KB":"Baki, Nampan & Talam", "HUP30":"Baki, Nampan & Talam",
    "MA-3455":"Baki, Nampan & Talam", "MA-3465":"Baki, Nampan & Talam",
    "TB-30":"Baki, Nampan & Talam", "TB-40":"Baki, Nampan & Talam",
    "YD601":"Baki, Nampan & Talam", "TA43KP":"Baki, Nampan & Talam",
    "TA2LKBM":"Baki, Nampan & Talam", "TA2LKIA":"Baki, Nampan & Talam",
    "TA2LKP":"Baki, Nampan & Talam", "TK-112/04":"Baki, Nampan & Talam",

    # Gantungan, Kapstock & Hanger (19)
    "GKV":"Gantungan, Kapstock & Hanger", "238-CORNER":"Gantungan, Kapstock & Hanger",
    "285-CORNER":"Gantungan, Kapstock & Hanger", "A38":"Gantungan, Kapstock & Hanger",
    "HW130":"Gantungan, Kapstock & Hanger", "E411-5":"Gantungan, Kapstock & Hanger",
    "181-G8857":"Gantungan, Kapstock & Hanger", "E-412-2":"Gantungan, Kapstock & Hanger",
    "A338-LL610":"Gantungan, Kapstock & Hanger", "KJ5K":"Gantungan, Kapstock & Hanger",
    "YD602":"Gantungan, Kapstock & Hanger", "K7KAIT-PD":"Gantungan, Kapstock & Hanger",
    "K7KAIT-PJ":"Gantungan, Kapstock & Hanger", "K8KJ":"Gantungan, Kapstock & Hanger",
    "KLL347":"Gantungan, Kapstock & Hanger", "K6RX":"Gantungan, Kapstock & Hanger",
    "4855":"Gantungan, Kapstock & Hanger", "FDS-S100":"Gantungan, Kapstock & Hanger",
    "FDS-S110":"Gantungan, Kapstock & Hanger",

    # Rak Penyimpanan (15)
    "5406P6R":"Rak Penyimpanan", "RA4X4":"Rak Penyimpanan",
    "TW608M1046":"Rak Penyimpanan", "RAK-PRG":"Rak Penyimpanan",
    "B045":"Rak Penyimpanan", "B003":"Rak Penyimpanan", "B002":"Rak Penyimpanan",
    "RPA243CF":"Rak Penyimpanan", "RPA272CF":"Rak Penyimpanan",
    "RPA281CF":"Rak Penyimpanan", "RPA282CF":"Rak Penyimpanan",
    "RPA":"Rak Penyimpanan", "B004":"Rak Penyimpanan",
    "B047":"Rak Penyimpanan", "B005":"Rak Penyimpanan",

    # Talenan & Pisau Set (10)
    "TGBAB":"Talenan & Pisau Set", "TGBAK":"Talenan & Pisau Set",
    "TTB":"Talenan & Pisau Set", "TTK":"Talenan & Pisau Set",
    "TM298":"Talenan & Pisau Set", "TH-B":"Talenan & Pisau Set",
    "TH-K":"Talenan & Pisau Set", "TM-K":"Talenan & Pisau Set",
    "TPS":"Talenan & Pisau Set", "SESS5000CS":"Talenan & Pisau Set",

    # Timbangan Dapur (7)
    "HLTIMB2KG":"Timbangan Dapur", "HLTIMB3KG":"Timbangan Dapur",
    "SHKDO2000":"Timbangan Dapur", "SHKDO3000":"Timbangan Dapur",
    "TIM-2KG-SHUMA":"Timbangan Dapur", "TIM-3KG-SHUMA":"Timbangan Dapur",
    "TIM-5KG-SHUMA":"Timbangan Dapur",

    # Oil Pot & Ice Bucket (15)
    "IB-14CM":"Oil Pot & Ice Bucket", "IBT010":"Oil Pot & Ice Bucket",
    "IB":"Oil Pot & Ice Bucket", "SUS304":"Oil Pot & Ice Bucket",
    "ICYD104":"Oil Pot & Ice Bucket", "ISS10":"Oil Pot & Ice Bucket",
    "ISS8":"Oil Pot & Ice Bucket", "ISS9":"Oil Pot & Ice Bucket",
    "M-050":"Oil Pot & Ice Bucket", "OILPOTM":"Oil Pot & Ice Bucket",
    "OPYD105":"Oil Pot & Ice Bucket", "OPP":"Oil Pot & Ice Bucket",
    "YD596":"Oil Pot & Ice Bucket", "OPROSH":"Oil Pot & Ice Bucket",
    "OP-11CM":"Oil Pot & Ice Bucket",

    # Penjepit, Tong & Sekop (14)
    "JG":"Penjepit, Tong & Sekop", "JI":"Penjepit, Tong & Sekop",
    "JK-001":"Penjepit, Tong & Sekop", "JKK-12IN-HS":"Penjepit, Tong & Sekop",
    "JKK-9IN-HS":"Penjepit, Tong & Sekop", "JK.WT10.5CM":"Penjepit, Tong & Sekop",
    "JK.WT5.5CM":"Penjepit, Tong & Sekop", "JK.WT6.5CM":"Penjepit, Tong & Sekop",
    "JK.WT7.5CM":"Penjepit, Tong & Sekop", "JK.WT8.5CM-10LS":"Penjepit, Tong & Sekop",
    "JK.WT8.5CM-14LS":"Penjepit, Tong & Sekop", "JK.WT9.5CM":"Penjepit, Tong & Sekop",
    "JY1144":"Penjepit, Tong & Sekop", "A320-LL592":"Penjepit, Tong & Sekop",

    # Alat Pengolahan Makanan (16)
    "YD-564":"Alat Pengolahan Makanan", "YD-562":"Alat Pengolahan Makanan",
    "YD-563":"Alat Pengolahan Makanan", "YD-565":"Alat Pengolahan Makanan",
    "RP35CM":"Alat Pengolahan Makanan", "GND-P203":"Alat Pengolahan Makanan",
    "N705MC":"Alat Pengolahan Makanan", "CKYH03":"Alat Pengolahan Makanan",
    "QQMEE":"Alat Pengolahan Makanan", "GMY02":"Alat Pengolahan Makanan",
    "GMY01":"Alat Pengolahan Makanan", "GCAMPIA":"Alat Pengolahan Makanan",
    "GCATLAS":"Alat Pengolahan Makanan", "GMM":"Alat Pengolahan Makanan",
    "GMY02WRN":"Alat Pengolahan Makanan", "PJ":"Alat Pengolahan Makanan",

    # Aksesori Dapur Lainnya (3)
    "VIXION":"Aksesori Dapur Lainnya",
    "N209":"Aksesori Dapur Lainnya", "N929":"Aksesori Dapur Lainnya",
}


def _seed_products(db, categories):
    import hashlib
    cat_map = {c.name: c for c in categories}
    products = []
    for sku, name, cat_name, price, holding, stock in PRODUCT_DATA:
        final_cat = SKU_CATEGORY_OVERRIDE.get(sku, cat_name)
        # cost_price = 60-72% dari unit_price (markup distributor 40-65%)
        # Deterministic via hash(SKU) — reproducible antar seed run.
        h = int(hashlib.md5(sku.encode()).hexdigest(), 16)
        ratio = 0.60 + (h % 1000) / 1000 * 0.12
        cost = round(price * ratio / 100) * 100   # bulatkan ke ratusan rupiah
        p = Product(
            sku=sku,
            name=name,
            category_id=cat_map[final_cat].id,
            unit_price=Decimal(str(price)),
            cost_price=Decimal(str(cost)),
            holding_cost=Decimal(str(holding)),
            current_stock=stock,
        )
        db.add(p)
        products.append(p)
    db.flush()
    return products


# ── Product-Supplier links ────────────────────────────────────────────────────
# Setiap produk mapping ke TEPAT 1 supplier. Aturan utama:
#   "Produk dengan brand yang sama selalu datang dari supplier yang sama."
#
# Mekanisme:
#   1. BRAND_TO_SUPPLIER → tabel utama (brand keyword → kode supplier)
#   2. Untuk produk tanpa brand jelas:
#        - keyword agent-style (jepit, sekop, dll.) → CN-03
#        - keyword premium/elektronik              → CN-02
#        - kategori stainless cookware             → IN-01
#        - default                                 → CN-01

# Mapping per brand. Kunci di-lowercase; cocok kalau string ini muncul
# sebagai token di nama produk (whole-word match).
BRAND_TO_SUPPLIER = {
    # ── Brand India (IN-01: mainstream stainless cookware India) ─────────
    "vinod":    "IN-01",
    "k9":       "IN-01",
    "hammered": "IN-01",   # ware bermotif palu khas India
    "mayur":    "IN-01",

    # ── Brand India premium / specialty (IN-02) ──────────────────────────
    "decent":   "IN-02",
    "n.":       "IN-02",   # N. Dutch Oven (Indian-style large cookware)

    # ── Brand China premium (CN-02: manufaktur branded/elektronik) ───────
    "shuma":    "CN-02",
    "omicko":   "CN-02",
    "homelux":  "CN-02",
    "eagle":    "CN-02",
    "daisy":    "CN-02",
    "g2000":    "CN-02",
    "corner":   "CN-02",

    # ── Brand China mainstream (CN-01: manufaktur volume) ────────────────
    "yti":      "CN-01",
    "unica":    "CN-01",
    "acm":      "CN-01",
    "lbg":      "CN-01",
    "nagata":   "CN-01",
    "nagako":   "CN-01",
    "fujika":   "CN-01",
    "omizu":    "CN-01",
    "shore":    "CN-01",
    "j.k":      "CN-01",   # J.K WATI series
    "boya":     "CN-01",
    "shallow":  "CN-01",
    "ej":       "CN-01",   # EJ Talenan series
    "sa":       "CN-01",
    "gunindo":  "CN-01",
    "ta":       "CN-01",   # TA decorative trays
}

# Item kategori "agen" — small parts, miscellaneous accessories → CN-03
_AGENT_KEYWORDS = (
    "jepit", "sekop", "peeler", "egg moul", "rolling pin", "salad tong",
    "food clip", "saringan teh", "kain lap", "sikat", "lampu",
    "ice scoop", "ice crusher", "gantungan tissu", "gantungan tempel",
    "perasan jeruk", "talenan pisau",
)

# Item premium/elektronik tanpa brand → CN-02
_PREMIUM_KEYWORDS = (
    "rice cooker", "magic com", "seterika", "blender", "mixer",
    "juicer", "air fryer", "teko listrik", "timbangan", "digital",
    "vacuum",
)

# Kategori cookware stainless → IN-01 sebagai default kalau tidak ada brand
_INDIA_STAINLESS_CATEGORIES = (
    "Panci & Pot", "Wajan & Penggorengan",
)


def _pick_supplier_for_product(product_name: str, category_name: str,
                                supplier_map: dict) -> str:
    """Mapping: brand-known → fixed supplier; jika tidak, fallback heuristic."""
    n_lower = product_name.lower()
    tokens = set(n_lower.replace(",", " ").replace("/", " ").split())

    # 1. BRAND match (cek whole-word match dulu untuk presisi)
    for brand, sup_code in BRAND_TO_SUPPLIER.items():
        if brand in tokens or n_lower.startswith(brand + " "):
            return supplier_map[_SUP_CODE_TO_NAME[sup_code]].id

    # 2. Item agent-style (kata kunci, bukan brand)
    if any(k in n_lower for k in _AGENT_KEYWORDS):
        return supplier_map[_SUP_CODE_TO_NAME["CN-03"]].id

    # 3. Item premium/elektronik tanpa brand
    if any(k in n_lower for k in _PREMIUM_KEYWORDS):
        return supplier_map[_SUP_CODE_TO_NAME["CN-02"]].id

    # 4. Cookware stainless kategori India tradisi
    if category_name in _INDIA_STAINLESS_CATEGORIES and (
        "s/s" in n_lower or "stainless" in n_lower
    ):
        return supplier_map[_SUP_CODE_TO_NAME["IN-01"]].id

    # 5. Default mainstream
    return supplier_map[_SUP_CODE_TO_NAME["CN-01"]].id


_SUP_CODE_TO_NAME = {
    "CN-01": "Supplier CN-01 (Manufacturer)",
    "CN-02": "Supplier CN-02 (Manufacturer)",
    "CN-03": "Supplier CN-03 (Agent)",
    "IN-01": "Supplier IN-01 (Manufacturer)",
    "IN-02": "Supplier IN-02 (Manufacturer)",
}


def _seed_product_suppliers(db, products, suppliers) -> int:
    supplier_map = {s.name: s for s in suppliers}
    count = 0
    for p in products:
        sid = _pick_supplier_for_product(p.name, p.category.name, supplier_map)
        db.add(ProductSupplier(
            product_id=p.id,
            supplier_id=sid,
            is_primary=1,
        ))
        count += 1
    db.flush()
    return count


# ── Customers ────────────────────────────────────────────────────────────────
# 1 walk-in placeholder (UMU-000) + 50 langganan (LGN-001 .. LGN-050).
# Identitas customer disamarkan total — codename saja, tanpa info tipe bisnis,
# untuk menjaga kerahasiaan data mitra.

def _seed_customers(db):
    """Seed UMU-000 + 50 langganan."""
    customers = []

    # Walk-in placeholder
    walkin = Customer(
        code="UMU-000",
        name="UMU-000",
        type=CustomerType.UMUM,
        is_active=1,
    )
    db.add(walkin)
    customers.append(walkin)

    # 50 langganan dengan codename saja
    for i in range(1, 51):
        code = f"LGN-{i:03d}"
        c = Customer(
            code=code,
            name=code,
            type=CustomerType.LANGGANAN,
            is_active=1,
        )
        db.add(c)
        customers.append(c)

    db.flush()
    print(f"  -> Added {len(customers)} customers (1 UMU + 50 LGN)")
    return customers


# ── Inbound Orders ────────────────────────────────────────────────────────────

def _seed_inbound_orders(db, suppliers, products):
    """
    Generate PO secara realistis untuk distributor B2B:
      - Interval 5-12 hari antar PO (rata-rata 1-2 PO per minggu)
      - Total 5 tahun → ~200-300 PO (sebelumnya 60, kurang realistis)
      - Supplier dipilih dengan weighted probability berdasarkan ukuran
        portfolio (supplier dengan banyak produk lebih sering di-order)
      - Tiap PO berisi 5-15 produk dari portfolio supplier tersebut
      - Konsisten dengan brand→supplier mapping (BRAND_TO_SUPPLIER)
    """
    import math

    # Group produk berdasarkan primary supplier
    products_by_supplier: dict = {s.id: [] for s in suppliers}
    ps_rows = db.query(ProductSupplier).filter(ProductSupplier.is_primary == 1).all()
    for ps in ps_rows:
        if ps.supplier_id in products_by_supplier:
            products_by_supplier[ps.supplier_id].append(ps.product_id)

    product_by_id = {p.id: p for p in products}

    # Weighted probability: supplier dengan portfolio besar (mis. CN-01 dengan
    # 228 produk) lebih sering di-order daripada supplier kecil (IN-02 dengan 6).
    # Sqrt-weight supaya supplier kecil tetap dapat porsi cukup, bukan hanya
    # supplier terbesar yang dominan.
    weights = [
        math.sqrt(len(products_by_supplier.get(s.id, []))) for s in suppliers
    ]

    orders = []
    current_dt = START_DATE
    today = date.today()
    while current_dt <= today:
        supplier = random.choices(suppliers, weights=weights, k=1)[0]
        supplier_products = products_by_supplier.get(supplier.id, [])
        if not supplier_products:
            current_dt += timedelta(days=random.randint(5, 12))
            continue

        lt = supplier.lead_time_avg + random.randint(-5, 10)
        arrival_dt = current_dt + timedelta(days=lt)

        order = InboundOrder(
            supplier_id=supplier.id,
            order_date=current_dt,
            arrival_date=arrival_dt if arrival_dt <= today else None,
            ordering_cost=Decimal(str(random.randint(200_000, 500_000))),
            status=InboundStatus.ARRIVED if arrival_dt <= today else InboundStatus.IN_TRANSIT,
        )
        db.add(order)
        db.flush()

        # 5-15 produk per PO, qty 50-300 per produk
        # unit_cost mengacu ke product.cost_price (konsisten antar PO)
        k = min(random.randint(5, 15), len(supplier_products))
        for pid in random.sample(supplier_products, k=k):
            prod = product_by_id.get(pid)
            if not prod:
                continue
            db.add(InboundDetail(
                inbound_id=order.id,
                product_id=prod.id,
                quantity_ordered=random.randint(50, 300),
                unit_cost=prod.cost_price,
            ))

        orders.append(order)
        current_dt += timedelta(days=random.randint(5, 12))

    db.flush()
    return orders


# ── Sales Transactions ────────────────────────────────────────────────────────

SEASONAL_WEIGHTS = {
    1: 1.3, 2: 0.9, 3: 1.0, 4: 0.95, 5: 1.0,  6: 1.05,
    7: 1.2, 8: 1.0, 9: 0.95, 10: 1.0, 11: 1.4, 12: 1.5,
}

# Base monthly demand per category (units/month).
# Volume sengaja besar — UD. Jaya Agung Makmur adalah distributor B2B yang
# jual ke reseller dalam kuantitas besar, bukan toko ritel kecil.
# Angka di bawah merepresentasikan TOTAL pergerakan per kategori per bulan
# (langganan + walk-in).
BASE_DEMAND_BY_CATEGORY = {
    "Bowl & Mangkuk":                  600,
    "Ember & Baskom":                  450,
    "Gelas & Cangkir":                1000,
    "Panci & Pot":                     150,
    "Peralatan Listrik":               125,
    "Piring & Fast Food Dish":         500,
    "Saringan & Penyaring":            800,
    "Sendok, Garpu & Sumpit":         2000,
    "Wadah & Tempat Makan":            325,
    "Wajan & Penggorengan":            350,
    # Sub-kategori hasil pemecahan "Peralatan Dapur"
    "Baki, Nampan & Talam":            300,
    "Gantungan, Kapstock & Hanger":    500,
    "Rak Penyimpanan":                 125,
    "Talenan & Pisau Set":             400,
    "Timbangan Dapur":                 150,
    "Oil Pot & Ice Bucket":            350,
    "Penjepit, Tong & Sekop":          600,
    "Alat Pengolahan Makanan":         250,
    "Aksesori Dapur Lainnya":          400,
}

# Annual YoY growth rate per category
ANNUAL_GROWTH_BY_CATEGORY = {
    "Bowl & Mangkuk":                 0.03,
    "Ember & Baskom":                 0.02,
    "Gelas & Cangkir":                0.04,
    "Panci & Pot":                    0.02,
    "Peralatan Listrik":              0.05,
    "Piring & Fast Food Dish":        0.03,
    "Saringan & Penyaring":           0.02,
    "Sendok, Garpu & Sumpit":         0.01,
    "Wadah & Tempat Makan":           0.04,
    "Wajan & Penggorengan":           0.03,
    # Sub-kategori hasil pemecahan "Peralatan Dapur"
    "Baki, Nampan & Talam":           0.02,
    "Gantungan, Kapstock & Hanger":   0.03,
    "Rak Penyimpanan":                0.03,
    "Talenan & Pisau Set":            0.03,
    "Timbangan Dapur":                0.04,
    "Oil Pot & Ice Bucket":           0.03,
    "Penjepit, Tong & Sekop":         0.02,
    "Alat Pengolahan Makanan":        0.04,
    "Aksesori Dapur Lainnya":         0.02,
}


# ── Indonesian Holiday Calendar (2021-2026) ──────────────────────────────────
# Tanggal 1 Syawal (Idul Fitri) per tahun — resmi dari SKB Kemenag RI.
LEBARAN_DAY_1 = {
    2021: date(2021, 5, 13),
    2022: date(2022, 5, 2),
    2023: date(2023, 4, 22),
    2024: date(2024, 4, 10),
    2025: date(2025, 3, 31),
    2026: date(2026, 3, 20),
}

# Hari libur nasional Indonesia. Toko UD. Jaya Agung Makmur diasumsikan tutup
# pada tanggal-tanggal ini. Set ini di-build sekali saat module load.
INDONESIAN_HOLIDAYS: set = set()


def _build_holidays() -> None:
    for year in range(2021, 2027):
        # Tanggal merah fixed
        INDONESIAN_HOLIDAYS.add(date(year, 1, 1))    # Tahun Baru Masehi
        INDONESIAN_HOLIDAYS.add(date(year, 5, 1))    # Hari Buruh
        INDONESIAN_HOLIDAYS.add(date(year, 6, 1))    # Hari Lahir Pancasila
        INDONESIAN_HOLIDAYS.add(date(year, 8, 17))   # HUT RI
        INDONESIAN_HOLIDAYS.add(date(year, 12, 25))  # Natal
        # Lebaran: 2 hari Idul Fitri + cuti bersama (~5 hari toko tutup)
        d1 = LEBARAN_DAY_1[year]
        for off in range(-1, 5):  # H-1 sampai H+4
            INDONESIAN_HOLIDAYS.add(d1 + timedelta(days=off))


_build_holidays()


def _is_toko_tutup(d: date) -> bool:
    """Toko tutup hari Minggu + libur nasional. Buka Senin–Sabtu lainnya."""
    if d.weekday() == 6:  # Minggu
        return True
    return d in INDONESIAN_HOLIDAYS


def _seasonal_multiplier_for_date(d: date) -> float:
    """Multiplier kebutuhan untuk tanggal tertentu: base bulanan + spike pre-Lebaran."""
    base = SEASONAL_WEIGHTS.get(d.month, 1.0)
    lebaran = LEBARAN_DAY_1.get(d.year)
    if lebaran:
        delta = (lebaran - d).days
        if 21 <= delta <= 42:        # 3-6 minggu sebelum: spike awal
            base *= 1.4
        elif 7 <= delta < 21:        # 1-3 minggu sebelum: puncak
            base *= 1.6
        elif 0 <= delta < 7:         # minggu terakhir sebelum Lebaran
            base *= 1.5
        elif -7 < delta < 0:         # 1 minggu setelah Lebaran: slump
            base *= 0.3
    return base


def _archetype_for_customer(code: str) -> str:
    """Distribusi: ~30% aktif (weekly), ~50% sedang (bi-weekly), ~20% kecil (monthly).
    Berdasarkan nomor langganan modulo 10 → deterministic per code."""
    try:
        num = int(code.split("-")[1])
    except (IndexError, ValueError):
        return "sedang"
    mod = num % 10
    if mod <= 2:
        return "aktif"
    elif mod <= 7:
        return "sedang"
    else:
        return "kecil"


# (freq_range/bulan, jumlah_produk_per_order_range)
ARCHETYPE_CONFIG = {
    "aktif":  {"freq_range": (3, 5),  "products_range": (12, 22), "weight": 4},
    "sedang": {"freq_range": (1, 3),  "products_range": (6, 14),  "weight": 2},
    "kecil":  {"freq_range": (0, 2),  "products_range": (2, 7),   "weight": 1},
}


def _seed_sales(db, products, customers):
    """
    Customer-aware, order-based sales generation.

    LANGGANAN:
      • Tiap langganan punya archetype (aktif/sedang/kecil) dan portfolio (20-30 produk).
      • Per bulan generate N order (sesuai archetype) di tanggal kerja non-libur.
      • Per order: pilih random subset produk dari portfolio (multi-product, 1 nota).
      • Alokasi qty = (langganan share × monthly demand produk) / n_orders.
      • Lebaran lead-up: frekuensi & qty ter-boost (1.4-1.6×).
      • H-1 sampai H+4 Lebaran: toko tutup.

    UMU-000 (walk-in):
      • Generate 5-15 transaksi kecil per hari kerja.
      • Tiap tx: 1 produk (weighted by demand), qty 1-3.
      • Skip hari Minggu & libur nasional.
      • Sabtu lebih ramai (×1.3).
    """
    rng = random.Random(42)
    langganan = [c for c in customers if c.type == CustomerType.LANGGANAN]
    walkin = next(c for c in customers if c.type == CustomerType.UMUM)

    prod_ids = [p.id for p in products]

    # Build deterministic portfolio per langganan
    portfolios: dict = {}
    for c in langganan:
        crng = random.Random(hash(c.code) & 0xFFFFFFFF)
        n = crng.randint(20, 30)
        portfolios[c.id] = crng.sample(prod_ids, n)

    total_archetype_weight = sum(
        ARCHETYPE_CONFIG[_archetype_for_customer(c.code)]["weight"] for c in langganan
    )

    total_tx = 0
    cursor = date(START_DATE.year, START_DATE.month, 1)

    for month_num in range(HISTORY_MONTHS):
        days_in_month = (_next_month(cursor) - cursor).days
        month_seasonal = SEASONAL_WEIGHTS.get(cursor.month, 1.0)
        years_elapsed = month_num / 12.0

        # Pre-compute monthly demand per product
        monthly_demand: dict = {}
        for product in products:
            cat = product.category.name
            base = BASE_DEMAND_BY_CATEGORY.get(cat, 80)
            growth = ANNUAL_GROWTH_BY_CATEGORY.get(cat, 0.03)
            price_factor = max(0.3, min(2.0, 50_000 / max(float(product.unit_price), 1)))
            growth_factor = (1 + growth) ** years_elapsed
            qty = int(base * price_factor * month_seasonal * growth_factor * rng.uniform(0.85, 1.15))
            monthly_demand[product.id] = qty

        # Working days this month
        working_days = [
            cursor + timedelta(days=d)
            for d in range(days_in_month)
            if not _is_toko_tutup(cursor + timedelta(days=d))
        ]
        if not working_days:
            cursor = _next_month(cursor)
            continue

        # ── LANGGANAN ORDERS ─────────────────────────────────────────────
        for lgn in langganan:
            arche = _archetype_for_customer(lgn.code)
            cfg = ARCHETYPE_CONFIG[arche]

            # Frekuensi order bulan ini
            n_orders = rng.randint(*cfg["freq_range"])
            # Lebaran boost: bulan saat & 1 bulan sebelum Lebaran
            lebaran = LEBARAN_DAY_1.get(cursor.year)
            if lebaran:
                month_diff = (lebaran.year - cursor.year) * 12 + (lebaran.month - cursor.month)
                if 0 <= month_diff <= 1:
                    n_orders = int(n_orders * 1.4) + 1
            if n_orders <= 0:
                continue
            n_orders = min(n_orders, len(working_days))

            # Pick order dates roughly evenly spread (avoid clustering)
            step = max(1, len(working_days) // n_orders)
            chosen_indices = set()
            for i in range(n_orders):
                idx = i * step + rng.randint(0, max(0, step - 1))
                idx = min(idx, len(working_days) - 1)
                chosen_indices.add(idx)
            order_dates = sorted(working_days[i] for i in chosen_indices)
            actual_n_orders = len(order_dates)

            share_pct = (cfg["weight"] / total_archetype_weight) * 0.70
            portfolio = portfolios[lgn.id]

            for order_date in order_dates:
                day_mult = _seasonal_multiplier_for_date(order_date) / max(month_seasonal, 0.01)

                # Multi-product per order
                p_lo, p_hi = cfg["products_range"]
                n_products = rng.randint(p_lo, min(p_hi, len(portfolio)))
                products_in_order = rng.sample(portfolio, n_products)

                tx_hour = rng.randint(9, 16)

                for pid in products_in_order:
                    monthly = monthly_demand.get(pid, 0)
                    if monthly == 0:
                        continue
                    base_qty = (monthly * share_pct) / actual_n_orders
                    qty = int(base_qty * day_mult * rng.uniform(0.6, 1.4))
                    if qty < 1:
                        qty = 1
                    db.add(SalesTransaction(
                        product_id=pid,
                        customer_id=lgn.id,
                        quantity=qty,
                        transaction_date=datetime.combine(
                            order_date, datetime.min.time().replace(hour=tx_hour)
                        ),
                    ))
                    total_tx += 1

        # ── WALK-IN (UMU-000) ────────────────────────────────────────────
        weights = [max(1, monthly_demand.get(p.id, 0)) for p in products]

        for wday in working_days:
            day_mult = _seasonal_multiplier_for_date(wday) / max(month_seasonal, 0.01)
            base_n = rng.randint(5, 15)
            if wday.weekday() == 5:  # Sabtu lebih ramai
                base_n = int(base_n * 1.3)
            n_tx = max(1, int(base_n * day_mult))

            for _ in range(n_tx):
                pid = rng.choices(prod_ids, weights=weights, k=1)[0]
                qty = rng.randint(1, 3)
                db.add(SalesTransaction(
                    product_id=pid,
                    customer_id=walkin.id,
                    quantity=qty,
                    transaction_date=datetime.combine(
                        wday, datetime.min.time().replace(hour=rng.randint(9, 17))
                    ),
                ))
                total_tx += 1

        cursor = _next_month(cursor)

    db.flush()
    print(f"  -> Generated {total_tx:,} sales transactions (order-based, customer-aware)")


def _next_month(d: date) -> date:
    if d.month == 12:
        return date(d.year + 1, 1, 1)
    return date(d.year, d.month + 1, 1)


if __name__ == "__main__":
    run()
