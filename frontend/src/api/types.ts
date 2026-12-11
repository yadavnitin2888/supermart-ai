export type Role = "owner" | "admin" | "staff";
export type StoreType = "general" | "liquor" | "snacks" | "dairy" | "other";
export type PaymentMode = "cash" | "upi" | "card" | "credit";

export interface Store {
  id: number;
  name: string;
  store_type: StoreType;
  city: string;
}
export interface Me {
  id: number;
  name: string;
  email: string;
  role: Role;
  org_name: string;
  stores: Store[];
}
export interface User {
  id: number;
  name: string;
  email: string;
  role: Role;
  store_ids: number[];
}
export interface Category {
  id: number;
  name: string;
}
export interface Product {
  id: number;
  name: string;
  sku: string;
  category_id: number;
  category: string;
  brand: string;
  unit_size: string;
  cost_price?: number;
  reorder_level: number;
  is_age_restricted: boolean;
}
export interface Pricebook {
  id: number;
  store_id: number;
  store_name: string;
  name: string;
  is_default: boolean;
}
export interface PriceItem {
  product_id: number;
  name: string;
  sku: string;
  category: string;
  price: number | null;
  cost_price?: number;
  margin?: number | null;
}
export interface Location {
  id: number;
  store_id: number;
  name: string;
  is_sale_location: boolean;
}
export interface StockRow {
  store_id: number;
  store_name: string;
  product_id: number;
  name: string;
  category: string;
  quantity: number;
  reorder_level: number;
  is_low_stock: boolean;
  locations: { location_id: number; name: string; quantity: number }[];
}
export interface Movement {
  id: number;
  change_qty: number;
  reason: string;
  note: string | null;
  created_at: string;
  location: string;
  store_name: string;
  created_by: string;
}
export interface Account {
  id: number;
  customer_name: string;
  phone: string;
  type: "retail" | "wholesale";
  balance: number;
  status: 1 | 2;
  home_store_id: number | null;
}
export interface Summary {
  revenue: number;
  orders: number;
  avg_order_value: number;
  low_stock_count: number;
  today: {
    revenue: number;
    orders: number;
    payment_split: { payment_mode: PaymentMode; amount: number; bills: number }[];
  };
  by_day: { day: string; revenue: number; orders: number }[];
  top_products: { id: number; name: string; quantity: number }[];
  by_store: { store_id: number; store_name: string; revenue: number; orders: number }[];
}
export interface BillingProduct {
  id: number;
  name: string;
  sku: string;
  unit_size: string;
  price: number;
  stock: number;
  reorder_level: number;
}
export interface BillRow {
  id: number;
  bill_no: string;
  store_name: string;
  created_at: string;
  status: "confirmed" | "cancelled";
  payment_mode: PaymentMode;
  total_amount: number;
  customer_name: string | null;
  created_by_name: string;
  item_count: number;
}
export interface Bill extends Omit<BillRow, "item_count"> {
  store_city: string;
  customer_phone: string | null;
  cancel_reason: string | null;
  items: { product_id: number; name: string; quantity: number; unit_price: number; line_total: number }[];
}
export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}
export interface ChatReply {
  answer: string;
  intent: string;
  log_id: number | null;
  clarify_options?: string[];
  /** What the database rows show, written with the query: lets the user see a misunderstanding at once. */
  understood?: string;
  debug?: Record<string, unknown>;
}

/** What the backend is doing while it answers: one per LangGraph node that starts. */
export type ChatStage =
  | "understanding"
  | "routing"
  | "analyzing"
  | "searching"
  | "writing_query"
  | "querying"
  | "processing"
  | "weather"
  | "web"
  | "flights"
  | "preparing";

export interface ChatThread {
  thread_id: string;
  title: string;
  updated_at: string;
  messages: number;
}

export interface ChatTurn {
  log_id: number;
  question: string;
  answer: string | null;
  intent: string | null;
  feedback: 1 | -1 | null;
  final_sql?: string | null;
}
