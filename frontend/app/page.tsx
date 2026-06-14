"use client";

import { useCallback, useEffect, useState } from "react";
import KPICards from "./components/KPICards";
import ABCChart from "./components/ABCChart";
import AlertsTable from "./components/AlertsTable";
import RecommendationsTable from "./components/RecommendationsTable";
import ForecastModal from "./components/ForecastModal";
import DSSDetailModal from "./components/DSSDetailModal";
import DashboardForecastChart from "./components/DashboardForecastChart";
import TopCustomersWidget from "./components/TopCustomersWidget";
import ActivityWidget from "./components/ActivityWidget";
import ErrorBoundary from "./components/ErrorBoundary";
import {
  fetchSummary,
  fetchABC,
  fetchAlerts,
  fetchRecommendations,
  runDSS,
  type Summary,
  type ABCDistribution,
  type AlertItem,
  type Recommendation,
} from "@/lib/api";

export default function Dashboard() {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [abcData, setAbcData] = useState<ABCDistribution[]>([]);
  const [alerts, setAlerts] = useState<AlertItem[]>([]);
  const [recommendations, setRecommendations] = useState<Recommendation[]>([]);
  const [loading, setLoading] = useState(true);
  const [dssRunning, setDssRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [selectedProductId, setSelectedProductId] = useState<string | null>(null);
  const [detailProductId, setDetailProductId] = useState<string | null>(null);
  const [lastRefreshed, setLastRefreshed] = useState<Date | null>(null);

  const loadData = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const [s, abc, al, rec] = await Promise.all([
        fetchSummary(),
        fetchABC(),
        fetchAlerts(),
        fetchRecommendations(),
      ]);
      setSummary(s);
      setAbcData(abc);
      setAlerts(al);
      setRecommendations(rec);
      setLastRefreshed(new Date());
    } catch (err) {
      console.error("[Dashboard] load failed:", err);
      setError("Gagal memuat data dashboard. Pastikan backend FastAPI sedang berjalan.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  const selectedProduct = recommendations.find((r) => r.product_id === selectedProductId);

  return (
    <div className="min-h-full">
      {/* Page header */}
      <div className="bg-white dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700 px-6 py-4 flex items-center justify-between sticky top-0 z-10">
        <div>
          <h1 className="text-lg font-bold text-gray-900 dark:text-gray-100">Dashboard</h1>
          {lastRefreshed && (
            <p className="text-xs text-gray-400 dark:text-gray-500 mt-0.5">
              Diperbarui {lastRefreshed.toLocaleTimeString("id-ID")}
            </p>
          )}
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={loadData}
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
            onClick={async () => {
              setDssRunning(true);
              setError(null);
              try {
                await runDSS();
                await loadData();
              } catch (err) {
                console.error("[Dashboard] runDSS gagal:", err);
                const msg = err instanceof Error ? err.message : "Penyebab tidak diketahui";
                setError(`DSS gagal dijalankan: ${msg}. Pastikan backend FastAPI berjalan dan tunggu hingga proses selesai (dapat memakan waktu hingga 1 menit untuk 317 produk).`);
              } finally {
                setDssRunning(false);
              }
            }}
            disabled={dssRunning || loading}
            className="flex items-center gap-1.5 text-sm bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white px-3 py-1.5 rounded-lg transition-colors font-medium"
          >
            <svg className={`w-3.5 h-3.5 ${dssRunning ? "animate-spin" : ""}`} fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                d="M9.663 17h4.673M12 3v1m6.364 1.636l-.707.707M21 12h-1M4 12H3m3.343-5.657l-.707-.707m2.828 9.9a5 5 0 117.072 0l-.548.547A3.374 3.374 0 0014 18.469V19a2 2 0 11-4 0v-.531c0-.895-.356-1.754-.988-2.386l-.548-.547z" />
            </svg>
            {dssRunning ? "Menghitung..." : "Jalankan DSS"}
          </button>
        </div>
      </div>

      <div className="px-6 py-6 space-y-6">
        {error && (
          <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-xl p-4 flex items-start gap-3">
            <svg className="w-5 h-5 text-red-500 mt-0.5 shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
            <p className="text-sm text-red-700 dark:text-red-400">{error}</p>
          </div>
        )}

        {/* Critical stock banner — shown whenever there are CRITICAL alerts */}
        {!loading && alerts.filter((a) => a.status === "CRITICAL").length > 0 && (
          <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-xl p-4">
            <div className="flex items-start gap-3">
              <svg className="w-5 h-5 text-red-500 shrink-0 mt-0.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                  d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
              </svg>
              <div className="flex-1 min-w-0">
                <p className="text-sm font-semibold text-red-700 dark:text-red-400">
                  {alerts.filter((a) => a.status === "CRITICAL").length} produk dalam kondisi stok kritis
                </p>
                <div className="mt-2 flex flex-wrap gap-2">
                  {alerts
                    .filter((a) => a.status === "CRITICAL")
                    .map((a) => (
                      <span key={a.sku}
                        className="inline-flex items-center gap-1.5 bg-red-100 dark:bg-red-900/40 text-red-700 dark:text-red-300 text-xs font-semibold px-2.5 py-1 rounded-full">
                        <span className="w-1.5 h-1.5 rounded-full bg-red-500 animate-pulse inline-block" />
                        {a.sku} — stok {a.current_stock} / ROP {a.rop}
                      </span>
                    ))}
                </div>
              </div>
            </div>
          </div>
        )}

        {loading && !summary ? (
          <div className="flex items-center justify-center h-64">
            <div className="flex flex-col items-center gap-3">
              <svg className="w-8 h-8 text-blue-400 animate-spin" fill="none" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
              </svg>
              <p className="text-sm text-gray-400 dark:text-gray-500">Memuat data dashboard...</p>
            </div>
          </div>
        ) : (
          <>
            {summary && <KPICards summary={summary} />}
            <ErrorBoundary scope="ActivityWidget">
              <ActivityWidget />
            </ErrorBoundary>
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              <ErrorBoundary scope="ABCChart">
                <ABCChart data={abcData} />
              </ErrorBoundary>
              <ErrorBoundary scope="AlertsTable">
                <AlertsTable alerts={alerts} />
              </ErrorBoundary>
            </div>
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              {recommendations.length > 0 && (
                <div className="lg:col-span-2">
                  <ErrorBoundary scope="DashboardForecastChart">
                    <DashboardForecastChart recommendations={recommendations} />
                  </ErrorBoundary>
                </div>
              )}
              <div className={recommendations.length > 0 ? "" : "lg:col-span-3"}>
                <ErrorBoundary scope="TopCustomersWidget">
                  <TopCustomersWidget />
                </ErrorBoundary>
              </div>
            </div>
            <ErrorBoundary scope="RecommendationsTable">
              <RecommendationsTable
                data={recommendations}
                onSelectProduct={setSelectedProductId}
                onSelectDetail={setDetailProductId}
              />
            </ErrorBoundary>
          </>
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
          productName={recommendations.find(r => r.product_id === detailProductId)?.name ?? ""}
          onClose={() => setDetailProductId(null)}
        />
      )}
    </div>
  );
}
