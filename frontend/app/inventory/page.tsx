"use client";

import { useCallback, useEffect, useState } from "react";
import {
  fetchProducts,
  fetchCategories,
  fetchSuppliers,
  createProduct,
  updateProduct,
  deleteProduct,
  adjustStock,
  fetchProductSuppliers,
  addProductSupplier,
  removeProductSupplier,
  setProductSupplierPrimary,
  type Product,
  type Category,
  type Supplier,
  type ProductCreatePayload,
  type ProductSupplierLink,
} from "@/lib/api";
import { abcBadge, formatIDR } from "@/lib/ui";

// ── Add Product Modal ─────────────────────────────────────────────────────────

interface AddProductModalProps {
  categories: Category[];
  suppliers: Supplier[];
  onClose: () => void;
  onSuccess: () => void;
}

function AddProductModal({ categories, suppliers, onClose, onSuccess }: AddProductModalProps) {
  const [form, setForm] = useState<ProductCreatePayload>({
    sku: "",
    name: "",
    category_id: categories[0]?.id ?? "",
    unit_price: 0,
    holding_cost: 0,
    current_stock: 0,
  });
  // Supplier utama optional — bisa dilewati kalau pemilik belum tahu suppliernya
  // saat tambah produk. Bisa ditambahkan belakangan via tab "Pemasok" di tabel.
  const [primarySupplierId, setPrimarySupplierId] = useState<string>("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const set = (field: keyof ProductCreatePayload, value: string | number) =>
    setForm((f) => ({ ...f, [field]: value }));

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.sku || !form.name || !form.category_id) {
      setError("SKU, nama, dan kategori wajib diisi.");
      return;
    }
    try {
      setSubmitting(true);
      setError(null);
      const newProduct = await createProduct({
        ...form,
        unit_price: Number(form.unit_price),
        holding_cost: Number(form.holding_cost),
        current_stock: Number(form.current_stock),
      });
      // Kalau pemilik pilih supplier utama, langsung link.
      // Kalau gagal link (mis. supplier sudah dihapus), produk tetap berhasil
      // dibuat — tampilkan warning tapi tidak hentikan flow.
      if (primarySupplierId) {
        try {
          await addProductSupplier(newProduct.id, {
            supplier_id: primarySupplierId,
            is_primary: 1,
          });
        } catch (linkErr) {
          console.warn("[AddProduct] Gagal link ke supplier:", linkErr);
          setError(`Produk berhasil dibuat tapi gagal di-assign ke supplier: ${(linkErr as Error).message}. Coba assign manual via menu Pemasok.`);
          // Jangan close modal supaya user lihat warning
          setSubmitting(false);
          onSuccess();  // refresh list supaya produk baru muncul
          return;
        }
      }
      onSuccess();
      onClose();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSubmitting(false);
    }
  };

  const inputCls = "w-full border border-gray-200 dark:border-gray-600 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-400 dark:placeholder-gray-500";

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={onClose}>
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-2xl w-full max-w-xl" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100 dark:border-gray-700">
          <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100">Tambah Produk Baru</h2>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-200">
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        <form onSubmit={handleSubmit} className="px-6 py-5 space-y-4">
          {error && (
            <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-700 rounded-lg p-3 text-sm text-red-700 dark:text-red-400">{error}</div>
          )}

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">SKU *</label>
              <input type="text" value={form.sku} onChange={(e) => set("sku", e.target.value)}
                placeholder="e.g. PRD-019" className={inputCls} required />
            </div>
            <div>
              <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Kategori *</label>
              <select value={form.category_id} onChange={(e) => set("category_id", e.target.value)}
                className={inputCls} required>
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>{c.name}</option>
                ))}
              </select>
            </div>
          </div>

          <div>
            <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Nama Produk *</label>
            <input type="text" value={form.name} onChange={(e) => set("name", e.target.value)}
              placeholder="e.g. Wajan Anti Lengket 28cm" className={inputCls} required />
          </div>

          <div className="grid grid-cols-3 gap-4">
            <div>
              <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Harga Satuan (IDR) *</label>
              <input type="number" min={1} value={form.unit_price || ""} onChange={(e) => set("unit_price", e.target.value)}
                placeholder="50000" className={inputCls} required />
            </div>
            <div>
              <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Holding Cost/Unit *</label>
              <input type="number" min={1} value={form.holding_cost || ""} onChange={(e) => set("holding_cost", e.target.value)}
                placeholder="5000" className={inputCls} required />
            </div>
            <div>
              <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Stok Awal</label>
              <input type="number" min={0} value={form.current_stock} onChange={(e) => set("current_stock", e.target.value)}
                className={inputCls} />
            </div>
          </div>

          {/* Supplier Utama — opsional, bisa di-skip dan diisi nanti */}
          <div>
            <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">
              Supplier Utama <span className="font-normal text-gray-400">(opsional)</span>
            </label>
            <select
              value={primarySupplierId}
              onChange={(e) => setPrimarySupplierId(e.target.value)}
              className={inputCls}
            >
              <option value="">— Tidak ada (isi nanti via menu Pemasok) —</option>
              {suppliers.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name} {s.origin_country ? `(${s.origin_country})` : ""}
                </option>
              ))}
            </select>
            {primarySupplierId && (
              <p className="text-[10px] text-blue-600 dark:text-blue-400 mt-1">
                ★ Akan ditandai sebagai supplier utama untuk perhitungan ROP & saran pemesanan.
              </p>
            )}
          </div>

          <div className="flex justify-end gap-3 pt-2">
            <button type="button" onClick={onClose}
              className="px-4 py-2 text-sm text-gray-600 dark:text-gray-300 hover:text-gray-800 dark:hover:text-gray-100 border border-gray-200 dark:border-gray-600 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors">
              Batal
            </button>
            <button type="submit" disabled={submitting}
              className="px-5 py-2 text-sm bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white rounded-lg font-medium transition-colors">
              {submitting ? "Menyimpan..." : "Simpan Produk"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ── Edit Product Modal ────────────────────────────────────────────────────────

function EditProductModal({ product, categories, onClose, onSuccess }: {
  product: Product; categories: Category[]; onClose: () => void; onSuccess: () => void;
}) {
  const [form, setForm] = useState({
    name: product.name,
    category_id: product.category_id,
    unit_price: product.unit_price,
    holding_cost: product.holding_cost,
    current_stock: product.current_stock,
  });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = (k: string, v: string | number) => setForm(f => ({ ...f, [k]: v }));
  const inputCls = "w-full border border-gray-200 dark:border-gray-600 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100";

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setSubmitting(true); setError(null);
      // current_stock SENGAJA tidak dikirim — perubahan stok harus lewat
      // tombol Adjust Stock (yang punya audit trail via /products/{id}/adjust-stock).
      const { current_stock: _ignored, ...metadata } = form;
      await updateProduct(product.id, { ...metadata, unit_price: Number(form.unit_price), holding_cost: Number(form.holding_cost) });
      onSuccess(); onClose();
    } catch (err) { setError((err as Error).message); }
    finally { setSubmitting(false); }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={onClose}>
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-2xl w-full max-w-xl" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100 dark:border-gray-700">
          <div>
            <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100">Edit Produk</h2>
            <p className="text-xs text-gray-400 dark:text-gray-500 mt-0.5">{product.sku}</p>
          </div>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-200">
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" /></svg>
          </button>
        </div>
        <form onSubmit={handleSubmit} className="px-6 py-5 space-y-4">
          {error && <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-700 rounded-lg p-3 text-sm text-red-700 dark:text-red-400">{error}</div>}
          <div>
            <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Nama Produk *</label>
            <input type="text" value={form.name} onChange={e => set("name", e.target.value)} className={inputCls} required />
          </div>
          <div>
            <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Kategori *</label>
            <select value={form.category_id} onChange={e => set("category_id", e.target.value)} className={inputCls}>
              {categories.map(c => <option key={c.id} value={c.id}>{c.name}</option>)}
            </select>
          </div>
          <div className="grid grid-cols-3 gap-4">
            <div>
              <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Harga Satuan</label>
              <input type="number" min={1} value={form.unit_price} onChange={e => set("unit_price", e.target.value)} className={inputCls} required />
            </div>
            <div>
              <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Holding Cost</label>
              <input type="number" min={1} value={form.holding_cost} onChange={e => set("holding_cost", e.target.value)} className={inputCls} required />
            </div>
            <div>
              <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Stok (read-only)</label>
              <input type="number" value={product.current_stock} disabled className={`${inputCls} bg-gray-100 dark:bg-gray-800 cursor-not-allowed`} title="Gunakan tombol Adjust Stock untuk mengubah stok (menjaga audit trail)" />
            </div>
          </div>
          <div className="flex justify-end gap-3 pt-1">
            <button type="button" onClick={onClose} className="px-4 py-2 text-sm border border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-300 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors">Batal</button>
            <button type="submit" disabled={submitting} className="px-5 py-2 text-sm bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white rounded-lg font-medium transition-colors">{submitting ? "Menyimpan..." : "Simpan"}</button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ── Stock Adjust Modal ────────────────────────────────────────────────────────

function StockAdjustModal({ product, onClose, onSuccess }: {
  product: Product; onClose: () => void; onSuccess: () => void;
}) {
  const [adjustment, setAdjustment] = useState(0);
  const [reason, setReason] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const newStock = product.current_stock + adjustment;
  const inputCls = "w-full border border-gray-200 dark:border-gray-600 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100";

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (adjustment === 0) { setError("Penyesuaian tidak boleh 0."); return; }
    if (newStock < 0) { setError("Stok tidak boleh negatif."); return; }
    try {
      setSubmitting(true); setError(null);
      await adjustStock(product.id, adjustment, reason);
      onSuccess(); onClose();
    } catch (err) { setError((err as Error).message); }
    finally { setSubmitting(false); }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={onClose}>
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-2xl w-full max-w-md" onClick={e => e.stopPropagation()}>
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100 dark:border-gray-700">
          <div>
            <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100">Sesuaikan Stok</h2>
            <p className="text-xs text-gray-400 dark:text-gray-500 mt-0.5">{product.sku} — {product.name}</p>
          </div>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-200">
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" /></svg>
          </button>
        </div>
        <form onSubmit={handleSubmit} className="px-6 py-5 space-y-4">
          {error && <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-700 rounded-lg p-3 text-sm text-red-700 dark:text-red-400">{error}</div>}
          <div className="bg-gray-50 dark:bg-gray-700/60 rounded-lg px-4 py-3 flex items-center justify-between">
            <span className="text-sm text-gray-500 dark:text-gray-400">Stok saat ini</span>
            <span className="text-lg font-bold text-gray-800 dark:text-gray-200 tabular-nums">{product.current_stock.toLocaleString("id-ID")}</span>
          </div>
          <div>
            <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">
              Penyesuaian <span className="font-normal text-gray-400">(positif = tambah, negatif = kurangi)</span>
            </label>
            <input type="number" value={adjustment}
              onChange={e => setAdjustment(Number(e.target.value))}
              className={inputCls} placeholder="e.g. -5 atau +20" />
          </div>
          {adjustment !== 0 && (
            <div className={`rounded-lg px-4 py-2 flex items-center justify-between text-sm ${newStock < 0 ? "bg-red-50 dark:bg-red-900/20" : "bg-emerald-50 dark:bg-emerald-900/20"}`}>
              <span className="text-gray-500 dark:text-gray-400">Stok baru</span>
              <span className={`font-bold tabular-nums ${newStock < 0 ? "text-red-600 dark:text-red-400" : "text-emerald-700 dark:text-emerald-400"}`}>{newStock.toLocaleString("id-ID")}</span>
            </div>
          )}
          <div>
            <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Alasan <span className="font-normal">(opsional)</span></label>
            <input type="text" value={reason} onChange={e => setReason(e.target.value)}
              placeholder="e.g. Stock opname, retur barang rusak..." className={inputCls} />
          </div>
          <div className="flex justify-end gap-3 pt-1">
            <button type="button" onClick={onClose} className="px-4 py-2 text-sm border border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-300 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors">Batal</button>
            <button type="submit" disabled={submitting || adjustment === 0 || newStock < 0}
              className="px-5 py-2 text-sm bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white rounded-lg font-medium transition-colors">
              {submitting ? "Menyimpan..." : "Simpan"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ── Delete Confirm ────────────────────────────────────────────────────────────

function DeleteProductConfirm({ product, onClose, onSuccess }: {
  product: Product; onClose: () => void; onSuccess: () => void;
}) {
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const handleDelete = async () => {
    try { setDeleting(true); await deleteProduct(product.id); onSuccess(); onClose(); }
    catch (err) { setError((err as Error).message); setDeleting(false); }
  };
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={onClose}>
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-2xl w-full max-w-sm p-6 space-y-4" onClick={e => e.stopPropagation()}>
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-full bg-red-100 dark:bg-red-900/30 flex items-center justify-center flex-shrink-0">
            <svg className="w-5 h-5 text-red-600 dark:text-red-400" fill="none" stroke="currentColor" viewBox="0 0 24 24"><path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" /></svg>
          </div>
          <div>
            <p className="text-sm font-semibold text-gray-900 dark:text-gray-100">Hapus Produk</p>
            <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">Hapus <span className="font-medium">{product.name}</span>? Semua data penjualan terkait juga akan terhapus.</p>
          </div>
        </div>
        {error && <p className="text-xs text-red-500">{error}</p>}
        <div className="flex justify-end gap-3">
          <button onClick={onClose} className="px-4 py-2 text-sm border border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-300 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors">Batal</button>
          <button onClick={handleDelete} disabled={deleting} className="px-4 py-2 text-sm bg-red-600 hover:bg-red-700 disabled:bg-red-400 text-white rounded-lg font-medium transition-colors">{deleting ? "Menghapus..." : "Hapus"}</button>
        </div>
      </div>
    </div>
  );
}

// ── Product Suppliers Modal ───────────────────────────────────────────────────

function ProductSuppliersModal({
  product,
  onClose,
}: {
  product: Product;
  onClose: () => void;
}) {
  const [links, setLinks] = useState<ProductSupplierLink[]>([]);
  const [allSuppliers, setAllSuppliers] = useState<Supplier[]>([]);
  const [loading, setLoading] = useState(true);
  const [adding, setAdding] = useState(false);
  const [selectedSupplierId, setSelectedSupplierId] = useState("");
  const [isPrimary, setIsPrimary] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  const reload = async () => {
    setLoading(true);
    try {
      const [l, s] = await Promise.all([
        fetchProductSuppliers(product.id),
        fetchSuppliers(),
      ]);
      setLinks(l);
      setAllSuppliers(s);
      const linked = new Set(l.map((x) => x.supplier_id));
      const unlinked = s.filter((s) => !linked.has(s.id));
      setSelectedSupplierId(unlinked[0]?.id ?? "");
    } catch {
      setError("Gagal memuat data pemasok.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { reload(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const linkedIds = new Set(links.map((l) => l.supplier_id));
  const availableSuppliers = allSuppliers.filter((s) => !linkedIds.has(s.id));

  const handleAdd = async () => {
    if (!selectedSupplierId) return;
    try {
      setSaving(true);
      setError(null);
      await addProductSupplier(product.id, {
        supplier_id: selectedSupplierId,
        is_primary: isPrimary && links.length === 0 ? 1 : isPrimary ? 1 : 0,
      });
      await reload();
      setAdding(false);
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSaving(false);
    }
  };

  const handleSetPrimary = async (supplierId: string) => {
    try {
      setError(null);
      await setProductSupplierPrimary(product.id, supplierId);
      setLinks((prev) =>
        prev.map((l) => ({ ...l, is_primary: l.supplier_id === supplierId ? 1 : 0 }))
      );
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const handleRemove = async (supplierId: string) => {
    try {
      setError(null);
      await removeProductSupplier(product.id, supplierId);
      setLinks((prev) => prev.filter((l) => l.supplier_id !== supplierId));
      setAllSuppliers((prev) => prev); // keep list intact
      const remaining = links.filter((l) => l.supplier_id !== supplierId);
      const unlinked = allSuppliers.filter(
        (s) => !new Set(remaining.map((l) => l.supplier_id)).has(s.id)
      );
      setSelectedSupplierId(unlinked[0]?.id ?? "");
    } catch (err) {
      setError((err as Error).message);
    }
  };

  const selectCls = "w-full border border-gray-200 dark:border-gray-600 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100";

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={onClose}>
      <div
        className="bg-white dark:bg-gray-800 rounded-2xl shadow-2xl w-full max-w-lg max-h-[85vh] flex flex-col"
        onClick={(e) => e.stopPropagation()}
      >
        {/* Header */}
        <div className="flex items-start justify-between px-6 py-4 border-b border-gray-100 dark:border-gray-700 flex-shrink-0">
          <div>
            <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100">
              Pemasok — {product.name}
            </h2>
            <p className="text-xs text-gray-400 dark:text-gray-500 mt-0.5 font-mono">{product.sku}</p>
          </div>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-200 flex-shrink-0">
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        {/* Content */}
        <div className="flex-1 overflow-y-auto px-6 py-4 space-y-3">
          {error && (
            <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-700 rounded-lg p-3 text-xs text-red-700 dark:text-red-400">
              {error}
            </div>
          )}

          {loading ? (
            <div className="flex items-center justify-center h-24 text-gray-400 text-sm">Memuat...</div>
          ) : links.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-6 gap-2 text-gray-400 dark:text-gray-500">
              <svg className="w-8 h-8 opacity-40" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5}
                  d="M17 20h5v-2a3 3 0 00-5.356-1.857M17 20H7m10 0v-2c0-.656-.126-1.283-.356-1.857M7 20H2v-2a3 3 0 015.356-1.857M7 20v-2c0-.656.126-1.283.356-1.857m0 0a5.002 5.002 0 019.288 0M15 7a3 3 0 11-6 0 3 3 0 016 0z" />
              </svg>
              <p className="text-sm">Belum ada pemasok terhubung.</p>
            </div>
          ) : (
            <div className="space-y-2">
              {links.map((link) => (
                <div
                  key={link.supplier_id}
                  className={`flex items-center justify-between rounded-lg border px-4 py-3 ${
                    link.is_primary
                      ? "border-blue-200 dark:border-blue-700 bg-blue-50 dark:bg-blue-900/20"
                      : "border-gray-100 dark:border-gray-700 bg-gray-50 dark:bg-gray-700/40"
                  }`}
                >
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="text-sm font-medium text-gray-800 dark:text-gray-200 truncate">
                        {link.supplier?.name ?? "—"}
                      </span>
                      {link.is_primary === 1 && (
                        <span className="inline-flex items-center gap-1 text-[10px] font-bold bg-blue-100 dark:bg-blue-900/40 text-blue-700 dark:text-blue-300 px-1.5 py-0.5 rounded">
                          ★ Utama
                        </span>
                      )}
                    </div>
                    <p className="text-xs text-gray-400 dark:text-gray-500 mt-0.5">
                      {link.supplier?.origin_country} · Lead time {link.supplier?.lead_time_avg} hari
                    </p>
                  </div>
                  <div className="flex items-center gap-2 ml-3 flex-shrink-0">
                    {link.is_primary !== 1 && (
                      <button
                        onClick={() => handleSetPrimary(link.supplier_id)}
                        className="text-xs text-blue-500 hover:text-blue-700 dark:hover:text-blue-300 font-medium hover:underline"
                      >
                        Jadikan Utama
                      </button>
                    )}
                    <button
                      onClick={() => handleRemove(link.supplier_id)}
                      className="text-xs text-red-400 hover:text-red-600 dark:hover:text-red-300 font-medium hover:underline"
                    >
                      Hapus
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}

          {/* Add supplier form */}
          {adding ? (
            <div className="border border-dashed border-gray-200 dark:border-gray-600 rounded-lg p-4 space-y-3">
              <p className="text-xs font-semibold text-gray-600 dark:text-gray-400">Tambah Pemasok</p>
              {availableSuppliers.length === 0 ? (
                <p className="text-xs text-gray-400 dark:text-gray-500">Semua pemasok sudah terhubung ke produk ini.</p>
              ) : (
                <>
                  <select
                    value={selectedSupplierId}
                    onChange={(e) => setSelectedSupplierId(e.target.value)}
                    className={selectCls}
                  >
                    {availableSuppliers.map((s) => (
                      <option key={s.id} value={s.id}>
                        {s.name} ({s.origin_country}, {s.lead_time_avg} hari)
                      </option>
                    ))}
                  </select>
                  <label className="flex items-center gap-2 text-sm text-gray-600 dark:text-gray-300 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={isPrimary}
                      onChange={(e) => setIsPrimary(e.target.checked)}
                      className="rounded border-gray-300 text-blue-600 focus:ring-blue-500"
                    />
                    Jadikan pemasok utama
                  </label>
                  <div className="flex gap-2">
                    <button
                      onClick={handleAdd}
                      disabled={saving || !selectedSupplierId}
                      className="px-4 py-1.5 text-xs bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white rounded-lg font-medium transition-colors"
                    >
                      {saving ? "Menyimpan..." : "Tambah"}
                    </button>
                    <button
                      onClick={() => { setAdding(false); setError(null); }}
                      className="px-4 py-1.5 text-xs border border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-300 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
                    >
                      Batal
                    </button>
                  </div>
                </>
              )}
            </div>
          ) : (
            availableSuppliers.length > 0 && (
              <button
                onClick={() => setAdding(true)}
                className="w-full flex items-center justify-center gap-2 text-xs text-blue-600 dark:text-blue-400 border border-dashed border-blue-300 dark:border-blue-700 rounded-lg py-2.5 hover:bg-blue-50 dark:hover:bg-blue-900/20 transition-colors font-medium"
              >
                <svg className="w-3.5 h-3.5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
                </svg>
                Tambah Pemasok
              </button>
            )
          )}
        </div>

        {/* Footer */}
        <div className="px-6 py-3 border-t border-gray-100 dark:border-gray-700 flex-shrink-0">
          <button
            onClick={onClose}
            className="w-full py-2 text-sm border border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-300 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
          >
            Tutup
          </button>
        </div>
      </div>
    </div>
  );
}

// ── Main Page ─────────────────────────────────────────────────────────────────

const PAGE_SIZE = 25;
type SortCol = "sku" | "name" | "abc" | "stock" | "price";

export default function InventoryPage() {
  const [products, setProducts] = useState<Product[]>([]);
  const [categories, setCategories] = useState<Category[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showModal, setShowModal] = useState(false);
  const [search, setSearch] = useState("");
  const [filterABC, setFilterABC] = useState<string>("all");
  const [filterCategory, setFilterCategory] = useState<string>("all");
  const [editing, setEditing] = useState<Product | null>(null);
  const [adjusting, setAdjusting] = useState<Product | null>(null);
  const [deletingProduct, setDeletingProduct] = useState<Product | null>(null);
  const [managingSuppliers, setManagingSuppliers] = useState<Product | null>(null);
  const [sortCol, setSortCol] = useState<SortCol>("sku");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("asc");
  const [page, setPage] = useState(1);
  // Suppliers untuk dropdown di Add Product Modal — di-fetch sekali saat mount.
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);

  const handleSort = (col: SortCol) => {
    if (sortCol === col) setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    else { setSortCol(col); setSortDir("asc"); }
    setPage(1);
  };

  const load = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      const [prods, cats, sups] = await Promise.all([
        fetchProducts(), fetchCategories(), fetchSuppliers(),
      ]);
      setProducts(prods);
      setCategories(cats);
      setSuppliers(sups);
    } catch {
      setError("Gagal memuat data produk.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const filtered = products.filter((p) => {
    const matchSearch =
      p.name.toLowerCase().includes(search.toLowerCase()) ||
      p.sku.toLowerCase().includes(search.toLowerCase());
    const matchABC = filterABC === "all" || p.abc_category === filterABC;
    const matchCategory = filterCategory === "all" || p.category_id === filterCategory;
    return matchSearch && matchABC && matchCategory;
  });

  const sorted = [...filtered].sort((a, b) => {
    let cmp = 0;
    if (sortCol === "sku")   cmp = a.sku.localeCompare(b.sku);
    if (sortCol === "name")  cmp = a.name.localeCompare(b.name);
    if (sortCol === "abc")   cmp = (a.abc_category ?? "").localeCompare(b.abc_category ?? "");
    if (sortCol === "stock") cmp = a.current_stock - b.current_stock;
    if (sortCol === "price") cmp = a.unit_price - b.unit_price;
    return sortDir === "asc" ? cmp : -cmp;
  });

  const totalPages = Math.max(1, Math.ceil(sorted.length / PAGE_SIZE));
  const paginated = sorted.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  return (
    <div className="min-h-full">
      {/* Page header */}
      <div className="bg-white dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700 px-6 py-4 flex items-center justify-between sticky top-0 z-10">
        <h1 className="text-lg font-bold text-gray-900 dark:text-gray-100">Inventory</h1>
        <button
          onClick={() => setShowModal(true)}
          className="flex items-center gap-2 text-sm bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-lg font-medium transition-colors"
        >
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
          </svg>
          Tambah Produk
        </button>
      </div>

      <div className="px-6 py-6 space-y-4">
        {error && (
          <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-xl p-4 text-sm text-red-700 dark:text-red-400">{error}</div>
        )}

        {/* Filters */}
        <div className="flex items-center gap-3 flex-wrap">
          <div className="relative">
            <svg className="w-4 h-4 text-gray-400 absolute left-3 top-1/2 -translate-y-1/2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
            </svg>
            <input
              type="text"
              placeholder="Cari produk atau SKU..."
              value={search}
              onChange={(e) => { setSearch(e.target.value); setPage(1); }}
              className="pl-9 pr-4 py-2 text-sm border border-gray-200 dark:border-gray-600 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 w-64 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-400 dark:placeholder-gray-500"
            />
          </div>

          <div className="flex items-center gap-1.5">
            {["all", "A", "B", "C"].map((cat) => (
              <button
                key={cat}
                onClick={() => { setFilterABC(cat); setPage(1); }}
                className={`px-3 py-1.5 text-xs font-semibold rounded-lg transition-colors ${
                  filterABC === cat
                    ? "bg-blue-600 text-white"
                    : "bg-white dark:bg-gray-700 border border-gray-200 dark:border-gray-600 text-gray-500 dark:text-gray-400 hover:bg-gray-50 dark:hover:bg-gray-600"
                }`}
              >
                {cat === "all" ? "Semua" : `Kelas ${cat}`}
              </button>
            ))}
          </div>

          <select
            value={filterCategory}
            onChange={(e) => { setFilterCategory(e.target.value); setPage(1); }}
            className="border border-gray-200 dark:border-gray-600 rounded-lg px-3 py-1.5 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-800 dark:text-gray-200"
          >
            <option value="all">Semua Kategori</option>
            {categories.map((c) => (
              <option key={c.id} value={c.id}>{c.name}</option>
            ))}
          </select>

          {(search || filterABC !== "all" || filterCategory !== "all") && (
            <button
              onClick={() => { setSearch(""); setFilterABC("all"); setFilterCategory("all"); setPage(1); }}
              className="text-xs text-gray-400 hover:text-red-400 transition-colors"
            >
              Reset
            </button>
          )}

          <span className="text-xs text-gray-400 dark:text-gray-500 ml-auto">{filtered.length} produk</span>
        </div>

        {/* Table */}
        <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-100 dark:border-gray-700 overflow-hidden">
          {loading ? (
            <div className="flex items-center justify-center h-40 text-gray-400 dark:text-gray-500 text-sm">
              Memuat data produk...
            </div>
          ) : filtered.length === 0 ? (
            <div className="flex items-center justify-center h-40 text-gray-400 dark:text-gray-500 text-sm">
              Tidak ada produk ditemukan.
            </div>
          ) : (
            <div className="overflow-x-auto" key={`${sortCol}-${sortDir}-${page}`}>
              <table className="w-full text-sm">
                <thead>
                  <tr className="bg-gray-50 dark:bg-gray-700 border-b border-gray-100 dark:border-gray-700">
                    {(["sku","name","abc","stock","price"] as SortCol[]).map((col, i) => {
                      const labels: Record<SortCol, { label: string; align: string }> = {
                        sku:   { label: "SKU",          align: "text-left"  },
                        name:  { label: "Nama Produk",  align: "text-left"  },
                        abc:   { label: "ABC",          align: "text-center"},
                        stock: { label: "Stok",         align: "text-right" },
                        price: { label: "Harga Satuan", align: "text-right" },
                      };
                      const { label, align } = labels[col];
                      const active = sortCol === col;
                      return (
                        <th key={col} onClick={() => handleSort(col)}
                          className={`px-4 py-3 ${align} text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider cursor-pointer select-none hover:text-gray-700 dark:hover:text-gray-200 transition-colors ${i === 0 ? "" : ""}`}>
                          <span className="inline-flex items-center gap-1">
                            {label}
                            <span className={`text-[10px] ${active ? "text-blue-500" : "text-gray-300 dark:text-gray-600"}`}>
                              {active ? (sortDir === "asc" ? "▲" : "▼") : "⇅"}
                            </span>
                          </span>
                        </th>
                      );
                    })}
                    <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Kategori</th>
                    <th className="px-4 py-3 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Holding Cost</th>
                    <th className="px-4 py-3 text-center text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Aksi</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-50 dark:divide-gray-700">
                  {paginated.map((p) => (
                    <tr key={p.id} className="hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors">
                      <td className="px-4 py-3 font-mono text-xs text-gray-500 dark:text-gray-400">{p.sku}</td>
                      <td className="px-4 py-3 font-medium text-gray-800 dark:text-gray-200">{p.name}</td>
                      <td className="px-4 py-3 text-center">{abcBadge(p.abc_category)}</td>
                      <td className="px-4 py-3 text-right tabular-nums font-medium text-gray-800 dark:text-gray-200">
                        {p.current_stock.toLocaleString("id-ID")}
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums text-gray-600 dark:text-gray-300">
                        {formatIDR(p.unit_price)}
                      </td>
                      <td className="px-4 py-3 text-gray-500 dark:text-gray-400 text-xs">{p.category?.name ?? "–"}</td>
                      <td className="px-4 py-3 text-right tabular-nums text-gray-600 dark:text-gray-300">
                        {formatIDR(p.holding_cost)}
                      </td>
                      <td className="px-4 py-3 text-center">
                        <div className="flex items-center justify-center gap-2">
                          <button
                            onClick={() => setManagingSuppliers(p)}
                            className="text-xs text-purple-600 dark:text-purple-400 hover:underline font-medium"
                          >
                            Pemasok
                          </button>
                          <span className="text-gray-300 dark:text-gray-600">|</span>
                          <button
                            onClick={() => setEditing(p)}
                            className="text-xs text-blue-600 dark:text-blue-400 hover:underline font-medium"
                          >
                            Edit
                          </button>
                          <span className="text-gray-300 dark:text-gray-600">|</span>
                          <button
                            onClick={() => setAdjusting(p)}
                            className="text-xs text-amber-600 dark:text-amber-400 hover:underline font-medium"
                          >
                            Stok
                          </button>
                          <span className="text-gray-300 dark:text-gray-600">|</span>
                          <button
                            onClick={() => setDeletingProduct(p)}
                            className="text-xs text-red-500 dark:text-red-400 hover:underline font-medium"
                          >
                            Hapus
                          </button>
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>

        {/* Pagination */}
        {!loading && totalPages > 1 && (
          <div className="flex items-center justify-between text-xs text-gray-500 dark:text-gray-400">
            <span>
              {(page - 1) * PAGE_SIZE + 1}–{Math.min(page * PAGE_SIZE, sorted.length)} dari {sorted.length} produk
            </span>
            <div className="flex items-center gap-1">
              <button
                onClick={() => setPage(1)}
                disabled={page === 1}
                className="px-2 py-1 rounded border border-gray-200 dark:border-gray-600 disabled:opacity-30 hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
              >«</button>
              <button
                onClick={() => setPage((p) => Math.max(1, p - 1))}
                disabled={page === 1}
                className="px-2 py-1 rounded border border-gray-200 dark:border-gray-600 disabled:opacity-30 hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
              >‹</button>
              {Array.from({ length: Math.min(5, totalPages) }, (_, i) => {
                const start = Math.max(1, Math.min(page - 2, totalPages - 4));
                const p = start + i;
                return p <= totalPages ? (
                  <button key={p} onClick={() => setPage(p)}
                    className={`px-2.5 py-1 rounded border transition-colors ${p === page ? "bg-blue-600 text-white border-blue-600" : "border-gray-200 dark:border-gray-600 hover:bg-gray-50 dark:hover:bg-gray-700"}`}>
                    {p}
                  </button>
                ) : null;
              })}
              <button
                onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
                disabled={page === totalPages}
                className="px-2 py-1 rounded border border-gray-200 dark:border-gray-600 disabled:opacity-30 hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
              >›</button>
              <button
                onClick={() => setPage(totalPages)}
                disabled={page === totalPages}
                className="px-2 py-1 rounded border border-gray-200 dark:border-gray-600 disabled:opacity-30 hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
              >»</button>
            </div>
          </div>
        )}
      </div>

      {showModal && (
        <AddProductModal
          categories={categories}
          suppliers={suppliers}
          onClose={() => setShowModal(false)}
          onSuccess={load}
        />
      )}
      {editing && (
        <EditProductModal
          product={editing}
          categories={categories}
          onClose={() => setEditing(null)}
          onSuccess={load}
        />
      )}
      {adjusting && (
        <StockAdjustModal
          product={adjusting}
          onClose={() => setAdjusting(null)}
          onSuccess={load}
        />
      )}
      {deletingProduct && (
        <DeleteProductConfirm
          product={deletingProduct}
          onClose={() => setDeletingProduct(null)}
          onSuccess={load}
        />
      )}
      {managingSuppliers && (
        <ProductSuppliersModal
          product={managingSuppliers}
          onClose={() => setManagingSuppliers(null)}
        />
      )}
    </div>
  );
}
