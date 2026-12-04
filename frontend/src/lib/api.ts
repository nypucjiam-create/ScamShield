// Thin fetch wrapper for the ScamShield API (same-origin via the Next.js /api rewrite).
// - Cookie auth (httpOnly access/refresh cookies set by the backend).
// - Double-submit CSRF: the readable `ss_csrf` cookie is echoed in X-CSRF-Token on mutations.
// - Active organisation context is sent as X-Org-Id (stored in localStorage "ss_org").
// - On 401 the refresh endpoint is tried once, then the request is replayed.

export const API_BASE = "/api/v1";
const ORG_KEY = "ss_org";

export type ApiErrorBody = {
  code: string;
  message_key?: string;
  detail?: unknown;
  request_id?: string;
  [k: string]: unknown;
};

export class ApiError extends Error {
  status: number;
  code: string;
  body: ApiErrorBody | null;
  constructor(status: number, body: ApiErrorBody | null) {
    super(body?.code ?? `http_${status}`);
    this.status = status;
    this.code = body?.code ?? (status === 0 ? "network" : "generic");
    this.body = body;
  }
  get field(): string | undefined {
    const f = this.body?.field;
    if (typeof f === "string") return f;
    // Request validation (422) lists fields as [{ loc: ["body", "email"], ... }]: take the first one's name.
    const list = this.body?.fields;
    const loc = Array.isArray(list) && list.length > 0 ? (list[0] as { loc?: unknown }).loc : undefined;
    const last = Array.isArray(loc) ? loc[loc.length - 1] : undefined;
    return typeof last === "string" ? last : undefined;
  }
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") return null;
  const m = document.cookie.split("; ").find((c) => c.startsWith(`${name}=`));
  return m ? decodeURIComponent(m.slice(name.length + 1)) : null;
}

export function getOrgId(): string | null {
  try {
    return localStorage.getItem(ORG_KEY);
  } catch {
    return null;
  }
}

export function setOrgId(id: string | null): void {
  try {
    if (id) localStorage.setItem(ORG_KEY, id);
    else localStorage.removeItem(ORG_KEY);
  } catch {
    /* storage unavailable: org context falls back to personal */
  }
}

let csrfPromise: Promise<string | null> | null = null;

async function ensureCsrf(): Promise<string | null> {
  const existing = readCookie("ss_csrf");
  if (existing) return existing;
  if (!csrfPromise) {
    csrfPromise = fetch(`${API_BASE}/auth/csrf`, { credentials: "same-origin" })
      .then(async (r) => {
        if (!r.ok) return null;
        const body = (await r.json().catch(() => null)) as { csrf_token?: string } | null;
        return readCookie("ss_csrf") ?? body?.csrf_token ?? null;
      })
      .catch(() => null)
      .finally(() => {
        csrfPromise = null;
      });
  }
  return csrfPromise;
}

let refreshPromise: Promise<boolean> | null = null;

async function tryRefresh(): Promise<boolean> {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      const token = await ensureCsrf();
      const r = await fetch(`${API_BASE}/auth/refresh`, {
        method: "POST",
        credentials: "same-origin",
        headers: token ? { "X-CSRF-Token": token } : {},
      }).catch(() => null);
      return !!r && r.ok;
    })().finally(() => {
      refreshPromise = null;
    });
  }
  return refreshPromise;
}

export type RequestOpts = {
  method?: "GET" | "POST" | "PUT" | "PATCH" | "DELETE";
  body?: unknown;
  form?: FormData;
  query?: Record<string, string | number | boolean | null | undefined>;
  headers?: Record<string, string>;
  /** Do not send X-Org-Id even if an organisation is selected. */
  personal?: boolean;
  signal?: AbortSignal;
  raw?: boolean;
};

export function buildUrl(path: string, query?: RequestOpts["query"]): string {
  const qs = new URLSearchParams();
  if (query) {
    for (const [k, v] of Object.entries(query)) {
      if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
    }
  }
  const s = qs.toString();
  return `${API_BASE}${path}${s ? `?${s}` : ""}`;
}

async function send(path: string, opts: RequestOpts): Promise<Response> {
  const method = opts.method ?? (opts.body !== undefined || opts.form ? "POST" : "GET");
  const headers: Record<string, string> = { Accept: "application/json", ...(opts.headers ?? {}) };
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.body !== undefined) {
    headers["Content-Type"] = "application/json";
    body = JSON.stringify(opts.body);
  }
  if (method !== "GET") {
    const token = await ensureCsrf();
    if (token) headers["X-CSRF-Token"] = token;
  }
  const org = opts.personal ? null : getOrgId();
  if (org) headers["X-Org-Id"] = org;
  return fetch(buildUrl(path, opts.query), { method, headers, body, credentials: "same-origin", signal: opts.signal });
}

export async function api<T = unknown>(path: string, opts: RequestOpts = {}): Promise<T> {
  let res: Response;
  try {
    res = await send(path, opts);
    if (res.status === 401 && !path.startsWith("/auth/")) {
      if (await tryRefresh()) res = await send(path, opts);
    }
    if (res.status === 403) {
      const peek = (await res.clone().json().catch(() => null)) as ApiErrorBody | null;
      if (peek?.code === "csrf_failed") {
        // Stale CSRF cookie: drop it and retry once with a fresh token.
        document.cookie = "ss_csrf=; path=/; max-age=0";
        res = await send(path, opts);
      }
    }
  } catch (e) {
    if ((e as Error)?.name === "AbortError") throw e;
    throw new ApiError(0, { code: "network" });
  }
  if (!res.ok) {
    const body = (await res.json().catch(() => null)) as ApiErrorBody | null;
    if (res.status === 400 && body?.code === "invalid_org") setOrgId(null);
    throw new ApiError(res.status, body);
  }
  if (opts.raw) return res as unknown as T;
  if (res.status === 204) return undefined as T;
  const ct = res.headers.get("content-type") ?? "";
  return (ct.includes("application/json") ? await res.json() : await res.text()) as T;
}

/** Download a binary/text response as a file in the browser. */
export async function download(path: string, filename: string, opts: RequestOpts = {}): Promise<void> {
  const res = await api<Response>(path, { ...opts, raw: true });
  const blob = await res.blob();
  const cd = res.headers.get("content-disposition") ?? "";
  const m = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(cd);
  const name = m ? decodeURIComponent(m[1]) : filename;
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

/* ------------------------------------------------------------------ shared response types */

export type RiskCategory = "low" | "moderate" | "suspicious" | "high" | "critical";
export type ScanType = "url" | "message" | "qr" | "website" | "email" | "ad";
export const SCAN_TYPES: ScanType[] = ["url", "message", "qr", "website", "email", "ad"];
export const RISK_CATEGORIES: RiskCategory[] = ["low", "moderate", "suspicious", "high", "critical"];

export type Indicator = {
  code: string;
  category: string;
  kind: "risk" | "mitigation" | string;
  severity?: string;
  title: string;
  description?: string;
  strength?: number;
  weight?: number;
  source: "rule" | "ml" | "external" | "header" | "ai" | string;
  verified?: boolean;
  evidence?: unknown;
  contribution?: number;
};

export type DataSource = { name: string; status: string; kind?: string; detail?: string | null };

export type ScanResult = {
  scan_type: ScanType;
  risk_score: number;
  risk_category: RiskCategory;
  indicators: Indicator[];
  evidence_coverage: "high" | "medium" | "low";
  evidence_coverage_ratio?: number;
  checks?: { planned: number; completed: number };
  data_sources?: DataSource[];
  limitations?: { key: string; text: string }[];
  recommendations?: { key: string; text: string }[];
  explanation?: string;
  explanation_source?: string;
  artifacts?: Record<string, unknown>;
  model_version?: string | null;
  engine_version?: string;
  assessed_at?: string;
};

export type ScanResponse = {
  id: string | null;
  stored: boolean;
  created_at?: string;
  input_excerpt?: string;
  scan_type?: ScanType;
  expires_at?: string | null;
  result: ScanResult;
  quota?: { limit: number; used?: number; remaining?: number; reset_at?: string; plan?: string };
};

export type Plan = {
  code: string;
  name: string;
  price_kzt: number;
  currency?: string;
  interval?: string;
  entitlements: Entitlements;
};

export type Entitlements = {
  daily_scan_limit?: number;
  modules?: string[];
  history_days?: number;
  pdf_reports?: boolean;
  api_access?: boolean;
  bulk_max?: number;
  seats?: number;
  ai_advanced?: boolean;
  org_reports?: boolean;
  [k: string]: unknown;
};
