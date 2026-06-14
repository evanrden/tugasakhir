"use client";

import {
  PieChart,
  Pie,
  Cell,
  Tooltip,
  Legend,
  ResponsiveContainer,
} from "recharts";
import type { ABCDistribution } from "@/lib/api";

const COLORS: Record<string, string> = {
  A: "#3b82f6",
  B: "#f59e0b",
  C: "#64748b",
  Unclassified: "#e2e8f0",
};

const LABELS: Record<string, string> = {
  A: "Kelas A (≤80%)",
  B: "Kelas B (≤95%)",
  C: "Kelas C (>95%)",
};

import { formatIDRCompact as formatIDR } from "@/lib/ui";

function CustomTooltip({ active, payload }: { active?: boolean; payload?: { name: string; payload: { key: string; count: number; value: number } }[] }) {
  if (!active || !payload?.length) return null;
  const d = payload[0].payload;
  return (
    <div className="bg-white dark:bg-gray-800 border border-gray-200 dark:border-gray-700 rounded-lg px-3 py-2 text-xs shadow-lg">
      <p className="font-semibold text-gray-800 dark:text-gray-200 mb-1">{payload[0].name}</p>
      <p className="text-gray-600 dark:text-gray-300">{d.count} produk · {formatIDR(d.value)}</p>
    </div>
  );
}

interface Props {
  data: ABCDistribution[];
}

export default function ABCChart({ data }: Props) {
  const chartData = data.map((d) => ({
    name: LABELS[d.category] ?? d.category,
    key: d.category,
    count: d.count,
    value: d.total_value,
  }));

  const total = data.reduce((s, d) => s + d.count, 0);

  return (
    <div className="bg-white dark:bg-gray-800 rounded-xl shadow-sm border border-gray-100 dark:border-gray-700 p-5">
      <h2 className="text-base font-semibold text-gray-800 dark:text-gray-200 mb-4">
        Distribusi Klasifikasi ABC
      </h2>

      {chartData.length === 0 ? (
        <div className="flex items-center justify-center h-48 text-gray-400 dark:text-gray-500 text-sm">
          Belum ada data ABC. Jalankan DSS terlebih dahulu.
        </div>
      ) : (
        <>
          <ResponsiveContainer width="100%" height={220}>
            <PieChart>
              <Pie
                data={chartData}
                dataKey="count"
                nameKey="name"
                cx="50%"
                cy="50%"
                outerRadius={80}
                label={({ key, percent }) =>
                  `${key} ${(percent * 100).toFixed(0)}%`
                }
                labelLine={false}
              >
                {chartData.map((entry) => (
                  <Cell
                    key={entry.key}
                    fill={COLORS[entry.key] ?? "#94a3b8"}
                  />
                ))}
              </Pie>
              <Tooltip content={<CustomTooltip />} />
              <Legend wrapperStyle={{ fontSize: 12 }} />
            </PieChart>
          </ResponsiveContainer>

          <div className="mt-3 divide-y divide-gray-100 dark:divide-gray-700">
            {chartData.map((d) => (
              <div key={d.key} className="flex items-center justify-between py-2 text-sm">
                <div className="flex items-center gap-2">
                  <span
                    className="w-3 h-3 rounded-full inline-block"
                    style={{ background: COLORS[d.key] ?? "#94a3b8" }}
                  />
                  <span className="text-gray-600 dark:text-gray-300">{d.name}</span>
                </div>
                <div className="text-right">
                  <span className="font-medium text-gray-800 dark:text-gray-200">{d.count} produk</span>
                  <span className="text-gray-400 dark:text-gray-500 ml-2">
                    ({total > 0 ? ((d.count / total) * 100).toFixed(0) : 0}%)
                  </span>
                </div>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
}
