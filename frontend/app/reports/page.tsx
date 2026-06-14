"use client";

import { useCallback, useEffect, useState } from "react";
import * as XLSX from "xlsx";
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Cell,
} from "recharts";
import {
  fetchSalesRecap, fetchStockBalance, fetchOverstock, fetchSalesByCustomer,
  salesRecapPdfUrl, stockBalancePdfUrl, overstockPdfUrl,
  type SalesRecapRow, type SalesRecapResponse,
  type StockBalanceCategory, type OverstockItem,
  type SalesByCustomerResponse,
} from "@/lib/api";
import { abcBadge, formatIDR as fmtIDR, fmtNum as fmt } from "@/lib/ui";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Ags", "Sep", "Okt", "Nov", "Des"];
const PAGE_SALES = 50;

function exportXlsx(rows: Record<string, unknown>[], filename: string) {
  const ws = XLSX.utils.json_to_sheet(rows);
  const wb = XLSX.utils.book_new();
  XLSX.utils.book_append_sheet(wb, ws, "Data");
  XLSX.writeFile(wb, `${filename}.xlsx`);
}

function ExportButton({ onClick }: { onClick: () => void }) {
  return (
    <button
      onClick={onClick}
      className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold border border-emerald-300 dark:border-emerald-700 text-emerald-700 dark:text-emerald-400 rounded-lg hover:bg-emerald-50 dark:hover:bg-emerald-900/20 transition-colors"
    >
      <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
          d="M12 10v6m0 0l-3-3m3 3l3-3m2 8H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
      </svg>
      Export Excel
    </button>
  );
}

function PdfButton({ url }: { url: string }) {
  // Direct download via anchor tag; backend returns Content-Disposition: attachment.
  return (
    <a
      href={url}
      target="_blank"
      rel="noopener noreferrer"
      className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold border border-red-300 dark:border-red-700 text-red-700 dark:text-red-400 rounded-lg hover:bg-red-50 dark:hover:bg-red-900/20 transition-colors"
    >
      <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
          d="M9 12h6m-6 4h6m2 5H7a2 2 0 01-2-2V5a2 2 0 012-2h5.586a1 1 0 01.707.293l5.414 5.414a1 1 0 01.293.707V19a2 2 0 01-2 2z" />
      </svg>
      Download PDF
    </a>
  );
}

function BarTooltip({ active, payload, label }: { active?: boolean; payload?: { value: number }[]; label?: string }) {
  if (!active || !payload?.length) return null;
  return (
    <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg px-3 py-2 text-xs shadow-lg">
      <p className="font-semibold text-gray-700 dark:text-gray-300 mb-1">{label}</p>
      <p className="text-gray-800 dark:text-gray-200">{fmt(payload[0].value)} unit</p>
    </div>
  );
}

// ── Tab 1: Rekap Omset per Barang ─────────────────────────────────────────────

function SalesRecapTab() {
  const [data, setData] = useState<SalesRecapResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [selectedYear, setSelectedYear] = useState<number | null>(null);
  const [search, setSearch] = useState("");
  const [chartProduct, setChartProduct] = useState<SalesRecapRow | null>(null);
  const [page, setPage] = useState(1);
  const [compareYoY, setCompareYoY] = useState(false);

  const load = useCallback(async (year?: number, compare = false) => {
    setLoading(true);
    setError(false);
    setChartProduct(null);
    try {
      const res = await fetchSalesRecap(year, compare);
      setData(res);
      setSelectedYear(res.year);
      setPage(1);
    } catch {
      setError(true);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(undefined, compareYoY); }, [load, compareYoY]);

  const showYoY = compareYoY && data?.compare_year != null;

  const filtered = (data?.products ?? []).filter((p) =>
    !search ||
    p.name.toLowerCase().includes(search.toLowerCase()) ||
    p.sku.toLowerCase().includes(search.toLowerCase())
  );

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SALES));
  const safePage = Math.min(page, totalPages);
  const paginated = filtered.slice((safePage - 1) * PAGE_SALES, safePage * PAGE_SALES);

  const totalRow = filtered.reduce<number[]>(
    (acc, p) => acc.map((v, i) => v + p.monthly[i]),
    Array(12).fill(0)
  );

  const maxQty = chartProduct ? Math.max(...chartProduct.monthly) : 0;

  return (
    <div className="space-y-4">
      {/* Controls */}
      <div className="flex flex-wrap items-center gap-3">
        <div className="flex items-center gap-1.5">
          <span className="text-xs text-gray-400 mr-1">Tahun:</span>
          {(data?.available_years ?? []).map((y) => (
            <button
              key={y}
              onClick={() => load(y, compareYoY)}
              className={`px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors ${
                y === selectedYear
                  ? "bg-blue-600 text-white"
                  : "bg-white dark:bg-gray-700 border border-gray-200 dark:border-gray-600 text-gray-500 dark:text-gray-400 hover:bg-gray-50"
              }`}
            >
              {y}
            </button>
          ))}
        </div>
        <label className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-white dark:bg-gray-700 border border-gray-200 dark:border-gray-600 cursor-pointer hover:bg-gray-50 dark:hover:bg-gray-600 transition-colors">
          <input
            type="checkbox"
            checked={compareYoY}
            onChange={(e) => setCompareYoY(e.target.checked)}
            className="w-3.5 h-3.5 accent-blue-600"
          />
          <span className="text-xs font-semibold text-gray-700 dark:text-gray-300">
            Bandingkan {selectedYear ? selectedYear - 1 : "tahun lalu"}
          </span>
        </label>
        <div className="relative ml-auto">
          <svg className="w-4 h-4 text-gray-400 absolute left-3 top-1/2 -translate-y-1/2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
          </svg>
          <input
            type="text"
            placeholder="Cari produk..."
            value={search}
            onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            className="pl-9 pr-4 py-1.5 text-sm border border-gray-200 dark:border-gray-600 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 w-48 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-400"
          />
        </div>
        <span className="text-xs text-gray-400">{filtered.length} produk</span>
        <span className="print:hidden flex items-center gap-2">
          <ExportButton onClick={() => {
            const rows = filtered.map((p) => {
              const obj: Record<string, unknown> = { SKU: p.sku, Nama: p.name, ABC: p.abc_category ?? "" };
              MONTHS.forEach((m, i) => { obj[m] = p.monthly[i]; });
              obj["Total"] = p.total;
              return obj;
            });
            exportXlsx(rows, `Rekap_Omset_${selectedYear ?? "all"}`);
          }} />
          <PdfButton url={salesRecapPdfUrl(selectedYear ?? undefined)} />
        </span>
      </div>

      {/* Chart panel */}
      {chartProduct && (
        <div className="print:hidden bg-blue-50 dark:bg-blue-900/10 border border-blue-200 dark:border-blue-800 rounded-xl p-4">
          <div className="flex items-center justify-between mb-3">
            <div>
              <p className="text-sm font-semibold text-gray-800 dark:text-gray-200">{chartProduct.name}</p>
              <p className="text-xs text-gray-400">{chartProduct.sku} · Total {selectedYear}: {fmt(chartProduct.total)} unit</p>
            </div>
            <button onClick={() => setChartProduct(null)} className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-200">
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
              </svg>
            </button>
          </div>
          <ResponsiveContainer width="100%" height={160}>
            <BarChart data={MONTHS.map((m, i) => ({ month: m, qty: chartProduct.monthly[i] }))}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" opacity={0.5} />
              <XAxis dataKey="month" tick={{ fontSize: 11 }} />
              <YAxis tick={{ fontSize: 11 }} width={50} tickFormatter={(v) => fmt(v)} />
              <Tooltip content={<BarTooltip />} />
              <Bar dataKey="qty" radius={[3, 3, 0, 0]}>
                {chartProduct.monthly.map((v, i) => (
                  <Cell key={i} fill={v === maxQty ? "#3b82f6" : "#93c5fd"} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}

      {/* Table */}
      {loading ? (
        <div className="flex items-center justify-center h-40 text-gray-400 text-sm">Memuat data...</div>
      ) : error ? (
        <div className="flex items-center justify-center h-40 text-red-400 text-sm">Gagal memuat data rekap omset.</div>
      ) : (
        <>
          <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700 overflow-hidden">
            <div className="overflow-x-auto">
              <table className="w-full text-xs">
                <thead>
                  <tr className="bg-gray-50 dark:bg-gray-700 border-b border-gray-100 dark:border-gray-700">
                    <th className="px-3 py-3 text-left text-gray-500 dark:text-gray-400 font-semibold uppercase tracking-wider sticky left-0 bg-gray-50 dark:bg-gray-700 z-10 min-w-[170px]">Produk</th>
                    <th className="px-2 py-3 text-center text-gray-500 dark:text-gray-400 font-semibold uppercase tracking-wider">ABC</th>
                    {MONTHS.map((m) => (
                      <th key={m} className="px-2 py-3 text-right text-gray-500 dark:text-gray-400 font-semibold uppercase tracking-wider min-w-[46px]">{m}</th>
                    ))}
                    <th className="px-3 py-3 text-right text-gray-500 dark:text-gray-400 font-semibold uppercase tracking-wider">Total {selectedYear ?? ""}</th>
                    {showYoY && (
                      <>
                        <th className="px-3 py-3 text-right text-gray-500 dark:text-gray-400 font-semibold uppercase tracking-wider bg-gray-100 dark:bg-gray-700/60">Total {data?.compare_year}</th>
                        <th className="px-3 py-3 text-right text-gray-500 dark:text-gray-400 font-semibold uppercase tracking-wider bg-gray-100 dark:bg-gray-700/60">YoY %</th>
                      </>
                    )}
                    <th className="px-3 py-3 text-center text-gray-500 dark:text-gray-400 font-semibold uppercase tracking-wider print:hidden">Grafik</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-50 dark:divide-gray-700">
                  {paginated.map((row) => (
                    <tr
                      key={row.product_id}
                      className={`hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors ${
                        chartProduct?.product_id === row.product_id ? "bg-blue-50/50 dark:bg-blue-900/10" : ""
                      }`}
                    >
                      <td className="px-3 py-2.5 sticky left-0 bg-white dark:bg-gray-800 z-10">
                        <div className="font-medium text-gray-800 dark:text-gray-200 truncate max-w-[155px]">{row.name}</div>
                        <div className="text-gray-400 font-mono text-[10px] mt-0.5">{row.sku}</div>
                      </td>
                      <td className="px-2 py-2.5 text-center">{abcBadge(row.abc_category)}</td>
                      {row.monthly.map((qty, i) => (
                        <td key={i} className={`px-2 py-2.5 text-right tabular-nums ${qty > 0 ? "text-gray-800 dark:text-gray-200" : "text-gray-300 dark:text-gray-600"}`}>
                          {qty > 0 ? fmt(qty) : "–"}
                        </td>
                      ))}
                      <td className="px-3 py-2.5 text-right tabular-nums font-bold text-gray-900 dark:text-gray-100">{fmt(row.total)}</td>
                      {showYoY && (
                        <>
                          <td className="px-3 py-2.5 text-right tabular-nums text-gray-600 dark:text-gray-300 bg-gray-50/60 dark:bg-gray-700/30">
                            {row.prev_total != null && row.prev_total > 0 ? fmt(row.prev_total) : "–"}
                          </td>
                          <td className="px-3 py-2.5 text-right tabular-nums font-semibold bg-gray-50/60 dark:bg-gray-700/30">
                            {row.growth_pct == null ? (
                              <span className="text-gray-400">–</span>
                            ) : row.growth_pct > 0 ? (
                              <span className="text-emerald-600 dark:text-emerald-400">+{row.growth_pct.toFixed(1)}%</span>
                            ) : row.growth_pct < 0 ? (
                              <span className="text-red-600 dark:text-red-400">{row.growth_pct.toFixed(1)}%</span>
                            ) : (
                              <span className="text-gray-500">0%</span>
                            )}
                          </td>
                        </>
                      )}
                      <td className="px-3 py-2.5 text-center print:hidden">
                        <button
                          onClick={() => setChartProduct(chartProduct?.product_id === row.product_id ? null : row)}
                          className={`w-6 h-6 rounded flex items-center justify-center mx-auto transition-colors ${
                            chartProduct?.product_id === row.product_id
                              ? "bg-blue-100 text-blue-600 dark:bg-blue-900/40 dark:text-blue-400"
                              : "text-gray-400 hover:text-blue-500 hover:bg-blue-50 dark:hover:bg-blue-900/20"
                          }`}
                          title="Lihat grafik"
                        >
                          <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 19v-6a2 2 0 00-2-2H5a2 2 0 00-2 2v6a2 2 0 002 2h2a2 2 0 002-2zm0 0V9a2 2 0 012-2h2a2 2 0 012 2v10m-6 0a2 2 0 002 2h2a2 2 0 002-2m0 0V5a2 2 0 012-2h2a2 2 0 012 2v14a2 2 0 01-2 2h-2a2 2 0 01-2-2z" />
                          </svg>
                        </button>
                      </td>
                    </tr>
                  ))}
                  {/* Total row — always reflects full filtered set */}
                  <tr className="bg-blue-50 dark:bg-blue-900/20 border-t-2 border-blue-200 dark:border-blue-800">
                    <td className="px-3 py-2.5 text-xs font-bold text-blue-700 dark:text-blue-400 sticky left-0 bg-blue-50 dark:bg-blue-900/20 z-10">TOTAL</td>
                    <td />
                    {totalRow.map((v, i) => (
                      <td key={i} className="px-2 py-2.5 text-right tabular-nums text-xs font-bold text-blue-700 dark:text-blue-400">
                        {v > 0 ? fmt(v) : "–"}
                      </td>
                    ))}
                    <td className="px-3 py-2.5 text-right tabular-nums text-xs font-bold text-blue-700 dark:text-blue-400">
                      {fmt(totalRow.reduce((a, b) => a + b, 0))}
                    </td>
                    {showYoY && (() => {
                      const currTotal = filtered.reduce((s, p) => s + p.total, 0);
                      const prevTotal = filtered.reduce((s, p) => s + (p.prev_total ?? 0), 0);
                      const growth = prevTotal > 0 ? ((currTotal - prevTotal) / prevTotal) * 100 : null;
                      return (
                        <>
                          <td className="px-3 py-2.5 text-right tabular-nums text-xs font-bold text-blue-700 dark:text-blue-400 bg-blue-100/60 dark:bg-blue-900/30">
                            {prevTotal > 0 ? fmt(prevTotal) : "–"}
                          </td>
                          <td className="px-3 py-2.5 text-right tabular-nums text-xs font-bold bg-blue-100/60 dark:bg-blue-900/30">
                            {growth == null ? (
                              <span className="text-gray-400">–</span>
                            ) : growth > 0 ? (
                              <span className="text-emerald-700 dark:text-emerald-400">+{growth.toFixed(1)}%</span>
                            ) : growth < 0 ? (
                              <span className="text-red-700 dark:text-red-400">{growth.toFixed(1)}%</span>
                            ) : (
                              <span className="text-gray-500">0%</span>
                            )}
                          </td>
                        </>
                      );
                    })()}
                    <td className="print:hidden" />
                  </tr>
                </tbody>
              </table>
            </div>
          </div>

          {/* Pagination */}
          {totalPages > 1 && (
            <div className="flex items-center justify-between text-xs text-gray-500 dark:text-gray-400">
              <span>Hal {safePage} dari {totalPages} · {filtered.length} produk</span>
              <div className="flex items-center gap-1">
                <button onClick={() => setPage((p) => Math.max(1, p - 1))} disabled={safePage === 1}
                  className="px-2.5 py-1 border border-gray-200 dark:border-gray-600 rounded-lg disabled:opacity-40 hover:bg-gray-50 dark:hover:bg-gray-700 disabled:cursor-not-allowed">‹</button>
                {Array.from({ length: Math.min(7, totalPages) }, (_, i) => {
                  const start = Math.max(1, Math.min(safePage - 3, totalPages - 6));
                  const p = start + i;
                  return p <= totalPages ? (
                    <button key={p} onClick={() => setPage(p)}
                      className={`px-2.5 py-1 border rounded-lg transition-colors ${p === safePage ? "bg-blue-600 border-blue-600 text-white" : "border-gray-200 dark:border-gray-600 hover:bg-gray-50 dark:hover:bg-gray-700"}`}>
                      {p}
                    </button>
                  ) : null;
                })}
                <button onClick={() => setPage((p) => Math.min(totalPages, p + 1))} disabled={safePage === totalPages}
                  className="px-2.5 py-1 border border-gray-200 dark:border-gray-600 rounded-lg disabled:opacity-40 hover:bg-gray-50 dark:hover:bg-gray-700 disabled:cursor-not-allowed">›</button>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}

// ── Tab 2: Saldo Stock ────────────────────────────────────────────────────────

function StockBalanceTab() {
  const [data, setData] = useState<StockBalanceCategory[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [expanded, setExpanded] = useState<Set<string>>(new Set());

  useEffect(() => {
    fetchStockBalance()
      .then((d) => {
        setData(d);
        setExpanded(new Set(d.map((c) => c.category_id)));
      })
      .catch((err) => {
        console.error("[StockBalance] Gagal load:", err);
        setLoadError("Gagal memuat saldo stok. Periksa koneksi backend.");
      })
      .finally(() => setLoading(false));
  }, []);

  const toggle = (id: string) =>
    setExpanded((prev) => {
      const next = new Set(prev);
      next.has(id) ? next.delete(id) : next.add(id);
      return next;
    });

  const totalValue = data.reduce((s, c) => s + c.total_stock_value, 0);
  const totalProducts = data.reduce((s, c) => s + c.total_products, 0);

  const handleExport = () => {
    const rows: Record<string, unknown>[] = [];
    data.forEach((cat) => {
      cat.products.forEach((p) => {
        rows.push({
          Kategori: cat.category_name,
          SKU: p.sku,
          "Nama Produk": p.name,
          ABC: p.abc_category ?? "",
          "Stok Saat Ini": p.current_stock,
          "Harga Pokok": p.unit_price,
          "Nilai Stok": p.stock_value,
        });
      });
    });
    exportXlsx(rows, "Saldo_Stock");
  };

  return (
    <div className="space-y-4">
      {!loading && (
        <div className="flex justify-end gap-2">
          <ExportButton onClick={handleExport} />
          <PdfButton url={stockBalancePdfUrl()} />
        </div>
      )}
      {!loading && (
        <div className="grid grid-cols-3 gap-4">
          <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700 px-4 py-3">
            <p className="text-xs text-gray-400 dark:text-gray-500">Total Nilai Stok</p>
            <p className="text-lg font-bold text-gray-900 dark:text-gray-100 mt-0.5 tabular-nums">{fmtIDR(totalValue)}</p>
          </div>
          <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700 px-4 py-3">
            <p className="text-xs text-gray-400 dark:text-gray-500">Total Produk</p>
            <p className="text-lg font-bold text-gray-900 dark:text-gray-100 mt-0.5 tabular-nums">{totalProducts}</p>
          </div>
          <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700 px-4 py-3">
            <p className="text-xs text-gray-400 dark:text-gray-500">Kategori</p>
            <p className="text-lg font-bold text-gray-900 dark:text-gray-100 mt-0.5 tabular-nums">{data.length}</p>
          </div>
        </div>
      )}

      {loading ? (
        <div className="flex items-center justify-center h-40 text-gray-400 text-sm">Memuat data...</div>
      ) : loadError ? (
        <div className="flex items-center justify-center h-40 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-700 rounded-xl text-sm text-red-700 dark:text-red-400">
          {loadError}
        </div>
      ) : (
        <div className="space-y-3">
          {data.map((cat) => (
            <div key={cat.category_id} className="bg-white dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700 overflow-hidden">
              <button
                onClick={() => toggle(cat.category_id)}
                className="w-full flex items-center justify-between px-4 py-3 hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
              >
                <div className="flex items-center gap-3">
                  <svg className={`w-4 h-4 text-gray-400 transition-transform ${expanded.has(cat.category_id) ? "rotate-90" : ""}`}
                    fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
                  </svg>
                  <span className="font-semibold text-sm text-gray-800 dark:text-gray-200">{cat.category_name}</span>
                  <span className="text-xs text-gray-400 dark:text-gray-500">{cat.total_products} produk</span>
                </div>
                <span className="text-sm font-bold text-gray-700 dark:text-gray-300 tabular-nums">{fmtIDR(cat.total_stock_value)}</span>
              </button>

              {expanded.has(cat.category_id) && (
                <div className="border-t border-gray-100 dark:border-gray-700">
                  <table className="w-full text-sm">
                    <thead>
                      <tr className="bg-gray-50 dark:bg-gray-700">
                        <th className="px-4 py-2 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">SKU</th>
                        <th className="px-4 py-2 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Nama Produk</th>
                        <th className="px-4 py-2 text-center text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">ABC</th>
                        <th className="px-4 py-2 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Stok</th>
                        <th className="px-4 py-2 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Harga Pokok</th>
                        <th className="px-4 py-2 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Nilai Stok</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-gray-50 dark:divide-gray-700">
                      {cat.products.map((p) => (
                        <tr key={p.product_id} className="hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors">
                          <td className="px-4 py-2.5 font-mono text-xs text-gray-500 dark:text-gray-400">{p.sku}</td>
                          <td className="px-4 py-2.5 font-medium text-gray-800 dark:text-gray-200">{p.name}</td>
                          <td className="px-4 py-2.5 text-center">{abcBadge(p.abc_category)}</td>
                          <td className="px-4 py-2.5 text-right tabular-nums font-medium text-gray-800 dark:text-gray-200">{fmt(p.current_stock)}</td>
                          <td className="px-4 py-2.5 text-right tabular-nums text-gray-600 dark:text-gray-300">{fmtIDR(p.unit_price)}</td>
                          <td className="px-4 py-2.5 text-right tabular-nums font-semibold text-gray-800 dark:text-gray-200">{fmtIDR(p.stock_value)}</td>
                        </tr>
                      ))}
                      <tr className="bg-gray-50 dark:bg-gray-700 font-bold">
                        <td colSpan={5} className="px-4 py-2 text-xs text-right text-gray-500 dark:text-gray-400">
                          Subtotal {cat.category_name}
                        </td>
                        <td className="px-4 py-2 text-right tabular-nums text-xs font-bold text-gray-800 dark:text-gray-200">
                          {fmtIDR(cat.total_stock_value)}
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          ))}

          <div className="bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800 rounded-xl px-4 py-3 flex justify-between items-center">
            <span className="text-sm font-bold text-blue-700 dark:text-blue-400">TOTAL NILAI STOK</span>
            <span className="text-lg font-bold text-blue-700 dark:text-blue-400 tabular-nums">{fmtIDR(totalValue)}</span>
          </div>
        </div>
      )}
    </div>
  );
}

// ── Tab 3: Barang Over Stock ──────────────────────────────────────────────────

function OverstockTab() {
  const [data, setData] = useState<OverstockItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);
  const [multiplier, setMultiplier] = useState(2);

  const load = useCallback(async (m: number) => {
    setLoading(true);
    setError(false);
    try {
      const res = await fetchOverstock(m);
      setData(res);
    } catch {
      setError(true);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(2); }, [load]);

  const handleMultiplier = (m: number) => {
    setMultiplier(m);
    load(m);
  };

  const totalExcessValue = data.reduce((s, r) => s + r.excess_value, 0);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-4">
        <div className="bg-white dark:bg-gray-800 border border-gray-100 dark:border-gray-700 rounded-xl px-4 py-3 flex items-center gap-3">
          <span className="text-xs text-gray-500 dark:text-gray-400 whitespace-nowrap">Stok &gt;</span>
          <div className="flex items-center gap-1.5">
            {[1.5, 2, 3, 4].map((m) => (
              <button
                key={m}
                onClick={() => handleMultiplier(m)}
                className={`px-3 py-1 text-xs font-semibold rounded-lg transition-colors ${
                  multiplier === m
                    ? "bg-amber-500 text-white"
                    : "bg-gray-100 dark:bg-gray-600 text-gray-500 dark:text-gray-400 hover:bg-gray-200 dark:hover:bg-gray-500"
                }`}
              >
                {m}× EOQ
              </button>
            ))}
          </div>
          <span className="text-xs text-gray-400 ml-2">= dianggap over stock</span>
        </div>

        {!loading && !error && data.length > 0 && (
          <div className="bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-800 rounded-xl px-4 py-3">
            <p className="text-xs text-amber-600 dark:text-amber-400">{data.length} produk over stock</p>
            <p className="text-sm font-bold text-amber-700 dark:text-amber-300 tabular-nums">Nilai Kelebihan: {fmtIDR(totalExcessValue)}</p>
          </div>
        )}
        {!loading && !error && data.length > 0 && (
          <div className="flex items-center gap-2">
            <ExportButton onClick={() => exportXlsx(
              data.map((r) => ({
                SKU: r.sku,
                "Nama Produk": r.name,
                ABC: r.abc_category ?? "",
                "Stok Saat Ini": r.current_stock,
                EOQ: r.eoq,
                [`Threshold (${multiplier}x EOQ)`]: r.threshold,
                "Kelebihan Qty": r.excess_qty,
                "Harga Satuan": r.unit_price,
                "Nilai Kelebihan": r.excess_value,
              })),
              `Overstock_${multiplier}x_EOQ`
            )} />
            <PdfButton url={overstockPdfUrl(multiplier)} />
          </div>
        )}
      </div>

      {loading ? (
        <div className="flex items-center justify-center h-40 text-gray-400 text-sm">Memuat data...</div>
      ) : error ? (
        <div className="flex items-center justify-center h-40 bg-white dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700">
          <p className="text-sm text-red-400">Gagal memuat data overstock.</p>
        </div>
      ) : data.length === 0 ? (
        <div className="flex flex-col items-center justify-center h-40 bg-white dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700 gap-2">
          <svg className="w-8 h-8 text-emerald-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
          </svg>
          <p className="text-sm text-gray-400 dark:text-gray-500">Tidak ada produk over stock pada threshold {multiplier}× EOQ</p>
        </div>
      ) : (
        <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700 overflow-hidden">
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-gray-50 dark:bg-gray-700 border-b border-gray-100 dark:border-gray-700">
                  <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">SKU</th>
                  <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Nama Produk</th>
                  <th className="px-4 py-3 text-center text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">ABC</th>
                  <th className="px-4 py-3 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Stok Saat Ini</th>
                  <th className="px-4 py-3 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">EOQ</th>
                  <th className="px-4 py-3 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Threshold ({multiplier}×)</th>
                  <th className="px-4 py-3 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Kelebihan</th>
                  <th className="px-4 py-3 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Nilai Kelebihan</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-50 dark:divide-gray-700">
                {data.map((row) => (
                  <tr key={row.product_id} className="hover:bg-amber-50/40 dark:hover:bg-amber-900/10 transition-colors">
                    <td className="px-4 py-3 font-mono text-xs text-gray-500 dark:text-gray-400">{row.sku}</td>
                    <td className="px-4 py-3 font-medium text-gray-800 dark:text-gray-200 max-w-[180px] truncate">{row.name}</td>
                    <td className="px-4 py-3 text-center">{abcBadge(row.abc_category)}</td>
                    <td className="px-4 py-3 text-right tabular-nums font-medium text-gray-800 dark:text-gray-200">{fmt(row.current_stock)}</td>
                    <td className="px-4 py-3 text-right tabular-nums text-gray-600 dark:text-gray-300">{fmt(row.eoq)}</td>
                    <td className="px-4 py-3 text-right tabular-nums text-gray-600 dark:text-gray-300">{fmt(row.threshold)}</td>
                    <td className="px-4 py-3 text-right tabular-nums font-bold text-amber-600 dark:text-amber-400">{fmt(row.excess_qty)}</td>
                    <td className="px-4 py-3 text-right tabular-nums font-semibold text-amber-700 dark:text-amber-300">{fmtIDR(row.excess_value)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </div>
  );
}

// ── Tab 4: Per Pelanggan ──────────────────────────────────────────────────────

function CustomerBreakdownTab() {
  const [data, setData] = useState<SalesByCustomerResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [selectedYear, setSelectedYear] = useState<number | "all">("all");

  const load = useCallback((year: number | "all") => {
    setLoading(true);
    setLoadError(null);
    const yr = year === "all" ? undefined : year;
    fetchSalesByCustomer(yr)
      .then(setData)
      .catch((err) => {
        console.error("[CustomerBreakdown] Gagal load:", err);
        setLoadError("Gagal memuat data breakdown pelanggan.");
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { load(selectedYear); }, [selectedYear, load]);

  const handleExport = () => {
    if (!data) return;
    const rows: Record<string, unknown>[] = [
      { "Tipe": "─── Ringkasan ───" },
      ...data.breakdown.map((b) => ({
        "Tipe": b.type,
        "Jumlah Customer": b.n_customers,
        "Jumlah Transaksi": b.n_transactions,
        "Unit Terjual": b.total_quantity,
        "Total Revenue (IDR)": b.total_revenue,
        "Persentase (%)": b.revenue_pct.toFixed(2),
      })),
      {},
      { "Tipe": "─── Top 20 Langganan ───" },
      ...data.top_customers.map((t, i) => ({
        "Rank": i + 1,
        "Kode": t.code,
        "Nama": t.name,
        "Transaksi": t.n_transactions,
        "Unit": t.total_quantity,
        "Revenue (IDR)": t.total_revenue,
      })),
    ];
    const yr = selectedYear === "all" ? "semua-tahun" : String(selectedYear);
    exportXlsx(rows, `Breakdown-Pelanggan-${yr}`);
  };

  return (
    <div className="space-y-4">
      {/* Filter year + export */}
      <div className="flex items-center justify-between gap-3 print:hidden">
        <div className="flex items-center gap-2">
          <label className="text-xs font-semibold text-gray-600 dark:text-gray-400">Periode:</label>
          <select
            value={selectedYear}
            onChange={(e) => setSelectedYear(e.target.value === "all" ? "all" : Number(e.target.value))}
            className="border border-gray-200 dark:border-gray-600 rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100"
            disabled={loading || !data}
          >
            <option value="all">Semua Tahun</option>
            {(data?.available_years ?? []).map((y) => (
              <option key={y} value={y}>{y}</option>
            ))}
          </select>
        </div>
        {data && <ExportButton onClick={handleExport} />}
      </div>

      {loading && <div className="flex items-center justify-center h-40 text-gray-400 text-sm">Memuat data...</div>}

      {loadError && (
        <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-700 rounded-lg p-3 text-sm text-red-700 dark:text-red-400">
          {loadError}
        </div>
      )}

      {!loading && !loadError && data && (
        <>
          {/* Breakdown by Type */}
          <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700 p-5">
            <h2 className="text-sm font-bold text-gray-900 dark:text-gray-100 mb-3">Distribusi Penjualan per Tipe Pelanggan</h2>
            <p className="text-xs text-gray-500 dark:text-gray-400 mb-4">
              Total Revenue: <strong className="text-gray-800 dark:text-gray-200">{fmtIDR(data.grand_total_revenue)}</strong>
              {selectedYear !== "all" && <span className="ml-2">· Tahun {selectedYear}</span>}
            </p>
            <div className="grid grid-cols-2 gap-4">
              {data.breakdown.map((b) => {
                const isLgn = b.type === "LANGGANAN";
                return (
                  <div key={b.type} className={`rounded-lg p-4 border ${isLgn
                    ? "bg-blue-50 dark:bg-blue-900/20 border-blue-200 dark:border-blue-800/40"
                    : "bg-slate-50 dark:bg-slate-800/50 border-slate-200 dark:border-slate-700"}`}>
                    <div className="flex items-baseline justify-between mb-2">
                      <span className={`text-xs font-bold ${isLgn ? "text-blue-700 dark:text-blue-400" : "text-slate-600 dark:text-slate-400"}`}>
                        {isLgn ? "LANGGANAN" : "UMUM (Walk-in)"}
                      </span>
                      <span className={`text-2xl font-bold tabular-nums ${isLgn ? "text-blue-700 dark:text-blue-400" : "text-slate-700 dark:text-slate-300"}`}>
                        {b.revenue_pct.toFixed(1)}%
                      </span>
                    </div>
                    <p className={`text-lg font-bold ${isLgn ? "text-blue-900 dark:text-blue-200" : "text-slate-800 dark:text-slate-200"}`}>
                      {fmtIDR(b.total_revenue)}
                    </p>
                    <div className="mt-3 grid grid-cols-3 gap-2 text-xs">
                      <div>
                        <p className="text-gray-500 dark:text-gray-400">Customer</p>
                        <p className="font-semibold text-gray-800 dark:text-gray-200">{fmt(b.n_customers)}</p>
                      </div>
                      <div>
                        <p className="text-gray-500 dark:text-gray-400">Transaksi</p>
                        <p className="font-semibold text-gray-800 dark:text-gray-200">{fmt(b.n_transactions)}</p>
                      </div>
                      <div>
                        <p className="text-gray-500 dark:text-gray-400">Unit</p>
                        <p className="font-semibold text-gray-800 dark:text-gray-200">{fmt(b.total_quantity)}</p>
                      </div>
                    </div>
                  </div>
                );
              })}
            </div>
          </div>

          {/* Visual chart */}
          {data.breakdown.length > 0 && (
            <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700 p-5">
              <h2 className="text-sm font-bold text-gray-900 dark:text-gray-100 mb-3">Visualisasi Revenue per Tipe</h2>
              <ResponsiveContainer width="100%" height={200}>
                <BarChart data={data.breakdown} layout="vertical" margin={{ top: 5, right: 30, left: 60, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#94a3b8" opacity={0.2} />
                  <XAxis type="number" tickFormatter={(v) => {
                    if (v >= 1_000_000_000) return `${(v / 1_000_000_000).toFixed(1)}M`;
                    if (v >= 1_000_000) return `${(v / 1_000_000).toFixed(0)}jt`;
                    return v.toLocaleString("id-ID");
                  }} tick={{ fontSize: 11 }} />
                  <YAxis type="category" dataKey="type" tick={{ fontSize: 12 }} />
                  <Tooltip
                    formatter={(value: number) => [fmtIDR(value), "Revenue"]}
                    cursor={{ fill: "rgba(148,163,184,0.1)" }}
                    contentStyle={{ borderRadius: 8, fontSize: 12 }}
                  />
                  <Bar dataKey="total_revenue" name="Revenue" radius={[0, 4, 4, 0]}>
                    {data.breakdown.map((b, i) => (
                      <Cell key={i} fill={b.type === "LANGGANAN" ? "#3b82f6" : "#94a3b8"} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          )}

          {/* Top 20 Langganan */}
          <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700 overflow-hidden">
            <div className="px-5 py-3 border-b border-gray-100 dark:border-gray-700">
              <h2 className="text-sm font-bold text-gray-900 dark:text-gray-100">Top 20 Langganan by Revenue</h2>
            </div>
            <table className="w-full text-sm">
              <thead className="bg-gray-50 dark:bg-gray-700/40">
                <tr>
                  <th className="px-4 py-2 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase w-12">#</th>
                  <th className="px-4 py-2 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase">Pelanggan</th>
                  <th className="px-4 py-2 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase">Transaksi</th>
                  <th className="px-4 py-2 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase">Unit</th>
                  <th className="px-4 py-2 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase">Revenue</th>
                </tr>
              </thead>
              <tbody>
                {data.top_customers.map((tc, i) => (
                  <tr key={tc.customer_id} className="border-t border-gray-50 dark:border-gray-700/60 hover:bg-gray-50/50 dark:hover:bg-gray-700/30">
                    <td className="px-4 py-2 text-gray-400 dark:text-gray-500 font-mono text-xs">{i + 1}</td>
                    <td className="px-4 py-2">
                      <p className="font-semibold text-gray-800 dark:text-gray-200">{tc.name}</p>
                      <p className="text-xs text-gray-500 dark:text-gray-400">{tc.code}</p>
                    </td>
                    <td className="px-4 py-2 text-right tabular-nums text-gray-700 dark:text-gray-300">{fmt(tc.n_transactions)}</td>
                    <td className="px-4 py-2 text-right tabular-nums text-gray-700 dark:text-gray-300">{fmt(tc.total_quantity)}</td>
                    <td className="px-4 py-2 text-right tabular-nums font-semibold text-gray-800 dark:text-gray-200">{fmtIDR(tc.total_revenue)}</td>
                  </tr>
                ))}
                {data.top_customers.length === 0 && (
                  <tr>
                    <td colSpan={5} className="px-4 py-8 text-center text-gray-400 text-sm">
                      Belum ada transaksi langganan pada periode ini.
                    </td>
                  </tr>
                )}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  );
}


// ── Main Page ─────────────────────────────────────────────────────────────────

const TABS = [
  { id: "sales",     label: "Rekap Omset per Barang" },
  { id: "stock",     label: "Saldo Stock"             },
  { id: "overstock", label: "Barang Over Stock"       },
  { id: "customer",  label: "Per Pelanggan"           },
];

const TAB_TITLES: Record<string, string> = {
  sales:     "Rekap Omset per Barang",
  stock:     "Saldo Stock",
  overstock: "Barang Over Stock",
  customer:  "Breakdown Penjualan per Pelanggan",
};

export default function ReportsPage() {
  const [activeTab, setActiveTab] = useState("sales");

  const handlePrint = () => {
    const title = TAB_TITLES[activeTab] ?? "Laporan";
    document.title = `${title} – UD. Jaya Agung Makmur`;
    window.print();
    document.title = "DSS Inventory";
  };

  return (
    <div className="min-h-full">
      <style>{`
        @media print {
          nav, aside, [data-sidebar], header.sticky { display: none !important; }
          .print\\:hidden { display: none !important; }
          body { background: white !important; color: black !important; }
          * { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
          table { font-size: 10px; }
          th, td { padding: 4px 6px !important; }
        }
      `}</style>

      <div className="bg-white dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700 px-6 py-4 sticky top-0 z-10 flex items-center justify-between print:hidden">
        <h1 className="text-lg font-bold text-gray-900 dark:text-gray-100">Laporan</h1>
        <button
          onClick={handlePrint}
          className="flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold border border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-300 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
        >
          <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
              d="M17 17h2a2 2 0 002-2v-4a2 2 0 00-2-2H5a2 2 0 00-2 2v4a2 2 0 002 2h2m2 4h6a2 2 0 002-2v-4a2 2 0 00-2-2H9a2 2 0 00-2 2v4a2 2 0 002 2zm8-12V5a2 2 0 00-2-2H9a2 2 0 00-2 2v4h10z" />
          </svg>
          Cetak / PDF
        </button>
      </div>

      <div className="hidden print:block px-6 pt-4 pb-2 border-b border-gray-300">
        <p className="text-lg font-bold text-gray-900">UD. Jaya Agung Makmur</p>
        <p className="text-sm text-gray-600">{TAB_TITLES[activeTab]} · Dicetak: {new Date().toLocaleDateString("id-ID", { day: "numeric", month: "long", year: "numeric" })}</p>
      </div>

      <div className="px-6 py-6 space-y-5">
        <div className="flex border-b border-gray-200 dark:border-gray-700 print:hidden">
          {TABS.map((tab) => (
            <button
              key={tab.id}
              onClick={() => setActiveTab(tab.id)}
              className={`px-4 py-2.5 text-sm font-medium border-b-2 transition-colors whitespace-nowrap ${
                activeTab === tab.id
                  ? "border-blue-600 text-blue-600 dark:text-blue-400 dark:border-blue-400"
                  : "border-transparent text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-200"
              }`}
            >
              {tab.label}
            </button>
          ))}
        </div>

        {activeTab === "sales"     && <SalesRecapTab />}
        {activeTab === "stock"     && <StockBalanceTab />}
        {activeTab === "overstock" && <OverstockTab />}
        {activeTab === "customer"  && <CustomerBreakdownTab />}
      </div>
    </div>
  );
}
