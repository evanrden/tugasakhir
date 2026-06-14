"""
PDF Export Service
──────────────────
Generate professional PDF reports menggunakan ReportLab untuk:
  • Rekap Penjualan Tahunan (sales_recap)
  • Saldo Stok per Kategori (stock_balance)
  • Identifikasi Produk Overstock (overstock)

Setiap PDF menyertakan header (nama perusahaan + judul + tanggal cetak),
tabel data utama, dan footer (nomor halaman) untuk presentasi formal.
"""

from __future__ import annotations

from datetime import datetime
from io import BytesIO
from typing import List

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer, PageBreak
)

COMPANY_NAME = "UD. Jaya Agung Makmur"
TAGLINE = "Sistem Informasi Manajemen Inventaris berbasis DSS"

# ── Style helpers ─────────────────────────────────────────────────────────────

_styles = getSampleStyleSheet()
_title_style = ParagraphStyle(
    "Title", parent=_styles["Heading1"],
    fontSize=14, leading=18, spaceAfter=4, alignment=1,
)
_subtitle_style = ParagraphStyle(
    "Subtitle", parent=_styles["Normal"],
    fontSize=10, leading=14, spaceAfter=2, alignment=1,
    textColor=colors.HexColor("#475569"),
)
_meta_style = ParagraphStyle(
    "Meta", parent=_styles["Normal"],
    fontSize=9, leading=11, alignment=1, spaceAfter=14,
    textColor=colors.HexColor("#64748b"),
)
_section_style = ParagraphStyle(
    "Section", parent=_styles["Heading2"],
    fontSize=11, leading=14, spaceBefore=12, spaceAfter=6,
    textColor=colors.HexColor("#1e293b"),
)


def _header(title: str) -> List:
    """Build the common header block (company + title + timestamp)."""
    now = datetime.now().strftime("%d %B %Y, %H:%M WIB")
    return [
        Paragraph(COMPANY_NAME, _title_style),
        Paragraph(TAGLINE, _subtitle_style),
        Paragraph(title, _subtitle_style),
        Paragraph(f"Dicetak: {now}", _meta_style),
    ]


def _page_footer(canvas_obj, doc) -> None:
    """Print page number at bottom-center."""
    canvas_obj.saveState()
    canvas_obj.setFont("Helvetica", 8)
    canvas_obj.setFillColor(colors.HexColor("#94a3b8"))
    canvas_obj.drawCentredString(
        doc.pagesize[0] / 2.0, 10 * mm,
        f"Halaman {doc.page}"
    )
    canvas_obj.restoreState()


def _build_doc(buffer: BytesIO, *, landscape_mode: bool = False) -> SimpleDocTemplate:
    page = landscape(A4) if landscape_mode else A4
    return SimpleDocTemplate(
        buffer, pagesize=page,
        leftMargin=12 * mm, rightMargin=12 * mm,
        topMargin=12 * mm, bottomMargin=18 * mm,
    )


def _table_style(header_bg: str = "#1e40af") -> TableStyle:
    """Common table style: bold header, alternating row colors, grid lines."""
    return TableStyle([
        ("BACKGROUND",   (0, 0), (-1, 0), colors.HexColor(header_bg)),
        ("TEXTCOLOR",    (0, 0), (-1, 0), colors.white),
        ("FONTNAME",     (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE",     (0, 0), (-1, -1), 8),
        ("ALIGN",        (0, 0), (-1, 0), "CENTER"),
        ("VALIGN",       (0, 0), (-1, -1), "MIDDLE"),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1),
         [colors.white, colors.HexColor("#f1f5f9")]),
        ("GRID",         (0, 0), (-1, -1), 0.4, colors.HexColor("#cbd5e1")),
        ("BOTTOMPADDING",(0, 0), (-1, 0), 6),
        ("TOPPADDING",   (0, 0), (-1, 0), 6),
    ])


def _fmt_idr(value: float | int) -> str:
    """Format IDR sederhana tanpa simbol mata uang untuk PDF (lebih ringkas)."""
    return f"Rp {value:,.0f}".replace(",", ".")


def _fmt_num(value: float | int) -> str:
    return f"{value:,.0f}".replace(",", ".")


# ── Generator: Sales Recap ────────────────────────────────────────────────────

MONTHS_SHORT = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun",
                "Jul", "Ags", "Sep", "Okt", "Nov", "Des"]


def render_sales_recap(year: int, products: List[dict]) -> bytes:
    """
    Render Sales Recap as PDF (landscape A4).

    `products` adalah list dict dengan kunci: sku, name, abc_category, monthly[12], total.
    """
    buffer = BytesIO()
    doc = _build_doc(buffer, landscape_mode=True)
    story: List = _header(f"Rekap Penjualan Tahun {year}")

    # Build table data
    header_row = ["SKU", "Nama Produk", "ABC"] + MONTHS_SHORT + ["Total"]
    rows = [header_row]
    for p in products:
        monthly = p.get("monthly") or [0] * 12
        rows.append([
            p["sku"],
            p["name"][:38] + ("..." if len(p["name"]) > 38 else ""),
            (p.get("abc_category") or "-"),
            *[_fmt_num(q) for q in monthly],
            _fmt_num(p["total"]),
        ])

    # Total row
    monthly_totals = [sum(p.get("monthly", [0]*12)[m] for p in products) for m in range(12)]
    grand_total = sum(p["total"] for p in products)
    rows.append([
        "", "TOTAL", "",
        *[_fmt_num(q) for q in monthly_totals],
        _fmt_num(grand_total),
    ])

    table = Table(rows, repeatRows=1)
    style = _table_style()
    # Bold the last row (TOTAL)
    style.add("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")
    style.add("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#e0e7ff"))
    # Right-align numeric columns
    style.add("ALIGN", (3, 1), (-1, -1), "RIGHT")
    table.setStyle(style)

    story.append(Paragraph(f"Total {len(products)} produk", _section_style))
    story.append(table)

    doc.build(story, onFirstPage=_page_footer, onLaterPages=_page_footer)
    pdf = buffer.getvalue()
    buffer.close()
    return pdf


# ── Generator: Stock Balance ──────────────────────────────────────────────────

def render_stock_balance(categories: List[dict]) -> bytes:
    """
    Render Stock Balance as PDF (portrait A4).

    `categories` adalah list dict dengan kunci: category_name, total_products,
    total_stock_value, products[].
    """
    buffer = BytesIO()
    doc = _build_doc(buffer)
    story: List = _header("Laporan Saldo Stok per Kategori")

    # Summary table per kategori
    grand_value = sum(c["total_stock_value"] for c in categories)
    grand_products = sum(c["total_products"] for c in categories)

    summary_rows = [["Kategori", "Jumlah Produk", "Total Nilai Stok"]]
    for c in sorted(categories, key=lambda x: -x["total_stock_value"]):
        summary_rows.append([
            c["category_name"],
            _fmt_num(c["total_products"]),
            _fmt_idr(c["total_stock_value"]),
        ])
    summary_rows.append([
        "TOTAL", _fmt_num(grand_products), _fmt_idr(grand_value),
    ])

    summary = Table(summary_rows, colWidths=[80 * mm, 35 * mm, 55 * mm], repeatRows=1)
    s_style = _table_style()
    s_style.add("ALIGN", (1, 1), (-1, -1), "RIGHT")
    s_style.add("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")
    s_style.add("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#e0e7ff"))
    summary.setStyle(s_style)

    story.append(Paragraph("Ringkasan per Kategori", _section_style))
    story.append(summary)

    # Detail table per kategori (page break per kategori untuk readability)
    for c in sorted(categories, key=lambda x: x["category_name"]):
        story.append(PageBreak())
        story.append(Paragraph(
            f"Detail Kategori: {c['category_name']} "
            f"({c['total_products']} produk, {_fmt_idr(c['total_stock_value'])})",
            _section_style
        ))
        detail_rows = [["SKU", "Nama Produk", "ABC", "Stok", "Harga", "Nilai Stok"]]
        for p in sorted(c["products"], key=lambda x: -x["stock_value"]):
            detail_rows.append([
                p["sku"],
                p["name"][:42] + ("..." if len(p["name"]) > 42 else ""),
                (p.get("abc_category") or "-"),
                _fmt_num(p["current_stock"]),
                _fmt_idr(p["unit_price"]),
                _fmt_idr(p["stock_value"]),
            ])
        d_table = Table(
            detail_rows,
            colWidths=[22 * mm, 70 * mm, 12 * mm, 18 * mm, 25 * mm, 28 * mm],
            repeatRows=1,
        )
        d_style = _table_style()
        d_style.add("ALIGN", (3, 1), (-1, -1), "RIGHT")
        d_table.setStyle(d_style)
        story.append(d_table)

    doc.build(story, onFirstPage=_page_footer, onLaterPages=_page_footer)
    pdf = buffer.getvalue()
    buffer.close()
    return pdf


# ── Generator: Overstock ──────────────────────────────────────────────────────

def render_overstock(items: List[dict], threshold_multiplier: float) -> bytes:
    """
    Render Overstock report as PDF.

    `items` adalah list dict dengan kunci: sku, name, abc_category, current_stock,
    eoq, threshold, excess_qty, unit_price, excess_value.
    """
    buffer = BytesIO()
    doc = _build_doc(buffer, landscape_mode=True)
    story: List = _header(
        f"Identifikasi Produk Overstock "
        f"(threshold = {threshold_multiplier:g}× EOQ)"
    )

    total_excess_qty = sum(i["excess_qty"] for i in items)
    total_excess_value = sum(i["excess_value"] for i in items)

    story.append(Paragraph(
        f"Ditemukan <b>{len(items)} produk overstock</b> dengan total kelebihan "
        f"<b>{_fmt_num(total_excess_qty)} unit</b> "
        f"senilai <b>{_fmt_idr(total_excess_value)}</b>.",
        _styles["Normal"],
    ))
    story.append(Spacer(1, 8))

    rows = [["SKU", "Nama Produk", "ABC", "Stok", "EOQ", "Threshold", "Kelebihan", "Harga", "Nilai Kelebihan"]]
    for i in items:
        rows.append([
            i["sku"],
            i["name"][:38] + ("..." if len(i["name"]) > 38 else ""),
            (i.get("abc_category") or "-"),
            _fmt_num(i["current_stock"]),
            _fmt_num(i["eoq"]),
            _fmt_num(i["threshold"]),
            _fmt_num(i["excess_qty"]),
            _fmt_idr(i["unit_price"]),
            _fmt_idr(i["excess_value"]),
        ])
    rows.append([
        "", "TOTAL", "", "", "", "",
        _fmt_num(total_excess_qty), "", _fmt_idr(total_excess_value),
    ])

    table = Table(rows, repeatRows=1)
    style = _table_style()
    style.add("ALIGN", (3, 1), (-1, -1), "RIGHT")
    style.add("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold")
    style.add("BACKGROUND", (0, -1), (-1, -1), colors.HexColor("#fef3c7"))
    table.setStyle(style)
    story.append(table)

    doc.build(story, onFirstPage=_page_footer, onLaterPages=_page_footer)
    pdf = buffer.getvalue()
    buffer.close()
    return pdf
