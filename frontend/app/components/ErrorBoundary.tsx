"use client";

import { Component, type ReactNode, type ErrorInfo } from "react";

interface Props {
  children: ReactNode;
  /** Identifier untuk laporan bug — biasanya nama halaman/komponen */
  scope?: string;
  /** Custom fallback UI; default-nya pakai built-in CardFallback */
  fallback?: (error: Error, reset: () => void) => ReactNode;
}

interface State {
  hasError: boolean;
  error: Error | null;
  componentStack: string | null;
}

/**
 * React Error Boundary — safety net untuk crash di component children.
 *
 * Tanpa Error Boundary:
 *   Bug di salah satu komponen (null pointer, malformed data, dll) → seluruh
 *   sub-tree React unmount → user lihat blank page tanpa pesan apa-apa.
 *
 * Dengan Error Boundary:
 *   Error di-catch di level boundary → render fallback UI dengan pesan
 *   ramah + tombol Refresh + info teknis untuk dilaporkan ke developer.
 *   Sidebar & navigasi tetap fungsi (karena di luar boundary).
 *
 * Wajib pakai class component karena `getDerivedStateFromError` &
 * `componentDidCatch` belum tersedia di hooks (per React 18).
 */
export default class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, error: null, componentStack: null };

  static getDerivedStateFromError(error: Error): Partial<State> {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    // Log untuk dev console — di production bisa kirim ke backend untuk dianalisis
    console.error(
      `[ErrorBoundary${this.props.scope ? ` · ${this.props.scope}` : ""}]`,
      error,
      errorInfo.componentStack,
    );
    this.setState({ componentStack: errorInfo.componentStack ?? null });
  }

  reset = () => {
    this.setState({ hasError: false, error: null, componentStack: null });
  };

  render() {
    if (this.state.hasError && this.state.error) {
      if (this.props.fallback) {
        return this.props.fallback(this.state.error, this.reset);
      }
      return (
        <CardFallback
          error={this.state.error}
          scope={this.props.scope}
          componentStack={this.state.componentStack}
          onReset={this.reset}
        />
      );
    }
    return this.props.children;
  }
}


function CardFallback({ error, scope, componentStack, onReset }: {
  error: Error;
  scope?: string;
  componentStack: string | null;
  onReset: () => void;
}) {
  const timestamp = new Date().toLocaleString("id-ID", {
    day: "numeric", month: "short", year: "numeric",
    hour: "2-digit", minute: "2-digit", second: "2-digit",
  });

  const bugReportBody = [
    `Error: ${error.message}`,
    scope ? `Lokasi: ${scope}` : "",
    `Waktu: ${timestamp}`,
    "",
    "Apa yang sedang Anda lakukan saat error muncul?",
    "(Mohon jelaskan langkah-langkah agar tim teknis bisa reproduce)",
  ].filter(Boolean).join("\n");

  return (
    <div className="min-h-[60vh] flex items-center justify-center p-6">
      <div className="max-w-xl w-full bg-white dark:bg-gray-800 border border-red-200 dark:border-red-900/40 rounded-xl shadow-sm p-6">
        <div className="flex items-start gap-4">
          <span className="text-3xl flex-shrink-0" aria-hidden>⚠️</span>
          <div className="flex-1 min-w-0">
            <h2 className="text-lg font-bold text-gray-900 dark:text-gray-100">
              Maaf, halaman ini bermasalah
            </h2>
            <p className="text-sm text-gray-600 dark:text-gray-300 mt-2">
              Komponen yang sedang Anda buka tidak dapat ditampilkan karena ada
              kesalahan internal. <strong>Halaman lain tetap berfungsi</strong> —
              silakan navigasi via menu di samping.
            </p>

            <div className="mt-4 p-3 bg-red-50 dark:bg-red-900/20 border border-red-100 dark:border-red-900/40 rounded-lg">
              <p className="text-xs font-bold text-red-700 dark:text-red-400 uppercase tracking-wider mb-1">
                Detail Teknis
              </p>
              <p className="text-xs font-mono text-red-900 dark:text-red-300 break-words">
                {error.message || error.name || "Unknown error"}
              </p>
              {scope && (
                <p className="text-xs font-mono text-red-700 dark:text-red-400 mt-1">
                  Lokasi: <span className="font-semibold">{scope}</span>
                </p>
              )}
              <p className="text-xs font-mono text-red-700 dark:text-red-400 mt-1">
                Waktu: <span className="font-semibold">{timestamp}</span>
              </p>
            </div>

            {process.env.NODE_ENV === "development" && componentStack && (
              <details className="mt-3">
                <summary className="text-xs text-gray-500 dark:text-gray-400 cursor-pointer hover:text-gray-700 dark:hover:text-gray-200">
                  Component Stack (development only)
                </summary>
                <pre className="mt-2 p-2 bg-gray-50 dark:bg-gray-900 text-[10px] font-mono text-gray-600 dark:text-gray-400 rounded overflow-x-auto max-h-48">
                  {componentStack}
                </pre>
              </details>
            )}

            <div className="mt-5 flex flex-wrap gap-2">
              <button
                onClick={onReset}
                className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-sm font-semibold transition-colors"
              >
                🔄 Coba Lagi
              </button>
              <button
                onClick={() => window.location.reload()}
                className="px-4 py-2 bg-gray-100 dark:bg-gray-700 hover:bg-gray-200 dark:hover:bg-gray-600 text-gray-700 dark:text-gray-200 rounded-lg text-sm font-semibold transition-colors"
              >
                ↻ Reload Halaman
              </button>
              <a
                href={`mailto:teknis@jayaagungmakmur.local?subject=${encodeURIComponent("Bug Report — DSS Inventory")}&body=${encodeURIComponent(bugReportBody)}`}
                className="px-4 py-2 border border-gray-300 dark:border-gray-600 text-gray-700 dark:text-gray-200 rounded-lg text-sm font-semibold hover:bg-gray-50 dark:hover:bg-gray-700 transition-colors"
              >
                ✉️ Lapor Bug
              </a>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
