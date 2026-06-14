"use client";

import { useEffect, useState } from "react";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ResponsiveContainer,
  ReferenceLine,
} from "recharts";
import { fetchForecast, type ForecastData } from "@/lib/api";

const MONTH_NAMES = ["Jan", "Feb", "Mar", "Apr", "Mei", "Jun", "Jul", "Ags", "Sep", "Okt", "Nov", "Des"];

interface ChartPoint {
  label: string;
  actual: number | null;
  forecast: number | null;
}

function buildChartData(data: ForecastData, showAll: boolean): ChartPoint[] {
  const history = showAll ? data.history : data.history.slice(-24);
  const points: ChartPoint[] = history.map((h) => ({
    label: `${MONTH_NAMES[h.month - 1]} ${h.year}`,
    actual: h.actual,
    forecast: null,
  }));

  if (data.history.length > 0 && data.forecast_next_period != null) {
    const last = data.history[data.history.length - 1];
    let nextMonth = last.month + 1;
    let nextYear  = last.year;
    if (nextMonth > 12) { nextMonth = 1; nextYear += 1; }

    // Bridge: set the forecast value on the last actual point so the
    // dashed line connects seamlessly from the historical line.
    if (points.length > 0) {
      points[points.length - 1] = {
        ...points[points.length - 1],
        forecast: points[points.length - 1].actual,
      };
    }

    points.push({
      label: `${MONTH_NAMES[nextMonth - 1]} ${nextYear}`,
      actual: null,
      forecast: data.forecast_next_period,
    });
  }

  return points;
}

const trendIcon = (dir: string | null) => {
  if (dir === "GROWING")   return { icon: "↑", color: "text-emerald-600 dark:text-emerald-400", label: "Naik" };
  if (dir === "DECLINING") return { icon: "↓", color: "text-red-500 dark:text-red-400",         label: "Turun" };
  return                          { icon: "→", color: "text-amber-500 dark:text-amber-400",      label: "Stabil" };
};

interface Props {
  productId: string;
  productName: string;
  onClose: () => void;
}

export default function ForecastModal({ productId, productName, onClose }: Props) {
  const [data, setData] = useState<ForecastData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showAll, setShowAll] = useState(false);

  useEffect(() => {
    setLoading(true);
    setError(null);
    fetchForecast(productId)
      .then(setData)
      .catch(() => setError("Gagal memuat data forecast."))
      .finally(() => setLoading(false));
  }, [productId]);

  const chartData = data ? buildChartData(data, showAll) : [];
  const forecastVal = data?.forecast_next_period;
  const trend = data?.trend ?? null;
  const trendInfo = trendIcon(trend?.trend_direction ?? null);

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4"
      onClick={onClose}
    >
      <div
        className="bg-white dark:bg-gray-800 rounded-2xl shadow-2xl w-full max-w-3xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100 dark:border-gray-700">
          <div>
            <h3 className="text-base font-semibold text-gray-900 dark:text-gray-100">Grafik Forecast Penjualan</h3>
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-0.5">{productName}</p>
          </div>
          <button
            onClick={onClose}
            className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-200 transition-colors"
            aria-label="Tutup"
          >
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        <div className="px-6 py-5 space-y-4">
          {loading && (
            <div className="flex items-center justify-center h-48 text-gray-400 dark:text-gray-500 text-sm">
              Memuat data...
            </div>
          )}

          {error && (
            <div className="flex items-center justify-center h-48 text-red-500 text-sm">{error}</div>
          )}

          {!loading && !error && data && (
            <>
              {/* ── Trend info strip ── */}
              {trend && (
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  <div className="bg-gray-50 dark:bg-gray-700/60 rounded-lg px-3 py-2 text-center">
                    <p className="text-xs text-gray-500 dark:text-gray-400 mb-0.5">Tren</p>
                    <p className={`text-sm font-bold ${trendInfo.color}`}>
                      {trendInfo.icon} {trendInfo.label}
                    </p>
                  </div>
                  <div className="bg-gray-50 dark:bg-gray-700/60 rounded-lg px-3 py-2 text-center">
                    <p className="text-xs text-gray-500 dark:text-gray-400 mb-0.5">YoY Growth</p>
                    <p className={`text-sm font-bold ${
                      (trend.yoy_growth_rate ?? 0) >= 0
                        ? "text-emerald-600 dark:text-emerald-400"
                        : "text-red-500 dark:text-red-400"
                    }`}>
                      {trend.yoy_growth_rate != null
                        ? `${(trend.yoy_growth_rate * 100).toFixed(1)}%`
                        : "–"}
                    </p>
                  </div>
                  <div className="bg-gray-50 dark:bg-gray-700/60 rounded-lg px-3 py-2 text-center">
                    <p className="text-xs text-gray-500 dark:text-gray-400 mb-0.5">Variabilitas (CV)</p>
                    <p className="text-sm font-bold text-gray-800 dark:text-gray-200">
                      {trend.demand_cv != null ? `${(trend.demand_cv * 100).toFixed(1)}%` : "–"}
                    </p>
                  </div>
                  <div className="bg-gray-50 dark:bg-gray-700/60 rounded-lg px-3 py-2 text-center">
                    <p className="text-xs text-gray-500 dark:text-gray-400 mb-0.5">Puncak / Terendah</p>
                    <p className="text-sm font-bold text-gray-800 dark:text-gray-200">
                      {trend.peak_month ? MONTH_NAMES[trend.peak_month - 1] : "–"}
                      {" / "}
                      {trend.low_month ? MONTH_NAMES[trend.low_month - 1] : "–"}
                    </p>
                  </div>
                </div>
              )}

              {/* ── Forecast badge + toggle ── */}
              <div className="flex items-center gap-3 flex-wrap">
                {forecastVal != null && (
                  <div className="bg-blue-50 dark:bg-blue-900/30 border border-blue-200 dark:border-blue-700 rounded-lg px-4 py-2 text-sm">
                    <span className="text-gray-500 dark:text-gray-400">Forecast periode berikutnya: </span>
                    <span className="font-bold text-blue-700 dark:text-blue-400">
                      {forecastVal.toLocaleString("id-ID", { maximumFractionDigits: 1 })} unit
                    </span>
                  </div>
                )}
                {data.history.length > 24 && (
                  <button
                    onClick={() => setShowAll((v) => !v)}
                    className="ml-auto text-xs text-blue-600 dark:text-blue-400 hover:underline"
                  >
                    {showAll ? `Tampilkan 24 bln terakhir` : `Tampilkan semua (${data.history.length} bln)`}
                  </button>
                )}
              </div>

              <ResponsiveContainer width="100%" height={280}>
                <LineChart data={chartData} margin={{ top: 5, right: 20, left: 0, bottom: 5 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#374151" />
                  <XAxis
                    dataKey="label"
                    tick={{ fontSize: 10, fill: "#94a3b8" }}
                    tickLine={false}
                    axisLine={false}
                    interval={showAll ? Math.floor(chartData.length / 10) : "preserveStartEnd"}
                  />
                  <YAxis
                    tick={{ fontSize: 11, fill: "#94a3b8" }}
                    tickLine={false}
                    axisLine={false}
                    width={40}
                  />
                  <Tooltip
                    contentStyle={{
                      borderRadius: "8px",
                      border: "1px solid #374151",
                      background: "#1f2937",
                      color: "#f9fafb",
                      fontSize: 12,
                    }}
                    formatter={(value, name) => [
                      value != null
                        ? Number(value).toLocaleString("id-ID", { maximumFractionDigits: 1 }) + " unit"
                        : "–",
                      name === "actual" ? "Aktual" : "Forecast",
                    ]}
                  />
                  <Legend
                    formatter={(value) => (value === "actual" ? "Aktual" : "Forecast")}
                    wrapperStyle={{ fontSize: 12, color: "#94a3b8" }}
                  />
                  {/* Vertical divider between history and forecast */}
                  {chartData.length > 1 && (
                    <ReferenceLine
                      x={chartData[chartData.length - 2].label}
                      stroke="#4b5563"
                      strokeDasharray="4 4"
                    />
                  )}
                  <Line
                    type="monotone"
                    dataKey="actual"
                    stroke="#3b82f6"
                    strokeWidth={2}
                    dot={showAll ? false : { r: 3, fill: "#3b82f6" }}
                    activeDot={{ r: 5 }}
                    connectNulls={false}
                  />
                  <Line
                    type="monotone"
                    dataKey="forecast"
                    stroke="#f59e0b"
                    strokeWidth={2.5}
                    strokeDasharray="6 3"
                    dot={(props) => {
                      // Only render a dot on the final forecast point
                      const { cx, cy, index } = props;
                      if (index !== chartData.length - 1) return <g key={`dot-${index}`} />;
                      return (
                        <circle key={`dot-${index}`} cx={cx} cy={cy} r={5}
                          fill="#f59e0b" stroke="#fff" strokeWidth={2} />
                      );
                    }}
                    activeDot={{ r: 5, fill: "#f59e0b" }}
                    connectNulls
                  />
                </LineChart>
              </ResponsiveContainer>

              <p className="text-xs text-gray-400 dark:text-gray-500 text-center">
                <span className="inline-block w-3 h-0.5 bg-blue-500 mr-1 align-middle" />Aktual &nbsp;|&nbsp;
                <span className="inline-block w-3 h-0.5 bg-amber-400 mr-1 align-middle" style={{ borderTop: "2px dashed #f59e0b", background: "none" }} />Forecast
                {trend?.total_months ? ` &nbsp;|&nbsp; Data: ${trend.total_months} bulan` : ""}
              </p>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
