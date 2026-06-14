"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  fetchCustomers,
  createCustomer, updateCustomer, deleteCustomer,
  type Customer, type CustomerType,
} from "@/lib/api";
import { useToast } from "@/app/components/Toast";

const inputCls = "w-full border border-gray-200 dark:border-gray-600 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100";
const filterInputCls = "border border-gray-200 dark:border-gray-600 rounded-lg px-3 py-2 text-sm focus:outline-none focus:ring-2 focus:ring-blue-500 bg-white dark:bg-gray-700 text-gray-900 dark:text-gray-100 placeholder-gray-400 dark:placeholder-gray-500";

// ── Type Badge ────────────────────────────────────────────────────────────────
function TypeBadge({ type }: { type: CustomerType }) {
  if (type === "LANGGANAN") {
    return <span className="inline-flex px-2 py-0.5 rounded text-xs font-semibold bg-blue-100 text-blue-700 dark:bg-blue-900/40 dark:text-blue-400">LANGGANAN</span>;
  }
  return <span className="inline-flex px-2 py-0.5 rounded text-xs font-semibold bg-slate-100 text-slate-600 dark:bg-slate-700 dark:text-slate-300">UMUM</span>;
}

// ── Create/Edit Customer Modal ────────────────────────────────────────────────
function CustomerModal({ customer, onClose, onSaved }: {
  customer: Customer | null; onClose: () => void; onSaved: () => void;
}) {
  const isEdit = Boolean(customer);
  // Form ini khusus untuk LANGGANAN — tipe UMUM hanya digunakan oleh
  // placeholder system UMU-000 yang tidak boleh dibuat/diedit dari UI.
  const [code, setCode] = useState(customer?.code ?? "");
  const [name, setName] = useState(customer?.name ?? "");
  const [type] = useState<CustomerType>(customer?.type ?? "LANGGANAN");
  const [isActive, setIsActive] = useState(customer?.is_active ?? 1);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!code.trim() || !name.trim()) {
      setError("Kode dan nama wajib diisi.");
      return;
    }
    setSaving(true);
    setError("");
    try {
      if (isEdit && customer) {
        await updateCustomer(customer.id, {
          code: code.trim(), name: name.trim(), type, is_active: isActive,
        });
      } else {
        await createCustomer({
          code: code.trim(), name: name.trim(), type, is_active: isActive,
        });
      }
      onSaved();
      onClose();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Gagal menyimpan.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm p-4" onClick={onClose}>
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-xl w-full max-w-md" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center justify-between px-6 py-4 border-b border-gray-100 dark:border-gray-700">
          <h2 className="font-semibold text-gray-900 dark:text-gray-100">
            {isEdit ? "Edit Pelanggan" : "Tambah Pelanggan"}
          </h2>
          <button onClick={onClose} aria-label="Tutup" className="text-gray-400 hover:text-gray-600 dark:hover:text-gray-200">
            <svg className="w-5 h-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
            </svg>
          </button>
        </div>
        <form onSubmit={handleSubmit} className="px-6 py-5 space-y-4">
          {error && <div className="bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-700 rounded-lg p-3 text-sm text-red-700 dark:text-red-400">{error}</div>}

          <div>
            <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">
              Kode <span className="text-red-500">*</span>
            </label>
            <input type="text" value={code} onChange={(e) => setCode(e.target.value.toUpperCase())}
              placeholder="cth. LGN-051" className={inputCls} required maxLength={20} />
            <p className="text-xs text-gray-400 mt-1">Gunakan format LGN-xxx (auto-increment manual).</p>
          </div>

          <div>
            <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">
              Nama <span className="text-red-500">*</span>
            </label>
            <input type="text" value={name} onChange={(e) => setName(e.target.value)}
              placeholder="Biasanya sama dengan kode (mis. LGN-051)" className={inputCls} required />
          </div>

          <div>
            <label className="block text-xs font-semibold text-gray-600 dark:text-gray-400 mb-1">Status</label>
            <select value={isActive} onChange={(e) => setIsActive(Number(e.target.value))} className={inputCls}>
              <option value={1}>Aktif</option>
              <option value={0}>Nonaktif</option>
            </select>
          </div>

          <div className="flex justify-end gap-3 pt-1">
            <button type="button" onClick={onClose}
              className="px-4 py-2 text-sm text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors">
              Batal
            </button>
            <button type="submit" disabled={saving}
              className="px-5 py-2 text-sm bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white rounded-lg font-medium transition-colors">
              {saving ? "Menyimpan..." : isEdit ? "Simpan" : "Tambah"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}

// ── Confirm Delete ────────────────────────────────────────────────────────────
function ConfirmDeleteModal({ customer, onCancel, onConfirm, loading }: {
  customer: Customer; onCancel: () => void; onConfirm: () => void; loading: boolean;
}) {
  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 backdrop-blur-sm p-4" onClick={onCancel}>
      <div className="bg-white dark:bg-gray-800 rounded-2xl shadow-xl w-full max-w-sm" onClick={(e) => e.stopPropagation()}>
        <div className="px-6 py-5">
          <h2 className="font-semibold text-gray-900 dark:text-gray-100 mb-1">Hapus Pelanggan?</h2>
          <p className="text-sm text-gray-600 dark:text-gray-400">
            Pelanggan <strong>{customer.name}</strong> ({customer.code}) akan dihapus permanen.
          </p>
          <p className="text-xs text-amber-700 dark:text-amber-400 mt-2">
            Catatan: jika pelanggan masih punya transaksi, server akan menolak. Lebih aman set ke <strong>nonaktif</strong>.
          </p>
        </div>
        <div className="flex justify-end gap-3 px-6 pb-5">
          <button onClick={onCancel} disabled={loading}
            className="px-4 py-2 text-sm text-gray-600 dark:text-gray-300 border border-gray-200 dark:border-gray-600 rounded-lg hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors">
            Batal
          </button>
          <button onClick={onConfirm} disabled={loading}
            className="px-5 py-2 text-sm bg-red-600 hover:bg-red-700 disabled:bg-red-400 text-white rounded-lg font-medium transition-colors">
            {loading ? "Menghapus..." : "Hapus"}
          </button>
        </div>
      </div>
    </div>
  );
}

// ── Main Page ─────────────────────────────────────────────────────────────────
export default function CustomersPage() {
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  // Default fokus ke LANGGANAN — page ini untuk manage reseller tetap.
  // UMU-000 (walk-in placeholder) tetap accessible via filter "Semua".
  const [filterType, setFilterType] = useState<"all" | CustomerType>("LANGGANAN");
  const [filterActive, setFilterActive] = useState<"all" | "active" | "inactive">("all");

  const [editing, setEditing] = useState<Customer | null | "new">(null);
  const [deleting, setDeleting] = useState<Customer | null>(null);
  const [deletingLoading, setDeletingLoading] = useState(false);

  const toast = useToast();

  const load = useCallback(() => {
    setLoading(true);
    setLoadError(null);
    fetchCustomers()
      .then(setCustomers)
      .catch((err) => {
        console.error("[Customers] Gagal load:", err);
        setLoadError("Gagal memuat daftar pelanggan. Periksa koneksi backend.");
      })
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => { load(); }, [load]);

  const filtered = customers.filter((c) => {
    if (filterType !== "all" && c.type !== filterType) return false;
    if (filterActive === "active" && c.is_active !== 1) return false;
    if (filterActive === "inactive" && c.is_active !== 0) return false;
    if (search) {
      const s = search.toLowerCase();
      if (!c.code.toLowerCase().includes(s) && !c.name.toLowerCase().includes(s)) return false;
    }
    return true;
  });

  const langgananList = customers.filter((c) => c.type === "LANGGANAN");
  const counts = {
    langganan: langgananList.length,
    umum: customers.filter((c) => c.type === "UMUM").length,
    activeLangganan: langgananList.filter((c) => c.is_active === 1).length,
    inactiveLangganan: langgananList.filter((c) => c.is_active === 0).length,
  };

  const handleDelete = async () => {
    if (!deleting) return;
    setDeletingLoading(true);
    try {
      await deleteCustomer(deleting.id);
      toast.success(`Pelanggan ${deleting.code} berhasil dihapus.`);
      setDeleting(null);
      load();
    } catch (err) {
      toast.error(`Gagal menghapus: ${(err as Error).message}`);
    } finally {
      setDeletingLoading(false);
    }
  };

  return (
    <div className="min-h-full">
      {/* Header */}
      <div className="bg-white dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700 px-6 py-4 sticky top-0 z-10">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-lg font-bold text-gray-900 dark:text-gray-100">Langganan</h1>
            <p className="text-xs text-gray-500 dark:text-gray-400 mt-0.5">
              Kelola reseller tetap. Walk-in customer dikelola otomatis lewat placeholder UMU-000.
            </p>
          </div>
          <button onClick={() => setEditing("new")}
            className="flex items-center gap-1.5 text-sm bg-blue-600 hover:bg-blue-700 text-white px-4 py-2 rounded-lg font-medium transition-colors">
            <svg className="w-4 h-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
              <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M12 4v16m8-8H4" />
            </svg>
            Tambah Langganan
          </button>
        </div>
      </div>

      <div className="p-6 space-y-4">
        {/* Stats — fokus ke langganan */}
        <div className="grid grid-cols-3 gap-3">
          <div className="bg-white dark:bg-gray-800 border border-gray-100 dark:border-gray-700 rounded-xl p-4">
            <p className="text-xs text-blue-700 dark:text-blue-400 font-semibold">Total Langganan</p>
            <p className="text-2xl font-bold text-blue-900 dark:text-blue-200 mt-1">{counts.langganan}</p>
          </div>
          <div className="bg-white dark:bg-gray-800 border border-gray-100 dark:border-gray-700 rounded-xl p-4">
            <p className="text-xs text-emerald-700 dark:text-emerald-400 font-semibold">Langganan Aktif</p>
            <p className="text-2xl font-bold text-emerald-900 dark:text-emerald-200 mt-1">{counts.activeLangganan}</p>
          </div>
          <div className="bg-white dark:bg-gray-800 border border-gray-100 dark:border-gray-700 rounded-xl p-4">
            <p className="text-xs text-amber-700 dark:text-amber-400 font-semibold">Nonaktif</p>
            <p className="text-2xl font-bold text-amber-700 dark:text-amber-400 mt-1">{counts.inactiveLangganan}</p>
          </div>
        </div>

        {/* Filter bar */}
        <div className="bg-white dark:bg-gray-800 border border-gray-100 dark:border-gray-700 rounded-xl p-3 flex flex-wrap items-center gap-3">
          <div className="flex-1 min-w-[200px]">
            <input type="text" value={search} onChange={(e) => setSearch(e.target.value)}
              placeholder="Cari kode atau nama..." className={`${filterInputCls} w-full`} />
          </div>
          <select value={filterType} onChange={(e) => setFilterType(e.target.value as "all" | CustomerType)} className={filterInputCls}>
            <option value="LANGGANAN">Langganan saja</option>
            <option value="all">Semua (incl. UMU-000)</option>
            <option value="UMUM">UMU-000 saja</option>
          </select>
          <select value={filterActive} onChange={(e) => setFilterActive(e.target.value as "all" | "active" | "inactive")} className={filterInputCls}>
            <option value="all">Semua Status</option>
            <option value="active">Aktif</option>
            <option value="inactive">Nonaktif</option>
          </select>
        </div>

        {/* Table */}
        {loading ? (
          <div className="flex items-center justify-center h-40 text-gray-400 text-sm">Memuat data...</div>
        ) : loadError ? (
          <div className="flex flex-col items-center justify-center h-40 bg-red-50 dark:bg-red-900/20 border border-red-200 dark:border-red-700 rounded-xl gap-2">
            <p className="text-sm text-red-700 dark:text-red-400">{loadError}</p>
            <button onClick={load} className="text-xs px-3 py-1 rounded border border-red-300 text-red-700 hover:bg-red-100 dark:border-red-600 dark:text-red-400 dark:hover:bg-red-900/40">
              Coba Lagi
            </button>
          </div>
        ) : filtered.length === 0 ? (
          <div className="flex items-center justify-center h-40 bg-white dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700">
            <p className="text-sm text-gray-400 dark:text-gray-500 text-center px-4">
              {search
                ? "Tidak ada hasil yang cocok dengan pencarian."
                : filterActive !== "all"
                ? "Tidak ada langganan dengan status itu. Coba ganti filter status."
                : filterType === "LANGGANAN" && counts.langganan === 0
                ? "Belum ada langganan. Klik \"Tambah Langganan\" untuk mulai."
                : filterType === "UMUM" && counts.umum === 0
                ? "Placeholder UMU-000 tidak ditemukan."
                : "Tidak ada pelanggan yang cocok dengan filter."}
            </p>
          </div>
        ) : (
          <div className="bg-white dark:bg-gray-800 rounded-xl border border-gray-100 dark:border-gray-700 overflow-hidden">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 dark:bg-gray-700/40 border-b border-gray-100 dark:border-gray-700">
                <tr>
                  <th className="text-left px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide w-28">Kode</th>
                  <th className="text-left px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide">Nama</th>
                  {filterType === "all" && (
                    <th className="text-left px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide w-32">Tipe</th>
                  )}
                  <th className="text-left px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide w-24">Status</th>
                  <th className="text-right px-4 py-2.5 text-xs font-semibold text-gray-500 dark:text-gray-400 uppercase tracking-wide w-32">Aksi</th>
                </tr>
              </thead>
              <tbody>
                {filtered.map((c) => (
                  <tr key={c.id} className="border-b border-gray-50 dark:border-gray-700/60 hover:bg-gray-50/50 dark:hover:bg-gray-700/30">
                    <td className="px-4 py-2.5 font-mono text-xs font-semibold text-gray-700 dark:text-gray-300">{c.code}</td>
                    <td className="px-4 py-2.5 text-gray-800 dark:text-gray-200">{c.name}</td>
                    {filterType === "all" && (
                      <td className="px-4 py-2.5"><TypeBadge type={c.type} /></td>
                    )}
                    <td className="px-4 py-2.5">
                      {c.is_active === 1
                        ? <span className="text-xs text-emerald-600 dark:text-emerald-400">● Aktif</span>
                        : <span className="text-xs text-gray-400">○ Nonaktif</span>}
                    </td>
                    <td className="px-4 py-2.5 text-right space-x-1">
                      <Link href={`/customers/${c.id}`}
                        className="text-xs px-2 py-1 rounded text-blue-600 dark:text-blue-400 hover:bg-blue-50 dark:hover:bg-blue-900/30 transition-colors">
                        Detail
                      </Link>
                      {c.code === "UMU-000" ? (
                        <span className="text-xs text-gray-400 dark:text-gray-500 italic px-2">
                          placeholder sistem
                        </span>
                      ) : (
                        <>
                          <button onClick={() => setEditing(c)}
                            className="text-xs px-2 py-1 rounded text-gray-600 dark:text-gray-400 hover:bg-gray-100 dark:hover:bg-gray-700 transition-colors">
                            Edit
                          </button>
                          <button onClick={() => setDeleting(c)}
                            className="text-xs px-2 py-1 rounded text-red-600 dark:text-red-400 hover:bg-red-50 dark:hover:bg-red-900/30 transition-colors">
                            Hapus
                          </button>
                        </>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="px-4 py-2 bg-gray-50 dark:bg-gray-700/40 border-t border-gray-100 dark:border-gray-700 text-xs text-gray-500 dark:text-gray-400">
              {filterType === "UMUM" ? (
                <>Menampilkan {filtered.length} dari {counts.umum} placeholder UMUM</>
              ) : filterType === "LANGGANAN" ? (
                <>Menampilkan {filtered.length} dari {counts.langganan} langganan</>
              ) : (
                <>Menampilkan {filtered.length} dari {counts.langganan + counts.umum} total ({counts.langganan} langganan + {counts.umum} UMUM)</>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Modals */}
      {editing !== null && (
        <CustomerModal
          customer={editing === "new" ? null : editing}
          onClose={() => setEditing(null)}
          onSaved={() => { load(); toast.success(editing === "new" ? "Pelanggan ditambahkan." : "Perubahan tersimpan."); }}
        />
      )}
      {deleting && (
        <ConfirmDeleteModal customer={deleting} onCancel={() => setDeleting(null)} onConfirm={handleDelete} loading={deletingLoading} />
      )}
    </div>
  );
}
