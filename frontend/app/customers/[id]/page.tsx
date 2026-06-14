"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import {
  fetchCustomerStats, fetchCustomerTransactions, fetchCustomerMonthlyTrend,
  type CustomerStats, type CustomerTransaction, type CustomerMonthlyTrend,
  type Page as ApiPage,
} from "@/lib/api";
import { formatIDR, fmtNum } from "@/lib/ui";
import {
  ComposedChart, Line, Bar, XAxis, YAxis, CartesianGrid, Tooltip,
  ResponsiveContainer, Legend,
} from "recharts";

const PAGE_LIMIT = 50;

export default function CustomerDetailPage() {
  const params = useParams<{ id: string }>();
  const router = useRouter();
  const customerId = params.id;

  const [stats, setStats] = useState<CustomerStats | null>(null);
  const [statsError, setStatsError] = useState<string | null>(null);
  const [statsLoading, setStatsLoading] = useState(true);

  const [txPage, setTxPage] = useState<ApiPage<CustomerTransaction> | null>(null);
  const [txLoading, setTxLoading] = useState(true);
  const [txError, setTxError] = useState<string | null>(null);
  const [skip, setSkip] = useState(0);

  const [trend, setTrend] = useState<CustomerMonthlyTrend | null>(null);

  useEffect(() => {
    fetchCustomerMonthlyTrend(customerId)
      .then(setTrend)
      .catch((err) => console.warn("[CustomerDetail] trend:", err));
  }, [customerId]);

  useEffect(() => {
    setStatsLoading(true);
    setStatsError(null);
    fetchCustomerStats(customerId)
      .then(setStats)
      .catch((err) => {
        console.error("[CustomerDetail] stats:", err);
        setStatsError("Gagal memuat ringkasan pelanggan.");
      })
      .finally(() => setStatsLoading(false));
  }, [customerId]);

  // Track the latest AbortController across both initial load AND pagination
  // button clicks. Tanpa ini, klik "Berikutnya" cepat-cepat bisa bikin response
  // lama menimpa state baru (race condition).
  const txCtrlRef = useRef<AbortController | null>(null);

  const loadTx = useCallback((newSkip: number) => {
    // Cancel any in-flight request before starting a new one.
    txCtrlRef.current?.abort();
    const ctrl = new AbortController();
    txCtrlRef.current = ctrl;
    const signal = ctrl.signal;

    setTxLoading(true);
    setTxError(null);
    fetchCustomerTransactions(customerId, { skip: newSkip, limit: PAGE_LIMIT })
      .then((data) => {
        if (signal.aborted) return;
        setTxPage(data);
        setSkip(newSkip);
      })
      .catch((err) => {
        if (err instanceof DOMException && err.name === "AbortError") return;
        console.error("[CustomerDetail] tx:", err);
        setTxError("Gagal memuat riwayat transaksi.");
      })
      .finally(() => { if (!signal.aborted) setTxLoading(false); });
  }, [customerId]);

  useEffect(() => {
    loadTx(0);
    return () => txCtrlRef.current?.abort();
  }, [loadTx]);

  const formatDate = (iso: string) =>
    new Date(iso).toLocaleDateString("id-ID", { day: "numeric", month: "short", year: "numeric" });

  const totalPages = txPage ? Math.max(1, Math.ceil(txPage.total / PAGE_LIMIT)) : 1;
  const currentPage = Math.floor(skip / PAGE_LIMIT) + 1;

  return (
    <div className="min-h-full">
      {/* Header */}
      <div className="bg-white dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700 px-6 py-4 sticky top-0 z-10">
        <div className="flex items-center gap-3">
          <button onClick={() => router.back()} aria-label="Kembali"
            className="text-gray-400 hover:text-gray-700 dark:hover:text-gray-200 p-1 rounded hover:bg-gray-100 dark:hover:bg-gray-700">
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 19l-7-7 7-7" />
            </svg>
          </button>
          <div>
            <Link href="/customers" className="text-xs text-gray-400 hover:text-blue-600 dark:hover:text-blue-400">Langganan</Link>
            <h1 className="text-lg font-bold text-gray-900 dark:text-gray-100">
              {stats ? stats.customer.name : "Memuat..."}
            </h1>
          </div>
        </div>
      </div>

      <div className="p-6 space-y-5">
        {/* Stats Section */}
        {statsLoading && <div className="text-sm text-gray-400">Memuat ringkasan...</div>}
        {statsError && (
          <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-700 rounded-lg p-3 text-sm text-red-700 dark:text-red-400">{statsError}</div>
        )}
        {stats && (
          <>
            <div className="grid grid-cols-4 gap-3">
              <div className="bg-white dark:bg-gray-800 border border-gray-100 dark:border-gray-700 rounded-xl p-4">
                <p className="text-xs text-gray-500 dark:text-gray-400 font-semibold">Tipe</p>
                <p className="text-lg font-bold text-gray-900 dark:text-gray-100 mt-1">{stats.customer.type}</p>
                <p className="text-xs text-gray-400 mt-0.5">{stats.customer.code}</p>
              </div>
              <div className="bg-blue-50 dark:bg-blue-900/20 border border-blue-100 dark:border-blue-800/40 rounded-xl p-4">
                <p className="text-xs text-blue-700 dark:text-blue-400 font-semibold">Total Transaksi</p>
                <p className="text-2xl font-bold text-blue-900 dark:text-blue-200 mt-1">{fmtNum(stats.summary.total_transactions)}</p>
              </div>
              <div className="bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-100 dark:border-emerald-800/40 rounded-xl p-4">
                <p className="text-xs text-emerald-700 dark:text-emerald-400 font-semibold">Unit Terjual</p>
                <p className="text-2xl font-bold text-emerald-900 dark:text-emerald-200 mt-1">{fmtNum(stats.summary.total_quantity)}</p>
              </div>
              <div className="bg-purple-50 dark:bg-purple-900/20 border border-purple-100 dark:border-purple-800/40 rounded-xl p-4">
                <p className="text-xs text-purple-700 dark:text-purple-400 font-semibold">Total Revenue</p>
                <p className="text-base font-bold text-purple-900 dark:text-purple-200 mt-1">{formatIDR(stats.summary.total_revenue)}</p>
              </div>
            </div>

            {/* Monthly Trend Chart */}
            {trend && trend.series.length > 0 && (
              <div className="bg-white dark:bg-gray-800 border border-gray-100 dark:border-gray-700 rounded-xl p-5">
                <div className="flex items-baseline justify-between mb-3">
                  <h2 className="text-sm font-bold text-gray-900 dark:text-gray-100">Tren Pembelian {trend.months} Bulan Terakhir</h2>
                  <span className="text-xs text-gray-400">s/d {new Date(trend.anchor_date).toLocaleDateString("id-ID", { month: "short", year: "numeric" })}</span>
                </div>
                <ResponsiveContainer width="100%" height={220}>
                  <ComposedChart data={trend.series} margin={{ top: 5, right: 20, left: 0, bottom: 0 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e5e7eb" opacity={0.4} />
                    <XAxis dataKey="label" tick={{ fontSize: 11 }} />
                    <YAxis yAxisId="qty" tick={{ fontSize: 11 }} width={50} tickFormatter={(v) => fmtNum(v)} />
                    <YAxis yAxisId="rev" orientation="right" tick={{ fontSize: 11 }} width={70}
                      tickFormatter={(v) => v >= 1_000_000 ? `${(v / 1_000_000).toFixed(0)}jt` : v >= 1_000 ? `${(v / 1_000).toFixed(0)}rb` : String(v)} />
                    <Tooltip
                      formatter={(value: number, name: string) =>
                        name === "Revenue" ? [formatIDR(value), name] : [fmtNum(value), name]
                      }
                      contentStyle={{ borderRadius: 8, fontSize: 12 }}
                    />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                    <Bar yAxisId="qty" dataKey="quantity" name="Unit" fill="#93c5fd" radius={[3, 3, 0, 0]} />
                    <Line yAxisId="rev" type="monotone" dataKey="revenue" name="Revenue" stroke="#10b981" strokeWidth={2} dot={{ r: 3 }} />
                  </ComposedChart>
                </ResponsiveContainer>
              </div>
            )}

            {/* Top Favorite Products */}
            {stats.favorite_products.length > 0 && (
              <div className="bg-white dark:bg-gray-800 border border-gray-100 dark:border-gray-700 rounded-xl p-5">
                <h2 className="text-sm font-bold text-gray-900 dark:text-gray-100 mb-3">Produk Favorit</h2>
                <div className="space-y-1.5">
                  {stats.favorite_products.map((fp, idx) => (
                    <div key={fp.sku} className="flex items-center gap-3 bg-gray-50 dark:bg-gray-700/40 border border-gray-100 dark:border-gray-700 rounded-lg px-3 py-2">
                      <div className="w-6 h-6 rounded-full bg-amber-100 dark:bg-amber-900/40 text-amber-700 dark:text-amber-400 text-xs font-bold flex items-center justify-center flex-shrink-0">{idx + 1}</div>
                      <div className="flex-1 min-w-0">
                        <p className="text-sm font-medium text-gray-800 dark:text-gray-200 truncate">{fp.name}</p>
                        <p className="text-xs text-gray-500 dark:text-gray-400">{fp.sku} · {fp.transactions} transaksi</p>
                      </div>
                      <div className="text-sm font-semibold text-gray-700 dark:text-gray-300 tabular-nums">{fmtNum(fp.total_quantity)} unit</div>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </>
        )}

        {/* Transactions Table */}
        <div className="bg-white dark:bg-gray-800 border border-gray-100 dark:border-gray-700 rounded-xl overflow-hidden">
          <div className="px-5 py-3 border-b border-gray-100 dark:border-gray-700 flex items-center justify-between">
            <h2 className="text-sm font-bold text-gray-900 dark:text-gray-100">Riwayat Transaksi</h2>
            {txPage && (
              <span className="text-xs text-gray-500 dark:text-gray-400">
                {fmtNum(txPage.total)} transaksi
              </span>
            )}
          </div>

          {txLoading && !txPage && (
            <div className="flex items-center justify-center h-40 text-gray-400 text-sm">Memuat...</div>
          )}
          {txError && (
            <div className="m-4 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-700 rounded-lg p-3 text-sm text-red-700 dark:text-red-400">{txError}</div>
          )}

          {txPage && txPage.items.length === 0 && (
            <div className="flex items-center justify-center h-40 text-gray-400 text-sm">Belum ada transaksi.</div>
          )}

          {txPage && txPage.items.length > 0 && (
            <>
              <table className="w-full text-sm">
                <thead className="bg-gray-50 dark:bg-gray-700/40 border-b border-gray-100 dark:border-gray-700">
                  <tr>
                    <th className="text-left px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase">Tanggal</th>
                    <th className="text-left px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase">SKU</th>
                    <th className="text-left px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase">Produk</th>
                    <th className="text-right px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase">Qty</th>
                    <th className="text-right px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase">Harga Satuan</th>
                    <th className="text-right px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase">Subtotal</th>
                  </tr>
                </thead>
                <tbody>
                  {txPage.items.map((tx) => (
                    <tr key={tx.id} className="border-b border-gray-50 dark:border-gray-700/60 hover:bg-gray-50/50 dark:hover:bg-gray-700/30">
                      <td className="px-4 py-2.5 text-xs text-gray-500 dark:text-gray-400 tabular-nums whitespace-nowrap">{formatDate(tx.transaction_date)}</td>
                      <td className="px-4 py-2.5 font-mono text-xs text-gray-500 dark:text-gray-400">{tx.sku}</td>
                      <td className="px-4 py-2.5 text-gray-800 dark:text-gray-200">{tx.product_name}</td>
                      <td className="px-4 py-2.5 text-right tabular-nums">{fmtNum(tx.quantity)}</td>
                      <td className="px-4 py-2.5 text-right tabular-nums text-gray-600 dark:text-gray-400">{formatIDR(tx.unit_price)}</td>
                      <td className="px-4 py-2.5 text-right tabular-nums font-semibold text-gray-800 dark:text-gray-200">{formatIDR(tx.subtotal)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>

              {/* Pagination */}
              {totalPages > 1 && (
                <div className="px-4 py-3 bg-gray-50 dark:bg-gray-700/40 border-t border-gray-100 dark:border-gray-700 flex items-center justify-between text-xs">
                  <span className="text-gray-500 dark:text-gray-400">
                    Halaman {currentPage} dari {totalPages}
                  </span>
                  <div className="flex gap-1">
                    <button
                      onClick={() => loadTx(Math.max(0, skip - PAGE_LIMIT))}
                      disabled={skip === 0 || txLoading}
                      className="px-3 py-1 rounded border border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-300 hover:bg-white dark:hover:bg-gray-700 disabled:opacity-50 transition-colors">
                      ← Sebelumnya
                    </button>
                    <button
                      onClick={() => loadTx(skip + PAGE_LIMIT)}
                      disabled={skip + PAGE_LIMIT >= txPage.total || txLoading}
                      className="px-3 py-1 rounded border border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-300 hover:bg-white dark:hover:bg-gray-700 disabled:opacity-50 transition-colors">
                      Berikutnya →
                    </button>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>
    </div>
  );
}
