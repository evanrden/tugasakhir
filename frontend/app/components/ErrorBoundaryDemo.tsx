"use client";

import { useState } from "react";

/**
 * Komponen untuk DEMO Error Boundary.
 *
 * Sengaja didesain untuk crash on demand — saat tombol "Trigger Error" diklik,
 * dia throw error → Error Boundary di parent akan catch & render fallback UI.
 *
 * Gunakan ini saat sidang skripsi untuk demonstrasi: "Kalau ada bug di
 * komponen, ini yang user akan lihat — bukan blank page."
 *
 * Cara pakai:
 *   import ErrorBoundaryDemo from "@/app/components/ErrorBoundaryDemo";
 *   <ErrorBoundary scope="DemoZone"><ErrorBoundaryDemo /></ErrorBoundary>
 */
export default function ErrorBoundaryDemo() {
  const [shouldCrash, setShouldCrash] = useState(false);

  if (shouldCrash) {
    // Sengaja throw runtime error — replikasi bug klasik (null pointer)
    throw new Error("Demo error: tidak bisa membaca property 'name' dari null");
  }

  return (
    <div className="bg-yellow-50 dark:bg-yellow-900/20 border border-yellow-200 dark:border-yellow-800 rounded-xl p-4">
      <p className="text-sm font-bold text-yellow-700 dark:text-yellow-400">
        🧪 Error Boundary Demo
      </p>
      <p className="text-xs text-gray-600 dark:text-gray-400 mt-1">
        Klik tombol di bawah untuk simulasi crash — Error Boundary akan
        menangkap dan menampilkan fallback UI yang ramah.
      </p>
      <button
        onClick={() => setShouldCrash(true)}
        className="mt-3 px-3 py-1.5 text-xs font-semibold bg-red-600 hover:bg-red-700 text-white rounded-lg"
      >
        💥 Trigger Bug Test
      </button>
    </div>
  );
}
