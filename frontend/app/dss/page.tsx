"use client";

import { useCallback, useEffect, useState } from "react";
import RecommendationsTable from "@/app/components/RecommendationsTable";
import ForecastModal from "@/app/components/ForecastModal";
import DSSDetailModal from "@/app/components/DSSDetailModal";
import {
  fetchRecommendations,
  fetchDSSParameters,
  updateDSSParameters,
  runDSS,
  type Recommendation,
  type DSSParameters,
} from "@/lib/api";

const Z_PRESETS = [
  { label: "90% (Z = 1.28)", value: 1.28 },
  { label: "95% (Z = 1.65) — default", value: 1.65 },
  { label: "98% (Z = 2.05)", value: 2.05 },
  { label: "99% (Z = 2.33)", value: 2.33 },
];

export default function DSSPage() {
  const [recommendations, setRecommendations] = useState<Recommendation[]>([]);
  const [loading, setLoading] = useState(true);
  const [dssRunning, setDssRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [lastRun, setLastRun] = useState<Date | null>(null);
  const [selectedProductId, setSelectedProductId] = useState<string | null>(null);
  const [detailProductId, setDetailProductId] = useState<string | null>(null);

  const [filterStatus, setFilterStatus] = useState("all");
  const [filterABC, setFilterABC] = useState("all");
  const [search, setSearch] = useState("");

  // Buffer settings modal
  const [showSettings, setShowSettings] = useState(false);
  const [params, setParams] = useState<DSSParameters>({
    lead_time_buffer_days: 0,
    safety_stock_multiplier: 1.0,
    service_level_z: 1.65,
    abc_a_multiplier: 1.5,
    abc_b_multiplier: 1.2,
    abc_c_multiplier: 1.0,
  });
  const [paramsDraft, setParamsDraft] = useState<DSSParameters>(params);
  const [paramsLoaded, setParamsLoaded] = useState(false);  // true setelah berhasil fetch dari backend
  const [savingParams, setSavingParams] = useState(false);
  const [paramsSaved, setParamsSaved] = useState(false);

  const load = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await fetchRecommendations();
      setRecommendations(data);
      if (data.length > 0) {
        setLastRun(new Date(data[0].calculated_at));
      }
    } catch {
      setError("Gagal memuat hasil DSS. Pastikan backend berjalan.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  useEffect(() => {
    fetchDSSParameters().then((p) => {
      setParams(p);
      setParamsDraft(p);
      setParamsLoaded(true);
    }).catch((e) => {
      console.error("[DSS] Gagal load parameter:", e);
      setError("Gagal memuat parameter DSS. Form pengaturan dinonaktifkan untuk mencegah menimpa nilai yang sebenarnya — coba reload halaman.");
    });
  }, []);

  const handleRunDSS = async () => {
    setDssRunning(true);
    setError(null);
    try {
      await runDSS();
      await load();
    } catch (err) {
      console.error("[DSS] runDSS gagal:", err);
      const msg = err instanceof Error ? err.message : "Penyebab tidak diketahui";
      setError(`DSS gagal dijalankan: ${msg}. Proses ini dapat memakan waktu hingga 1 menit untuk seluruh katalog produk.`);
    } finally {
      setDssRunning(false);
    }
  };

  const handleSaveParams = async (andRun = false) => {
    setSavingParams(true);
    setParamsSaved(false);
    try {
      const saved = await updateDSSParameters(paramsDraft);
      setParams(saved);
      setParamsDraft(saved);
      setParamsSaved(true);
      if (andRun) {
        setShowSettings(false);
        await handleRunDSS();
      } else {
        setTimeout(() => setParamsSaved(false), 3000);
      }
    } catch (err) {
      console.error("[DSS] Save parameter gagal:", err);
      const msg = err instanceof Error ? err.message : "Penyebab tidak diketahui";
      setError(`Gagal menyimpan parameter buffer: ${msg}`);
    } finally {
      setSavingParams(false);
    }
  };

  const numField = (
    key: keyof Omit<DSSParameters, "updated_at">,
    label: string,
    hint: string,
    min = 0,
    step = 0.1,
  ) => (
    <div>
      <label className="block text-xs font-medium text-gray-700 dark:text-gray-300 mb-1">{label}</label>
      <input
        type="number"
        min={min}
        step={step}
        value={paramsDraft[key] as number}
        onChange={(e) => setParamsDraft((d) => ({ ...d, [key]: parseFloat(e.target.value) || 0 }))}
        className="w-full text-sm border border-gray-200 dark:border-gray-600 rounded-lg px-3 py-1.5 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-blue-500"
      />
      <p className="text-xs text-gray-400 dark:text-gray-500 mt-1">{hint}</p>
    </div>
  );

  const filtered = recommendations.filter((r) => {
    const matchSearch = !search ||
      r.name.toLowerCase().includes(search.toLowerCase()) ||
      r.sku.toLowerCase().includes(search.toLowerCase());
    const matchStatus = filterStatus === "all" || r.status === filterStatus;
    const matchABC = filterABC === "all" || r.abc_category === filterABC;
    return matchSearch && matchStatus && matchABC;
  });

  const critical = recommendations.filter((r) => r.status === "CRITICAL").length;
  const warning  = recommendations.filter((r) => r.status === "WARNING").length;
  const ok       = recommendations.filter((r) => r.status === "OK").length;

  const selectedProduct = recommendations.find((r) => r.product_id === selectedProductId);

  return (
    <div className="min-h-full">
      {/* Header */}
      <div className="bg-white dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700 px-6 py-4 flex items-center justify-between sticky top-0 z-10">
        <div>
          <h1 className="text-lg font-bold text-gray-900 dark:text-gray-100">Decision Support System</h1>
          {lastRun && (
            <p className="text-xs text-gray-400 dark:text-gray-500 mt-0.5">
              Terakhir dihitung: {lastRun.toLocaleString("id-ID")}
            </p>
          )}
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={load}
            disabled={loading || dssRunning}
            className="flex items-center gap-1.5 text-sm border border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-700 disabled:opacity-50 px-3 py-1.5 rounded-lg transition-colors"
          >
            <svg className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
            </svg>
            Refresh
          </button>
          <button
            onClick={() => { setParamsDraft(params); setShowSettings(true); setParamsSaved(false); }}
            className="flex items-center gap-1.5 text-sm border border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-700 px-3 py-1.5 rounded-lg transition-colors"
          >
            <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                d="M10.325 4.317c.426-1.756 2.924-1.756 3.35 0a1.724 1.724 0 002.573 1.066c1.543-.94 3.31.826 2.37 2.37a1.724 1.724 0 001.065 2.572c1.756.426 1.756 2.924 0 3.35a1.724 1.724 0 00-1.066 2.573c.94 1.543-.826 3.31-2.37 2.37a1.724 1.724 0 00-2.572 1.065c-.426 1.756-2.924 1.756-3.35 0a1.724 1.724 0 00-2.573-1.066c-1.543.94-3.31-.826-2.37-2.37a1.724 1.724 0 00-1.065-2.572c-1.756-.426-1.756-2.924 0-3.35a1.724 1.724 0 001.066-2.573c-.94-1.543.826-3.31 2.37-2.37.996.608 2.296.07 2.572-1.065z" />
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M15 12a3 3 0 11-6 0 3 3 0 016 0z" />
            </svg>
            Parameter Buffer
            {params.lead_time_buffer_days > 0 || params.safety_stock_multiplier !== 1 ? (
              <span className="w-2 h-2 rounded-full bg-amber-400" />
            ) : null}
          </button>
          <button
            onClick={handleRunDSS}
            disabled={dssRunning || loading}
            className="flex items-center gap-1.5 text-sm bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white px-4 py-1.5 rounded-lg transition-colors font-medium"
          >
            <svg className={`w-3.5 h-3.5 ${dssRunning ? "animate-spin" : ""}`} fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
            </svg>
            {dssRunning ? "Menghitung..." : "Jalankan DSS"}
          </button>
        </div>
      </div>

      <div className="px-6 py-6 space-y-5">
        {error && (
          <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-xl p-4 text-sm text-red-700 dark:text-red-400">{error}</div>
        )}

        {/* Status summary cards */}
        {recommendations.length > 0 && (
          <div className="grid grid-cols-3 gap-4">
            <div
              onClick={() => setFilterStatus(filterStatus === "CRITICAL" ? "all" : "CRITICAL")}
              className={`rounded-xl border px-4 py-3 cursor-pointer transition-all ${
                filterStatus === "CRITICAL"
                  ? "border-red-400 bg-red-50 dark:bg-red-900/20"
                  : "border-gray-100 dark:border-gray-700 bg-white dark:bg-gray-800 hover:border-red-200"
              }`}
            >
              <p className="text-xs text-gray-400 dark:text-gray-500">Kritis</p>
              <p className="text-2xl font-bold text-red-600 dark:text-red-400 tabular-nums mt-0.5">{critical}</p>
              <p className="text-xs text-gray-400 dark:text-gray-500 mt-0.5">produk stok di bawah ROP</p>
            </div>
            <div
              onClick={() => setFilterStatus(filterStatus === "WARNING" ? "all" : "WARNING")}
              className={`rounded-xl border px-4 py-3 cursor-pointer transition-all ${
                filterStatus === "WARNING"
                  ? "border-amber-400 bg-amber-50 dark:bg-amber-900/20"
                  : "border-gray-100 dark:border-gray-700 bg-white dark:bg-gray-800 hover:border-amber-200"
              }`}
            >
              <p className="text-xs text-gray-400 dark:text-gray-500">Peringatan</p>
              <p className="text-2xl font-bold text-amber-600 dark:text-amber-400 tabular-nums mt-0.5">{warning}</p>
              <p className="text-xs text-gray-400 dark:text-gray-500 mt-0.5">produk mendekati ROP</p>
            </div>
            <div
              onClick={() => setFilterStatus(filterStatus === "OK" ? "all" : "OK")}
              className={`rounded-xl border px-4 py-3 cursor-pointer transition-all ${
                filterStatus === "OK"
                  ? "border-emerald-400 bg-emerald-50 dark:bg-emerald-900/20"
                  : "border-gray-100 dark:border-gray-700 bg-white dark:bg-gray-800 hover:border-emerald-200"
              }`}
            >
              <p className="text-xs text-gray-400 dark:text-gray-500">Aman</p>
              <p className="text-2xl font-bold text-emerald-600 dark:text-emerald-400 tabular-nums mt-0.5">{ok}</p>
              <p className="text-xs text-gray-400 dark:text-gray-500 mt-0.5">produk stok cukup</p>
            </div>
          </div>
        )}

        {/* Filter bar */}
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
              className="pl-9 pr-4 py-1.5 text-sm border border-gray-200 dark:border-gray-600 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 w-56 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-400 dark:placeholder-gray-500"
            />
          </div>

          <div className="flex items-center gap-1.5">
            {["all", "A", "B", "C"].map((cat) => (
              <button
                key={cat}
                onClick={() => setFilterABC(cat)}
                className={`px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors ${
                  filterABC === cat
                    ? "bg-blue-600 text-white"
                    : "bg-white dark:bg-gray-700 border border-gray-200 dark:border-gray-600 text-gray-500 dark:text-gray-400 hover:bg-gray-50 dark:hover:bg-gray-600"
                }`}
              >
                {cat === "all" ? "Semua ABC" : `Kelas ${cat}`}
              </button>
            ))}
          </div>

          <span className="text-xs text-gray-400 dark:text-gray-500 ml-auto">{filtered.length} produk</span>
        </div>

        {/* Table */}
        {loading && recommendations.length === 0 ? (
          <div className="flex items-center justify-center h-48">
            <div className="flex flex-col items-center gap-3">
              <svg className="w-8 h-8 text-blue-400 animate-spin" fill="none" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
              </svg>
              <p className="text-sm text-gray-400 dark:text-gray-500">Memuat hasil DSS...</p>
            </div>
          </div>
        ) : (
          <RecommendationsTable
            data={filtered}
            onSelectProduct={setSelectedProductId}
            onSelectDetail={setDetailProductId}
          />
        )}
      </div>

      {selectedProductId && selectedProduct && (
        <ForecastModal
          productId={selectedProductId}
          productName={selectedProduct.name}
          onClose={() => setSelectedProductId(null)}
        />
      )}
      {detailProductId && (
        <DSSDetailModal
          productId={detailProductId}
          productName={recommendations.find((r) => r.product_id === detailProductId)?.name ?? ""}
          onClose={() => setDetailProductId(null)}
        />
      )}

      {/* Buffer settings modal */}
      {showSettings && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 backdrop-blur-sm p-4">
          <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-2xl w-full max-w-xl max-h-[90vh] overflow-y-auto">
            {/* Modal header */}
            <div className="px-6 pt-5 pb-4 border-b border-gray-100 dark:border-gray-700 flex items-start justify-between">
              <div>
                <h2 className="text-base font-bold text-gray-900 dark:text-gray-100">Parameter Buffer Safety Stock</h2>
                <p className="text-xs text-gray-400 dark:text-gray-500 mt-0.5">
                  Perubahan hanya berlaku setelah menjalankan DSS ulang.
                </p>
              </div>
              <button onClick={() => setShowSettings(false)} className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-200 mt-0.5">
                <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
                </svg>
              </button>
            </div>

            <div className="px-6 py-5 space-y-6">
              {/* Lead time buffer */}
              <div className="space-y-3">
                <h3 className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide">Lead Time</h3>
                {numField(
                  "lead_time_buffer_days",
                  "Buffer Lead Time (hari)",
                  "Tambahan hari ke rata-rata & maksimum lead time. Contoh: 14 = asumsi pengiriman 2 minggu lebih lambat dari biasanya.",
                  0, 1,
                )}
              </div>

              {/* Service level */}
              <div className="space-y-3">
                <h3 className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide">Tingkat Layanan (Service Level)</h3>
                <div>
                  <label className="block text-xs font-medium text-gray-700 dark:text-gray-300 mb-1">Z-Score</label>
                  <select
                    value={paramsDraft.service_level_z}
                    onChange={(e) => setParamsDraft((d) => ({ ...d, service_level_z: parseFloat(e.target.value) }))}
                    className="w-full text-sm border border-gray-200 dark:border-gray-600 rounded-lg px-3 py-1.5 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 focus:outline-none focus:ring-2 focus:ring-blue-500"
                  >
                    {Z_PRESETS.map((p) => (
                      <option key={p.value} value={p.value}>{p.label}</option>
                    ))}
                  </select>
                  <p className="text-xs text-gray-400 dark:text-gray-500 mt-1">
                    Probabilitas stok tidak habis sebelum pesanan tiba. Naikkan saat kondisi pasokan tidak pasti.
                  </p>
                </div>
              </div>

              {/* Global SS multiplier */}
              <div className="space-y-3">
                <h3 className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide">Pengali Global</h3>
                {numField(
                  "safety_stock_multiplier",
                  "Pengali Safety Stock",
                  "Dikalikan ke semua hasil SS setelah formula. Contoh: 1.3 = tambah 30% buffer untuk semua produk.",
                  0.1, 0.05,
                )}
              </div>

              {/* ABC multipliers */}
              <div className="space-y-3">
                <h3 className="text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide">Pengali per Kelas ABC</h3>
                <p className="text-xs text-gray-400 dark:text-gray-500 -mt-1">
                  Diterapkan sebelum pengali global. Produk kelas A (kontributor revenue terbesar) sebaiknya diberi buffer lebih tinggi.
                </p>
                <div className="grid grid-cols-3 gap-3">
                  {numField("abc_a_multiplier", "Kelas A", "", 0.1, 0.05)}
                  {numField("abc_b_multiplier", "Kelas B", "", 0.1, 0.05)}
                  {numField("abc_c_multiplier", "Kelas C", "", 0.1, 0.05)}
                </div>
              </div>

              {/* Active buffer indicator */}
              {(paramsDraft.lead_time_buffer_days > 0 || paramsDraft.safety_stock_multiplier !== 1 || paramsDraft.service_level_z !== 1.65) && (
                <div className="bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-700 rounded-xl px-4 py-3 text-xs text-amber-700 dark:text-amber-400">
                  Buffer aktif — hasil DSS akan berbeda dari perhitungan standar.
                </div>
              )}

              {paramsSaved && (
                <div className="bg-emerald-50 dark:bg-emerald-900/20 border border-emerald-200 dark:border-emerald-700 rounded-xl px-4 py-3 text-xs text-emerald-700 dark:text-emerald-400">
                  Parameter disimpan. Jalankan DSS untuk menerapkan perubahan.
                </div>
              )}
            </div>

            {/* Modal footer */}
            <div className="px-6 pb-5 flex items-center justify-end gap-2 border-t border-gray-100 dark:border-gray-700 pt-4">
              <button
                onClick={() => setShowSettings(false)}
                className="text-sm px-4 py-1.5 rounded-lg border border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
              >
                Batal
              </button>
              <button
                onClick={() => handleSaveParams(false)}
                disabled={savingParams || !paramsLoaded}
                title={!paramsLoaded ? "Parameter belum berhasil dimuat dari server" : ""}
                className="text-sm px-4 py-1.5 rounded-lg border border-blue-200 dark:border-blue-700 text-blue-600 dark:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-900/20 disabled:opacity-50 transition-colors"
              >
                {savingParams ? "Menyimpan..." : "Simpan"}
              </button>
              <button
                onClick={() => handleSaveParams(true)}
                disabled={savingParams || dssRunning || !paramsLoaded}
                title={!paramsLoaded ? "Parameter belum berhasil dimuat dari server" : ""}
                className="text-sm px-4 py-1.5 rounded-lg bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white font-medium transition-colors"
              >
                Simpan & Jalankan DSS
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
