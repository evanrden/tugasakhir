"use client";

import { useCallback, useEffect, useState } from "react";
import {
  fetchSuppliers,
  createSupplier,
  updateSupplier,
  deleteSupplier,
  fetchInbound,
  type Supplier,
  type InboundOrder,
} from "@/lib/api";

// ── Supplier Detail Modal ─────────────────────────────────────────────────────

const STATUS_STYLES: Record<string, string> = {
  PENDING:    "bg-yellow-100 dark:bg-yellow-900/30 text-yellow-700 dark:text-yellow-300",
  IN_TRANSIT: "bg-blue-100 dark:bg-blue-900/30 text-blue-700 dark:text-blue-300",
  ARRIVED:    "bg-green-100 dark:bg-green-900/30 text-green-700 dark:text-green-300",
  CANCELLED:  "bg-gray-100 dark:bg-gray-700 text-gray-500 dark:text-gray-400",
};
const STATUS_LABELS: Record<string, string> = {
  PENDING: "Menunggu", IN_TRANSIT: "Dikirim", ARRIVED: "Tiba", CANCELLED: "Dibatalkan",
};

function SupplierDetailModal({ supplier, onClose }: { supplier: Supplier; onClose: () => void }) {
  const [orders, setOrders] = useState<InboundOrder[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    fetchInbound({ limit: 500 })
      .then((all) => setOrders(all.filter((o) => o.supplier_id === supplier.id)))
      .catch((err) => {
        console.error("[SupplierDetail] Gagal load inbound orders:", err);
        setLoadError("Gagal memuat riwayat order pemasok ini.");
      })
      .finally(() => setLoading(false));
  }, [supplier.id]);

  const totalItems = orders.reduce((sum, o) => sum + o.details.reduce((s, d) => s + d.quantity_ordered, 0), 0);

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={onClose}>
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-2xl w-full max-w-2xl max-h-[85vh] flex flex-col" onClick={(e) => e.stopPropagation()}>
        {/* Header */}
        <div className="flex items-start justify-between px-6 py-4 border-b border-gray-100 dark:border-gray-700 flex-shrink-0">
          <div>
            <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100">{supplier.name}</h2>
            <div className="flex items-center gap-3 mt-1">
              <span className="text-xs text-gray-500 dark:text-gray-400 flex items-center gap-1">
                <span className="text-base">{countryFlag(supplier.origin_country)}</span>
                {supplier.origin_country}
              </span>
              <span className="text-xs text-gray-400">•</span>
              <span className="text-xs text-gray-500 dark:text-gray-400">Lead time: {supplier.lead_time_avg} hari</span>
            </div>
          </div>
          <button onClick={onClose} className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-200 flex-shrink-0">
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>

        {/* Stats strip */}
        <div className="flex items-center gap-6 px-6 py-3 bg-gray-50 dark:bg-gray-700/50 border-b border-gray-100 dark:border-gray-700 flex-shrink-0">
          <div>
            <p className="text-lg font-bold text-gray-900 dark:text-gray-100">{orders.length}</p>
            <p className="text-xs text-gray-400 dark:text-gray-500">Total PO</p>
          </div>
          <div>
            <p className="text-lg font-bold text-gray-900 dark:text-gray-100">
              {orders.filter((o) => o.status === "ARRIVED").length}
            </p>
            <p className="text-xs text-gray-400 dark:text-gray-500">PO Tiba</p>
          </div>
          <div>
            <p className="text-lg font-bold text-gray-900 dark:text-gray-100">
              {orders.filter((o) => o.status === "PENDING" || o.status === "IN_TRANSIT").length}
            </p>
            <p className="text-xs text-gray-400 dark:text-gray-500">PO Aktif</p>
          </div>
          <div>
            <p className="text-lg font-bold text-gray-900 dark:text-gray-100">{totalItems.toLocaleString("id-ID")}</p>
            <p className="text-xs text-gray-400 dark:text-gray-500">Total Item Dipesan</p>
          </div>
        </div>

        {/* Order list */}
        <div className="flex-1 overflow-y-auto">
          {loading ? (
            <div className="flex items-center justify-center h-32 text-gray-400 text-sm">Memuat riwayat PO...</div>
          ) : loadError ? (
            <div className="flex items-center justify-center h-32 text-red-700 dark:text-red-400 text-sm bg-red-50 dark:bg-red-900/20 mx-4 my-2 rounded-lg border border-red-200 dark:border-red-700 px-4 text-center">
              {loadError}
            </div>
          ) : orders.length === 0 ? (
            <div className="flex flex-col items-center justify-center h-32 gap-2 text-gray-400">
              <svg className="w-8 h-8 opacity-50" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={1.5} d="M9 5H7a2 2 0 00-2 2v12a2 2 0 002 2h10a2 2 0 002-2V7a2 2 0 00-2-2h-2M9 5a2 2 0 002 2h2a2 2 0 002-2M9 5a2 2 0 012-2h2a2 2 0 012 2" />
              </svg>
              <p className="text-sm">Belum ada purchase order dari pemasok ini.</p>
            </div>
          ) : (
            <table className="w-full text-sm">
              <thead className="sticky top-0 bg-white dark:bg-gray-800 border-b border-gray-100 dark:border-gray-700">
                <tr>
                  <th className="px-4 py-2.5 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Tanggal PO</th>
                  <th className="px-4 py-2.5 text-center text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Status</th>
                  <th className="px-4 py-2.5 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Jml Item</th>
                  <th className="px-4 py-2.5 text-right text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Biaya PO</th>
                  <th className="px-4 py-2.5 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Tiba</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-gray-50 dark:divide-gray-700">
                {orders.map((o) => {
                  const itemCount = o.details.reduce((s, d) => s + d.quantity_ordered, 0);
                  return (
                    <tr key={o.id} className="hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors">
                      <td className="px-4 py-2.5 text-gray-700 dark:text-gray-300">
                        {new Date(o.order_date).toLocaleDateString("id-ID", { day: "2-digit", month: "short", year: "numeric" })}
                      </td>
                      <td className="px-4 py-2.5 text-center">
                        <span className={`inline-block text-xs font-semibold px-2 py-0.5 rounded-full ${STATUS_STYLES[o.status] ?? ""}`}>
                          {STATUS_LABELS[o.status] ?? o.status}
                        </span>
                      </td>
                      <td className="px-4 py-2.5 text-right text-gray-600 dark:text-gray-400">{itemCount.toLocaleString("id-ID")}</td>
                      <td className="px-4 py-2.5 text-right text-gray-600 dark:text-gray-400">
                        Rp {o.ordering_cost.toLocaleString("id-ID")}
                      </td>
                      <td className="px-4 py-2.5 text-gray-500 dark:text-gray-400 text-xs">
                        {o.arrival_date
                          ? new Date(o.arrival_date).toLocaleDateString("id-ID", { day: "2-digit", month: "short", year: "numeric" })
                          : "—"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </div>
  );
}

// ── Supplier Form Modal ───────────────────────────────────────────────────────

interface ModalProps {
  initial?: Supplier;
  onClose: () => void;
  onSuccess: () => void;
}

function SupplierModal({ initial, onClose, onSuccess }: ModalProps) {
  const [form, setForm] = useState({
    name:           initial?.name           ?? "",
    origin_country: initial?.origin_country ?? "",
    lead_time_avg:  initial?.lead_time_avg  ?? 30,
  });
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const isEdit = !!initial;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name.trim() || !form.origin_country.trim()) {
      setError("Nama dan negara wajib diisi.");
      return;
    }
    try {
      setSubmitting(true);
      setError(null);
      const payload = { ...form, lead_time_avg: Number(form.lead_time_avg) };
      if (isEdit) {
        await updateSupplier(initial!.id, payload);
      } else {
        await createSupplier(payload);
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
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-2xl w-full max-w-md" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100 dark:border-gray-700">
          <h2 className="text-base font-semibold text-gray-900 dark:text-gray-100">
            {isEdit ? "Edit Pemasok" : "Tambah Pemasok"}
          </h2>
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

          <div>
            <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Nama Pemasok *</label>
            <input autoFocus type="text" value={form.name}
              onChange={(e) => setForm((f) => ({ ...f, name: e.target.value }))}
              placeholder="e.g. Guangzhou Kitchenware Co." className={inputCls} required />
          </div>

          <div className="grid grid-cols-2 gap-4">
            <div>
              <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Negara Asal *</label>
              <input type="text" value={form.origin_country}
                onChange={(e) => setForm((f) => ({ ...f, origin_country: e.target.value }))}
                placeholder="e.g. China" className={inputCls} required />
            </div>
            <div>
              <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Lead Time (hari) *</label>
              <input type="number" min={1} max={365} value={form.lead_time_avg}
                onChange={(e) => setForm((f) => ({ ...f, lead_time_avg: Number(e.target.value) }))}
                className={inputCls} required />
            </div>
          </div>

          <div className="flex justify-end gap-3 pt-1">
            <button type="button" onClick={onClose}
              className="px-4 py-2 text-sm text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors">
              Batal
            </button>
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

// ── Delete Confirm ────────────────────────────────────────────────────────────

function DeleteConfirm({ supplier, onClose, onSuccess }: { supplier: Supplier; onClose: () => void; onSuccess: () => void }) {
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleDelete = async () => {
    try {
      setDeleting(true);
      await deleteSupplier(supplier.id);
      onSuccess();
      onClose();
    } catch (err) {
      setError((err as Error).message);
      setDeleting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4" onClick={onClose}>
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-2xl w-full max-w-sm p-6 space-y-4" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-full bg-red-100 dark:bg-red-900/30 flex items-center justify-center flex-shrink-0">
            <svg className="w-5 h-5 text-red-600 dark:text-red-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 9v2m0 4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
            </svg>
          </div>
          <div>
            <p className="text-sm font-semibold text-gray-900 dark:text-gray-100">Hapus Pemasok</p>
            <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
              Hapus <span className="font-medium">{supplier.name}</span>? Tindakan ini tidak dapat dibatalkan.
            </p>
          </div>
        </div>
        {error && <p className="text-xs text-red-500">{error}</p>}
        <div className="flex justify-end gap-3">
          <button onClick={onClose}
            className="px-4 py-2 text-sm border border-gray-200 dark:border-gray-600 text-gray-600 dark:text-gray-300 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors">
            Batal
          </button>
          <button onClick={handleDelete} disabled={deleting}
            className="px-4 py-2 text-sm bg-red-600 hover:bg-red-700 disabled:bg-red-400 text-white rounded-lg font-medium transition-colors">
            {deleting ? "Menghapus..." : "Hapus"}
          </button>
        </div>
      </div>
    </div>
  );
}

// ── Main Page ─────────────────────────────────────────────────────────────────

export default function SuppliersPage() {
  const [suppliers, setSuppliers] = useState<Supplier[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [showModal, setShowModal] = useState(false);
  const [editing, setEditing] = useState<Supplier | null>(null);
  const [deleting, setDeleting] = useState<Supplier | null>(null);
  const [viewDetail, setViewDetail] = useState<Supplier | null>(null);

  const load = useCallback(async () => {
    try {
      setLoading(true);
      setError(null);
      setSuppliers(await fetchSuppliers());
    } catch {
      setError("Gagal memuat data pemasok.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => { load(); }, [load]);

  const filtered = suppliers.filter((s) =>
    !search ||
    s.name.toLowerCase().includes(search.toLowerCase()) ||
    s.origin_country.toLowerCase().includes(search.toLowerCase())
  );

  return (
    <div className="min-h-full">
      <div className="bg-white dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700 px-6 py-4 flex items-center justify-between sticky top-0 z-10">
        <h1 className="text-lg font-bold text-gray-900 dark:text-gray-100">Suppliers</h1>
        <button onClick={() => setShowModal(true)}
          className="flex items-center gap-2 text-sm bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-lg font-medium transition-colors">
          <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
          </svg>
          Tambah Pemasok
        </button>
      </div>

      <div className="px-6 py-6 space-y-4">
        {error && (
          <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-800 rounded-xl p-4 text-sm text-red-700 dark:text-red-400">{error}</div>
        )}

        <div className="flex items-center gap-3">
          <div className="relative">
            <svg className="w-4 h-4 text-gray-400 absolute left-3 top-1/2 -translate-y-1/2" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M21 21l-6-6m2-5a7 7 0 11-14 0 7 7 0 0114 0z" />
            </svg>
            <input type="text" placeholder="Cari nama atau negara..." value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="pl-9 pr-4 py-2 text-sm border border-gray-200 dark:border-gray-600 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500 w-64 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-400 dark:placeholder-gray-500" />
          </div>
          <span className="text-xs text-gray-400 dark:text-gray-500 ml-auto">{filtered.length} pemasok</span>
        </div>

        <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-100 dark:border-gray-700 overflow-hidden">
          {loading ? (
            <div className="flex items-center justify-center h-40 text-gray-400 dark:text-gray-500 text-sm">Memuat data...</div>
          ) : filtered.length === 0 ? (
            <div className="flex flex-col items-center justify-center h-40 text-gray-400 dark:text-gray-500 gap-2">
              <p className="text-sm">{suppliers.length === 0 ? "Belum ada pemasok." : "Tidak ada pemasok yang cocok."}</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="bg-gray-50 dark:bg-gray-700 border-b border-gray-100 dark:border-gray-700">
                    <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Nama Pemasok</th>
                    <th className="px-4 py-3 text-left text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Negara</th>
                    <th className="px-4 py-3 text-center text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Lead Time</th>
                    <th className="px-4 py-3 text-center text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wider">Aksi</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-gray-50 dark:divide-gray-700">
                  {filtered.map((s) => (
                    <tr key={s.id} className="hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors">
                      <td className="px-4 py-3 font-medium text-gray-800 dark:text-gray-200">{s.name}</td>
                      <td className="px-4 py-3 text-gray-500 dark:text-gray-400">
                        <span className="flex items-center gap-1.5">
                          <span className="text-base">{countryFlag(s.origin_country)}</span>
                          {s.origin_country}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-center">
                        <span className="inline-flex items-center gap-1 text-xs font-medium text-gray-700 dark:text-gray-300 bg-gray-100 dark:bg-gray-700 px-2 py-0.5 rounded">
                          {s.lead_time_avg} hari
                        </span>
                      </td>
                      <td className="px-4 py-3 text-center">
                        <div className="flex items-center justify-center gap-2">
                          <button onClick={() => setViewDetail(s)}
                            className="text-xs text-gray-500 dark:text-gray-400 hover:text-gray-700 dark:hover:text-gray-200 font-medium hover:underline">
                            Detail
                          </button>
                          <span className="text-gray-300 dark:text-gray-600">|</span>
                          <button onClick={() => setEditing(s)}
                            className="text-xs text-blue-600 dark:text-blue-400 hover:text-blue-800 dark:hover:text-blue-300 font-medium hover:underline">
                            Edit
                          </button>
                          <span className="text-gray-300 dark:text-gray-600">|</span>
                          <button onClick={() => setDeleting(s)}
                            className="text-xs text-red-500 dark:text-red-400 hover:text-red-700 dark:hover:text-red-300 font-medium hover:underline">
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
      </div>

      {showModal && (
        <SupplierModal onClose={() => setShowModal(false)} onSuccess={load} />
      )}
      {editing && (
        <SupplierModal initial={editing} onClose={() => setEditing(null)} onSuccess={load} />
      )}
      {deleting && (
        <DeleteConfirm supplier={deleting} onClose={() => setDeleting(null)} onSuccess={load} />
      )}
      {viewDetail && (
        <SupplierDetailModal supplier={viewDetail} onClose={() => setViewDetail(null)} />
      )}
    </div>
  );
}

function countryFlag(country: string): string {
  const flags: Record<string, string> = {
    China: "🇨🇳", India: "🇮🇳", Japan: "🇯🇵", Korea: "🇰🇷",
    Indonesia: "🇮🇩", Malaysia: "🇲🇾", Thailand: "🇹🇭", Vietnam: "🇻🇳",
    USA: "🇺🇸", Germany: "🇩🇪",
  };
  return flags[country] ?? "🌐";
}
