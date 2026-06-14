"use client";

import { useCallback, useEffect, useState } from "react";
import { fetchDSSParameters, updateDSSParameters, runDSS, type DSSParameters } from "@/lib/api";

interface Field {
  key: keyof Omit<DSSParameters, "updated_at">;
  label: string;
  description: string;
  min: number;
  max: number;
  step: number;
  unit?: string;
}

const FIELDS: Field[] = [
  {
    key: "service_level_z",
    label: "Service Level Z-Score",
    description: "Z-score for statistical safety stock. 1.28 = 90%, 1.65 = 95%, 2.05 = 98%, 2.33 = 99%",
    min: 0.5, max: 3.5, step: 0.01,
  },
  {
    key: "safety_stock_multiplier",
    label: "Safety Stock Multiplier",
    description: "Global multiplier applied to all calculated safety stock values. 1.0 = no change, 1.5 = 50% extra buffer.",
    min: 0.1, max: 5.0, step: 0.01,
  },
  {
    key: "lead_time_buffer_days",
    label: "Lead Time Buffer",
    description: "Extra days added to both avg and max lead time before ROP calculation. Useful for unreliable suppliers.",
    min: 0, max: 30, step: 1,
    unit: "hari",
  },
  {
    key: "abc_a_multiplier",
    label: "Safety Stock Multiplier — Kelas A",
    description: "Per-class safety stock multiplier for Class A products (high-value). Applied before the global multiplier.",
    min: 0.5, max: 5.0, step: 0.1,
  },
  {
    key: "abc_b_multiplier",
    label: "Safety Stock Multiplier — Kelas B",
    description: "Per-class safety stock multiplier for Class B products (medium-value).",
    min: 0.5, max: 5.0, step: 0.1,
  },
  {
    key: "abc_c_multiplier",
    label: "Safety Stock Multiplier — Kelas C",
    description: "Per-class safety stock multiplier for Class C products (low-value).",
    min: 0.5, max: 5.0, step: 0.1,
  },
];

export default function SettingsPage() {
  const [params, setParams] = useState<Omit<DSSParameters, "updated_at"> | null>(null);
  const [form, setForm] = useState<Omit<DSSParameters, "updated_at"> | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [runAfterSave, setRunAfterSave] = useState(true);
  const [status, setStatus] = useState<{ type: "success" | "error"; message: string } | null>(null);
  const [updatedAt, setUpdatedAt] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setLoading(true);
      const p = await fetchDSSParameters();
      const { updated_at, ...rest } = p;
      setParams(rest);
      setForm(rest);
      setUpdatedAt(updated_at ?? null);
    } catch {
      setStatus({ type: "error", message: "Gagal memuat parameter DSS." });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const isDirty = form && params && JSON.stringify(form) !== JSON.stringify(params);

  const handleSave = async () => {
    if (!form) return;
    try {
      setSaving(true);
      setStatus(null);
      const updated = await updateDSSParameters(form);
      const { updated_at, ...rest } = updated;
      setParams(rest);
      setUpdatedAt(updated_at ?? null);
      if (runAfterSave) {
        await runDSS();
        setStatus({ type: "success", message: "Parameter disimpan dan DSS berhasil dijalankan ulang." });
      } else {
        setStatus({ type: "success", message: "Parameter berhasil disimpan." });
      }
    } catch (err) {
      setStatus({ type: "error", message: (err as Error).message });
    } finally {
      setSaving(false);
    }
  };

  const handleReset = () => {
    if (params) setForm({ ...params });
    setStatus(null);
  };

  return (
    <div className="min-h-full">
      {/* Header */}
      <div className="bg-white dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700 px-6 py-4 sticky top-0 z-10">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-lg font-bold text-gray-900 dark:text-gray-100">Pengaturan DSS</h1>
            {updatedAt && (
              <p className="text-xs text-gray-400 dark:text-gray-500 mt-0.5">
                Terakhir diubah:{" "}
                {new Date(updatedAt).toLocaleString("id-ID", {
                  day: "2-digit", month: "short", year: "numeric",
                  hour: "2-digit", minute: "2-digit",
                })}
              </p>
            )}
          </div>
          <div className="flex items-center gap-2">
            {isDirty && (
              <button
                onClick={handleReset}
                className="px-3 py-1.5 text-sm border border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-300 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
              >
                Reset
              </button>
            )}
            <button
              onClick={handleSave}
              disabled={saving || !isDirty}
              className="flex items-center gap-1.5 px-4 py-1.5 text-sm bg-blue-600 hover:bg-blue-700 disabled:bg-blue-300 dark:disabled:bg-blue-900 text-white rounded-lg font-medium transition-colors"
            >
              {saving ? (
                <>
                  <svg className="w-3.5 h-3.5 animate-spin" fill="none" viewBox="0 0 24 24">
                    <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                    <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
                  </svg>
                  Menyimpan...
                </>
              ) : "Simpan"}
            </button>
          </div>
        </div>
      </div>

      <div className="px-6 py-6 max-w-2xl space-y-6">
        {status && (
          <div className={`rounded-xl border p-4 text-sm flex items-start gap-3 ${
            status.type === "success"
              ? "bg-green-50 dark:bg-green-900/20 border-green-200 dark:border-green-800 text-green-700 dark:text-green-400"
              : "bg-red-50 dark:bg-red-900/20 border-red-200 dark:border-red-800 text-red-700 dark:text-red-400"
          }`}>
            <svg className="w-4 h-4 mt-0.5 flex-shrink-0" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              {status.type === "success"
                ? <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
                : <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 8v4m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />}
            </svg>
            {status.message}
          </div>
        )}

        {loading ? (
          <div className="flex items-center justify-center h-40">
            <svg className="w-6 h-6 text-blue-400 animate-spin" fill="none" viewBox="0 0 24 24">
              <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
              <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4z" />
            </svg>
          </div>
        ) : form ? (
          <>
            {/* Parameter cards */}
            <div className="space-y-4">
              {FIELDS.map((field) => {
                const value = form[field.key] as number;
                const original = params?.[field.key] as number | undefined;
                const changed = original !== undefined && value !== original;
                return (
                  <div
                    key={field.key}
                    className={`bg-white dark:bg-gray-800 rounded-xl border shadow-sm p-5 transition-colors ${
                      changed
                        ? "border-blue-200 dark:border-blue-700"
                        : "border-gray-100 dark:border-gray-700"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-4 mb-3">
                      <div className="min-w-0">
                        <div className="flex items-center gap-2">
                          <label className="text-sm font-semibold text-gray-800 dark:text-gray-200">
                            {field.label}
                          </label>
                          {changed && (
                            <span className="text-[10px] font-bold bg-blue-100 dark:bg-blue-900/30 text-blue-600 dark:text-blue-400 px-1.5 py-0.5 rounded">
                              Diubah
                            </span>
                          )}
                        </div>
                        <p className="text-xs text-gray-400 dark:text-gray-500 mt-1 leading-relaxed">
                          {field.description}
                        </p>
                      </div>
                      <div className="flex-shrink-0 text-right">
                        <span className="text-xl font-bold tabular-nums text-gray-900 dark:text-gray-100">
                          {value.toFixed(field.step < 1 ? 2 : 0)}
                        </span>
                        {field.unit && (
                          <span className="text-xs text-gray-400 dark:text-gray-500 ml-1">{field.unit}</span>
                        )}
                        {changed && original !== undefined && (
                          <p className="text-[10px] text-gray-400 dark:text-gray-500 mt-0.5">
                            sebelumnya: {original.toFixed(field.step < 1 ? 2 : 0)}
                          </p>
                        )}
                      </div>
                    </div>
                    <input
                      type="range"
                      min={field.min}
                      max={field.max}
                      step={field.step}
                      value={value}
                      onChange={(e) =>
                        setForm((f) => f ? { ...f, [field.key]: parseFloat(e.target.value) } : f)
                      }
                      className="w-full accent-blue-600"
                    />
                    <div className="flex justify-between text-[10px] text-gray-300 dark:text-gray-600 mt-0.5">
                      <span>{field.min}{field.unit ? ` ${field.unit}` : ""}</span>
                      <span>{field.max}{field.unit ? ` ${field.unit}` : ""}</span>
                    </div>
                  </div>
                );
              })}
            </div>

            {/* Run DSS after save */}
            <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700 shadow-sm p-5">
              <label className="flex items-start gap-3 cursor-pointer">
                <input
                  type="checkbox"
                  checked={runAfterSave}
                  onChange={(e) => setRunAfterSave(e.target.checked)}
                  className="mt-0.5 rounded border-gray-300 text-blue-600 focus:ring-blue-500"
                />
                <div>
                  <p className="text-sm font-semibold text-gray-800 dark:text-gray-200">
                    Jalankan ulang DSS setelah menyimpan
                  </p>
                  <p className="text-xs text-gray-400 dark:text-gray-500 mt-0.5">
                    Secara otomatis menghitung ulang semua rekomendasi stok dengan parameter baru.
                    Disarankan untuk diaktifkan.
                  </p>
                </div>
              </label>
            </div>

            <p className="text-xs text-gray-400 dark:text-gray-500 text-center">
              Perubahan parameter hanya berlaku setelah DSS dijalankan ulang.
            </p>
          </>
        ) : null}
      </div>
    </div>
  );
}
