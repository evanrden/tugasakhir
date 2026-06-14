import type { AlertItem } from "@/lib/api";
import { statusBadge } from "@/lib/ui";

interface Props {
  alerts: AlertItem[];
}

export default function AlertsTable({ alerts }: Props) {
  return (
    <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-100 dark:border-gray-700 p-5 flex flex-col">
      <div className="flex items-center justify-between mb-4">
        <h2 className="text-base font-semibold text-gray-800 dark:text-gray-200">Peringatan Stok</h2>
        {alerts.length > 0 && (
          <span className="text-xs bg-red-50 dark:bg-red-900/30 text-red-600 dark:text-red-400 font-medium px-2 py-1 rounded-full">
            {alerts.length} item
          </span>
        )}
      </div>

      {alerts.length === 0 ? (
        <div className="flex-1 flex items-center justify-center text-gray-400 dark:text-gray-500 text-sm">
          Semua stok dalam kondisi aman.
        </div>
      ) : (
        <div className="overflow-y-auto max-h-72 space-y-2">
          {alerts.map((alert) => (
            <div
              key={alert.sku}
              className={`rounded-lg border p-3 text-sm ${
                alert.status === "CRITICAL"
                  ? "bg-red-50 border-red-200 dark:bg-red-900/20 dark:border-red-800"
                  : "bg-amber-50 border-amber-200 dark:bg-amber-900/20 dark:border-amber-800"
              }`}
            >
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="font-semibold text-gray-800 dark:text-gray-200 truncate">{alert.name}</p>
                  <p className="text-gray-500 dark:text-gray-400 text-xs">{alert.sku}</p>
                </div>
                {statusBadge(alert.status)}
              </div>
              <div className="mt-2 grid grid-cols-3 gap-1 text-xs text-gray-600 dark:text-gray-300">
                <div>
                  <p className="text-gray-400 dark:text-gray-500">Stok</p>
                  <p className="font-medium">{alert.current_stock.toLocaleString("id-ID")}</p>
                </div>
                <div>
                  <p className="text-gray-400 dark:text-gray-500">Safety Stock</p>
                  <p className="font-medium">{Math.round(alert.safety_stock).toLocaleString("id-ID")}</p>
                </div>
                <div>
                  <p className="text-gray-400 dark:text-gray-500">ROP</p>
                  <p className="font-medium">{Math.round(alert.rop).toLocaleString("id-ID")}</p>
                </div>
              </div>
              <p className="mt-2 text-xs font-semibold text-gray-700 dark:text-gray-300">
                Tindakan: {alert.action_label}
              </p>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}
