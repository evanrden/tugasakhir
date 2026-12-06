const BASE_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

export interface Summary {
  total_products: number;
  total_stock_value: number;
  critical_alerts: number;
  pending_orders: number;
}

export interface ABCDistribution {
  category: string;
  count: number;
  total_value: number;
}

export interface AlertItem {
  sku: string;
  name: string;
  current_stock: number;
  safety_stock: number;
  rop: number;
  status: "CRITICAL" | "WARNING";
  action_label: string;
}

export interface Recommendation {
  product_id: string;
  sku: string;
  name: string;
  abc_category: string | null;
  current_stock: number;
  safety_stock: number;
  rop: number;
  eoq: number;
  forecast_next_period: number;
  mape: number | null;
  status: "CRITICAL" | "WARNING" | "OK";
  calculated_at: string;
  trend_direction: string | null;
  yoy_growth_rate: number | null;
  demand_cv: number | null;
}

export interface ProductTrend {
  id: string;
  product_id: string;
  calculated_at: string;
  avg_monthly_demand: number | null;
  demand_std_monthly: number | null;
  demand_cv: number | null;
  yoy_growth_rate: number | null;
  trend_direction: string | null;
  trend_slope: number | null;
  peak_month: number | null;
  low_month: number | null;
  seasonality_strength: number | null;
  total_months: number | null;
}

export interface ForecastPoint {
  year: number;
  month: number;
  actual: number;
}

export interface ForecastData {
  history: ForecastPoint[];
  forecast_next_period: number | null;
  trend: ProductTrend | null;
}

export interface Category {
  id: string;
  name: string;
  description: string | null;
}

export interface Product {
  id: string;
  sku: string;
  name: string;
  category_id: string;
  unit_price: number;
  cost_price: number | null;       // harga beli standar / HPP (referensi)
  holding_cost: number;
  current_stock: number;
  abc_category: string | null;
  category: Category | null;
}

export interface ProductCreatePayload {
  sku: string;
  name: string;
  category_id: string;
  unit_price: number;
  holding_cost: number;
  current_stock: number;
}

// Default timeout: 30s. Operasi berat seperti /dss/run dapat override via options.signal.
const DEFAULT_TIMEOUT_MS = 30_000;

async function apiFetch<T>(path: string, options?: RequestInit): Promise<T> {
  // Honor caller-provided signal jika ada; jika tidak, pakai AbortSignal.timeout.
  const signal = options?.signal ?? AbortSignal.timeout(DEFAULT_TIMEOUT_MS);
  let res: Response;
  try {
    res = await fetch(`${BASE_URL}${path}`, {
      cache: "no-store",
      headers: { "Content-Type": "application/json" },
      ...options,
      signal,
    });
  } catch (err) {
    if (err instanceof DOMException && err.name === "TimeoutError") {
      throw new Error(`Request ke ${path} timeout setelah ${DEFAULT_TIMEOUT_MS / 1000} detik.`);
    }
    if (err instanceof DOMException && err.name === "AbortError") {
      throw err;  // caller batalkan request — propagasi apa adanya
    }
    throw new Error(`Tidak dapat terhubung ke server (${path}). Pastikan backend berjalan.`);
  }
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    // Pydantic 422 validation error: `detail` adalah ARRAY of objects
    //   [{ "type":"missing", "loc":["body","field"], "msg":"...", "input":... }, ...]
    // Custom HTTPException: `detail` adalah STRING.
    // Tanpa branching ini, JS akan render "[object Object]" karena implicit
    // toString() pada array of objects.
    const detail = (body as { detail?: unknown }).detail;
    let msg: string;
    if (typeof detail === "string") {
      msg = detail;
    } else if (Array.isArray(detail)) {
      msg = detail
        .map((e: { loc?: unknown[]; msg?: string }) => {
          const path = Array.isArray(e.loc) ? e.loc.slice(1).join(".") : "";
          return path ? `${path}: ${e.msg ?? "invalid"}` : (e.msg ?? "invalid");
        })
        .join("; ");
    } else {
      msg = `API error ${res.status}`;
    }
    throw new Error(msg);
  }
  if (res.status === 204) return undefined as unknown as T;
  return res.json() as Promise<T>;
}

// Dashboard
export const fetchSummary = () => apiFetch<Summary>("/dashboard/summary");
export const fetchABC = () => apiFetch<ABCDistribution[]>("/dashboard/abc");
export const fetchAlerts = () => apiFetch<AlertItem[]>("/dashboard/alerts");
export const fetchRecommendations = () => apiFetch<Recommendation[]>("/dashboard/recommendations");
export const fetchForecast = (productId: string) =>
  apiFetch<ForecastData>(`/dashboard/forecast/${productId}`);

// Products
export const fetchProducts = (params?: { supplier_id?: string; category_id?: string; abc_category?: string; q?: string }) => {
  const qs = new URLSearchParams();
  if (params?.supplier_id)  qs.set("supplier_id",  params.supplier_id);
  if (params?.category_id)  qs.set("category_id",  params.category_id);
  if (params?.abc_category) qs.set("abc_category", params.abc_category);
  if (params?.q)            qs.set("q",            params.q);
  const s = qs.toString();
  return apiFetch<Product[]>(`/products/${s ? `?${s}` : ""}`);
};
export const createProduct = (payload: ProductCreatePayload) =>
  apiFetch<Product>("/products/", { method: "POST", body: JSON.stringify(payload) });
export const updateProduct = (id: string, payload: Partial<ProductCreatePayload>) =>
  apiFetch<Product>(`/products/${id}`, { method: "PATCH", body: JSON.stringify(payload) });
export const deleteProduct = (id: string) =>
  apiFetch<void>(`/products/${id}`, { method: "DELETE" });
export const adjustStock = (id: string, adjustment: number, reason: string) =>
  apiFetch<Product>(`/products/${id}/adjust-stock`, { method: "PATCH", body: JSON.stringify({ adjustment, reason }) });

export interface ProductSupplierLink {
  id: string;
  product_id: string;
  supplier_id: string;
  is_primary: number;
  notes: string | null;
  supplier: Supplier | null;
}
export const fetchProductSuppliers = (productId: string) =>
  apiFetch<ProductSupplierLink[]>(`/products/${productId}/suppliers`);
export const addProductSupplier = (
  productId: string,
  payload: { supplier_id: string; is_primary: number; notes?: string | null },
) => apiFetch<ProductSupplierLink>(`/products/${productId}/suppliers`, { method: "POST", body: JSON.stringify(payload) });
export const removeProductSupplier = (productId: string, supplierId: string) =>
  apiFetch<void>(`/products/${productId}/suppliers/${supplierId}`, { method: "DELETE" });
export const setProductSupplierPrimary = (productId: string, supplierId: string) =>
  apiFetch<ProductSupplierLink>(`/products/${productId}/suppliers/${supplierId}`, { method: "PATCH" });

export interface DSSDetail {
  product: { id: string; sku: string; name: string; abc_category: string | null; unit_price: number; holding_cost: number; current_stock: number };
  abc: { category: string; annual_usage_value: number | null; cumulative_pct: number | null };
  forecast: { method: string; forecast_next_period: number; forecast_adjusted: number; mape: number | null; history_12m: number[]; wma_weights: number[] };
  eoq: { annual_demand: number; ordering_cost: number; holding_cost: number; eoq: number; orders_per_year: number; total_annual_cost: number };
  safety_stock: { avg_daily_demand: number; max_daily_demand: number; avg_lead_time: number; max_lead_time: number; demand_std_monthly: number | null; safety_stock: number; formula_used: string };
  rop: { rop: number; avg_daily_demand: number; avg_lead_time: number; safety_stock: number };
  trend: { direction: string | null; yoy_growth_rate: number | null; demand_cv: number | null; peak_month: number | null; low_month: number | null; avg_monthly_demand: number | null; demand_std_monthly: number | null; total_months: number | null } | null;
  status: string;
}
export const fetchDSSDetail = (productId: string) =>
  apiFetch<DSSDetail>(`/dss/detail/${productId}`);

// Categories
export const fetchCategories = () => apiFetch<Category[]>("/categories/");
export const createCategory = (payload: { name: string; description?: string | null }) =>
  apiFetch<Category>("/categories/", { method: "POST", body: JSON.stringify(payload) });
export const updateCategory = (id: string, payload: { name: string; description?: string | null }) =>
  apiFetch<Category>(`/categories/${id}`, { method: "PATCH", body: JSON.stringify(payload) });
export const deleteCategory = (id: string) =>
  apiFetch<void>(`/categories/${id}`, { method: "DELETE" });

// Suppliers
export interface Supplier {
  id: string;
  name: string;
  origin_country: string;
  lead_time_avg: number;
}
export const fetchSuppliers = () => apiFetch<Supplier[]>("/suppliers/");
export const createSupplier = (payload: Omit<Supplier, "id">) =>
  apiFetch<Supplier>("/suppliers/", { method: "POST", body: JSON.stringify(payload) });
export const updateSupplier = (id: string, payload: Omit<Supplier, "id">) =>
  apiFetch<Supplier>(`/suppliers/${id}`, { method: "PUT", body: JSON.stringify(payload) });
export const deleteSupplier = (id: string) =>
  apiFetch<void>(`/suppliers/${id}`, { method: "DELETE" });

// DSS
// /dss/run memproses semua produk (ABC + forecasting + EOQ + ROP). Pada katalog
// ~317 produk butuh ~60 detik. Naikkan timeout ke 3 menit supaya tidak dianggap
// gagal padahal sebenarnya backend masih bekerja.
export const runDSS = () => apiFetch<unknown[]>("/dss/run", {
  method: "POST",
  signal: AbortSignal.timeout(180_000),
});

export interface ReorderSuggestion {
  product_id: string;
  sku: string;
  name: string;
  abc_category: string | null;
  current_stock: number;
  rop: number;
  safety_stock: number;
  suggested_order_qty: number;
  status: "CRITICAL" | "WARNING";
  primary_supplier: { id: string; name: string; lead_time_avg: number } | null;
}
export const fetchReorderSuggestions = () =>
  apiFetch<ReorderSuggestion[]>("/dss/reorder-suggestions");

export interface DSSParameters {
  lead_time_buffer_days: number;
  safety_stock_multiplier: number;
  service_level_z: number;
  abc_a_multiplier: number;
  abc_b_multiplier: number;
  abc_c_multiplier: number;
  updated_at?: string | null;
}

export const fetchDSSParameters = () =>
  apiFetch<DSSParameters>("/dss/parameters");

export const updateDSSParameters = (payload: Partial<Omit<DSSParameters, "updated_at">>) =>
  apiFetch<DSSParameters>("/dss/parameters", {
    method: "PATCH",
    body: JSON.stringify(payload),
  });

// Pagination
export interface Page<T> {
  items: T[];
  total: number;
  skip: number;
  limit: number;
}

// Customer
export type CustomerType = "LANGGANAN" | "UMUM";
export interface Customer {
  id: string;
  code: string;
  name: string;
  type: CustomerType;
  is_active: number;
}
export interface CustomerCreatePayload {
  code: string;
  name: string;
  type: CustomerType;
  is_active?: number;
}
export interface CustomerUpdatePayload {
  code?: string;
  name?: string;
  type?: CustomerType;
  is_active?: number;
}
export interface CustomerStats {
  customer: Customer;
  summary: {
    total_transactions: number;
    total_quantity: number;
    total_revenue: number;
    first_transaction: string | null;
    last_transaction: string | null;
  };
  favorite_products: Array<{
    sku: string;
    name: string;
    total_quantity: number;
    transactions: number;
  }>;
}
export const fetchCustomers = (params?: {
  type?: CustomerType;
  is_active?: number;
  search?: string;
}) => {
  const q = new URLSearchParams();
  if (params?.type) q.set("type", params.type);
  if (params?.is_active !== undefined) q.set("is_active", String(params.is_active));
  if (params?.search) q.set("search", params.search);
  const qs = q.toString();
  return apiFetch<Customer[]>(`/customers/${qs ? `?${qs}` : ""}`);
};
export const fetchCustomerStats = (id: string) =>
  apiFetch<CustomerStats>(`/customers/${id}/stats`);

export interface CustomerMonthlyTrendPoint {
  year: number;
  month: number;
  label: string;       // "Jan 26", "Feb 26", ...
  n_tx: number;
  quantity: number;
  revenue: number;
}
export interface CustomerMonthlyTrend {
  customer_id: string;
  anchor_date: string;
  months: number;
  series: CustomerMonthlyTrendPoint[];
}
export const fetchCustomerMonthlyTrend = (id: string, months = 12) =>
  apiFetch<CustomerMonthlyTrend>(`/customers/${id}/monthly-trend?months=${months}`);

// Dashboard activity (time-windowed KPIs)
export interface DashboardActivityKPI {
  total_revenue: number;
  total_quantity: number;
  total_transactions: number;
  active_customers: number;
}
export interface DashboardActivityTopProduct {
  product_id: string;
  sku: string;
  name: string;
  quantity: number;
  revenue: number;
}
export interface DashboardActivity {
  label: string;
  period_from: string;
  period_to: string;
  anchor_date: string;
  kpi: DashboardActivityKPI;
  top_products: DashboardActivityTopProduct[];
}
export const fetchDashboardActivity = (params: { days?: number; date_from?: string; date_to?: string }) => {
  const q = new URLSearchParams();
  if (params.days != null)  q.set("days", String(params.days));
  if (params.date_from)     q.set("date_from", params.date_from);
  if (params.date_to)       q.set("date_to", params.date_to);
  const qs = q.toString();
  return apiFetch<DashboardActivity>(`/dashboard/activity${qs ? `?${qs}` : ""}`);
};

export interface CustomerTransaction {
  id: string;
  transaction_date: string;
  quantity: number;
  sku: string;
  product_name: string;
  unit_price: number;
  subtotal: number;
}
export const fetchCustomerTransactions = (id: string, params?: { skip?: number; limit?: number }) => {
  const q = new URLSearchParams();
  if (params?.skip != null)  q.set("skip", String(params.skip));
  if (params?.limit != null) q.set("limit", String(params.limit));
  const qs = q.toString();
  return apiFetch<Page<CustomerTransaction>>(`/customers/${id}/transactions${qs ? `?${qs}` : ""}`);
};
export const createCustomer = (payload: CustomerCreatePayload) =>
  apiFetch<Customer>("/customers/", { method: "POST", body: JSON.stringify(payload) });
export const updateCustomer = (id: string, payload: CustomerUpdatePayload) =>
  apiFetch<Customer>(`/customers/${id}`, { method: "PATCH", body: JSON.stringify(payload) });
export const deleteCustomer = (id: string) =>
  apiFetch<void>(`/customers/${id}`, { method: "DELETE" });

// Sales
export interface SalesTransaction {
  id: string;
  product_id: string;
  quantity: number;
  transaction_date: string;
  customer_id: string | null;
}
export interface SalesCreatePayload {
  product_id: string;
  quantity: number;
  transaction_date: string;
  customer_id?: string | null;
}
export const fetchSales = (params?: {
  product_id?: string;
  date_from?: string;
  date_to?: string;
  skip?: number;
  limit?: number;
  signal?: AbortSignal;
}) => {
  const q = new URLSearchParams();
  if (params?.product_id) q.set("product_id", params.product_id);
  if (params?.date_from)  q.set("date_from", params.date_from);
  if (params?.date_to)    q.set("date_to", params.date_to);
  if (params?.skip != null)  q.set("skip", String(params.skip));
  if (params?.limit != null) q.set("limit", String(params.limit));
  const qs = q.toString();
  return apiFetch<Page<SalesTransaction>>(`/sales/${qs ? `?${qs}` : ""}`, { signal: params?.signal });
};
export const recordSale = (payload: SalesCreatePayload) =>
  apiFetch<SalesTransaction>("/sales/", { method: "POST", body: JSON.stringify(payload) });
export const deleteSale = (id: string) =>
  apiFetch<void>(`/sales/${id}`, { method: "DELETE" });
export interface SalesUpdatePayload { quantity?: number; transaction_date?: string; customer_id?: string | null }

// ── Sales grouped (paginate per nota, bukan per individual sale) ──
export interface SalesGroup {
  customer_id: string | null;
  transaction_date: string;
  items: SalesTransaction[];
}
export interface SalesGroupPage {
  items: SalesGroup[];   // 1 item = 1 nota (bisa berisi N produk)
  total: number;         // total nota
  skip: number;
  limit: number;
}
export const fetchSalesGrouped = (params?: {
  product_id?: string;
  date_from?: string;
  date_to?: string;
  skip?: number;
  limit?: number;
  signal?: AbortSignal;
}) => {
  const q = new URLSearchParams();
  if (params?.product_id) q.set("product_id", params.product_id);
  if (params?.date_from)  q.set("date_from", params.date_from);
  if (params?.date_to)    q.set("date_to", params.date_to);
  if (params?.skip != null)  q.set("skip", String(params.skip));
  if (params?.limit != null) q.set("limit", String(params.limit));
  const qs = q.toString();
  return apiFetch<SalesGroupPage>(`/sales/grouped${qs ? `?${qs}` : ""}`, { signal: params?.signal });
};
export const updateSale = (id: string, payload: SalesUpdatePayload) =>
  apiFetch<SalesTransaction>(`/sales/${id}`, { method: "PATCH", body: JSON.stringify(payload) });

// Inbound / Purchases
export interface InboundDetail {
  id: string;
  product_id: string;
  quantity_ordered: number;
  unit_cost: number | null;        // harga beli aktual per unit (IDR)
}
export interface InboundOrder {
  id: string;
  supplier_id: string;
  order_date: string;
  ordering_cost: number;
  status: string;
  arrival_date: string | null;
  details: InboundDetail[];
  supplier: Supplier | null;
}
export interface InboundDetailPayload {
  product_id: string;
  quantity_ordered: number;
  unit_cost?: number | null;       // optional — kalau null backend pakai product.cost_price
}
export interface InboundCreatePayload {
  supplier_id: string;
  order_date: string;
  ordering_cost: number;
  status: string;
  details: InboundDetailPayload[];
}
export interface InboundUpdatePayload {
  arrival_date?: string;
  status?: string;
}
export const fetchInbound = (params?: { limit?: number; skip?: number }) => {
  const q = new URLSearchParams();
  if (params?.limit != null) q.set("limit", String(params.limit));
  if (params?.skip != null)  q.set("skip",  String(params.skip));
  const qs = q.toString();
  return apiFetch<{ items: InboundOrder[]; total: number; skip: number; limit: number }>(`/inbound/${qs ? `?${qs}` : ""}`)
    .then((res) => res.items);
};

/** Versi paginated yang mengembalikan full Page object (untuk halaman Purchases). */
export const fetchInboundPaged = (params?: { limit?: number; skip?: number; signal?: AbortSignal }) => {
  const q = new URLSearchParams();
  if (params?.limit != null) q.set("limit", String(params.limit));
  if (params?.skip != null)  q.set("skip",  String(params.skip));
  const qs = q.toString();
  return apiFetch<Page<InboundOrder>>(`/inbound/${qs ? `?${qs}` : ""}`, { signal: params?.signal });
};
export const createInboundOrder = (payload: InboundCreatePayload) =>
  apiFetch<InboundOrder>("/inbound/", { method: "POST", body: JSON.stringify(payload) });
export const updateInboundOrder = (id: string, payload: InboundUpdatePayload) =>
  apiFetch<InboundOrder>(`/inbound/${id}`, { method: "PATCH", body: JSON.stringify(payload) });
export const editInboundOrder = (id: string, payload: InboundCreatePayload) =>
  apiFetch<InboundOrder>(`/inbound/${id}`, { method: "PUT", body: JSON.stringify(payload) });
export const deleteInboundOrder = (id: string) =>
  apiFetch<void>(`/inbound/${id}`, { method: "DELETE" });

// Stock Movements
export interface StockMovement {
  id: string;
  product_id: string;
  movement_type: "SALE" | "PURCHASE" | "ADJUSTMENT";
  quantity: number;
  stock_before: number;
  stock_after: number;
  reference_id: string | null;
  notes: string | null;
  created_at: string;
  product_sku: string | null;
  product_name: string | null;
}
export interface StockMovementSummary {
  total: number;
  by_type: { SALE: number; PURCHASE: number; ADJUSTMENT: number };
}
export const fetchStockMovementSummary = (params?: {
  date_from?: string;
  date_to?: string;
  signal?: AbortSignal;
}) => {
  const q = new URLSearchParams();
  if (params?.date_from) q.set("date_from", params.date_from);
  if (params?.date_to)   q.set("date_to", params.date_to);
  const qs = q.toString();
  return apiFetch<StockMovementSummary>(`/stock-movements/summary${qs ? `?${qs}` : ""}`, { signal: params?.signal });
};

export const fetchStockMovements = (params?: {
  product_id?: string;
  movement_type?: string;
  date_from?: string;
  date_to?: string;
  skip?: number;
  limit?: number;
  signal?: AbortSignal;
}) => {
  const q = new URLSearchParams();
  if (params?.product_id)    q.set("product_id", params.product_id);
  if (params?.movement_type) q.set("movement_type", params.movement_type);
  if (params?.date_from)     q.set("date_from", params.date_from);
  if (params?.date_to)       q.set("date_to", params.date_to);
  if (params?.skip != null)  q.set("skip", String(params.skip));
  if (params?.limit != null) q.set("limit", String(params.limit));
  const qs = q.toString();
  return apiFetch<Page<StockMovement>>(`/stock-movements/${qs ? `?${qs}` : ""}`, { signal: params?.signal });
};

// Import
export const downloadTemplate = () =>
  `${BASE_URL}/import/template`;

export interface ImportSuppliersPayload { suppliers: { name: string; country: string; lead_time_days: number }[] }
export interface ImportProductsPayload  { products:  { sku: string; name: string; category_name: string; unit_price: number; holding_cost: number; current_stock: number }[] }
export interface ImportSalesPayload     { transactions: { sku: string; date: string; quantity: number }[] }

export interface ImportResult { created?: number; updated?: number; inserted?: number; skipped: number; errors: string[] }

export const importSuppliers = (payload: ImportSuppliersPayload) =>
  apiFetch<ImportResult>("/import/suppliers", { method: "POST", body: JSON.stringify(payload) });
export const importProducts = (payload: ImportProductsPayload) =>
  apiFetch<ImportResult>("/import/products", { method: "POST", body: JSON.stringify(payload) });
export const importSales = (payload: ImportSalesPayload) =>
  apiFetch<ImportResult>("/import/sales", { method: "POST", body: JSON.stringify(payload) });

// Reports
export interface SalesRecapRow {
  product_id: string;
  sku: string;
  name: string;
  abc_category: string | null;
  monthly: number[];           // 12 elements: index 0 = Jan, 11 = Dec (qty)
  total: number;               // total qty
  monthly_revenue: number[];   // 12 elements: monthly revenue (IDR)
  total_revenue: number;       // total revenue (IDR)
  unit_price: number;
  // YoY comparison (populated when compare=true)
  prev_total?: number | null;
  prev_total_revenue?: number | null;
  growth_pct?: number | null;
}
export interface SalesRecapResponse {
  year: number;
  available_years: number[];
  products: SalesRecapRow[];
  compare_year?: number | null;
}
export interface StockBalanceProduct {
  product_id: string;
  sku: string;
  name: string;
  abc_category: string | null;
  current_stock: number;
  unit_price: number;
  stock_value: number;
}
export interface StockBalanceCategory {
  category_id: string;
  category_name: string;
  products: StockBalanceProduct[];
  total_stock_value: number;
  total_products: number;
}
export interface OverstockItem {
  product_id: string;
  sku: string;
  name: string;
  abc_category: string | null;
  current_stock: number;
  eoq: number;
  threshold: number;
  excess_qty: number;
  unit_price: number;
  excess_value: number;
}
export const fetchSalesRecap = (year?: number, compare = false) => {
  const params = new URLSearchParams();
  if (year) params.set("year", String(year));
  if (compare) params.set("compare", "true");
  const qs = params.toString();
  return apiFetch<SalesRecapResponse>(`/reports/sales-recap${qs ? `?${qs}` : ""}`);
};
export const fetchStockBalance = () =>
  apiFetch<StockBalanceCategory[]>("/reports/stock-balance");
export const fetchOverstock = (threshold_multiplier = 2.0) =>
  apiFetch<OverstockItem[]>(`/reports/overstock?threshold_multiplier=${threshold_multiplier}`);

// PDF download URLs — direct anchor href (browser akan handle download).
export const salesRecapPdfUrl = (year?: number) =>
  `${BASE_URL}/reports/sales-recap/pdf${year ? `?year=${year}` : ""}`;
export const stockBalancePdfUrl = () =>
  `${BASE_URL}/reports/stock-balance/pdf`;
export const overstockPdfUrl = (threshold_multiplier = 2.0) =>
  `${BASE_URL}/reports/overstock/pdf?threshold_multiplier=${threshold_multiplier}`;

// Sales by Customer breakdown report
export interface CustomerTypeBreakdown {
  type: "LANGGANAN" | "UMUM";
  n_customers: number;
  n_transactions: number;
  total_quantity: number;
  total_revenue: number;
  revenue_pct: number;
}
export interface TopCustomerRow {
  customer_id: string;
  code: string;
  name: string;
  type: "LANGGANAN" | "UMUM";
  n_transactions: number;
  total_quantity: number;
  total_revenue: number;
}
export interface SalesByCustomerResponse {
  year: number | null;
  available_years: number[];
  breakdown: CustomerTypeBreakdown[];
  top_customers: TopCustomerRow[];
  grand_total_revenue: number;
}
export const fetchSalesByCustomer = (year?: number) =>
  apiFetch<SalesByCustomerResponse>(`/reports/sales-by-customer${year ? `?year=${year}` : ""}`);
