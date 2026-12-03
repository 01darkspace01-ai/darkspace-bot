import { tg } from "./tg";

/** Local development outside Telegram: open http://localhost:5173/?dev=<telegram_id> (needs DEV_AUTH=true). */
const devUser = new URLSearchParams(window.location.search).get("dev");

export class ApiError extends Error {
  constructor(public code: string, public status: number) {
    super(code);
  }
}

function headers(extra?: Record<string, string>): Record<string, string> {
  const h: Record<string, string> = { ...(extra || {}) };
  if (tg?.initData) h["X-Telegram-Init-Data"] = tg.initData;
  else if (devUser) h["X-Dev-User"] = devUser;
  return h;
}

async function handle<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let code = "error.generic";
    try {
      code = (await res.json()).error || code;
    } catch {
      /* not json */
    }
    throw new ApiError(code, res.status);
  }
  return res.json();
}

export const api = {
  get<T>(path: string): Promise<T> {
    return fetch(path, { headers: headers() }).then((r) => handle<T>(r));
  },
  post<T>(path: string, body?: unknown): Promise<T> {
    return fetch(path, {
      method: "POST",
      headers: headers({ "Content-Type": "application/json" }),
      body: JSON.stringify(body ?? {}),
    }).then((r) => handle<T>(r));
  },
  patch<T>(path: string, body: unknown): Promise<T> {
    return fetch(path, {
      method: "PATCH",
      headers: headers({ "Content-Type": "application/json" }),
      body: JSON.stringify(body),
    }).then((r) => handle<T>(r));
  },
  form<T>(path: string, form: FormData): Promise<T> {
    return fetch(path, { method: "POST", headers: headers(), body: form }).then((r) => handle<T>(r));
  },
  /** Short-lived link that opens a private file outside the Mini App. */
  fileLink(fileId: number): Promise<{ url: string }> {
    return this.get<{ url: string }>(`/api/files/${fileId}/link`);
  },
  async blob(fileId: number): Promise<Blob> {
    const res = await fetch(`/api/files/${fileId}`, { headers: headers() });
    if (!res.ok) throw new ApiError("error.not_found", res.status);
    return res.blob();
  },
  /** Private files need the auth header, so they are fetched as blobs. */
  async blobUrl(fileId: number): Promise<string> {
    const res = await fetch(`/api/files/${fileId}`, { headers: headers() });
    if (!res.ok) throw new ApiError("error.not_found", res.status);
    return URL.createObjectURL(await res.blob());
  },
};

// ---- types --------------------------------------------------------------------

export type Lang = "uz" | "ru" | "en";
export type Theme = "light" | "dark" | "auto";
export type Role = "main_admin" | "company_admin" | "guest" | "blocked";
export type L10n = Record<Lang, string>;

export interface Me {
  telegram_id: number;
  role: Role;
  language: Lang;
  theme: Theme;
  company: { id: number; name: string; status: string } | null;
  login: string | null;
  signed_in?: boolean;
  pending_request: { id: number; status: string; company_name: string; reject_reason: string | null } | null;
}

export interface Service {
  id: number;
  code: string;
  group: "dev" | "network" | "security" | "other";
  icon: string;
  name: L10n;
  description: L10n;
}

export interface FileInfo {
  id: number;
  name: string;
  mime: string;
  size: number;
}

export interface Payment {
  id: number;
  order_id: number;
  company_id: number;
  amount: number;
  status: "pending" | "approved" | "rejected";
  reject_reason: string | null;
  uploaded_at: string;
  reviewed_at: string | null;
  files: FileInfo[];
  company?: string;
  service_id?: number | null;
  kind?: OrderKind;
  items?: OrderItem[];
  order_price?: number;
}

export type WorkStatus = "review" | "priced" | "negotiation" | "in_progress" | "cancelled" | "awaiting_confirmation" | "done";
export type OrderKind = "service" | "product";

export interface OrderItem {
  product_id: number | null;
  icon: string;
  qty: number;
  price: number;
  name: L10n;
}

/** Anything that names what an order is about (orders, calendar events, attention items). */
export interface OrderRef {
  kind?: OrderKind;
  service_id?: number | null;
  items?: OrderItem[];
}

export interface PriceOfferStep {
  by: "admin" | "client";
  amount: number;
  comment: string | null;
  result: "accepted" | "countered" | "declined" | null;
  at: string;
}

export interface Product {
  id: number;
  icon: string;
  name: L10n;
  description: L10n;
  raw: Record<string, string>;
  price: number;
  stock: number;
  is_active: boolean;
  photo_id: number | null;
}
export type PayStatus = "none" | "unpaid" | "checking" | "partial" | "paid";

export interface Order extends OrderRef {
  id: number;
  kind: OrderKind;
  items: OrderItem[];
  client_offer: number | null;
  company_id: number;
  company: string | null;
  service_id: number | null;
  urgency: "normal" | "urgent";
  price: number | null;
  work_status: WorkStatus;
  payment_status: PayStatus;
  paid: number;
  created_at: string;
  has_return: boolean;
  description?: string;
  admin_comment?: string | null;
  decline_comment?: string | null;
  price_set_at?: string | null;
  accepted_at?: string | null;
  cancelled_at?: string | null;
  completed_at?: string | null;
  confirmed_at?: string | null;
  files?: FileInfo[];
  payments?: Payment[];
  offers?: PriceOfferStep[];
  agreed_by?: "client" | "admin" | null;
  cancelled_by?: "client" | "admin" | null;
  cancel_reason?: string | null;
}

export interface Balance {
  ordered: number;
  paid: number;
  pending: number;
  debt: number;
  overpaid: number;
}

export interface Company {
  id: number;
  name: string;
  inn: string;
  sphere: string;
  address: string;
  contact_name: string;
  contact_position: string;
  phone: string;
  status: "active" | "terminated";
  connected_at: string;
  terminated_at: string | null;
  termination_reason: string | null;
  termination_comment: string | null;
  balance: Balance;
  attention: number;
}

export interface CompanyDetail extends Company {
  login: string | null;
  telegram_linked: boolean;
  orders: Order[];
  payments: Payment[];
  documents: FileInfo[];
}

export interface AccessRequest {
  id: number;
  telegram_id: number;
  company_name: string;
  inn: string;
  sphere: string;
  address: string;
  contact_name: string;
  contact_position: string;
  phone: string;
  status: "pending" | "approved" | "rejected";
  reject_reason: string | null;
  created_at: string;
  files: FileInfo[];
}

export interface AttentionItem extends OrderRef {
  type: "access_request" | "receipt" | "new_order" | "not_done" | "negotiation" | "shop_order";
  id: number;
  order_id?: number;
  company: string;
  amount?: number | null;
  service_id?: number | null;
  urgency?: string;
  at: string | null;
}

export interface Dashboard {
  active_companies: number;
  total_debt: number;
  received_month: number;
  attention_count: number;
  attention: AttentionItem[];
  top_debtors: { company_id: number; company: string; debt: number }[];
  monthly_income: number[];
  year: number;
  recent_orders: Order[];
}

export interface CalendarEvent extends OrderRef {
  type: "order" | "payment";
  at: string;
  order_id: number;
  payment_id?: number;
  service_id: number | null;
  company_id: number;
  company: string;
  price?: number | null;
  amount?: number;
  work_status?: WorkStatus;
}

export interface CalendarData {
  year: number;
  month: number;
  events: CalendarEvent[];
  totals: { ordered: number; paid: number; debt: number };
}
