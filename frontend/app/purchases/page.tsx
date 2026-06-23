"use client";

import { useCallback, useEffect, useState } from "react";
import {
  fetchInboundPaged,
  fetchProducts,
  fetchSuppliers,
  createInboundOrder,
  updateInboundOrder,
  editInboundOrder,
  deleteInboundOrder,
  type InboundOrder,
  type Product,
  type Supplier,
  type InboundDetailPayload,
} from "@/lib/api";
import { todayLocalISO } from "@/lib/ui";
import { useToast } from "@/app/components/Toast";

const STATUS_STYLES: Record<string, string> = {
  PENDING:    "bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-400",
  IN_TRANSIT: "bg-blue-100 text-blue-700 dark:bg-blue-900/40 dark:text-blue-400",
  ARRIVED:    "bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-400",
  CANCELLED:  "bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-400",
};
const STATUS_LABELS: Record<string, string> = {
  PENDING:    "Menunggu",
  IN_TRANSIT: "Dikirim",
  ARRIVED:    "Tiba",
  CANCELLED:  "Dibatalkan",
};
const formatIDR = (v: number) =>
  new Intl.NumberFormat("id-ID", { style: "currency", currency: "IDR", minimumFractionDigits: 0 }).format(v);

const inputCls = "w-full border border-gray-200 dark:border-gray-600 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-400 dark:placeholder-gray-500";

// ── Shared PO Form (used for both Create and Edit) ─────────────────────────────

interface POFormProps {
  title: string;
  suppliers: Supplier[];
  products: Product[];
  initial?: {
    supplier_id: string;
    order_date: string;
    ordering_cost: number | "";
    lines: InboundDetailPayload[];
  };
  onClose: () => void;
  onSubmit: (data: { supplier_id: string; order_date: string; ordering_cost: number; lines: InboundDetailPayload[] }) => Promise<void>;
}

function POFormModal({ title, suppliers, products, initial, onClose, onSubmit }: POFormProps) {
  const [supplierId, setSupplierId] = useState(initial?.supplier_id ?? suppliers[0]?.id ?? "");
  const [orderDate, setOrderDate] = useState(initial?.order_date ?? todayLocalISO());
  const [orderingCost, setOrderingCost] = useState<number | "">(initial?.ordering_cost ?? "");
  const [lines, setLines] = useState<InboundDetailPayload[]>(
    initial?.lines ?? [{ product_id: products[0]?.id ?? "", quantity_ordered: 1 }]
  );
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Produk yang sebenarnya dijual oleh supplier yang dipilih. Sebelumnya kita
  // tampilkan SEMUA produk — pemilik bisa keliru pilih produk supplier B saat
  // mau bikin PO ke supplier A. Sekarang dropdown hanya menampilkan produk
  // yang punya link di product_suppliers terhadap supplier yang dipilih.
  const [supplierProducts, setSupplierProducts] = useState<Product[]>(products);
  const [loadingProducts, setLoadingProducts] = useState(false);

  useEffect(() => {
    if (!supplierId) {
      setSupplierProducts([]);
      return;
    }
    setLoadingProducts(true);
    fetchProducts({ supplier_id: supplierId })
      .then(setSupplierProducts)
      .catch((err) => {
        console.error("[POForm] gagal load produk supplier:", err);
        setSupplierProducts([]);
      })
      .finally(() => setLoadingProducts(false));
  }, [supplierId]);

  // Saat supplier berubah dan ada line dengan produk yang tidak masuk daftar
  // supplier baru, reset baris tersebut ke produk pertama supplier baru.
  // Dilakukan setelah supplierProducts ter-update.
  useEffect(() => {
    if (supplierProducts.length === 0) return;
    const validIds = new Set(supplierProducts.map((p) => p.id));
    setLines((curr) =>
      curr.map((l) =>
        validIds.has(l.product_id)
          ? l
          : { ...l, product_id: supplierProducts[0].id }
      )
    );
  }, [supplierProducts]);

  // Helper: cari product object dari ID (untuk auto-fill cost_price)
  const findProduct = (pid: string) => supplierProducts.find((p) => p.id === pid);

  const addLine = () => {
    const firstProd = supplierProducts[0];
    setLines((l) => [...l, {
      product_id: firstProd?.id ?? "",
      quantity_ordered: 1,
      // Auto-fill harga dari cost_price produk (kalau ada). User bisa override.
      unit_cost: firstProd?.cost_price ?? null,
    }]);
  };
  const removeLine = (i: number) => setLines((l) => l.filter((_, idx) => idx !== i));
  const setLine = (i: number, field: keyof InboundDetailPayload, value: string | number) =>
    setLines((l) => l.map((line, idx) => {
      if (idx !== i) return line;
      const updated = { ...line, [field]: value };
      // Saat user pilih produk baru, auto-fill unit_cost dari cost_price produk
      // tersebut. User tetap bisa override kalau dapat harga khusus dari supplier.
      if (field === "product_id" && typeof value === "string") {
        const prod = findProduct(value);
        updated.unit_cost = prod?.cost_price ?? null;
      }
      return updated;
    }));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!supplierId || lines.length === 0) { setError("Pilih supplier dan tambahkan minimal satu produk."); return; }
    try {
      setSubmitting(true); setError(null);
      await onSubmit({
        supplier_id: supplierId,
        order_date: orderDate,
        ordering_cost: Number(orderingCost),
        lines: lines.map((l) => ({
          ...l,
          quantity_ordered: Number(l.quantity_ordered),
          unit_cost: l.unit_cost !== null && l.unit_cost !== undefined ? Number(l.unit_cost) : null,
        })),
      });
      onClose();
    } catch (err) { setError((err as Error).message); }
    finally { setSubmitting(false); }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={onClose}>
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-2xl w-full max-w-2xl max-h-[90vh] overflow-y-auto"
        onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100 dark:border-gray-700 sticky top-0 bg-white dark:bg-gray-800 z-10">
          <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100">{title}</h2>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-200">
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" /></svg>
          </button>
        </div>
        <form onSubmit={handleSubmit} className="px-6 py-5 space-y-4">
          {error && <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-700 rounded-lg p-3 text-sm text-red-700 dark:text-red-400">{error}</div>}
          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Supplier *</label>
              <select value={supplierId} onChange={(e) => setSupplierId(e.target.value)} className={inputCls} required>
                {suppliers.map((s) => <option key={s.id} value={s.id}>{s.name}</option>)}
              </select>
            </div>
            <div>
              <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Tanggal Order *</label>
              <input type="date" value={orderDate} onChange={(e) => setOrderDate(e.target.value)} className={inputCls} required />
            </div>
          </div>
          <div>
            <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Biaya Pesan (IDR) *</label>
            <input type="number" min={1} value={orderingCost}
              onChange={(e) => setOrderingCost(e.target.value === "" ? "" : Number(e.target.value))}
              placeholder="e.g. 50000" className={inputCls} required />
          </div>
          <div>
            <div className="flex items-center justify-between mb-2">
              <div>
                <label className="text-xs font-semibold text-gray-600 dark:text-gray-400">Item Produk *</label>
                {supplierId && !loadingProducts && (
                  <p className="text-[10px] text-gray-400 mt-0.5">
                    Hanya menampilkan produk yang dijual oleh supplier ini ({supplierProducts.length} produk)
                  </p>
                )}
              </div>
              <button type="button" onClick={addLine}
                disabled={supplierProducts.length === 0 || loadingProducts}
                className="text-xs text-blue-600 dark:text-blue-400 hover:text-blue-700 font-semibold flex items-center gap-1 disabled:opacity-40 disabled:cursor-not-allowed">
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
                <span className="w-32 text-center">Harga Beli/Unit</span>
                <span className="w-20 text-center">Qty</span>
                <span className="w-6" />
              </div>
            )}
            <div className="space-y-2">
              {lines.map((line, i) => {
                const prod = findProduct(line.product_id);
                const defaultCost = prod?.cost_price ?? null;
                const userOverride = line.unit_cost != null && defaultCost != null && Number(line.unit_cost) !== defaultCost;
                return (
                <div key={i} className="flex items-center gap-3">
                  <select value={line.product_id} onChange={(e) => setLine(i, "product_id", e.target.value)}
                    disabled={loadingProducts || supplierProducts.length === 0}
                    className="flex-1 min-w-0 border border-gray-200 dark:border-gray-600 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 disabled:opacity-60 truncate">
                    {loadingProducts && <option value="">Memuat produk supplier...</option>}
                    {!loadingProducts && supplierProducts.length === 0 && (
                      <option value="">Tidak ada produk terdaftar untuk supplier ini</option>
                    )}
                    {!loadingProducts && supplierProducts.map((p) => (
                      <option key={p.id} value={p.id}>[{p.sku}] {p.name}</option>
                    ))}
                  </select>
                  <div className="w-32 flex-shrink-0">
                    <input type="number" min={0} step={100}
                      value={line.unit_cost ?? ""}
                      onChange={(e) => setLine(i, "unit_cost", e.target.value === "" ? "" : Number(e.target.value))}
                      placeholder={defaultCost != null ? defaultCost.toLocaleString("id-ID") : "harga beli"}
                      title={defaultCost != null ? `Patokan: Rp ${defaultCost.toLocaleString("id-ID")}` : "Harga beli per unit (IDR)"}
                      className={`w-full border ${userOverride ? "border-amber-300 dark:border-amber-700" : "border-gray-200 dark:border-gray-600"} rounded-lg px-2 py-2 text-xs focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 text-right tabular-nums`}
                    />
                    {userOverride && (
                      <p className="text-[9px] text-amber-600 dark:text-amber-400 mt-0.5 leading-tight">
                        ≠ patokan {(defaultCost ?? 0).toLocaleString("id-ID")}
                      </p>
                    )}
                  </div>
                  <input type="number" min={1} value={line.quantity_ordered}
                    onChange={(e) => setLine(i, "quantity_ordered", e.target.value)}
                    className="w-20 flex-shrink-0 border border-gray-200 dark:border-gray-600 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 text-center tabular-nums" required />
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
                );
              })}
            </div>
          </div>
          <div className="flex justify-end gap-3 pt-1">
            <button type="button" onClick={onClose}
              className="px-4 py-2 text-sm text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors">Batal</button>
            <button type="submit" disabled={submitting}
              className="px-5 py-2 text-sm bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white rounded-lg font-medium transition-colors">
              {submitting ? "Menyimpan..." : "Simpan"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ── Arrived Date Modal ─────────────────────────────────────────────────────────

function ArrivedModal({ order, onClose, onConfirm }: {
  order: InboundOrder; onClose: () => void; onConfirm: (date: string) => Promise<void>;
}) {
  const [arrivalDate, setArrivalDate] = useState(todayLocalISO());
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setSubmitting(true); setError(null);
      await onConfirm(arrivalDate);
      onClose();
    } catch (err) { setError((err as Error).message); }
    finally { setSubmitting(false); }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={onClose}>
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-2xl w-full max-w-sm" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100 dark:border-gray-700">
          <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100">Tandai Tiba</h2>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-200">
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" /></svg>
          </button>
        </div>
        <form onSubmit={handleSubmit} className="px-6 py-5 space-y-4">
          {error && <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-700 rounded-lg p-3 text-sm text-red-700 dark:text-red-400">{error}</div>}
          <p className="text-sm text-gray-600 dark:text-gray-400">
            Pesanan dari <span className="font-semibold">{order.supplier?.name}</span> akan ditandai tiba dan stok akan diperbarui.
          </p>
          <div>
            <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Tanggal Tiba *</label>
            <input type="date" value={arrivalDate} onChange={(e) => setArrivalDate(e.target.value)} className={inputCls} required />
          </div>
          <div className="flex justify-end gap-3 pt-1">
            <button type="button" onClick={onClose}
              className="px-4 py-2 text-sm text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors">Batal</button>
            <button type="submit" disabled={submitting}
              className="px-5 py-2 text-sm bg-emerald-600 hover:bg-emerald-700 disabled:bg-emerald-400 text-white rounded-lg font-medium transition-colors">
              {submitting ? "Menyimpan..." : "Konfirmasi Tiba"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ── Main Page ──────────────────────────────────────────────────────────────────

// Key sessionStorage untuk hand-off data Reorder → Purchases.
const PENDING_PO_KEY = "pendingPOFromReorder";

interface PendingPOData {
  supplier_id: string;
  supplier_name: string;
  items: { product_id: string; quantity_ordered: number; product_name: string }[];
}

const PAGE_LIMIT = 25;

export default function PurchasesPage() {
  const [orders, setOrders] = useState<InboundOrder[]>([]);
  const [total, setTotal] = useState(0);
  const [skip, setSkip] = useState(0);
  const [products, setProducts] = useState<Product[]>([]);
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showCreateModal, setShowCreateModal] = useState(false);
  // Prefill state untuk PO yang datang dari halaman Reorder.
  const [prefillData, setPrefillData] = useState<PendingPOData | null>(null);
  const [editOrder, setEditOrder] = useState<InboundOrder | null>(null);
  const [arrivedOrder, setArrivedOrder] = useState<InboundOrder | null>(null);
  const [cancelConfirmId, setCancelConfirmId] = useState<string | null>(null);
  const [deleteConfirmId, setDeleteConfirmId] = useState<string | null>(null);
  const [updatingId, setUpdatingId] = useState<string | null>(null);

  const productMap = new Map(products.map((p) => [p.id, p]));

  const load = useCallback(async (newSkip = 0) => {
    try {
      setLoading(true); setError(null);
      const [page, prods, sups] = await Promise.all([
        fetchInboundPaged({ skip: newSkip, limit: PAGE_LIMIT }),
        products.length === 0 ? fetchProducts() : Promise.resolve(null),
        suppliers.length === 0 ? fetchSuppliers() : Promise.resolve(null),
      ]);
      setOrders(page.items);
      setTotal(page.total);
      setSkip(newSkip);
      if (prods) setProducts(prods);
      if (sups) setSuppliers(sups);
    } catch { setError("Gagal memuat data pembelian."); }
    finally { setLoading(false); }
  }, [products.length, suppliers.length]);

  useEffect(() => { load(0); }, []);  // eslint-disable-line react-hooks/exhaustive-deps

  const toast = useToast();

  // Auto-open Create PO modal jika ada data dari Reorder page (via sessionStorage).
  // Hanya jalan setelah products + suppliers ter-load (supaya modal siap).
  useEffect(() => {
    if (loading || products.length === 0 || suppliers.length === 0) return;
    const raw = sessionStorage.getItem(PENDING_PO_KEY);
    if (!raw) return;
    try {
      const data: PendingPOData = JSON.parse(raw);
      setPrefillData(data);
      setShowCreateModal(true);
      sessionStorage.removeItem(PENDING_PO_KEY);
      toast.info(`PO untuk ${data.supplier_name} sudah disiapkan dari saran pemesanan.`);
    } catch (err) {
      console.warn("[Purchases] Failed to parse pending PO data:", err);
      sessionStorage.removeItem(PENDING_PO_KEY);
    }
  }, [loading, products.length, suppliers.length, toast]);

  const markInTransit = async (order: InboundOrder) => {
    try {
      setUpdatingId(order.id);
      await updateInboundOrder(order.id, { status: "IN_TRANSIT" });
      await load(skip);
      toast.success(`PO ditandai sebagai 'In Transit'.`);
    } catch (err) {
      toast.error(`Gagal mengubah status: ${(err as Error).message}`);
    } finally {
      setUpdatingId(null);
    }
  };

  const deleteOrder = async (id: string) => {
    try {
      setUpdatingId(id);
      await deleteInboundOrder(id);
      setDeleteConfirmId(null);
      await load(skip);
      toast.success("Purchase Order berhasil dihapus.");
    } catch (err) {
      toast.error(`Gagal menghapus: ${(err as Error).message}`);
    } finally {
      setUpdatingId(null);
    }
  };

  const cancelOrder = async (order: InboundOrder) => {
    try {
      setUpdatingId(order.id);
      await updateInboundOrder(order.id, { status: "CANCELLED" });
      setCancelConfirmId(null);
      await load(skip);
      toast.success("Purchase Order dibatalkan.");
    } catch (err) {
      toast.error(`Gagal membatalkan: ${(err as Error).message}`);
    } finally {
      setUpdatingId(null);
    }
  };

  const formatDate = (d: string) =>
    new Date(d).toLocaleDateString("id-ID", { day: "numeric", month: "short", year: "numeric" });

  const activeCount = orders.filter((o) => o.status === "PENDING" || o.status === "IN_TRANSIT").length;
  const inTransitCount = orders.filter((o) => o.status === "IN_TRANSIT").length;

  return (
    <div className="min-h-full">
      <div className="bg-white dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700 px-6 py-4 flex items-center justify-between sticky top-0 z-10">
        <div className="flex items-center gap-3">
          <h1 className="text-lg font-bold text-gray-900 dark:text-gray-100">Purchases</h1>
          {activeCount > 0 && (
            <span className="text-xs bg-amber-100 dark:bg-amber-900/40 text-amber-700 dark:text-amber-400 font-semibold px-2 py-0.5 rounded-full">
              {activeCount} aktif
            </span>
          )}
          {inTransitCount > 0 && (
            <span className="text-xs bg-blue-100 dark:bg-blue-900/40 text-blue-700 dark:text-blue-400 font-semibold px-2 py-0.5 rounded-full">
              {inTransitCount} dikirim
            </span>
          )}
        </div>
        <button onClick={() => setShowCreateModal(true)}
          className="flex items-center gap-2 text-sm bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-lg font-medium transition-colors">
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
          </svg>
          Buat Purchase Order
        </button>
      </div>

      <div className="px-6 py-6 space-y-4">
        {error && (
          <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-xl p-4 text-sm text-red-700 dark:text-red-400">{error}</div>
        )}

        <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-100 dark:border-gray-700 overflow-hidden">
          {loading ? (
            <div className="flex items-center justify-center h-40 text-gray-400 dark:text-gray-500 text-sm">Memuat data...</div>
          ) : orders.length === 0 ? (
            <div className="flex flex-col items-center justify-center h-48 text-gray-400 dark:text-gray-500 gap-2">
              <svg className="w-10 h-10 text-gray-200 dark:text-gray-600" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M16 11V7a4 4 0 00-8 0v4M5 9h14l1 12H4L5 9z" />
              </svg>
              <p className="text-sm">Belum ada purchase order.</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="bg-gray-50 dark:bg-gray-700 border-b border-gray-100 dark:border-gray-700">
                    <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Tgl Order</th>
                    <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Supplier</th>
                    <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Item</th>
                    <th className="px-4 py-3 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Biaya Pesan</th>
                    <th className="px-4 py-3 text-center text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Status</th>
                    <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Tgl Tiba</th>
                    <th className="px-4 py-3"></th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-50 dark:divide-gray-700">
                  {orders.map((order) => (
                    <tr key={order.id} className="hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors">
                      <td className="px-4 py-3 text-xs text-gray-500 dark:text-gray-400 whitespace-nowrap tabular-nums">
                        {formatDate(order.order_date)}
                      </td>
                      <td className="px-4 py-3 font-medium text-gray-800 dark:text-gray-200">{order.supplier?.name ?? "–"}</td>
                      <td className="px-4 py-3 text-xs text-gray-500 dark:text-gray-400 max-w-xs">
                        {order.details.map((d, i) => (
                          <span key={d.id}>
                            {i > 0 && ", "}
                            <span className="font-mono">{productMap.get(d.product_id)?.sku ?? "–"}</span>
                            {" ×"}{d.quantity_ordered}
                          </span>
                        ))}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-gray-600 dark:text-gray-300 text-xs whitespace-nowrap">
                        {formatIDR(order.ordering_cost)}
                      </td>
                      <td className="px-4 py-3 text-center">
                        <span className={`text-xs px-2 py-0.5 rounded font-semibold ${STATUS_STYLES[order.status] ?? "bg-gray-100 text-gray-600"}`}>
                          {STATUS_LABELS[order.status] ?? order.status}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-xs text-gray-500 dark:text-gray-400 whitespace-nowrap">
                        {order.arrival_date ? formatDate(order.arrival_date) : "–"}
                      </td>
                      <td className="px-4 py-3 text-right">
                        {order.status === "CANCELLED" && (
                          deleteConfirmId === order.id ? (
                            <span className="flex items-center justify-end gap-1.5">
                              <button onClick={() => deleteOrder(order.id)} disabled={updatingId === order.id}
                                className="text-xs px-2 py-1 bg-red-600 hover:bg-red-700 text-white rounded font-semibold disabled:opacity-50">
                                {updatingId === order.id ? "..." : "Hapus"}
                              </button>
                              <button onClick={() => setDeleteConfirmId(null)}
                                className="text-xs px-2 py-1 border border-gray-200 dark:border-gray-600 rounded text-gray-500 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-700">
                                Tidak
                              </button>
                            </span>
                          ) : (
                            <button onClick={() => setDeleteConfirmId(order.id)}
                              className="text-xs text-red-400 hover:text-red-600 dark:hover:text-red-300 transition-colors px-1">
                              Hapus
                            </button>
                          )
                        )}
                        {(order.status === "PENDING" || order.status === "IN_TRANSIT") && (
                          cancelConfirmId === order.id ? (
                            <span className="flex items-center justify-end gap-1.5">
                              <button onClick={() => cancelOrder(order)} disabled={updatingId === order.id}
                                className="text-xs px-2 py-1 bg-red-500 hover:bg-red-600 text-white rounded font-semibold disabled:opacity-50">
                                {updatingId === order.id ? "..." : "Batalkan"}
                              </button>
                              <button onClick={() => setCancelConfirmId(null)}
                                className="text-xs px-2 py-1 border border-gray-200 dark:border-gray-600 rounded text-gray-500 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-700">
                                Tidak
                              </button>
                            </span>
                          ) : order.status === "PENDING" ? (
                            <span className="flex items-center justify-end gap-2">
                              <button
                                onClick={() => markInTransit(order)}
                                disabled={updatingId === order.id}
                                className="text-xs px-3 py-1.5 bg-blue-50 dark:bg-blue-900/30 hover:bg-blue-100 dark:hover:bg-blue-900/50 text-blue-700 dark:text-blue-400 rounded-lg font-semibold transition-colors whitespace-nowrap disabled:opacity-50">
                                {updatingId === order.id ? "..." : "Tandai Dikirim"}
                              </button>
                              <button onClick={() => setEditOrder(order)}
                                className="text-xs px-2.5 py-1.5 border border-gray-200 dark:border-gray-600 text-gray-500 dark:text-gray-400 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors">
                                Edit
                              </button>
                              <button onClick={() => setCancelConfirmId(order.id)}
                                className="text-xs text-gray-400 hover:text-gray-600 dark:hover:text-gray-200 transition-colors px-1">
                                Batalkan
                              </button>
                              <button onClick={() => setDeleteConfirmId(order.id)}
                                className="text-xs text-red-400 hover:text-red-600 dark:hover:text-red-300 transition-colors px-1">
                                Hapus
                              </button>
                            </span>
                          ) : (
                            /* IN_TRANSIT */
                            <span className="flex items-center justify-end gap-2">
                              <button onClick={() => setArrivedOrder(order)}
                                className="text-xs px-3 py-1.5 bg-emerald-50 dark:bg-emerald-900/30 hover:bg-emerald-100 dark:hover:bg-emerald-900/50 text-emerald-700 dark:text-emerald-400 rounded-lg font-semibold transition-colors whitespace-nowrap">
                                Tandai Tiba
                              </button>
                              <button onClick={() => setCancelConfirmId(order.id)}
                                className="text-xs text-red-400 hover:text-red-600 dark:hover:text-red-300 transition-colors px-1">
                                Batalkan
                              </button>
                            </span>
                          )
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          {/* Pagination */}
          {!loading && total > PAGE_LIMIT && (
            <div className="flex items-center justify-between mt-4 px-1">
              <p className="text-xs text-gray-500 dark:text-gray-400">
                Menampilkan {skip + 1}–{Math.min(skip + PAGE_LIMIT, total)} dari {total.toLocaleString("id-ID")} PO
              </p>
              <div className="flex items-center gap-1">
                <button
                  onClick={() => load(Math.max(0, skip - PAGE_LIMIT))}
                  disabled={skip === 0}
                  className="px-3 py-1 text-xs rounded border border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
                >
                  ← Sebelumnya
                </button>
                <span className="text-xs px-3 py-1 text-gray-500 dark:text-gray-400">
                  Halaman {Math.floor(skip / PAGE_LIMIT) + 1} dari {Math.ceil(total / PAGE_LIMIT)}
                </span>
                <button
                  onClick={() => load(skip + PAGE_LIMIT)}
                  disabled={skip + PAGE_LIMIT >= total}
                  className="px-3 py-1 text-xs rounded border border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-300 hover:bg-gray-50 dark:hover:bg-gray-700 disabled:opacity-40 disabled:cursor-not-allowed transition-colors"
                >
                  Berikutnya →
                </button>
              </div>
            </div>
          )}
        </div>
      </div>

      {/* Create PO Modal — bisa dengan prefill data dari halaman Reorder */}
      {showCreateModal && suppliers.length > 0 && products.length > 0 && (
        <POFormModal
          title={prefillData ? `Buat PO untuk ${prefillData.supplier_name}` : "Buat Purchase Order"}
          suppliers={suppliers}
          products={products}
          initial={prefillData ? {
            supplier_id: prefillData.supplier_id,
            order_date: todayLocalISO(),
            ordering_cost: "",
            lines: prefillData.items.map((it) => ({
              product_id: it.product_id,
              quantity_ordered: it.quantity_ordered,
            })),
          } : undefined}
          onClose={() => { setShowCreateModal(false); setPrefillData(null); }}
          onSubmit={async ({ supplier_id, order_date, ordering_cost, lines }) => {
            await createInboundOrder({ supplier_id, order_date, ordering_cost, status: "PENDING", details: lines });
            await load(skip);
            setPrefillData(null);
            toast.success(prefillData
              ? `PO untuk ${prefillData.supplier_name} berhasil dibuat dengan ${lines.length} item.`
              : "Purchase Order berhasil dibuat.");
          }}
        />
      )}

      {/* Edit PO Modal */}
      {editOrder && suppliers.length > 0 && products.length > 0 && (
        <POFormModal
          title="Edit Purchase Order"
          suppliers={suppliers}
          products={products}
          initial={{
            supplier_id: editOrder.supplier_id,
            order_date: editOrder.order_date,
            ordering_cost: editOrder.ordering_cost,
            lines: editOrder.details.map((d) => ({ product_id: d.product_id, quantity_ordered: d.quantity_ordered })),
          }}
          onClose={() => setEditOrder(null)}
          onSubmit={async ({ supplier_id, order_date, ordering_cost, lines }) => {
            await editInboundOrder(editOrder.id, { supplier_id, order_date, ordering_cost, status: "PENDING", details: lines });
            setEditOrder(null);
            await load(skip);
          }}
        />
      )}

      {/* Arrived Date Modal */}
      {arrivedOrder && (
        <ArrivedModal
          order={arrivedOrder}
          onClose={() => setArrivedOrder(null)}
          onConfirm={async (date) => {
            await updateInboundOrder(arrivedOrder.id, { status: "ARRIVED", arrival_date: date });
            await load(skip);
          }}
        />
      )}
    </div>
  );
}
