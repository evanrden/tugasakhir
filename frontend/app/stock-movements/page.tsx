"use client";

import { useCallback, useEffect, useState } from "react";
import { fetchStockMovements, fetchStockMovementSummary, type StockMovement, type StockMovementSummary } from "@/lib/api";

const PAGE_LIMIT = 50;

const TYPE_LABELS: Record<string, { label: string; color: string; sign: string }> = {
  SALE:       { label: "Penjualan",   color: "bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-400",           sign: "−" },
  PURCHASE:   { label: "Pembelian",   color: "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-400", sign: "+" },
  ADJUSTMENT: { label: "Penyesuaian", color: "bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-400",   sign: "±" },
};

function TypeBadge({ type }: { type: string }) {
  const cfg = TYPE_LABELS[type] ?? { label: type, color: "bg-gray-100 text-gray-500", sign: "?" };
  return (
    <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded text-xs font-semibold ${cfg.color}`}>
      {cfg.sign} {cfg.label}
    </span>
  );
}

export default function StockMovementsPage() {
  const [movements, setMovements] = useState<StockMovement[]>([]);
  const [total, setTotal] = useState(0);
  const [skip, setSkip] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [filterType, setFilterType] = useState("all");
  const [search, setSearch] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [summary, setSummary] = useState<StockMovementSummary | null>(null);

  // Fetch summary (mengikuti filter tanggal, bukan filterType)
  useEffect(() => {
    fetchStockMovementSummary({
      date_from: dateFrom ? `${dateFrom}T00:00:00` : undefined,
      date_to: dateTo ? `${dateTo}T23:59:59` : undefined,
    })
      .then(setSummary)
      .catch((err) => console.warn("[StockMovements] Gagal load summary:", err));
  }, [dateFrom, dateTo]);

  const load = useCallback(async (newSkip = 0, signal?: AbortSignal) => {
    try {
      setLoading(true);
      setError(null);
      const page = await fetchStockMovements({
        movement_type: filterType !== "all" ? filterType : undefined,
        date_from: dateFrom ? `${dateFrom}T00:00:00` : undefined,
        date_to: dateTo ? `${dateTo}T23:59:59` : undefined,
        skip: newSkip,
        limit: PAGE_LIMIT,
        signal,
      });
      if (signal?.aborted) return;
      setMovements(page.items);
      setTotal(page.total);
      setSkip(newSkip);
    } catch (err) {
      if (err instanceof DOMException && err.name === "AbortError") return;
      setError("Gagal memuat data mutasi stok.");
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [filterType, dateFrom, dateTo]);

  // Race-safe: abort fetch sebelumnya saat filter berubah.
  useEffect(() => {
    const ctrl = new AbortController();
    load(0, ctrl.signal);
    return () => ctrl.abort();
  }, [filterType, dateFrom, dateTo]);  // eslint-disable-line react-hooks/exhaustive-deps

  const filtered = movements.filter((m) => {
    if (!search) return true;
    const s = search.toLowerCase();
    return (
      (m.product_sku ?? "").toLowerCase().includes(s) ||
      (m.product_name ?? "").toLowerCase().includes(s)
    );
  });

  const totalPages = Math.ceil(total / PAGE_LIMIT);
  const currentPage = Math.floor(skip / PAGE_LIMIT) + 1;

  const inputCls = "text-sm border border-gray-200 dark:border-gray-600 rounded-lg px-3 py-1.5 focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-400 dark:placeholder-gray-500";

  return (
    <div className="min-h-full">
      <div className="bg-white dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700 px-6 py-4 flex items-center justify-between sticky top-0 z-10">
        <h1 className="text-lg font-bold text-gray-900 dark:text-gray-100">Mutasi Stok</h1>
        <button
          onClick={() => load(0)}
          disabled={loading}
          className="flex items-center gap-1.5 text-sm border border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-700 disabled:opacity-50 px-3 py-1.5 rounded-lg transition-colors"
        >
          <svg className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
              d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
          </svg>
          Refresh
        </button>
      </div>

      <div className="px-6 py-6 space-y-4">
        {error && (
          <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-xl p-4 text-sm text-red-700 dark:text-red-400">{error}</div>
        )}

        {/* Summary cards */}
        {summary && (
          <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
            <div className="bg-white dark:bg-gray-800 border border-gray-100 dark:border-gray-700 rounded-xl p-4">
              <p className="text-xs text-gray-500 dark:text-gray-400 font-semibold">Total Mutasi</p>
              <p className="text-2xl font-bold text-gray-900 dark:text-gray-100 mt-1 tabular-nums">
                {summary.total.toLocaleString("id-ID")}
              </p>
            </div>
            <div className="bg-white dark:bg-gray-800 border border-gray-100 dark:border-gray-700 rounded-xl p-4">
              <p className="text-xs text-red-700 dark:text-red-400 font-semibold">Penjualan</p>
              <p className="text-2xl font-bold text-red-900 dark:text-red-300 mt-1 tabular-nums">
                {summary.by_type.SALE.toLocaleString("id-ID")}
              </p>
            </div>
            <div className="bg-white dark:bg-gray-800 border border-gray-100 dark:border-gray-700 rounded-xl p-4">
              <p className="text-xs text-emerald-700 dark:text-emerald-400 font-semibold">Pembelian</p>
              <p className="text-2xl font-bold text-emerald-900 dark:text-emerald-300 mt-1 tabular-nums">
                {summary.by_type.PURCHASE.toLocaleString("id-ID")}
              </p>
            </div>
            <div className="bg-white dark:bg-gray-800 border border-gray-100 dark:border-gray-700 rounded-xl p-4">
              <p className="text-xs text-amber-700 dark:text-amber-400 font-semibold">Penyesuaian</p>
              <p className="text-2xl font-bold text-amber-900 dark:text-amber-300 mt-1 tabular-nums">
                {summary.by_type.ADJUSTMENT.toLocaleString("id-ID")}
              </p>
            </div>
          </div>
        )}

        {/* Filters */}
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative">
            <svg className="w-4 h-4 text-gray-400 absolute left-3 top-1/2 -translate-y-1/2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
            </svg>
            <input
              type="text"
              placeholder="Cari produk atau SKU..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className={`pl-9 pr-4 py-1.5 ${inputCls} w-56`}
            />
          </div>

          <div className="flex items-center gap-1.5">
            {["all", "SALE", "PURCHASE", "ADJUSTMENT"].map((t) => (
              <button
                key={t}
                onClick={() => { setFilterType(t); setSkip(0); }}
                className={`px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors ${
                  filterType === t
                    ? "bg-blue-600 text-white"
                    : "bg-white dark:bg-gray-700 border border-gray-200 dark:border-gray-600 text-gray-500 dark:text-gray-400 hover:bg-gray-50 dark:hover:bg-gray-600"
                }`}
              >
                {t === "all" ? "Semua" : TYPE_LABELS[t]?.label ?? t}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2 ml-auto">
            <input type="date" value={dateFrom}
              onChange={(e) => { setDateFrom(e.target.value); setSkip(0); }}
              className={inputCls} />
            <span className="text-xs text-gray-400">s/d</span>
            <input type="date" value={dateTo}
              onChange={(e) => { setDateTo(e.target.value); setSkip(0); }}
              className={inputCls} />
            {(dateFrom || dateTo) && (
              <button
                onClick={() => { setDateFrom(""); setDateTo(""); setSkip(0); }}
                className="text-xs text-gray-400 hover:text-gray-600 dark:hover:text-gray-200"
              >
                Reset
              </button>
            )}
          </div>

          <span className="text-xs text-gray-400 dark:text-gray-500">
            {total.toLocaleString("id-ID")} entri total
          </span>
        </div>

        {/* Summary Cards */}
        {!loading && total > 0 && (
          <div className="grid grid-cols-3 gap-4">
            {(["SALE", "PURCHASE", "ADJUSTMENT"] as const).map((type) => {
              const items = movements.filter((m) => m.movement_type === type);
              const qty = items.reduce((s, m) => s + Math.abs(m.quantity), 0);
              const cfg = TYPE_LABELS[type];
              return (
                <div key={type} className="bg-white dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700 px-4 py-3">
                  <p className="text-xs text-gray-400 dark:text-gray-500">{cfg.label} (halaman ini)</p>
                  <p className="text-xl font-bold text-gray-900 dark:text-gray-100 tabular-nums mt-0.5">
                    {qty.toLocaleString("id-ID")}
                    <span className="text-xs font-normal text-gray-400 ml-1">unit</span>
                  </p>
                  <p className="text-xs text-gray-400 dark:text-gray-500 mt-0.5">{items.length} transaksi</p>
                </div>
              );
            })}
          </div>
        )}

        {/* Table */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-100 dark:border-gray-700 overflow-hidden">
          {loading ? (
            <div className="flex items-center justify-center h-40 text-gray-400 dark:text-gray-500 text-sm">
              Memuat data mutasi stok...
            </div>
          ) : filtered.length === 0 ? (
            <div className="flex items-center justify-center h-40 text-gray-400 dark:text-gray-500 text-sm">
              Belum ada data mutasi stok.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="bg-gray-50 dark:bg-gray-700 border-b border-gray-100 dark:border-gray-700">
                    <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Waktu</th>
                    <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">SKU</th>
                    <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Produk</th>
                    <th className="px-4 py-3 text-center text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Tipe</th>
                    <th className="px-4 py-3 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Perubahan</th>
                    <th className="px-4 py-3 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Stok Sebelum</th>
                    <th className="px-4 py-3 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Stok Sesudah</th>
                    <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Keterangan</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-50 dark:divide-gray-700">
                  {filtered.map((m) => {
                    const isIn = m.quantity > 0;
                    return (
                      <tr key={m.id} className="hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors">
                        <td className="px-4 py-3 text-xs text-gray-500 dark:text-gray-400 whitespace-nowrap">
                          {new Date(m.created_at).toLocaleString("id-ID", {
                            day: "2-digit", month: "short", year: "numeric",
                            hour: "2-digit", minute: "2-digit",
                          })}
                        </td>
                        <td className="px-4 py-3 font-mono text-xs text-gray-500 dark:text-gray-400">{m.product_sku ?? "–"}</td>
                        <td className="px-4 py-3 font-medium text-gray-800 dark:text-gray-200 max-w-[160px] truncate">{m.product_name ?? "–"}</td>
                        <td className="px-4 py-3 text-center"><TypeBadge type={m.movement_type} /></td>
                        <td className={`px-4 py-3 text-right tabular-nums font-bold ${isIn ? "text-emerald-600 dark:text-emerald-400" : "text-red-500 dark:text-red-400"}`}>
                          {isIn ? "+" : ""}{m.quantity.toLocaleString("id-ID")}
                        </td>
                        <td className="px-4 py-3 text-right tabular-nums text-gray-600 dark:text-gray-300">
                          {m.stock_before.toLocaleString("id-ID")}
                        </td>
                        <td className="px-4 py-3 text-right tabular-nums font-medium text-gray-800 dark:text-gray-200">
                          {m.stock_after.toLocaleString("id-ID")}
                        </td>
                        <td className="px-4 py-3 text-xs text-gray-500 dark:text-gray-400 max-w-[180px] truncate">
                          {m.notes ?? "–"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {totalPages > 1 && (
          <div className="flex items-center justify-between">
            <span className="text-xs text-gray-400 dark:text-gray-500">
              Halaman {currentPage} dari {totalPages}
            </span>
            <div className="flex items-center gap-1">
              <button onClick={() => load(0)} disabled={currentPage === 1}
                className="px-2 py-1 text-xs rounded border border-gray-200 dark:border-gray-600 disabled:opacity-40 hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors text-gray-600 dark:text-gray-300">«</button>
              <button onClick={() => load(skip - PAGE_LIMIT)} disabled={currentPage === 1}
                className="px-2 py-1 text-xs rounded border border-gray-200 dark:border-gray-600 disabled:opacity-40 hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors text-gray-600 dark:text-gray-300">‹</button>
              {Array.from({ length: Math.min(totalPages, 7) }, (_, i) => {
                let p: number;
                if (totalPages <= 7) p = i + 1;
                else if (currentPage <= 4) p = i + 1;
                else if (currentPage >= totalPages - 3) p = totalPages - 6 + i;
                else p = currentPage - 3 + i;
                return (
                  <button key={p} onClick={() => load((p - 1) * PAGE_LIMIT)}
                    className={`px-2.5 py-1 text-xs rounded border transition-colors ${p === currentPage ? "bg-blue-600 text-white border-blue-600" : "border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-700"}`}>
                    {p}
                  </button>
                );
              })}
              <button onClick={() => load(skip + PAGE_LIMIT)} disabled={currentPage === totalPages}
                className="px-2 py-1 text-xs rounded border border-gray-200 dark:border-gray-600 disabled:opacity-40 hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors text-gray-600 dark:text-gray-300">›</button>
              <button onClick={() => load((totalPages - 1) * PAGE_LIMIT)} disabled={currentPage === totalPages}
                className="px-2 py-1 text-xs rounded border border-gray-200 dark:border-gray-600 disabled:opacity-40 hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors text-gray-600 dark:text-gray-300">»</button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
