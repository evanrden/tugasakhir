"use client";

import { useEffect, useState } from "react";
import { fetchDSSDetail, fetchDSSParameters, type DSSDetail, type DSSParameters } from "@/lib/api";

const MONTH_NAMES = ["Jan","Feb","Mar","Apr","Mei","Jun","Jul","Ags","Sep","Okt","Nov","Des"];
const IDR = (n: number) => new Intl.NumberFormat("id-ID", { style: "currency", currency: "IDR", minimumFractionDigits: 0 }).format(n);
const fmt = (n: number | null | undefined, d = 2) => n == null ? "–" : Number(n).toLocaleString("id-ID", { maximumFractionDigits: d });

/** Map z-score → service level percent (standard normal CDF rounded). */
function zToServiceLevel(z: number): number {
  if (z >= 2.33) return 99;
  if (z >= 2.05) return 98;
  if (z >= 1.88) return 97;
  if (z >= 1.75) return 96;
  if (z >= 1.65) return 95;
  if (z >= 1.55) return 94;
  if (z >= 1.41) return 92;
  if (z >= 1.28) return 90;
  return Math.round(50 + 50 * z / 2.33);  // rough fallback
}

type Tab = "abc" | "forecast" | "eoq" | "ss" | "trend";

function Badge({ text, color }: { text: string; color: string }) {
  return <span className={`inline-flex px-2 py-0.5 rounded text-xs font-bold ${color}`}>{text}</span>;
}

function FormulaBox({ label, formula, result }: { label: string; formula: string; result: string }) {
  return (
    <div className="bg-gray-50 dark:bg-gray-700/60 rounded-lg p-3 space-y-1">
      <p className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide">{label}</p>
      <p className="font-mono text-xs text-blue-700 dark:text-blue-400">{formula}</p>
      <p className="text-sm font-bold text-gray-900 dark:text-gray-100">= {result}</p>
    </div>
  );
}

function Row({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="flex items-center justify-between py-1.5 border-b border-gray-100 dark:border-gray-700 last:border-0">
      <span className="text-xs text-gray-500 dark:text-gray-400">{label}</span>
      <span className="text-xs font-semibold text-gray-800 dark:text-gray-200">{value}</span>
    </div>
  );
}

interface Props {
  productId: string;
  productName: string;
  onClose: () => void;
}

export default function DSSDetailModal({ productId, productName, onClose }: Props) {
  const [data, setData] = useState<DSSDetail | null>(null);
  const [params, setParams] = useState<DSSParameters | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<Tab>("abc");

  useEffect(() => {
    setLoading(true);
    Promise.all([
      fetchDSSDetail(productId),
      fetchDSSParameters().catch((e) => {
        console.warn("[DSSDetailModal] gagal load parameter, pakai default Z=1.65:", e);
        return null;
      }),
    ])
      .then(([detail, p]) => {
        setData(detail);
        setParams(p);
      })
      .catch(() => setError("Gagal memuat detail DSS."))
      .finally(() => setLoading(false));
  }, [productId]);

  // Derive Z & service level dengan fallback aman.
  const zScore = params?.service_level_z ?? 1.65;
  const serviceLevel = zToServiceLevel(zScore);

  const tabs: { key: Tab; label: string }[] = [
    { key: "abc",      label: "① ABC" },
    { key: "forecast", label: "② Forecast" },
    { key: "eoq",      label: "③ EOQ" },
    { key: "ss",       label: "④ Safety Stock" },
    { key: "trend",    label: "⑤ Tren" },
  ];

  const abcColor: Record<string, string> = {
    A: "bg-blue-100 text-blue-700 dark:bg-blue-900/40 dark:text-blue-400",
    B: "bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-400",
    C: "bg-slate-100 text-slate-600 dark:bg-slate-700 dark:text-slate-300",
  };
  const statusColor: Record<string, string> = {
    CRITICAL: "text-red-600 dark:text-red-400",
    WARNING:  "text-amber-600 dark:text-amber-400",
    OK:       "text-emerald-600 dark:text-emerald-400",
  };
  const trendColor = (dir: string | null) =>
    dir === "GROWING" ? "text-emerald-600 dark:text-emerald-400" :
    dir === "DECLINING" ? "text-red-500 dark:text-red-400" : "text-amber-500 dark:text-amber-400";

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={onClose}>
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-2xl w-full max-w-2xl max-h-[90vh] flex flex-col" onClick={e => e.stopPropagation()}>

        {/* Header */}
        <div className="flex items-start justify-between px-6 py-4 border-b border-gray-100 dark:border-gray-700 flex-shrink-0">
          <div>
            <h3 className="text-base font-semibold text-gray-900 dark:text-gray-100">Detail Kalkulasi DSS</h3>
            <p className="text-sm text-gray-500 dark:text-gray-400 mt-0.5">{productName}</p>
          </div>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-200 mt-0.5">
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        {loading && (
          <div className="flex-1 flex items-center justify-center text-gray-400 dark:text-gray-500 text-sm">Menghitung...</div>
        )}
        {error && (
          <div className="flex-1 flex items-center justify-center text-red-500 text-sm">{error}</div>
        )}

        {!loading && !error && data && (
          <>
            {/* Status strip */}
            <div className="px-6 py-2 flex items-center gap-4 bg-gray-50 dark:bg-gray-700/40 flex-shrink-0 flex-wrap">
              <span className="text-xs text-gray-500 dark:text-gray-400">SKU: <span className="font-mono font-semibold text-gray-700 dark:text-gray-300">{data.product.sku}</span></span>
              <span className="text-xs text-gray-500 dark:text-gray-400">Stok: <span className="font-semibold text-gray-700 dark:text-gray-300">{data.product.current_stock}</span></span>
              <span className="text-xs text-gray-500 dark:text-gray-400">ABC: <Badge text={data.abc.category} color={abcColor[data.abc.category] ?? "bg-gray-100 text-gray-500"} /></span>
              <span className={`text-xs font-bold ml-auto ${statusColor[data.status] ?? ""}`}>
                {data.status === "CRITICAL" ? "⚠ KRITIS" : data.status === "WARNING" ? "⚠ PERINGATAN" : "✓ AMAN"}
              </span>
            </div>

            {/* Tabs */}
            <div className="flex border-b border-gray-100 dark:border-gray-700 flex-shrink-0 overflow-x-auto">
              {tabs.map(t => (
                <button key={t.key} onClick={() => setTab(t.key)}
                  className={`px-4 py-2.5 text-xs font-semibold whitespace-nowrap transition-colors ${
                    tab === t.key
                      ? "border-b-2 border-blue-600 text-blue-600 dark:text-blue-400"
                      : "text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-300"
                  }`}>
                  {t.label}
                </button>
              ))}
            </div>

            {/* Tab content */}
            <div className="flex-1 overflow-y-auto px-6 py-5 space-y-4">

              {/* ── ABC ── */}
              {tab === "abc" && (
                <div className="space-y-4">
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Analisis ABC mengklasifikasikan produk berdasarkan <strong>nilai penggunaan tahunan</strong> (harga × permintaan). Produk A = 80% nilai kumulatif, B = 95%, C = sisanya.
                  </p>
                  <div className="space-y-0">
                    <Row label="Kategori ABC" value={<Badge text={data.abc.category} color={abcColor[data.abc.category] ?? ""} />} />
                    <Row label="Nilai Penggunaan Tahunan" value={data.abc.annual_usage_value != null ? IDR(data.abc.annual_usage_value) : "–"} />
                    <Row label="Persentase Kumulatif" value={data.abc.cumulative_pct != null ? `${(data.abc.cumulative_pct * 100).toFixed(1)}%` : "–"} />
                    <Row label="Harga Satuan (HPP)" value={IDR(data.product.unit_price)} />
                  </div>
                  <FormulaBox
                    label="Nilai Penggunaan Tahunan"
                    formula="Harga Satuan × Permintaan Tahunan"
                    result={data.abc.annual_usage_value != null ? IDR(data.abc.annual_usage_value) : "–"}
                  />
                </div>
              )}

              {/* ── Forecast ── */}
              {tab === "forecast" && (
                <div className="space-y-4">
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    Metode <strong>{data.forecast.method}</strong> digunakan berdasarkan kategori ABC.
                    Kelas A → Seasonal-WMA, B → WMA, C → SMA.
                  </p>
                  <div className="space-y-0">
                    <Row label="Metode" value={data.forecast.method} />
                    <Row label="Forecast Periode Berikutnya" value={`${fmt(data.forecast.forecast_next_period, 1)} unit`} />
                    {data.forecast.forecast_adjusted !== data.forecast.forecast_next_period && (
                      <Row label="Forecast (disesuaikan tren)" value={`${fmt(data.forecast.forecast_adjusted, 1)} unit`} />
                    )}
                    <Row label="MAPE" value={data.forecast.mape != null ? `${fmt(data.forecast.mape, 2)}%` : "–"} />
                  </div>

                  {data.forecast.method.includes("WMA") && (() => {
                    const w = data.forecast.wma_weights;
                    // Use the last N months of history matching the window size
                    const hist = data.forecast.history_12m.slice(-w.length);
                    const wSum = w.reduce((s, v) => s + v, 0);
                    const wNumer = hist.reduce((s, d, i) => s + w[i] * d, 0);
                    const terms = hist.map((d, i) => `${w[i]}×${d}`).join(" + ");
                    const wSumStr = w.join("+");
                    return (
                      <div className="bg-gray-50 dark:bg-gray-700/60 rounded-lg p-3 space-y-2">
                        <p className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide">Perhitungan WMA</p>
                        <p className="font-mono text-xs text-blue-700 dark:text-blue-400 break-all">
                          F = ({terms}) / ({wSumStr})
                        </p>
                        <p className="font-mono text-xs text-blue-600 dark:text-blue-300">
                          F = {wNumer.toFixed(1)} / {wSum} = <span className="font-bold">{(wNumer / wSum).toFixed(2)}</span>
                        </p>
                        <p className="text-xs text-gray-400 dark:text-gray-500">Bobot linier — data terbaru (kanan) diberi bobot lebih besar</p>
                      </div>
                    );
                  })()}

                  <div className="bg-gray-50 dark:bg-gray-700/60 rounded-lg p-3 space-y-2">
                    <p className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide">12 Bulan Terakhir (unit)</p>
                    <div className="flex flex-wrap gap-1.5">
                      {data.forecast.history_12m.map((v, i) => (
                        <span key={i} className="text-xs bg-white dark:bg-gray-700 border border-gray-200 dark:border-gray-600 px-2 py-0.5 rounded font-mono text-gray-700 dark:text-gray-300">
                          {v}
                        </span>
                      ))}
                    </div>
                  </div>
                </div>
              )}

              {/* ── EOQ ── */}
              {tab === "eoq" && (
                <div className="space-y-4">
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    EOQ menentukan jumlah pemesanan optimal yang meminimalkan total biaya persediaan tahunan (biaya pesan + biaya simpan).
                  </p>
                  <div className="space-y-0">
                    <Row label="D — Permintaan Tahunan" value={`${fmt(data.eoq.annual_demand, 0)} unit`} />
                    <Row label="S — Biaya Pesan per Order" value={IDR(data.eoq.ordering_cost)} />
                    <Row label="H — Biaya Simpan per Unit/Tahun" value={IDR(data.eoq.holding_cost)} />
                  </div>
                  <FormulaBox
                    label="EOQ Formula"
                    formula={`Q* = √(2 × ${fmt(data.eoq.annual_demand, 0)} × ${fmt(data.eoq.ordering_cost, 0)} / ${fmt(data.eoq.holding_cost, 0)})`}
                    result={`${data.eoq.eoq} unit`}
                  />
                  <div className="space-y-0">
                    <Row label="Frekuensi Pesan / Tahun" value={`${fmt(data.eoq.orders_per_year, 1)}×`} />
                    <Row label="Total Biaya Tahunan (TAC)" value={IDR(data.eoq.total_annual_cost)} />
                  </div>
                </div>
              )}

              {/* ── Safety Stock & ROP ── */}
              {tab === "ss" && (
                <div className="space-y-4">
                  <p className="text-xs text-gray-500 dark:text-gray-400">
                    {data.safety_stock.formula_used === "statistical"
                      ? `Formula statistik digunakan karena data historis 5 tahun tersedia: SS = Z × σ_bulanan × √(LT_bulan), Z=${zScore} (tingkat layanan ${serviceLevel}%).`
                      : "Formula min-max digunakan: SS = (Permintaan Harian Maks × LT Maks) − (Permintaan Harian Rata × LT Rata)."}
                  </p>

                  <div className="space-y-0">
                    <Row label="Permintaan Harian Rata-rata" value={`${fmt(data.safety_stock.avg_daily_demand, 2)} unit/hari`} />
                    <Row label="Permintaan Harian Maksimum" value={`${fmt(data.safety_stock.max_daily_demand, 2)} unit/hari`} />
                    <Row label="Lead Time Rata-rata" value={`${fmt(data.safety_stock.avg_lead_time, 1)} hari`} />
                    <Row label="Lead Time Maksimum" value={`${fmt(data.safety_stock.max_lead_time, 1)} hari`} />
                    {data.safety_stock.demand_std_monthly != null && (
                      <Row label="Std. Dev. Permintaan Bulanan (σ)" value={`${fmt(data.safety_stock.demand_std_monthly, 2)} unit`} />
                    )}
                  </div>

                  {data.safety_stock.formula_used === "statistical" && data.safety_stock.demand_std_monthly != null ? (
                    <FormulaBox
                      label="Safety Stock (Statistik)"
                      formula={`SS = ${zScore} × ${fmt(data.safety_stock.demand_std_monthly, 2)} × √(${fmt(data.safety_stock.avg_lead_time, 1)}/30)`}
                      result={`${data.safety_stock.safety_stock} unit`}
                    />
                  ) : (
                    <FormulaBox
                      label="Safety Stock (Min-Max)"
                      formula={`SS = (${fmt(data.safety_stock.max_daily_demand, 2)} × ${fmt(data.safety_stock.max_lead_time, 1)}) − (${fmt(data.safety_stock.avg_daily_demand, 2)} × ${fmt(data.safety_stock.avg_lead_time, 1)})`}
                      result={`${data.safety_stock.safety_stock} unit`}
                    />
                  )}

                  <FormulaBox
                    label="Reorder Point (ROP)"
                    formula={`ROP = (${fmt(data.rop.avg_daily_demand, 2)} × ${fmt(data.rop.avg_lead_time, 1)}) + ${data.rop.safety_stock}`}
                    result={`${data.rop.rop} unit`}
                  />

                  <div className="space-y-0">
                    <Row label="Safety Stock" value={`${data.safety_stock.safety_stock} unit`} />
                    <Row label="Reorder Point" value={`${data.rop.rop} unit`} />
                    <Row label="Stok Saat Ini" value={
                      <span className={statusColor[data.status]}>{data.product.current_stock} unit</span>
                    } />
                  </div>
                </div>
              )}

              {/* ── Trend ── */}
              {tab === "trend" && (
                <div className="space-y-4">
                  {data.trend ? (
                    <>
                      <p className="text-xs text-gray-500 dark:text-gray-400">
                        Analisis tren berdasarkan data penjualan historis <strong>{data.trend.total_months} bulan</strong>.
                      </p>
                      <div className="space-y-0">
                        <Row label="Arah Tren" value={
                          <span className={`font-bold ${trendColor(data.trend.direction)}`}>
                            {data.trend.direction === "GROWING" ? "↑ Naik" :
                             data.trend.direction === "DECLINING" ? "↓ Turun" : "→ Stabil"}
                          </span>
                        } />
                        <Row label="YoY Growth (12 bln vs 12 bln sebelumnya)" value={
                          data.trend.yoy_growth_rate != null
                            ? <span className={trendColor(data.trend.direction)}>{(data.trend.yoy_growth_rate * 100).toFixed(1)}%</span>
                            : "–"
                        } />
                        <Row label="Rata-rata Permintaan Bulanan" value={`${fmt(data.trend.avg_monthly_demand, 1)} unit`} />
                        <Row label="Std. Dev. Bulanan (σ)" value={`${fmt(data.trend.demand_std_monthly, 2)} unit`} />
                        <Row label="Koefisien Variasi (CV)" value={data.trend.demand_cv != null ? `${(data.trend.demand_cv * 100).toFixed(1)}%` : "–"} />
                        <Row label="Bulan Puncak (avg tertinggi)" value={data.trend.peak_month ? MONTH_NAMES[data.trend.peak_month - 1] : "–"} />
                        <Row label="Bulan Terendah (avg terendah)" value={data.trend.low_month ? MONTH_NAMES[data.trend.low_month - 1] : "–"} />
                        <Row label="Jumlah Bulan Data" value={`${data.trend.total_months} bulan`} />
                      </div>
                      {data.trend.direction === "GROWING" && data.trend.yoy_growth_rate != null && (
                        <div className="bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-700 rounded-lg p-3 text-xs text-emerald-700 dark:text-emerald-400">
                          Forecast disesuaikan +{((data.trend.yoy_growth_rate * 0.5) * 100).toFixed(1)}% karena tren permintaan naik.
                        </div>
                      )}
                    </>
                  ) : (
                    <div className="flex items-center justify-center h-32 text-gray-400 dark:text-gray-500 text-sm">
                      Data historis tidak cukup untuk analisis tren (minimum 24 bulan).
                    </div>
                  )}
                </div>
              )}
            </div>
          </>
        )}
      </div>
    </div>
  );
}
