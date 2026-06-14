"use client";

import { useEffect, useState } from "react";
import { fetchDashboardActivity, type DashboardActivity } from "@/lib/api";
import { formatIDR, fmtNum } from "@/lib/ui";

const PRESETS: Array<{ days: number; label: string }> = [
  { days: 1,   label: "Hari ini" },
  { days: 7,   label: "7 hari" },
  { days: 30,  label: "30 hari" },
  { days: 90,  label: "90 hari" },
  { days: 365, label: "1 tahun" },
];

export default function ActivityWidget() {
  const [data, setData] = useState<DashboardActivity | null>(null);
  const [loading, setLoading] = useState(true);
  const [selectedDays, setSelectedDays] = useState(30);

  useEffect(() => {
    setLoading(true);
    fetchDashboardActivity({ days: selectedDays })
      .then(setData)
      .catch((err) => console.warn("[ActivityWidget] load failed:", err))
      .finally(() => setLoading(false));
  }, [selectedDays]);

  const fmtDate = (iso: string) =>
    new Date(iso).toLocaleDateString("id-ID", { day: "numeric", month: "short", year: "numeric" });

  return (
    <div className="bg-white dark:bg-gray-800 border border-gray-100 dark:border-gray-700 rounded-xl p-5">
      <div className="flex flex-wrap items-center justify-between gap-3 mb-4">
        <div>
          <h2 className="text-sm font-bold text-gray-900 dark:text-gray-100">Aktivitas Penjualan</h2>
          {data && (
            <p className="text-xs text-gray-400 dark:text-gray-500 mt-0.5">
              {fmtDate(data.period_from)} – {fmtDate(data.period_to)}
              <span className="ml-2 text-gray-300 dark:text-gray-600">· anchor: {fmtDate(data.anchor_date)}</span>
            </p>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-1.5">
          {PRESETS.map((p) => (
            <button
              key={p.days}
              onClick={() => setSelectedDays(p.days)}
              className={`px-3 py-1 text-xs font-semibold rounded-lg transition-colors ${
                selectedDays === p.days
                  ? "bg-blue-600 text-white"
                  : "bg-gray-50 dark:bg-gray-700 border border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-300 hover:bg-gray-100 dark:hover:bg-gray-600"
              }`}
            >
              {p.label}
            </button>
          ))}
        </div>
      </div>

      {loading && !data ? (
        <div className="h-24 flex items-center justify-center text-gray-400 text-sm">Memuat...</div>
      ) : data ? (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
          <KpiCard
            label="Revenue" value={formatIDR(data.kpi.total_revenue)}
            accent="from-emerald-50 to-emerald-100 dark:from-emerald-900/30 dark:to-emerald-900/10 text-emerald-700 dark:text-emerald-400"
          />
          <KpiCard
            label="Transaksi" value={fmtNum(data.kpi.total_transactions)}
            accent="from-blue-50 to-blue-100 dark:from-blue-900/30 dark:to-blue-900/10 text-blue-700 dark:text-blue-400"
          />
          <KpiCard
            label="Unit Terjual" value={fmtNum(data.kpi.total_quantity)}
            accent="from-amber-50 to-amber-100 dark:from-amber-900/30 dark:to-amber-900/10 text-amber-700 dark:text-amber-400"
          />
          <KpiCard
            label="Pelanggan Aktif" value={fmtNum(data.kpi.active_customers)}
            accent="from-purple-50 to-purple-100 dark:from-purple-900/30 dark:to-purple-900/10 text-purple-700 dark:text-purple-400"
          />
        </div>
      ) : null}

      {data && data.top_products.length > 0 && (
        <div className="mt-4 pt-4 border-t border-gray-100 dark:border-gray-700">
          <p className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider mb-2">
            Top 5 Produk
          </p>
          <div className="space-y-1">
            {data.top_products.map((p, i) => (
              <div key={p.product_id} className="flex items-center gap-3 text-xs">
                <span className="w-5 h-5 rounded bg-gray-100 dark:bg-gray-700 text-gray-500 dark:text-gray-400 flex items-center justify-center font-bold flex-shrink-0">
                  {i + 1}
                </span>
                <span className="flex-1 truncate text-gray-700 dark:text-gray-300" title={p.name}>{p.name}</span>
                <span className="text-gray-500 dark:text-gray-400 tabular-nums w-16 text-right">{fmtNum(p.quantity)} unit</span>
                <span className="font-semibold text-gray-800 dark:text-gray-200 tabular-nums w-28 text-right">{formatIDR(p.revenue)}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}

function KpiCard({ label, value, accent }: { label: string; value: string; accent: string }) {
  return (
    <div className={`bg-gradient-to-br ${accent} border-0 rounded-lg p-3`}>
      <p className="text-[10px] font-bold uppercase tracking-wider opacity-80">{label}</p>
      <p className="text-xl font-bold tabular-nums mt-1">{value}</p>
    </div>
  );
}
