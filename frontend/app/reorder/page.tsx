"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { fetchReorderSuggestions, type ReorderSuggestion } from "@/lib/api";

// Key sessionStorage untuk hand-off data Reorder → Purchases.
// Halaman /purchases akan baca key ini saat mount dan auto-open modal Create PO.
const PENDING_PO_KEY = "pendingPOFromReorder";

interface PendingPO {
  supplier_id: string;
  supplier_name: string;
  items: { product_id: string; quantity_ordered: number; product_name: string }[];
}

const ABC_COLORS: Record<string, string> = {
  A: "bg-red-100 dark:bg-red-900/30 text-red-700 dark:text-red-300",
  B: "bg-yellow-100 dark:bg-yellow-900/30 text-yellow-700 dark:text-yellow-300",
  C: "bg-green-100 dark:bg-green-900/30 text-green-700 dark:text-green-300",
};

export default function ReorderPage() {
  const router = useRouter();
  const [suggestions, setSuggestions] = useState<ReorderSuggestion[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      setSuggestions(await fetchReorderSuggestions());
    } catch {
      setError("Gagal memuat saran pemesanan. Pastikan DSS sudah dijalankan.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const critical = suggestions.filter((s) => s.status === "CRITICAL");
  const warning  = suggestions.filter((s) => s.status === "WARNING");

  // Group suggestions per pemasok utama untuk fitur "1-click PO".
  // Produk tanpa primary_supplier di-skip karena tidak bisa dijadikan PO.
  const groupedBySupplier = suggestions.reduce<Record<string, {
    supplier_id: string;
    supplier_name: string;
    items: ReorderSuggestion[];
  }>>((acc, s) => {
    if (!s.primary_supplier) return acc;
    const key = s.primary_supplier.id;
    if (!acc[key]) {
      acc[key] = {
        supplier_id: s.primary_supplier.id,
        supplier_name: s.primary_supplier.name,
        items: [],
      };
    }
    acc[key].items.push(s);
    return acc;
  }, {});
  const supplierGroups = Object.values(groupedBySupplier)
    .sort((a, b) => b.items.length - a.items.length);

  const handleConvertToPO = (group: typeof supplierGroups[0]) => {
    const payload: PendingPO = {
      supplier_id: group.supplier_id,
      supplier_name: group.supplier_name,
      items: group.items.map((s) => ({
        product_id: s.product_id,
        quantity_ordered: s.suggested_order_qty,
        product_name: s.name,
      })),
    };
    sessionStorage.setItem(PENDING_PO_KEY, JSON.stringify(payload));
    router.push("/purchases");
  };

  return (
    <div className="min-h-full">
      {/* Header */}
      <div className="bg-white dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700 px-6 py-4 flex items-center justify-between sticky top-0 z-10">
        <div>
          <h1 className="text-lg font-bold text-gray-900 dark:text-gray-100">Saran Pemesanan</h1>
          <p className="text-xs text-gray-400 dark:text-gray-500 mt-0.5">Produk yang perlu segera dipesan ulang berdasarkan ROP</p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={load}
            disabled={loading}
            className="flex items-center gap-1.5 text-sm border border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-700 disabled:opacity-50 px-3 py-1.5 rounded-lg transition-colors"
          >
            <svg className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                d="M4 4v5h.582m15.356 2A8.001 8.001 0 004.582 9m0 0H9m11 11v-5h-.581m0 0a8.003 8.003 0 01-15.357-2m15.357 2H15" />
            </svg>
            Refresh
          </button>
          <Link
            href="/purchases"
            className="flex items-center gap-1.5 text-sm bg-blue-600 hover:bg-blue-700 text-white px-3 py-1.5 rounded-lg font-medium transition-colors"
          >
            <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
            </svg>
            Buat PO Baru
          </Link>
        </div>
      </div>

      <div className="px-6 py-6 space-y-6">
        {error && (
          <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-xl p-4 text-sm text-red-700 dark:text-red-400">
            {error}
          </div>
        )}

        {loading ? (
          <div className="flex items-center justify-center h-64">
            <div className="flex flex-col items-center gap-3">
              <svg className="w-8 h-8 text-blue-400 animate-spin" fill="none" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
              </svg>
              <p className="text-sm text-gray-400 dark:text-gray-500">Memuat saran pemesanan...</p>
            </div>
          </div>
        ) : suggestions.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-64 gap-3">
            <div className="w-16 h-16 rounded-full bg-green-100 dark:bg-green-900/30 flex items-center justify-center">
              <svg className="w-8 h-8 text-green-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
            </div>
            <p className="text-sm font-semibold text-gray-700 dark:text-gray-300">Semua stok aman</p>
            <p className="text-xs text-gray-400 dark:text-gray-500 text-center max-w-xs">
              Tidak ada produk yang perlu dipesan ulang saat ini. Semua stok berada di atas titik ROP.
            </p>
          </div>
        ) : (
          <>
            {/* Summary cards */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
              <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700 shadow-sm p-4 flex items-center gap-4">
                <div className="w-10 h-10 rounded-lg bg-red-100 dark:bg-red-900/30 flex items-center justify-center flex-shrink-0">
                  <svg className="w-5 h-5 text-red-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                      d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
                  </svg>
                </div>
                <div>
                  <p className="text-2xl font-bold text-gray-900 dark:text-gray-100">{critical.length}</p>
                  <p className="text-xs text-gray-500 dark:text-gray-400">Kritis (di bawah safety stock)</p>
                </div>
              </div>
              <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700 shadow-sm p-4 flex items-center gap-4">
                <div className="w-10 h-10 rounded-lg bg-yellow-100 dark:bg-yellow-900/30 flex items-center justify-center flex-shrink-0">
                  <svg className="w-5 h-5 text-yellow-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                      d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
                  </svg>
                </div>
                <div>
                  <p className="text-2xl font-bold text-gray-900 dark:text-gray-100">{warning.length}</p>
                  <p className="text-xs text-gray-500 dark:text-gray-400">Peringatan (di bawah ROP)</p>
                </div>
              </div>
              <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700 shadow-sm p-4 flex items-center gap-4">
                <div className="w-10 h-10 rounded-lg bg-blue-100 dark:bg-blue-900/30 flex items-center justify-center flex-shrink-0">
                  <svg className="w-5 h-5 text-blue-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                      d="M16 11V7a4 4 0 00-8 0v4M5 9h14l1 12H4L5 9z" />
                  </svg>
                </div>
                <div>
                  <p className="text-2xl font-bold text-gray-900 dark:text-gray-100">{suggestions.length}</p>
                  <p className="text-xs text-gray-500 dark:text-gray-400">Total perlu dipesan</p>
                </div>
              </div>
            </div>

            {/* Konversi cepat ke PO — group per pemasok */}
            {supplierGroups.length > 0 && (
              <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-100 dark:border-gray-700 p-4">
                <div className="flex items-center justify-between mb-3">
                  <div>
                    <h2 className="text-sm font-semibold text-gray-800 dark:text-gray-200">Konversi ke Purchase Order</h2>
                    <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
                      Buat PO langsung dari saran pemesanan, dikelompokkan per pemasok utama.
                    </p>
                  </div>
                </div>
                <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
                  {supplierGroups.map((g) => {
                    const totalQty = g.items.reduce((sum, s) => sum + s.suggested_order_qty, 0);
                    const nCritical = g.items.filter((s) => s.status === "CRITICAL").length;
                    return (
                      <div key={g.supplier_id}
                        className="border border-gray-200 dark:border-gray-700 rounded-lg p-3 flex flex-col">
                        <div className="flex-1">
                          <p className="text-sm font-semibold text-gray-800 dark:text-gray-200 truncate">
                            {g.supplier_name}
                          </p>
                          <p className="text-xs text-gray-500 dark:text-gray-400 mt-1">
                            {g.items.length} produk · {totalQty.toLocaleString("id-ID")} unit
                            {nCritical > 0 && (
                              <span className="ml-1.5 text-red-600 dark:text-red-400">
                                · {nCritical} kritis
                              </span>
                            )}
                          </p>
                        </div>
                        <button
                          onClick={() => handleConvertToPO(g)}
                          className="mt-3 flex items-center justify-center gap-1.5 text-xs bg-blue-600 hover:bg-blue-700 text-white px-3 py-1.5 rounded-lg font-medium transition-colors"
                        >
                          <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
                              d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2m-6 9l2 2 4-4" />
                          </svg>
                          Buat PO
                        </button>
                      </div>
                    );
                  })}
                </div>
                {suggestions.some((s) => !s.primary_supplier) && (
                  <p className="text-xs text-amber-600 dark:text-amber-400 mt-3">
                    Catatan: {suggestions.filter((s) => !s.primary_supplier).length} produk belum punya pemasok utama, tidak dapat dikonversi otomatis.
                  </p>
                )}
              </div>
            )}

            {/* Table */}
            <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-100 dark:border-gray-700 overflow-hidden">
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="bg-gray-50 dark:bg-gray-700 border-b border-gray-100 dark:border-gray-700">
                      <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Status</th>
                      <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">SKU / Produk</th>
                      <th className="px-4 py-3 text-center text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">ABC</th>
                      <th className="px-4 py-3 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Stok Saat Ini</th>
                      <th className="px-4 py-3 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Safety Stock</th>
                      <th className="px-4 py-3 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">ROP</th>
                      <th className="px-4 py-3 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Qty Pesan (EOQ)</th>
                      <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Pemasok Utama</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-gray-50 dark:divide-gray-700">
                    {suggestions.map((s) => (
                      <tr key={s.product_id} className="hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors">
                        <td className="px-4 py-3">
                          {s.status === "CRITICAL" ? (
                            <span className="inline-flex items-center gap-1 text-xs font-semibold bg-red-100 dark:bg-red-900/30 text-red-700 dark:text-red-300 px-2 py-0.5 rounded-full">
                              <span className="w-1.5 h-1.5 bg-red-500 rounded-full animate-pulse inline-block" />
                              Kritis
                            </span>
                          ) : (
                            <span className="inline-flex items-center gap-1 text-xs font-semibold bg-yellow-100 dark:bg-yellow-900/30 text-yellow-700 dark:text-yellow-300 px-2 py-0.5 rounded-full">
                              <span className="w-1.5 h-1.5 bg-yellow-500 rounded-full inline-block" />
                              Peringatan
                            </span>
                          )}
                        </td>
                        <td className="px-4 py-3">
                          <p className="font-medium text-gray-800 dark:text-gray-200">{s.name}</p>
                          <p className="text-xs text-gray-400 dark:text-gray-500 font-mono">{s.sku}</p>
                        </td>
                        <td className="px-4 py-3 text-center">
                          {s.abc_category ? (
                            <span className={`inline-block text-xs font-bold px-2 py-0.5 rounded ${ABC_COLORS[s.abc_category] ?? ""}`}>
                              {s.abc_category}
                            </span>
                          ) : (
                            <span className="text-gray-300 dark:text-gray-600">—</span>
                          )}
                        </td>
                        <td className="px-4 py-3 text-right">
                          <span className={`font-semibold ${s.status === "CRITICAL" ? "text-red-600 dark:text-red-400" : "text-yellow-600 dark:text-yellow-400"}`}>
                            {s.current_stock}
                          </span>
                        </td>
                        <td className="px-4 py-3 text-right text-gray-600 dark:text-gray-400">
                          {s.safety_stock}
                        </td>
                        <td className="px-4 py-3 text-right text-gray-600 dark:text-gray-400">
                          {s.rop}
                        </td>
                        <td className="px-4 py-3 text-right">
                          <span className="font-semibold text-blue-600 dark:text-blue-400">{s.suggested_order_qty}</span>
                        </td>
                        <td className="px-4 py-3">
                          {s.primary_supplier ? (
                            <div>
                              <p className="text-sm text-gray-700 dark:text-gray-300 font-medium">{s.primary_supplier.name}</p>
                              <p className="text-xs text-gray-400 dark:text-gray-500">Lead time: {s.primary_supplier.lead_time_avg} hari</p>
                            </div>
                          ) : (
                            <span className="text-xs text-gray-400 dark:text-gray-500 italic">Belum ada pemasok</span>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>

            <p className="text-xs text-gray-400 dark:text-gray-500 text-center">
              Data berdasarkan kalkulasi DSS terakhir. Klik &ldquo;Buat PO Baru&rdquo; untuk membuat purchase order.
            </p>
          </>
        )}
      </div>
    </div>
  );
}
