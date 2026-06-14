import type { Metadata } from "next";
import "./globals.css";
import Sidebar from "./components/Sidebar";
import ThemeProvider from "./components/ThemeProvider";
import ThemeToggle from "./components/ThemeToggle";
import { ToastProvider } from "./components/Toast";
import ErrorBoundary from "./components/ErrorBoundary";

export const metadata: Metadata = {
  title: "DSS Inventory – UD. Jaya Agung Makmur",
  description: "Decision Support System for Inventory Management",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="id" className="h-full" suppressHydrationWarning>
      <head>
        {/* Prevent flash of unstyled content on theme load */}
        <script dangerouslySetInnerHTML={{ __html: `try{var t=localStorage.getItem('theme')||(matchMedia('(prefers-color-scheme: dark)').matches?'dark':'light');document.documentElement.classList.toggle('dark',t==='dark')}catch(e){}` }} />
      </head>
      <body className="h-full flex overflow-hidden bg-white dark:bg-gray-900">
        <ThemeProvider>
          <ToastProvider>
            <div className="print:hidden"><Sidebar /></div>
            <div className="flex-1 flex flex-col overflow-hidden">
              {/* Global topbar */}
              <div className="print:hidden flex items-center justify-end px-4 h-10 bg-white dark:bg-gray-800 border-b border-gray-200 dark:border-gray-700 flex-shrink-0">
                <ThemeToggle />
              </div>
              {/* Scrollable page content — wrapped in ErrorBoundary supaya
                  crash di salah satu page tidak menghancurkan sidebar/topbar */}
              <div className="flex-1 overflow-y-auto bg-slate-100 dark:bg-gray-900">
                <ErrorBoundary scope="page">
                  {children}
                </ErrorBoundary>
              </div>
            </div>
          </ToastProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
