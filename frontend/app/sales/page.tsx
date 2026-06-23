"use client";

import { Fragment, useCallback, useEffect, useMemo, useState } from "react";
import {
  fetchSalesGrouped,
  fetchProducts,
  recordSale,
  deleteSale,
  updateSale,
  fetchCustomers,
  type SalesTransaction,
  type SalesGroup,
  type Product,
  type SalesCreatePayload,
  type Customer,
} from "@/lib/api";
import { todayLocalISO, formatIDR } from "@/lib/ui";
import { useToast } from "@/app/components/Toast";

const inputCls = "w-full border border-gray-200 dark:border-gray-600 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100";

// ── Record Sale Modal ──────────────────────────────────────────────────────────

interface SaleLine { product_id: string; quantity: number; }

function RecordSaleModal({ products, customers, onClose, onSuccess }: {
  products: Product[]; customers: Customer[]; onClose: () => void; onSuccess: () => void;
}) {
  const today = todayLocalISO();
  const [date, setDate] = useState(today);
  // Default ke UMU-000 (walk-in). Kalau tidak ada UMU-000 (edge case), pakai customer pertama.
  const defaultCustomerId =
    customers.find((c) => c.code === "UMU-000")?.id ??
    customers.find((c) => c.type === "UMUM")?.id ??
    customers[0]?.id ?? "";
  const [customerId, setCustomerId] = useState(defaultCustomerId);
  // Sync ulang kalau customers baru ke-load setelah modal dibuka — supaya
  // dropdown tidak stuck di "" saat fetch customers selesai belakangan.
  useEffect(() => {
    if (!customerId && defaultCustomerId) setCustomerId(defaultCustomerId);
  }, [defaultCustomerId, customerId]);
  const [lines, setLines] = useState<SaleLine[]>([{ product_id: products[0]?.id ?? "", quantity: 1 }]);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const productMap = new Map(products.map((p) => [p.id, p]));
  const activeCustomers = customers.filter((c) => c.is_active === 1);
  const selectedCustomer = customers.find((c) => c.id === customerId);
  const isWalkIn = selectedCustomer?.code === "UMU-000";

  const addLine = () => setLines((l) => [...l, { product_id: products[0]?.id ?? "", quantity: 1 }]);
  const removeLine = (i: number) => setLines((l) => l.filter((_, idx) => idx !== i));
  const setLine = (i: number, field: keyof SaleLine, value: string | number) =>
    setLines((l) => l.map((line, idx) => (idx === i ? { ...line, [field]: value } : line)));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (lines.length === 0) { setError("Tambahkan minimal satu produk."); return; }
    try {
      setSubmitting(true); setError(null);
      for (const line of lines) {
        await recordSale({
          product_id: line.product_id,
          quantity: Number(line.quantity),
          transaction_date: `${date}T00:00:00`,
          customer_id: customerId || null,
        });
      }
      onSuccess(); onClose();
    } catch (err) { setError((err as Error).message); }
    finally { setSubmitting(false); }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={onClose}>
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-2xl w-full max-w-2xl max-h-[90vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100 dark:border-gray-700 sticky top-0 bg-white dark:bg-gray-800 z-10">
          <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100">Catat Penjualan</h2>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-200">
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" /></svg>
          </button>
        </div>
        <form onSubmit={handleSubmit} className="px-6 py-5 space-y-4">
          {error && <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-700 rounded-lg p-3 text-sm text-red-700 dark:text-red-400">{error}</div>}

          <div className="grid grid-cols-2 gap-3">
            <div>
              <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Tanggal Transaksi *</label>
              <input type="date" value={date} onChange={(e) => setDate(e.target.value)} className={inputCls} required />
            </div>
            <div>
              <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Pelanggan</label>
              <select value={customerId} onChange={(e) => setCustomerId(e.target.value)} className={inputCls}>
                {activeCustomers.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
            </div>
          </div>
          {isWalkIn && (
            <div className="bg-blue-50 dark:bg-blue-900/20 border border-blue-200 dark:border-blue-800/40 rounded-lg p-2 text-xs text-blue-700 dark:text-blue-400">
              Walk-in (pelanggan umum). Pilih langganan dari dropdown kalau memang dari pelanggan tetap.
            </div>
          )}

          <div>
            <div className="flex items-center justify-between mb-2">
              <label className="text-xs font-semibold text-gray-600 dark:text-gray-400">Item Produk *</label>
              <button type="button" onClick={addLine}
                className="text-xs text-blue-600 dark:text-blue-400 hover:text-blue-700 font-semibold flex items-center gap-1">
                <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
                </svg>
                Tambah Item
              </button>
            </div>
            {/* Header label kolom — tampil sekali, biar baris item bersih */}
            {lines.length > 0 && (
              <div className="flex items-center gap-3 px-1 mb-1 text-[10px] font-bold text-gray-400 dark:text-gray-500 uppercase tracking-wider">
                <span className="flex-1">Produk</span>
                <span className="w-28 text-center">Quantity</span>
                <span className="w-6" />
              </div>
            )}
            <div className="space-y-2">
              {lines.map((line, i) => {
                const prod = productMap.get(line.product_id);
                return (
                  <div key={i} className="space-y-1">
                    <div className="flex items-center gap-3">
                      <select
                        value={line.product_id}
                        onChange={(e) => setLine(i, "product_id", e.target.value)}
                        className="flex-1 min-w-0 border border-gray-200 dark:border-gray-600 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 truncate"
                        required
                      >
                        {products.map((p) => <option key={p.id} value={p.id}>[{p.sku}] {p.name}</option>)}
                      </select>
                      <input
                        type="number" min={1} max={prod?.current_stock}
                        value={line.quantity}
                        onChange={(e) => setLine(i, "quantity", e.target.value)}
                        className="w-28 flex-shrink-0 border border-gray-200 dark:border-gray-600 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 text-center tabular-nums"
                        required
                      />
                      <button
                        type="button"
                        onClick={() => removeLine(i)}
                        disabled={lines.length === 1}
                        title={lines.length === 1 ? "Minimal 1 item" : "Hapus item ini"}
                        className="w-6 h-6 flex items-center justify-center text-gray-300 dark:text-gray-600 hover:text-red-400 disabled:opacity-30 disabled:cursor-not-allowed transition-colors flex-shrink-0"
                      >
                        <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                        </svg>
                      </button>
                    </div>
                    {prod && (
                      <p className="text-xs text-gray-400 dark:text-gray-500 pl-1">
                        Stok tersedia: <span className="font-semibold text-gray-600 dark:text-gray-300">{prod.current_stock.toLocaleString("id-ID")}</span>
                      </p>
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          <div className="flex justify-end gap-3 pt-1">
            <button type="button" onClick={onClose} className="px-4 py-2 text-sm text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors">Batal</button>
            <button type="submit" disabled={submitting} className="px-5 py-2 text-sm bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white rounded-lg font-medium transition-colors">
              {submitting ? "Menyimpan..." : `Simpan${lines.length > 1 ? ` (${lines.length} item)` : ""}`}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ── Edit Sale Modal ────────────────────────────────────────────────────────────

function EditSaleModal({ tx, product, onClose, onSuccess }: {
  tx: SalesTransaction; product: Product | undefined; onClose: () => void; onSuccess: () => void;
}) {
  const [quantity, setQuantity] = useState(tx.quantity);
  const [date, setDate] = useState(tx.transaction_date.slice(0, 10));
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Estimasi stok maksimum kalau qty transaksi ini dinaikkan.
  // Estimasi ini hanya akurat kalau transaksi ini adalah mutasi TERAKHIR untuk
  // produk tsb — kalau ada penjualan/pembelian/adjustment lain setelahnya,
  // angka ini bisa keliru. Karena itu kita pakai sebagai *warning lunak*,
  // bukan hard-block. Validasi sesungguhnya dilakukan backend.
  const estimatedMaxStock = product ? product.current_stock + tx.quantity : undefined;
  const isQtyIncrease = Number(quantity) > tx.quantity;
  const exceedsEstimate = estimatedMaxStock !== undefined && Number(quantity) > estimatedMaxStock;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setSubmitting(true); setError(null);
      await updateSale(tx.id, {
        quantity: Number(quantity) !== tx.quantity ? Number(quantity) : undefined,
        transaction_date: date !== tx.transaction_date.slice(0, 10) ? `${date}T00:00:00` : undefined,
      });
      onSuccess(); onClose();
    } catch (err) { setError((err as Error).message); }
    finally { setSubmitting(false); }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={onClose}>
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-2xl w-full max-w-sm" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100 dark:border-gray-700">
          <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100">Edit Penjualan</h2>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-200">
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" /></svg>
          </button>
        </div>
        <form onSubmit={handleSubmit} className="px-6 py-5 space-y-4">
          {error && <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-700 rounded-lg p-3 text-sm text-red-700 dark:text-red-400">{error}</div>}
          <div>
            <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Produk</label>
            <p className="text-sm font-medium text-gray-800 dark:text-gray-200">[{product?.sku}] {product?.name ?? tx.product_id}</p>
            {product && (
              <p className="text-xs text-gray-400 mt-0.5">
                Stok saat ini: {product.current_stock.toLocaleString("id-ID")} unit
                {" · "}Jumlah lama: {tx.quantity.toLocaleString("id-ID")} unit
              </p>
            )}
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Jumlah *</label>
              <input type="number" min={1} value={quantity}
                onChange={(e) => setQuantity(Number(e.target.value))} className={inputCls} required />
            </div>
            <div>
              <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Tanggal *</label>
              <input type="date" value={date} onChange={(e) => setDate(e.target.value)} className={inputCls} required />
            </div>
          </div>
          {isQtyIncrease && exceedsEstimate && (
            <div className="bg-amber-50 dark:bg-amber-900/20 border border-amber-200 dark:border-amber-700 rounded-lg p-3 text-xs text-amber-700 dark:text-amber-400">
              <strong>Perhatian:</strong> Jumlah baru ({Number(quantity).toLocaleString("id-ID")}) melebihi estimasi maksimum aman ({estimatedMaxStock?.toLocaleString("id-ID")} unit, dihitung dari stok saat ini + jumlah lama).
              Estimasi ini bisa kurang akurat jika ada mutasi stok lain setelah transaksi ini terjadi. Server akan menolak jika perubahan menyebabkan stok negatif.
            </div>
          )}
          <div className="flex justify-end gap-3 pt-1">
            <button type="button" onClick={onClose} className="px-4 py-2 text-sm text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors">Batal</button>
            <button type="submit" disabled={submitting} className="px-5 py-2 text-sm bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white rounded-lg font-medium transition-colors">
              {submitting ? "Menyimpan..." : "Simpan"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ── Main Page ──────────────────────────────────────────────────────────────────

// Pagination per NOTA (bukan per individual sale). Backend ensure tepat N nota
// per page, jadi user lihat jumlah konsisten (tidak lagi 4 vs 9 nota tergantung
// berapa produk per nota).
const PAGE_LIMIT = 15;

export default function SalesPage() {
  const [groups, setGroups] = useState<SalesGroup[]>([]);
  const [total, setTotal] = useState(0);
  const [skip, setSkip] = useState(0);
  const [products, setProducts] = useState<Product[]>([]);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showModal, setShowModal] = useState(false);
  const [editTx, setEditTx] = useState<SalesTransaction | null>(null);
  const [deletingId, setDeletingId] = useState<string | null>(null);
  const [confirmId, setConfirmId] = useState<string | null>(null);
  const [filterProductId, setFilterProductId] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [expandedGroups, setExpandedGroups] = useState<Set<string>>(new Set());

  const productMap = new Map(products.map((p) => [p.id, p]));

  // Augment groups dengan key + total_qty + total_idr (perlu productMap)
  const enrichedGroups = useMemo(() => {
    return groups.map((g) => {
      const key = `${g.customer_id ?? "walkin"}_${g.transaction_date.slice(0, 19)}`;
      let total_qty = 0;
      let total_idr = 0;
      for (const tx of g.items) {
        const prod = productMap.get(tx.product_id);
        total_qty += tx.quantity;
        total_idr += (prod?.unit_price ?? 0) * tx.quantity;
      }
      return { ...g, key, total_qty, total_idr };
    });
  }, [groups, products]);  // eslint-disable-line react-hooks/exhaustive-deps

  const toggleGroup = (key: string) => {
    setExpandedGroups((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key); else next.add(key);
      return next;
    });
  };

  const load = useCallback(async (newSkip = 0, signal?: AbortSignal) => {
    try {
      setLoading(true); setError(null);
      const [page, prods] = await Promise.all([
        fetchSalesGrouped({
          product_id: filterProductId || undefined,
          date_from: dateFrom || undefined,
          date_to: dateTo || undefined,
          skip: newSkip,
          limit: PAGE_LIMIT,
          signal,
        }),
        products.length === 0 ? fetchProducts() : Promise.resolve(null),
      ]);
      if (signal?.aborted) return;  // jangan setState kalau sudah dibatalkan
      setGroups(page.items);
      setTotal(page.total);
      setSkip(newSkip);
      if (prods) setProducts(prods);
    } catch (err) {
      // Request yang dibatalkan oleh AbortController lempar AbortError — ignore.
      if (err instanceof DOMException && err.name === "AbortError") return;
      setError("Gagal memuat data penjualan.");
    } finally {
      if (!signal?.aborted) setLoading(false);
    }
  }, [filterProductId, dateFrom, dateTo, products.length]);

  // Race-safe: tiap filter berubah, abort fetch sebelumnya supaya respons
  // yang stale tidak menimpa state baru.
  useEffect(() => {
    const ctrl = new AbortController();
    load(0, ctrl.signal);
    return () => ctrl.abort();
  }, [filterProductId, dateFrom, dateTo]);  // eslint-disable-line react-hooks/exhaustive-deps
  useEffect(() => {
    fetchProducts().then(setProducts).catch((err) => {
      console.error("[Sales] Gagal load daftar produk:", err);
      setError("Gagal memuat daftar produk. Filter dan form transaksi mungkin kosong.");
    });
    // Fetch SEMUA customer (aktif & nonaktif) supaya tabel sales tetap bisa
    // resolve `customer_id` lama yang merujuk ke customer yang sudah dinonaktifkan.
    // Form RecordSaleModal sendiri filter ke yang aktif saja di dalam komponen.
    fetchCustomers().then(setCustomers).catch((err) => {
      console.error("[Sales] Gagal load daftar customer:", err);
    });
  }, []);

  const formatDate = (iso: string) =>
    new Date(iso).toLocaleDateString("id-ID", { day: "numeric", month: "short", year: "numeric" });

  const totalQty = enrichedGroups.reduce((s, g) => s + g.total_qty, 0);
  const totalPages = Math.ceil(total / PAGE_LIMIT);
  const currentPage = Math.floor(skip / PAGE_LIMIT) + 1;

  const toast = useToast();

  const handleDelete = async (id: string) => {
    try {
      setDeletingId(id);
      await deleteSale(id);
      setConfirmId(null);
      await load(skip);
      toast.success("Transaksi penjualan berhasil dihapus.");
    } catch (err) {
      toast.error(`Gagal menghapus: ${(err as Error).message}`);
    } finally {
      setDeletingId(null);
    }
  };

  const hasFilter = filterProductId || dateFrom || dateTo;
  const filterInputCls = "border border-gray-200 dark:border-gray-600 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-400 dark:placeholder-gray-500";

  return (
    <div className="min-h-full">
      <div className="bg-white dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700 px-6 py-4 flex items-center justify-between sticky top-0 z-10">
        <h1 className="text-lg font-bold text-gray-900 dark:text-gray-100">Sales</h1>
        <button onClick={() => setShowModal(true)}
          className="flex items-center gap-2 text-sm bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-lg font-medium transition-colors">
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
          </svg>
          Catat Penjualan
        </button>
      </div>

      <div className="px-6 py-6 space-y-4">
        {error && (
          <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-xl p-4 text-sm text-red-700 dark:text-red-400">{error}</div>
        )}

        {/* Filters */}
        <div className="flex items-center gap-3 flex-wrap">
          {/* Server-side product filter */}
          <select
            value={filterProductId}
            onChange={(e) => { setFilterProductId(e.target.value); setSkip(0); }}
            className={`${filterInputCls} max-w-xs`}
          >
            <option value="">Semua Produk</option>
            {products.map((p) => (
              <option key={p.id} value={p.id}>[{p.sku}] {p.name}</option>
            ))}
          </select>

          <input type="date" value={dateFrom} onChange={(e) => { setDateFrom(e.target.value); setSkip(0); }}
            className={filterInputCls} title="Dari tanggal" />
          <span className="text-gray-400 dark:text-gray-500 text-sm">–</span>
          <input type="date" value={dateTo} onChange={(e) => { setDateTo(e.target.value); setSkip(0); }}
            className={filterInputCls} title="Sampai tanggal" />

          {hasFilter && (
            <button onClick={() => { setFilterProductId(""); setDateFrom(""); setDateTo(""); setSkip(0); }}
              className="text-xs text-gray-400 hover:text-red-400 transition-colors">Reset</button>
          )}
          <span className="text-xs text-gray-400 dark:text-gray-500 ml-auto">
            {total.toLocaleString("id-ID")} nota{hasFilter ? " (terfilter)" : " total"}
          </span>
        </div>

        {!loading && total > 0 && (
          <div className="flex items-center gap-6">
            <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700 shadow-sm px-5 py-3">
              <p className="text-xs text-gray-500 dark:text-gray-400">Total Transaksi</p>
              <p className="text-xl font-bold text-gray-900 dark:text-gray-100 tabular-nums">{total.toLocaleString("id-ID")}</p>
            </div>
            <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700 shadow-sm px-5 py-3">
              <p className="text-xs text-gray-500 dark:text-gray-400">Unit Terjual (halaman ini)</p>
              <p className="text-xl font-bold text-gray-900 dark:text-gray-100 tabular-nums">{totalQty.toLocaleString("id-ID")}</p>
            </div>
          </div>
        )}

        <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-100 dark:border-gray-700 overflow-hidden">
          {loading ? (
            <div className="flex items-center justify-center h-40 text-gray-400 dark:text-gray-500 text-sm">Memuat data...</div>
          ) : enrichedGroups.length === 0 ? (
            <div className="flex flex-col items-center justify-center h-48 text-gray-400 dark:text-gray-500 gap-2">
              <svg className="w-10 h-10 text-gray-200 dark:text-gray-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5}
                  d="M3 3h2l.4 2M7 13h10l4-8H5.4M7 13L5.4 5M7 13l-2.293 2.293c-.63.63-.184 1.707.707 1.707H17m0 0a2 2 0 100 4 2 2 0 000-4zm-8 2a2 2 0 11-4 0 2 2 0 014 0z" />
              </svg>
              <p className="text-sm">Belum ada transaksi{hasFilter ? " yang cocok dengan filter." : "."}</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="bg-gray-50 dark:bg-gray-700 border-b border-gray-100 dark:border-gray-700">
                    <th className="px-2 py-3 w-8"></th>
                    <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Tanggal</th>
                    <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Pelanggan</th>
                    <th className="px-4 py-3 text-center text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Item</th>
                    <th className="px-4 py-3 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Total Qty</th>
                    <th className="px-4 py-3 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Total Harga</th>
                    <th className="px-4 py-3 w-16"></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-50 dark:divide-gray-700">
                  {enrichedGroups.map((g) => {
                    const customer = g.customer_id ? customers.find((c) => c.id === g.customer_id) : null;
                    const isExpanded = expandedGroups.has(g.key);
                    const isMultiItem = g.items.length > 1;
                    return (
                      <Fragment key={g.key}>
                        {/* HEADER ROW: ringkasan transaksi */}
                        <tr key={g.key}
                          className={`hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors cursor-pointer ${isExpanded ? "bg-blue-50/30 dark:bg-blue-900/10" : ""}`}
                          onClick={() => toggleGroup(g.key)}>
                          <td className="px-2 py-3 text-center">
                            <svg className={`w-3.5 h-3.5 text-gray-400 transition-transform inline-block ${isExpanded ? "rotate-90" : ""}`}
                              fill="none" stroke="currentColor" viewBox="0 0 24 24">
                              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M9 5l7 7-7 7" />
                            </svg>
                          </td>
                          <td className="px-4 py-3 text-xs text-gray-500 dark:text-gray-400 tabular-nums whitespace-nowrap">
                            {formatDate(g.transaction_date)}
                          </td>
                          <td className="px-4 py-3 text-xs">
                            {customer ? (
                              <span className={customer.type === "LANGGANAN"
                                ? "text-blue-700 dark:text-blue-400 font-semibold"
                                : "text-gray-500 dark:text-gray-400"}>
                                {customer.code} <span className="text-gray-400 font-normal">({customer.name})</span>
                              </span>
                            ) : (
                              <span className="text-gray-300 dark:text-gray-600">walk-in</span>
                            )}
                          </td>
                          <td className="px-4 py-3 text-center text-xs tabular-nums">
                            <span className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold ${isMultiItem ? "bg-blue-100 text-blue-700 dark:bg-blue-900/40 dark:text-blue-400" : "bg-gray-100 text-gray-600 dark:bg-gray-700 dark:text-gray-400"}`}>
                              {g.items.length} produk
                            </span>
                          </td>
                          <td className="px-4 py-3 text-right tabular-nums font-semibold text-gray-800 dark:text-gray-200">
                            {g.total_qty.toLocaleString("id-ID")}
                          </td>
                          <td className="px-4 py-3 text-right tabular-nums font-bold text-emerald-700 dark:text-emerald-400">
                            {formatIDR(g.total_idr)}
                          </td>
                          <td className="px-4 py-3"></td>
                        </tr>

                        {/* DETAIL ROWS: produk per group, hanya saat expanded */}
                        {isExpanded && g.items.map((tx) => {
                          const prod = productMap.get(tx.product_id);
                          const unitPrice = prod?.unit_price ?? 0;
                          const subtotal = unitPrice * tx.quantity;
                          const isConfirming = confirmId === tx.id;
                          const isDeleting = deletingId === tx.id;
                          return (
                            <tr key={tx.id} className="bg-gray-50/40 dark:bg-gray-900/30 group">
                              <td></td>
                              <td className="pl-8 pr-4 py-2 font-mono text-[10px] text-gray-500 dark:text-gray-400">
                                {prod?.sku ?? "–"}
                              </td>
                              <td className="px-4 py-2 text-xs text-gray-700 dark:text-gray-300" colSpan={2}>
                                <span className="text-gray-500 dark:text-gray-400 mr-1">└</span>
                                {prod?.name ?? tx.product_id}
                                <span className="text-[10px] text-gray-400 dark:text-gray-500 ml-2 font-mono">
                                  {tx.quantity}× @ {formatIDR(unitPrice)}
                                </span>
                              </td>
                              <td className="px-4 py-2 text-right text-xs tabular-nums text-gray-700 dark:text-gray-300">
                                {tx.quantity.toLocaleString("id-ID")}
                              </td>
                              <td className="px-4 py-2 text-right text-xs tabular-nums font-semibold text-gray-700 dark:text-gray-300">
                                {formatIDR(subtotal)}
                              </td>
                              <td className="px-4 py-2 text-right">
                                {isConfirming ? (
                                  <span className="flex items-center justify-end gap-1.5"
                                    onClick={(e) => e.stopPropagation()}>
                                    <button onClick={() => handleDelete(tx.id)} disabled={isDeleting}
                                      className="text-xs px-2 py-0.5 bg-red-500 hover:bg-red-600 text-white rounded font-semibold disabled:opacity-50">
                                      {isDeleting ? "..." : "Hapus"}
                                    </button>
                                    <button onClick={() => setConfirmId(null)}
                                      className="text-xs px-2 py-0.5 border border-gray-200 dark:border-gray-600 rounded text-gray-500 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-700">
                                      Batal
                                    </button>
                                  </span>
                                ) : (
                                  /* Always visible — sebelumnya opacity-0 group-hover:opacity-100
                                     bikin tombol tersembunyi & sulit ditemukan user */
                                  <span className="flex items-center justify-end gap-1"
                                    onClick={(e) => e.stopPropagation()}>
                                    <button onClick={() => setEditTx(tx)} title="Edit transaksi"
                                      className="text-blue-500 hover:text-blue-700 hover:bg-blue-50 dark:hover:bg-blue-900/30 transition-colors p-1.5 rounded border border-blue-200 dark:border-blue-800/40">
                                      <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M11 5H6a2 2 0 00-2 2v11a2 2 0 002 2h11a2 2 0 002-2v-5m-1.414-9.414a2 2 0 112.828 2.828L11.828 15H9v-2.828l8.586-8.586z" />
                                      </svg>
                                    </button>
                                    <button onClick={() => setConfirmId(tx.id)} title="Hapus transaksi"
                                      className="text-red-500 hover:text-red-700 hover:bg-red-50 dark:hover:bg-red-900/30 transition-colors p-1.5 rounded border border-red-200 dark:border-red-800/40">
                                      <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                                        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M19 7l-.867 12.142A2 2 0 0116.138 21H7.862a2 2 0 01-1.995-1.858L5 7m5 4v6m4-6v6m1-10V4a1 1 0 00-1-1h-4a1 1 0 00-1 1v3M4 7h16" />
                                      </svg>
                                    </button>
                                  </span>
                                )}
                              </td>
                            </tr>
                          );
                        })}
                      </Fragment>
                    );
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {totalPages > 1 && (
        <div className="px-6 pb-6 flex items-center justify-between">
          <span className="text-xs text-gray-400 dark:text-gray-500">Halaman {currentPage} dari {totalPages}</span>
          <div className="flex items-center gap-1">
            <button onClick={() => load(0)} disabled={currentPage === 1}
              className="px-2 py-1 text-xs rounded border border-gray-200 dark:border-gray-600 disabled:opacity-40 hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors text-gray-600 dark:text-gray-300">«</button>
            <button onClick={() => load(skip - PAGE_LIMIT)} disabled={currentPage === 1}
              className="px-2 py-1 text-xs rounded border border-gray-200 dark:border-gray-600 disabled:opacity-40 hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors text-gray-600 dark:text-gray-300">‹</button>
            {Array.from({ length: Math.min(totalPages, 7) }, (_, i) => {
              let p: number;
              if (totalPages <= 7) p = i + 1;
              else if (currentPage <= 4) p = i + 1;
              else if (currentPage >= totalPages - 3) p = totalPages - 6 + i;
              else p = currentPage - 3 + i;
              return (
                <button key={p} onClick={() => load((p - 1) * PAGE_LIMIT)}
                  className={`px-2.5 py-1 text-xs rounded border transition-colors ${p === currentPage ? "bg-blue-600 text-white border-blue-600" : "border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-700"}`}>
                  {p}
                </button>
              );
            })}
            <button onClick={() => load(skip + PAGE_LIMIT)} disabled={currentPage === totalPages}
              className="px-2 py-1 text-xs rounded border border-gray-200 dark:border-gray-600 disabled:opacity-40 hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors text-gray-600 dark:text-gray-300">›</button>
            <button onClick={() => load((totalPages - 1) * PAGE_LIMIT)} disabled={currentPage === totalPages}
              className="px-2 py-1 text-xs rounded border border-gray-200 dark:border-gray-600 disabled:opacity-40 hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors text-gray-600 dark:text-gray-300">»</button>
          </div>
        </div>
      )}

      {showModal && products.length > 0 && (
        <RecordSaleModal products={products} customers={customers} onClose={() => setShowModal(false)} onSuccess={() => load(0)} />
      )}
      {editTx && (
        <EditSaleModal
          tx={editTx}
          product={productMap.get(editTx.product_id)}
          onClose={() => setEditTx(null)}
          onSuccess={() => load(skip)}
        />
      )}
    </div>
  );
}
