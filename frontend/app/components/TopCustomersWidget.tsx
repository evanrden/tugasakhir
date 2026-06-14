"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { fetchSalesByCustomer, type SalesByCustomerResponse } from "@/lib/api";
import { formatIDR, fmtNum } from "@/lib/ui";

export default function TopCustomersWidget() {
  const [data, setData] = useState<SalesByCustomerResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    setError(null);
    fetchSalesByCustomer()
      .then(setData)
      .catch((err) => {
        console.error("[TopCustomersWidget] Gagal load:", err);
        setError("Gagal memuat data pelanggan.");
      })
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-100 dark:border-gray-700 p-5">
      <div className="flex items-center justify-between mb-3">
        <div>
          <h2 className="text-sm font-semibold text-gray-900 dark:text-gray-100">Top Pelanggan</h2>
          <p className="text-xs text-gray-400 dark:text-gray-500 mt-0.5">5 langganan dengan revenue tertinggi</p>
        </div>
        <Link href="/reports" className="text-xs text-blue-600 dark:text-blue-400 hover:underline">
          Lihat semua →
        </Link>
      </div>

      {loading && (
        <div className="flex items-center justify-center h-32 text-gray-400 text-sm">Memuat...</div>
      )}

      {error && (
        <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-700 rounded-lg p-3 text-sm text-red-700 dark:text-red-400">
          {error}
        </div>
      )}

      {!loading && !error && data && data.top_customers.length === 0 && (
        <div className="flex items-center justify-center h-32 text-gray-400 text-sm">
          Belum ada transaksi langganan.
        </div>
      )}

      {!loading && !error && data && data.top_customers.length > 0 && (
        <>
          {/* Mini breakdown ratio */}
          {data.breakdown.length > 0 && (
            <div className="mb-4 flex items-center gap-2 text-xs">
              {data.breakdown.map((b) => {
                const isLgn = b.type === "LANGGANAN";
                return (
                  <div key={b.type} className="flex-1">
                    <div className="flex items-center justify-between mb-0.5">
                      <span className={`font-semibold ${isLgn ? "text-blue-700 dark:text-blue-400" : "text-slate-600 dark:text-slate-400"}`}>
                        {isLgn ? "Langganan" : "Walk-in"}
                      </span>
                      <span className="text-gray-500 dark:text-gray-400 tabular-nums">{b.revenue_pct.toFixed(1)}%</span>
                    </div>
                    <div className="h-1.5 rounded-full bg-gray-100 dark:bg-gray-700 overflow-hidden">
                      <div className={isLgn ? "h-full bg-blue-500" : "h-full bg-slate-400"} style={{ width: `${b.revenue_pct}%` }} />
                    </div>
                  </div>
                );
              })}
            </div>
          )}

          {/* Top 5 langganan */}
          <div className="space-y-1.5">
            {data.top_customers.slice(0, 5).map((tc, i) => (
              <Link
                key={tc.customer_id}
                href={`/customers/${tc.customer_id}`}
                className="flex items-center gap-3 bg-gray-50 dark:bg-gray-700/40 border border-gray-100 dark:border-gray-700 rounded-lg px-3 py-2 hover:bg-blue-50 dark:hover:bg-blue-900/20 hover:border-blue-200 dark:hover:border-blue-700 transition-colors"
              >
                <div className="w-6 h-6 rounded-full bg-amber-100 dark:bg-amber-900/40 text-amber-700 dark:text-amber-400 text-xs font-bold flex items-center justify-center flex-shrink-0">
                  {i + 1}
                </div>
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-gray-800 dark:text-gray-200 truncate">{tc.name}</p>
                  <p className="text-xs text-gray-500 dark:text-gray-400">{fmtNum(tc.n_transactions)} transaksi · {fmtNum(tc.total_quantity)} unit</p>
                </div>
                <div className="text-xs font-semibold text-gray-700 dark:text-gray-300 tabular-nums text-right">
                  {formatIDR(tc.total_revenue)}
                </div>
              </Link>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
