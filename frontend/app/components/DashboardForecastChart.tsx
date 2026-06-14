"use client";

import { useEffect, useState } from "react";
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip,
  Legend, ResponsiveContainer, ReferenceLine,
} from "recharts";
import { fetchForecast, type ForecastData, type Recommendation } from "@/lib/api";

const MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Ags", "Sep", "Okt", "Nov", "Des"];

interface ChartPoint { label: string; actual: number | null; forecast: number | null }

function buildChartData(data: ForecastData): ChartPoint[] {
  const history = data.history.slice(-18);
  const points: ChartPoint[] = history.map((h) => ({
    label: `${MONTH_NAMES[h.month - 1]} ${h.year}`,
    actual: h.actual,
    forecast: null,
  }));

  if (data.history.length > 0 && data.forecast_next_period != null) {
    const last = data.history[data.history.length - 1];
    let nm = last.month + 1, ny = last.year;
    if (nm > 12) { nm = 1; ny += 1; }
    if (points.length > 0) {
      points[points.length - 1] = { ...points[points.length - 1], forecast: points[points.length - 1].actual };
    }
    points.push({ label: `${MONTH_NAMES[nm - 1]} ${ny}`, actual: null, forecast: data.forecast_next_period });
  }
  return points;
}

const trendMeta = (dir: string | null) => {
  if (dir === "GROWING")   return { icon: "↑", cls: "text-emerald-600 dark:text-emerald-400", label: "Naik" };
  if (dir === "DECLINING") return { icon: "↓", cls: "text-red-500 dark:text-red-400",         label: "Turun" };
  return                          { icon: "→", cls: "text-amber-500 dark:text-amber-400",      label: "Stabil" };
};

interface Props { recommendations: Recommendation[] }

export default function DashboardForecastChart({ recommendations }: Props) {
  const priorityId = (
    recommendations.find((r) => r.status === "CRITICAL") ??
    recommendations.find((r) => r.status === "WARNING") ??
    recommendations[0]
  )?.product_id ?? "";
  const [selectedId, setSelectedId] = useState(priorityId);
  const [data, setData] = useState<ForecastData | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // When recommendations refresh (e.g. after DSS run), reset to priority product
  // unless the user's current selection still exists in the new list.
  useEffect(() => {
    const stillExists = recommendations.some((r) => r.product_id === selectedId);
    if (!stillExists) setSelectedId(priorityId);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [recommendations]);

  useEffect(() => {
    if (!selectedId) return;
    setLoading(true);
    setData(null);
    setError(null);
    fetchForecast(selectedId)
      .then(setData)
      .catch((err) => {
        console.error("[DashboardForecastChart] Gagal load forecast:", err);
        setError("Gagal memuat data forecast untuk produk ini.");
      })
      .finally(() => setLoading(false));
  }, [selectedId]);

  const chartData = data ? buildChartData(data) : [];
  const selected = recommendations.find((r) => r.product_id === selectedId);
  const trend = data?.trend ?? null;
  const trendInfo = trendMeta(trend?.trend_direction ?? null);

  return (
    <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-100 dark:border-gray-700 p-5">
      <div className="flex items-center justify-between mb-4 flex-wrap gap-3">
        <div>
          <h2 className="text-sm font-semibold text-gray-900 dark:text-gray-100">Grafik Forecast Penjualan</h2>
          <p className="text-xs text-gray-400 dark:text-gray-500 mt-0.5">18 bulan terakhir + prediksi periode berikutnya</p>
        </div>
        <select
          value={selectedId}
          onChange={(e) => setSelectedId(e.target.value)}
          className="text-sm border border-gray-200 dark:border-gray-600 rounded-lg px-3 py-1.5 bg-white dark:bg-gray-700 text-gray-800 dark:text-gray-200 focus:outline-none focus:ring-2 focus:ring-blue-500 max-w-xs"
        >
          {(["CRITICAL", "WARNING", "OK"] as const).map((status) => {
            const group = recommendations.filter((r) => r.status === status);
            if (!group.length) return null;
            const label = status === "CRITICAL" ? "Kritis" : status === "WARNING" ? "Peringatan" : "Aman";
            return (
              <optgroup key={status} label={label}>
                {group.map((r) => (
                  <option key={r.product_id} value={r.product_id}>
                    [{r.sku}] {r.name}
                  </option>
                ))}
              </optgroup>
            );
          })}
        </select>
      </div>

      {/* Stats strip */}
      {data && (
        <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 mb-4">
          <div className="bg-blue-50 dark:bg-blue-900/20 rounded-lg px-3 py-2 text-center">
            <p className="text-xs text-gray-500 dark:text-gray-400">Forecast Berikutnya</p>
            <p className="text-base font-bold text-blue-700 dark:text-blue-400 tabular-nums mt-0.5">
              {data.forecast_next_period != null
                ? data.forecast_next_period.toLocaleString("id-ID", { maximumFractionDigits: 0 })
                : "–"}
              <span className="text-xs font-normal ml-1">unit</span>
            </p>
          </div>
          <div className="bg-gray-50 dark:bg-gray-700/60 rounded-lg px-3 py-2 text-center">
            <p className="text-xs text-gray-500 dark:text-gray-400">Tren</p>
            <p className={`text-sm font-bold mt-0.5 ${trendInfo.cls}`}>{trendInfo.icon} {trendInfo.label}</p>
          </div>
          <div className="bg-gray-50 dark:bg-gray-700/60 rounded-lg px-3 py-2 text-center">
            <p className="text-xs text-gray-500 dark:text-gray-400">YoY Growth</p>
            <p className={`text-sm font-bold mt-0.5 ${(trend?.yoy_growth_rate ?? 0) >= 0 ? "text-emerald-600 dark:text-emerald-400" : "text-red-500 dark:text-red-400"}`}>
              {trend?.yoy_growth_rate != null ? `${(trend.yoy_growth_rate * 100).toFixed(1)}%` : "–"}
            </p>
          </div>
          <div className="bg-gray-50 dark:bg-gray-700/60 rounded-lg px-3 py-2 text-center">
            <p className="text-xs text-gray-500 dark:text-gray-400">ABC / Status</p>
            <p className="text-sm font-bold text-gray-800 dark:text-gray-200 mt-0.5">
              {selected?.abc_category ?? "–"} · {selected?.status ?? "–"}
            </p>
          </div>
        </div>
      )}

      {loading && (
        <div className="flex items-center justify-center h-52 text-gray-400 dark:text-gray-500 text-sm">Memuat data forecast...</div>
      )}

      {!loading && error && (
        <div className="flex items-center justify-center h-52 text-red-600 dark:text-red-400 text-sm">
          {error}
        </div>
      )}

      {!loading && !error && chartData.length > 0 && (
        <ResponsiveContainer width="100%" height={260}>
          <LineChart data={chartData} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#374151" opacity={0.3} />
            <XAxis
              dataKey="label"
              tick={{ fontSize: 10, fill: "#94a3b8" }}
              tickLine={false}
              axisLine={false}
              interval="preserveStartEnd"
            />
            <YAxis tick={{ fontSize: 11, fill: "#94a3b8" }} tickLine={false} axisLine={false} width={40} />
            <Tooltip
              contentStyle={{ borderRadius: "8px", border: "1px solid #374151", background: "#1f2937", color: "#f9fafb", fontSize: 12 }}
              formatter={(value, name) => [
                value != null ? Number(value).toLocaleString("id-ID", { maximumFractionDigits: 1 }) + " unit" : "–",
                name === "actual" ? "Aktual" : "Forecast",
              ]}
            />
            <Legend formatter={(v) => (v === "actual" ? "Aktual" : "Forecast")} wrapperStyle={{ fontSize: 12, color: "#94a3b8" }} />
            {chartData.length > 1 && (
              <ReferenceLine x={chartData[chartData.length - 2].label} stroke="#4b5563" strokeDasharray="4 4" />
            )}
            <Line type="monotone" dataKey="actual" stroke="#3b82f6" strokeWidth={2}
              dot={{ r: 3, fill: "#3b82f6" }} activeDot={{ r: 5 }} connectNulls={false} />
            <Line type="monotone" dataKey="forecast" stroke="#f59e0b" strokeWidth={2.5}
              strokeDasharray="6 3"
              dot={(props) => {
                const { cx, cy, index } = props;
                if (index !== chartData.length - 1) return <g key={`dot-${index}`} />;
                return <circle key={`dot-${index}`} cx={cx} cy={cy} r={5} fill="#f59e0b" stroke="#fff" strokeWidth={2} />;
              }}
              activeDot={{ r: 5, fill: "#f59e0b" }} connectNulls />
          </LineChart>
        </ResponsiveContainer>
      )}
    </div>
  );
}
