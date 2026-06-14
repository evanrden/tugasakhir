"use client";

import { useRef, useState } from "react";
import * as XLSX from "xlsx";
import {
  downloadTemplate,
  importSuppliers,
  importProducts,
  importSales,
  type ImportResult,
} from "@/lib/api";

// ── Types ──────────────────────────────────────────────────────────────────────

interface SupplierRow { name: string; country: string; lead_time_days: number }
interface ProductRow  { sku: string; name: string; category_name: string; unit_price: number; holding_cost: number; current_stock: number }
interface SaleRow     { sku: string; date: string; quantity: number }

interface ParsedData {
  suppliers: SupplierRow[];
  products:  ProductRow[];
  sales:     SaleRow[];
}

type ImportStatus = "idle" | "parsing" | "ready" | "importing" | "done" | "error";

// ── Helpers ───────────────────────────────────────────────────────────────────

function parseSheet<T>(wb: XLSX.WorkBook, sheetName: string): T[] {
  const ws = wb.Sheets[sheetName];
  if (!ws) return [];
  return XLSX.utils.sheet_to_json<T>(ws, { defval: "" });
}

function normalizeSuppliers(rows: Record<string, unknown>[]): SupplierRow[] {
  return rows
    .map((r) => ({
      name:           String(r["name"] ?? "").trim(),
      country:        String(r["country"] ?? "").trim(),
      lead_time_days: Number(r["lead_time_days"] ?? 0),
    }))
    .filter((r) => r.name && r.lead_time_days > 0);
}

function normalizeProducts(rows: Record<string, unknown>[]): ProductRow[] {
  return rows
    .map((r) => ({
      sku:           String(r["sku"] ?? "").trim().toUpperCase(),
      name:          String(r["name"] ?? "").trim(),
      category_name: String(r["category_name"] ?? "Lainnya").trim(),
      unit_price:    Number(r["unit_price"] ?? 0),
      holding_cost:  Number(r["holding_cost"] ?? 0),
      current_stock: Number(r["current_stock"] ?? 0),
    }))
    .filter((r) => r.sku && r.name && r.unit_price > 0);
}

function normalizeSales(rows: Record<string, unknown>[]): SaleRow[] {
  return rows
    .map((r) => {
      let date = String(r["date"] ?? "").trim();
      // Excel serial date number → ISO string
      if (/^\d+$/.test(date)) {
        const d = XLSX.SSF.parse_date_code(Number(date));
        date = `${d.y}-${String(d.m).padStart(2, "0")}-${String(d.d).padStart(2, "0")}`;
      }
      return {
        sku:      String(r["sku"] ?? "").trim().toUpperCase(),
        date,
        quantity: Number(r["quantity"] ?? 0),
      };
    })
    .filter((r) => r.sku && r.date && r.quantity > 0);
}

// ── Result badge ──────────────────────────────────────────────────────────────

function ResultCard({ label, result }: { label: string; result: ImportResult | null }) {
  if (!result) return null;
  const hasErrors = result.errors.length > 0;
  return (
    <div className={`rounded-lg border p-4 space-y-2 ${hasErrors ? "border-amber-200 dark:border-amber-700 bg-amber-50 dark:bg-amber-900/20" : "border-emerald-200 dark:border-emerald-700 bg-emerald-50 dark:bg-emerald-900/20"}`}>
      <p className="text-sm font-semibold text-gray-800 dark:text-gray-200">{label}</p>
      <div className="flex flex-wrap gap-3 text-xs">
        {result.created != null && (
          <span className="text-emerald-700 dark:text-emerald-400 font-medium">+{result.created} dibuat</span>
        )}
        {result.updated != null && (
          <span className="text-blue-700 dark:text-blue-400 font-medium">{result.updated} diperbarui</span>
        )}
        {result.inserted != null && (
          <span className="text-emerald-700 dark:text-emerald-400 font-medium">+{result.inserted} dimasukkan</span>
        )}
        {result.skipped > 0 && (
          <span className="text-amber-700 dark:text-amber-400 font-medium">{result.skipped} dilewati</span>
        )}
      </div>
      {result.errors.length > 0 && (
        <ul className="text-xs text-amber-700 dark:text-amber-400 space-y-0.5 list-disc list-inside">
          {result.errors.slice(0, 5).map((e, i) => <li key={i}>{e}</li>)}
          {result.errors.length > 5 && <li>...dan {result.errors.length - 5} lainnya</li>}
        </ul>
      )}
    </div>
  );
}

// ── Preview table ─────────────────────────────────────────────────────────────

function PreviewTable({ headers, rows }: { headers: string[]; rows: string[][] }) {
  const preview = rows.slice(0, 8);
  return (
    <div className="overflow-x-auto rounded-lg border border-gray-200 dark:border-gray-600">
      <table className="w-full text-xs">
        <thead>
          <tr className="bg-gray-50 dark:bg-gray-700">
            {headers.map((h) => (
              <th key={h} className="px-3 py-2 text-left font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider whitespace-nowrap">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-100 dark:divide-gray-700">
          {preview.map((row, i) => (
            <tr key={i} className="hover:bg-gray-50 dark:hover:bg-gray-700">
              {row.map((cell, j) => (
                <td key={j} className="px-3 py-1.5 text-gray-700 dark:text-gray-300 whitespace-nowrap">{cell}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length > 8 && (
        <p className="text-xs text-center text-gray-400 dark:text-gray-500 py-2">
          …dan {rows.length - 8} baris lainnya
        </p>
      )}
    </div>
  );
}

// ── Main Page ─────────────────────────────────────────────────────────────────

export default function ImportPage() {
  const fileRef = useRef<HTMLInputElement>(null);
  const [status, setStatus] = useState<ImportStatus>("idle");
  const [parsed, setParsed] = useState<ParsedData | null>(null);
  const [fileName, setFileName] = useState<string>("");
  const [results, setResults] = useState<{ suppliers?: ImportResult; products?: ImportResult; sales?: ImportResult } | null>(null);
  const [importError, setImportError] = useState<string | null>(null);

  const handleFile = (file: File) => {
    setFileName(file.name);
    setStatus("parsing");
    const reader = new FileReader();
    reader.onload = (e) => {
      try {
        const data = new Uint8Array(e.target!.result as ArrayBuffer);
        const wb   = XLSX.read(data, { type: "array", cellDates: false });

        const suppliers = normalizeSuppliers(parseSheet(wb, "Suppliers"));
        const products  = normalizeProducts(parseSheet(wb, "Products"));
        const sales     = normalizeSales(parseSheet(wb, "Sales History"));

        setParsed({ suppliers, products, sales });
        setStatus("ready");
      } catch {
        setStatus("error");
        setImportError("Gagal membaca file. Pastikan format Excel sesuai template.");
      }
    };
    reader.readAsArrayBuffer(file);
  };

  const handleDrop = (e: React.DragEvent) => {
    e.preventDefault();
    const file = e.dataTransfer.files[0];
    if (file) handleFile(file);
  };

  const handleConfirm = async () => {
    if (!parsed) return;
    setStatus("importing");
    setImportError(null);
    try {
      const [suppRes, prodRes, salesRes] = await Promise.all([
        parsed.suppliers.length > 0 ? importSuppliers({ suppliers: parsed.suppliers }) : Promise.resolve(null),
        parsed.products.length  > 0 ? importProducts({ products: parsed.products })   : Promise.resolve(null),
        parsed.sales.length     > 0 ? importSales({ transactions: parsed.sales })      : Promise.resolve(null),
      ]);
      setResults({
        suppliers: suppRes ?? undefined,
        products:  prodRes ?? undefined,
        sales:     salesRes ?? undefined,
      });
      setStatus("done");
    } catch (err) {
      setImportError((err as Error).message);
      setStatus("error");
    }
  };

  const reset = () => {
    setStatus("idle");
    setParsed(null);
    setFileName("");
    setResults(null);
    setImportError(null);
    if (fileRef.current) fileRef.current.value = "";
  };

  return (
    <div className="min-h-full">
      {/* Header */}
      <div className="bg-white dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700 px-6 py-4 sticky top-0 z-10">
        <h1 className="text-lg font-bold text-gray-900 dark:text-gray-100">Import Data</h1>
        <p className="text-sm text-gray-500 dark:text-gray-400 mt-0.5">
          Impor data nyata perusahaan dari file Excel
        </p>
      </div>

      <div className="px-6 py-6 max-w-3xl space-y-6">

        {/* Step 1 — Template */}
        <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700 shadow-sm p-5 space-y-3">
          <div className="flex items-center gap-2">
            <span className="flex items-center justify-center w-6 h-6 rounded-full bg-blue-600 text-white text-xs font-bold flex-shrink-0">1</span>
            <h2 className="text-sm font-semibold text-gray-800 dark:text-gray-200">Unduh Template Excel</h2>
          </div>
          <p className="text-xs text-gray-500 dark:text-gray-400 pl-8">
            Template berisi 3 sheet: <strong>Suppliers</strong>, <strong>Products</strong>, dan <strong>Sales History</strong>.
            Isi sesuai data nyata perusahaan, lalu upload di bawah.
          </p>
          <div className="pl-8">
            <a
              href={downloadTemplate()}
              download="import_template.xlsx"
              className="inline-flex items-center gap-2 px-4 py-2 text-sm bg-blue-600 hover:bg-blue-700 text-white rounded-lg font-medium transition-colors"
            >
              <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M4 16v1a3 3 0 003 3h10a3 3 0 003-3v-1m-4-4l-4 4m0 0l-4-4m4 4V4" />
              </svg>
              Unduh import_template.xlsx
            </a>
          </div>
        </div>

        {/* Step 2 — Upload */}
        <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700 shadow-sm p-5 space-y-3">
          <div className="flex items-center gap-2">
            <span className="flex items-center justify-center w-6 h-6 rounded-full bg-blue-600 text-white text-xs font-bold flex-shrink-0">2</span>
            <h2 className="text-sm font-semibold text-gray-800 dark:text-gray-200">Upload File Excel</h2>
          </div>

          {status === "idle" || status === "error" ? (
            <div
              className="pl-8"
              onDrop={handleDrop}
              onDragOver={(e) => e.preventDefault()}
            >
              <label
                className="flex flex-col items-center justify-center w-full h-36 border-2 border-dashed border-gray-300 dark:border-gray-600 rounded-xl cursor-pointer hover:border-blue-400 dark:hover:border-blue-500 transition-colors bg-gray-50 dark:bg-gray-700/40 hover:bg-blue-50/40 dark:hover:bg-blue-900/10"
              >
                <svg className="w-8 h-8 text-gray-300 dark:text-gray-500 mb-2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
                </svg>
                <p className="text-sm text-gray-500 dark:text-gray-400">
                  Drag &amp; drop atau <span className="text-blue-600 dark:text-blue-400 font-medium">klik untuk pilih file</span>
                </p>
                <p className="text-xs text-gray-400 dark:text-gray-500 mt-1">.xlsx / .xls</p>
                <input
                  ref={fileRef}
                  type="file"
                  accept=".xlsx,.xls"
                  className="hidden"
                  onChange={(e) => { const f = e.target.files?.[0]; if (f) handleFile(f); }}
                />
              </label>
              {status === "error" && importError && (
                <p className="mt-2 text-sm text-red-500 dark:text-red-400">{importError}</p>
              )}
            </div>
          ) : status === "parsing" ? (
            <div className="pl-8 flex items-center gap-3 text-sm text-gray-500 dark:text-gray-400">
              <svg className="animate-spin w-5 h-5 text-blue-500" fill="none" viewBox="0 0 24 24">
                <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8z" />
              </svg>
              Membaca file…
            </div>
          ) : (
            <div className="pl-8 flex items-center gap-3">
              <svg className="w-5 h-5 text-emerald-500" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 12l2 2 4-4m6 2a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
              <span className="text-sm text-gray-700 dark:text-gray-300 font-medium">{fileName}</span>
              <button onClick={reset} className="text-xs text-gray-400 hover:text-red-400 transition-colors">Ganti</button>
            </div>
          )}
        </div>

        {/* Step 3 — Preview */}
        {parsed && status !== "done" && (
          <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700 shadow-sm p-5 space-y-5">
            <div className="flex items-center gap-2">
              <span className="flex items-center justify-center w-6 h-6 rounded-full bg-blue-600 text-white text-xs font-bold flex-shrink-0">3</span>
              <h2 className="text-sm font-semibold text-gray-800 dark:text-gray-200">Pratinjau Data</h2>
            </div>

            <div className="pl-8 space-y-5">
              {/* Suppliers */}
              {parsed.suppliers.length > 0 && (
                <div className="space-y-2">
                  <p className="text-xs font-semibold text-gray-600 dark:text-gray-400 uppercase tracking-wide">
                    Pemasok <span className="text-blue-600 dark:text-blue-400 ml-1 normal-case font-normal">{parsed.suppliers.length} baris</span>
                  </p>
                  <PreviewTable
                    headers={["name", "country", "lead_time_days"]}
                    rows={parsed.suppliers.map((r) => [r.name, r.country, String(r.lead_time_days)])}
                  />
                </div>
              )}

              {/* Products */}
              {parsed.products.length > 0 && (
                <div className="space-y-2">
                  <p className="text-xs font-semibold text-gray-600 dark:text-gray-400 uppercase tracking-wide">
                    Produk <span className="text-blue-600 dark:text-blue-400 ml-1 normal-case font-normal">{parsed.products.length} baris</span>
                  </p>
                  <PreviewTable
                    headers={["sku", "name", "category_name", "unit_price", "holding_cost", "current_stock"]}
                    rows={parsed.products.map((r) => [r.sku, r.name, r.category_name, String(r.unit_price), String(r.holding_cost), String(r.current_stock)])}
                  />
                </div>
              )}

              {/* Sales */}
              {parsed.sales.length > 0 && (
                <div className="space-y-2">
                  <p className="text-xs font-semibold text-gray-600 dark:text-gray-400 uppercase tracking-wide">
                    Riwayat Penjualan <span className="text-blue-600 dark:text-blue-400 ml-1 normal-case font-normal">{parsed.sales.length} transaksi</span>
                  </p>
                  <PreviewTable
                    headers={["sku", "date", "quantity"]}
                    rows={parsed.sales.map((r) => [r.sku, r.date, String(r.quantity)])}
                  />
                </div>
              )}

              {parsed.suppliers.length === 0 && parsed.products.length === 0 && parsed.sales.length === 0 && (
                <p className="text-sm text-amber-600 dark:text-amber-400">
                  Tidak ada data valid ditemukan. Pastikan nama sheet dan kolom sesuai template.
                </p>
              )}
            </div>

            {/* Confirm button */}
            {(parsed.suppliers.length > 0 || parsed.products.length > 0 || parsed.sales.length > 0) && (
              <div className="pl-8 pt-2 flex items-center gap-3">
                <button
                  onClick={handleConfirm}
                  disabled={status === "importing"}
                  className="flex items-center gap-2 px-5 py-2.5 text-sm bg-emerald-600 hover:bg-emerald-700 disabled:bg-emerald-400 text-white rounded-lg font-semibold transition-colors"
                >
                  {status === "importing" ? (
                    <>
                      <svg className="animate-spin w-4 h-4" fill="none" viewBox="0 0 24 24">
                        <circle className="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" strokeWidth="4" />
                        <path className="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8v8z" />
                      </svg>
                      Mengimpor…
                    </>
                  ) : (
                    <>
                      <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M5 13l4 4L19 7" />
                      </svg>
                      Konfirmasi Import
                    </>
                  )}
                </button>
                <button onClick={reset} className="text-sm text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-200 transition-colors">
                  Batal
                </button>
              </div>
            )}
          </div>
        )}

        {/* Step 4 — Results */}
        {status === "done" && results && (
          <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700 shadow-sm p-5 space-y-4">
            <div className="flex items-center gap-2">
              <span className="flex items-center justify-center w-6 h-6 rounded-full bg-emerald-500 text-white text-xs font-bold flex-shrink-0">
                <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2.5} d="M5 13l4 4L19 7" />
                </svg>
              </span>
              <h2 className="text-sm font-semibold text-gray-800 dark:text-gray-200">Import Selesai</h2>
            </div>

            <div className="pl-8 space-y-3">
              {results.suppliers && <ResultCard label="Pemasok" result={results.suppliers} />}
              {results.products  && <ResultCard label="Produk"  result={results.products} />}
              {results.sales     && <ResultCard label="Riwayat Penjualan" result={results.sales} />}

              <div className="pt-2 flex gap-3">
                <button
                  onClick={reset}
                  className="px-4 py-2 text-sm border border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-300 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
                >
                  Import File Lain
                </button>
                <a
                  href="/"
                  className="px-4 py-2 text-sm bg-blue-600 hover:bg-blue-700 text-white rounded-lg font-medium transition-colors"
                >
                  Ke Dashboard
                </a>
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
