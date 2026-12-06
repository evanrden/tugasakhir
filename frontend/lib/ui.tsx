// Shared UI primitives — badges, formatters

// ── ABC Badge ─────────────────────────────────────────────────────────────────

const ABC_COLORS: Record<string, string> = {
  A: "bg-blue-100 text-blue-700 dark:bg-blue-900/40 dark:text-blue-400",
  B: "bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-400",
  C: "bg-slate-100 text-slate-600 dark:bg-slate-700 dark:text-slate-300",
};

export const abcBadge = (cat: string | null) => {
  const cls = cat
    ? (ABC_COLORS[cat] ?? "bg-gray-100 text-gray-500")
    : "bg-gray-100 text-gray-400 dark:bg-gray-700 dark:text-gray-500";
  return (
    <span className={`inline-flex items-center px-2 py-0.5 rounded text-xs font-bold ${cls}`}>
      {cat ?? "–"}
    </span>
  );
};

// ── Status Badge ──────────────────────────────────────────────────────────────

export const statusBadge = (status: string) => {
  if (status === "CRITICAL")
    return (
      <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-semibold bg-red-100 text-red-700 dark:bg-red-900/40 dark:text-red-400">
        KRITIS
      </span>
    );
  if (status === "WARNING")
    return (
      <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-semibold bg-amber-100 text-amber-700 dark:bg-amber-900/40 dark:text-amber-400">
        PERINGATAN
      </span>
    );
  return (
    <span className="inline-flex items-center px-2 py-0.5 rounded text-xs font-semibold bg-emerald-100 text-emerald-700 dark:bg-emerald-900/40 dark:text-emerald-400">
      AMAN
    </span>
  );
};

// ── Number formatters ─────────────────────────────────────────────────────────

export const formatIDR = (v: number) =>
  new Intl.NumberFormat("id-ID", {
    style: "currency",
    currency: "IDR",
    minimumFractionDigits: 0,
    maximumFractionDigits: 0,
  }).format(v);

export const formatIDRCompact = (v: number) =>
  new Intl.NumberFormat("id-ID", {
    style: "currency",
    currency: "IDR",
    notation: "compact",
    maximumFractionDigits: 1,
  }).format(v);

export const fmtNum = (n: number, decimals = 0) =>
  n.toLocaleString("id-ID", { maximumFractionDigits: decimals });

// ── Date helpers ──────────────────────────────────────────────────────────────

/** Tanggal lokal hari ini sebagai "YYYY-MM-DD" (timezone-aware).
 *  toISOString() menghasilkan UTC — di Asia/Jakarta setelah pukul 17:00 WIB
 *  hasilnya bisa jadi tanggal besok. Helper ini mengikuti zona waktu user. */
export const todayLocalISO = (): string => {
  const d = new Date();
  const y = d.getFullYear();
  const m = String(d.getMonth() + 1).padStart(2, "0");
  const day = String(d.getDate()).padStart(2, "0");
  return `${y}-${m}-${day}`;
};
