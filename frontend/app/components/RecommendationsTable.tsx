"use client";

import { useMemo, useState } from "react";
import type { Recommendation } from "@/lib/api";
import { abcBadge, statusBadge } from "@/lib/ui";

interface Props {
  data: Recommendation[];
  onSelectProduct: (productId: string) => void;
  onSelectDetail: (productId: string) => void;
}

const PAGE_SIZE = 25;

const fmt = (n: number | null | undefined, decimals = 0) =>
  n == null ? "–" : Number(n).toLocaleString("id-ID", { maximumFractionDigits: decimals });

const trendBadge = (dir: string | null, yoy: number | null) => {
  if (!dir) return <span className="text-gray-300 dark:text-gray-600">–</span>;
  const cfg = {
    GROWING:  { icon: "↑", color: "text-emerald-600 dark:text-emerald-400" },
    DECLINING:{ icon: "↓", color: "text-red-500 dark:text-red-400" },
    STABLE:   { icon: "→", color: "text-amber-500 dark:text-amber-400" },
  }[dir] ?? { icon: "?", color: "text-gray-400" };
  return (
    <span className={`font-bold text-xs ${cfg.color}`}>
      {cfg.icon} {yoy != null ? `${(yoy * 100).toFixed(1)}%` : dir}
    </span>
  );
};

function getPageNumbers(current: number, total: number): (number | "…")[] {
  if (total <= 7) return Array.from({ length: total }, (_, i) => i + 1);
  if (current <= 4) return [1, 2, 3, 4, 5, "…", total];
  if (current >= total - 3) return [1, "…", total - 4, total - 3, total - 2, total - 1, total];
  return [1, "…", current - 1, current, current + 1, "…", total];
}

const selectCls =
  "text-sm border border-gray-200 dark:border-gray-600 rounded-lg px-3 py-1.5 bg-white dark:bg-gray-700 text-gray-800 dark:text-gray-200 focus:outline-none focus:ring-2 focus:ring-blue-500";

export default function RecommendationsTable({ data, onSelectProduct, onSelectDetail }: Props) {
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [abcFilter, setAbcFilter] = useState("ALL");
  const [page, setPage] = useState(1);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return data.filter((row) => {
      if (statusFilter !== "ALL" && row.status !== statusFilter) return false;
      if (abcFilter !== "ALL" && row.abc_category !== abcFilter) return false;
      if (q) return row.sku.toLowerCase().includes(q) || row.name.toLowerCase().includes(q);
      return true;
    });
  }, [data, search, statusFilter, abcFilter]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const safePage = Math.min(page, totalPages);
  const paginated = filtered.slice((safePage - 1) * PAGE_SIZE, safePage * PAGE_SIZE);

  const changeFilter = (setter: (v: string) => void) => (v: string) => {
    setter(v);
    setPage(1);
  };

  return (
    <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-100 dark:border-gray-700">
      {/* Header */}
      <div className="px-5 py-4 border-b border-gray-100 dark:border-gray-700 flex items-center justify-between">
        <h2 className="text-base font-semibold text-gray-800 dark:text-gray-200">Rekomendasi Pemesanan</h2>
        <span className="text-xs text-gray-400 dark:text-gray-500">
          {filtered.length !== data.length ? `${filtered.length} / ` : ""}{data.length} produk
        </span>
      </div>

      {/* Filters */}
      <div className="px-5 py-3 border-b border-gray-100 dark:border-gray-700 flex flex-wrap items-center gap-3">
        <input
          type="text"
          placeholder="Cari SKU atau nama..."
          value={search}
          onChange={(e) => { setSearch(e.target.value); setPage(1); }}
          className={`${selectCls} w-52`}
        />
        <select value={statusFilter} onChange={(e) => changeFilter(setStatusFilter)(e.target.value)} className={selectCls}>
          <option value="ALL">Semua Status</option>
          <option value="CRITICAL">Kritis</option>
          <option value="WARNING">Peringatan</option>
          <option value="OK">Aman</option>
        </select>
        <select value={abcFilter} onChange={(e) => changeFilter(setAbcFilter)(e.target.value)} className={selectCls}>
          <option value="ALL">Semua Kelas</option>
          <option value="A">Kelas A</option>
          <option value="B">Kelas B</option>
          <option value="C">Kelas C</option>
        </select>
        {(search || statusFilter !== "ALL" || abcFilter !== "ALL") && (
          <button
            onClick={() => { setSearch(""); setStatusFilter("ALL"); setAbcFilter("ALL"); setPage(1); }}
            className="text-xs text-gray-400 dark:text-gray-500 hover:text-gray-600 dark:hover:text-gray-300 underline"
          >
            Reset
          </button>
        )}
      </div>

      {/* Empty states */}
      {data.length === 0 ? (
        <div className="flex items-center justify-center h-32 text-gray-400 dark:text-gray-500 text-sm">
          Belum ada hasil DSS. Jalankan DSS terlebih dahulu.
        </div>
      ) : filtered.length === 0 ? (
        <div className="flex items-center justify-center h-32 text-gray-400 dark:text-gray-500 text-sm">
          Tidak ada produk yang sesuai filter.
        </div>
      ) : (
        <>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="bg-gray-50 dark:bg-gray-700 text-left">
                  <th className="px-4 py-3 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">SKU</th>
                  <th className="px-4 py-3 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Nama Produk</th>
                  <th className="px-4 py-3 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider text-center">ABC</th>
                  <th className="px-4 py-3 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider text-right">Stok</th>
                  <th className="px-4 py-3 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider text-right">Safety Stock</th>
                  <th className="px-4 py-3 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider text-right">ROP</th>
                  <th className="px-4 py-3 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider text-right">EOQ</th>
                  <th className="px-4 py-3 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider text-right">Forecast</th>
                  <th className="px-4 py-3 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider text-right">MAPE</th>
                  <th className="px-4 py-3 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider text-center">Tren</th>
                  <th className="px-4 py-3 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider text-center">Status</th>
                  <th className="px-4 py-3 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider text-center">Detail</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
                {paginated.map((row) => (
                  <tr
                    key={row.product_id}
                    className={`hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors ${
                      row.status === "CRITICAL" ? "bg-red-50/40 dark:bg-red-900/10" :
                      row.status === "WARNING"  ? "bg-amber-50/30 dark:bg-amber-900/10" : ""
                    }`}
                  >
                    <td className="px-4 py-3 font-mono text-xs text-gray-500 dark:text-gray-400">{row.sku}</td>
                    <td className="px-4 py-3 font-medium text-gray-800 dark:text-gray-200 max-w-[180px] truncate">{row.name}</td>
                    <td className="px-4 py-3 text-center">{abcBadge(row.abc_category)}</td>
                    <td className="px-4 py-3 text-right tabular-nums text-gray-800 dark:text-gray-200">{fmt(row.current_stock)}</td>
                    <td className="px-4 py-3 text-right tabular-nums text-gray-600 dark:text-gray-300">{fmt(row.safety_stock, 1)}</td>
                    <td className="px-4 py-3 text-right tabular-nums text-gray-600 dark:text-gray-300">{fmt(row.rop, 1)}</td>
                    <td className="px-4 py-3 text-right tabular-nums font-medium text-blue-700 dark:text-blue-400">{fmt(row.eoq, 0)}</td>
                    <td className="px-4 py-3 text-right tabular-nums text-gray-800 dark:text-gray-200">{fmt(row.forecast_next_period, 1)}</td>
                    <td className="px-4 py-3 text-right tabular-nums text-gray-500 dark:text-gray-400">
                      {row.mape != null ? `${Number(row.mape).toFixed(1)}%` : "–"}
                    </td>
                    <td className="px-4 py-3 text-center">{trendBadge(row.trend_direction ?? null, row.yoy_growth_rate ?? null)}</td>
                    <td className="px-4 py-3 text-center">{statusBadge(row.status)}</td>
                    <td className="px-4 py-3 text-center">
                      <div className="flex items-center justify-center gap-2">
                        <button
                          onClick={() => onSelectProduct(row.product_id)}
                          className="text-xs text-blue-600 dark:text-blue-400 hover:underline font-medium"
                        >
                          Forecast
                        </button>
                        <span className="text-gray-300 dark:text-gray-600">|</span>
                        <button
                          onClick={() => onSelectDetail(row.product_id)}
                          className="text-xs text-violet-600 dark:text-violet-400 hover:underline font-medium"
                        >
                          Detail
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {/* Pagination */}
          {totalPages > 1 && (
            <div className="px-5 py-3 border-t border-gray-100 dark:border-gray-700 flex items-center justify-between">
              <span className="text-xs text-gray-400 dark:text-gray-500">
                Hal {safePage} dari {totalPages} · {filtered.length} produk
              </span>
              <div className="flex items-center gap-1">
                <button
                  onClick={() => setPage((p) => Math.max(1, p - 1))}
                  disabled={safePage === 1}
                  className="px-2.5 py-1 text-xs border border-gray-200 dark:border-gray-600 rounded-lg disabled:opacity-40 hover:bg-gray-50 dark:hover:bg-gray-700 disabled:cursor-not-allowed"
                >
                  ‹
                </button>
                {getPageNumbers(safePage, totalPages).map((n, i) =>
                  n === "…" ? (
                    <span key={`ellipsis-${i}`} className="px-1.5 text-xs text-gray-400 dark:text-gray-500">…</span>
                  ) : (
                    <button
                      key={n}
                      onClick={() => setPage(n)}
                      className={`px-2.5 py-1 text-xs border rounded-lg transition-colors ${
                        n === safePage
                          ? "bg-blue-600 border-blue-600 text-white"
                          : "border-gray-200 dark:border-gray-600 hover:bg-gray-50 dark:hover:bg-gray-700 text-gray-700 dark:text-gray-300"
                      }`}
                    >
                      {n}
                    </button>
                  )
                )}
                <button
                  onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                  disabled={safePage === totalPages}
                  className="px-2.5 py-1 text-xs border border-gray-200 dark:border-gray-600 rounded-lg disabled:opacity-40 hover:bg-gray-50 dark:hover:bg-gray-700 disabled:cursor-not-allowed"
                >
                  ›
                </button>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}
