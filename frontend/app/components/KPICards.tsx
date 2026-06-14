import type { Summary } from "@/lib/api";
import { formatIDR } from "@/lib/ui";

interface Props {
  summary: Summary;
}

export default function KPICards({ summary }: Props) {
  const cards = [
    {
      label: "Total Produk",
      value: summary.total_products.toLocaleString("id-ID"),
      accent: "border-t-blue-500",
      valueColor: "text-blue-700 dark:text-blue-400",
      icon: (
        <svg className="w-6 h-6 text-blue-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
            d="M20 7l-8-4-8 4m16 0l-8 4m8-4v10l-8 4m0-10L4 7m8 4v10" />
        </svg>
      ),
    },
    {
      label: "Nilai Stok Total",
      value: formatIDR(summary.total_stock_value),
      accent: "border-t-emerald-500",
      valueColor: "text-emerald-700 dark:text-emerald-400",
      icon: (
        <svg className="w-6 h-6 text-emerald-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
            d="M12 8c-1.657 0-3 .895-3 2s1.343 2 3 2 3 .895 3 2-1.343 2-3 2m0-8c1.11 0 2.08.402 2.599 1M12 8V7m0 1v8m0 0v1m0-1c-1.11 0-2.08-.402-2.599-1" />
        </svg>
      ),
    },
    {
      label: "Peringatan Kritis",
      value: summary.critical_alerts.toLocaleString("id-ID"),
      accent: summary.critical_alerts > 0 ? "border-t-red-500" : "border-t-gray-300 dark:border-t-gray-600",
      valueColor: summary.critical_alerts > 0 ? "text-red-700 dark:text-red-400" : "text-gray-500 dark:text-gray-400",
      icon: (
        <svg className={`w-6 h-6 ${summary.critical_alerts > 0 ? "text-red-400" : "text-gray-300 dark:text-gray-600"}`}
          fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
            d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
        </svg>
      ),
    },
    {
      label: "Pesanan Tertunda",
      value: summary.pending_orders.toLocaleString("id-ID"),
      accent: "border-t-amber-500",
      valueColor: "text-amber-700 dark:text-amber-400",
      icon: (
        <svg className="w-6 h-6 text-amber-400" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
            d="M8 7h12m0 0l-4-4m4 4l-4 4m0 6H4m0 0l4 4m-4-4l4-4" />
        </svg>
      ),
    },
  ];

  return (
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
      {cards.map((card) => (
        <div
          key={card.label}
          className={`bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-100 dark:border-gray-700 border-t-4 ${card.accent} p-5`}
        >
          <div className="flex items-start justify-between mb-3">
            <p className="text-sm font-medium text-gray-500 dark:text-gray-400">{card.label}</p>
            {card.icon}
          </div>
          <p className={`text-2xl font-bold ${card.valueColor} break-words`}>{card.value}</p>
        </div>
      ))}
    </div>
  );
}
