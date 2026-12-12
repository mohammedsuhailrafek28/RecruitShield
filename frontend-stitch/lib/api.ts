import type { Investigation, InvestigationListItem, InvestigationRequest, ModelsStatus } from "./types";

/** Random per-browser key. In the public demo the backend shows each browser only the cases it created.
 *  Kept in localStorage when available (falls back to a per-tab key); never contains personal data. */
let memKey = "";
function clientKey(): string {
  try {
    const k = localStorage.getItem("rs-client");
    if (k && /^[A-Za-z0-9-]{16,64}$/.test(k)) return k;
    const n = typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 14)}-rs`;
    localStorage.setItem("rs-client", n);
    return n;
  } catch {
    if (!memKey) memKey = typeof crypto !== "undefined" && "randomUUID" in crypto ? crypto.randomUUID() : `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 14)}-rs`;
    return memKey;
  }
}

export type ApiErrorKind = "too_large" | "busy" | "not_found" | "invalid" | "server" | "network";

/** Typed API failure. `kind` lets screens explain what happened without leaking server internals. */
export class ApiError extends Error {
  readonly kind: ApiErrorKind;
  readonly status?: number;
  constructor(kind: ApiErrorKind, message: string, status?: number) {
    super(message);
    this.name = "ApiError";
    this.kind = kind;
    this.status = status;
  }
}

export function classifyStatus(status: number): ApiErrorKind {
  if (status === 413) return "too_large";
  if (status === 429) return "busy";
  if (status === 404) return "not_found";
  if (status === 422 || status === 400) return "invalid";
  return "server";
}

export const KIND_MESSAGE: Record<ApiErrorKind, string> = {
  too_large: "This submission is larger than the service accepts. Shorten long text or remove some evidence items.",
  busy: "Several investigations are already in progress. Wait a moment, then submit again.",
  not_found: "This investigation was not found. It may have been removed by the retention policy.",
  invalid: "The submission was not accepted.",
  server: "The backend reported an error.",
  network: "The RecruitShield backend could not be reached. Check that it is running.",
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let r: Response;
  try {
    r = await fetch(path, { cache: "no-store", ...init, headers: { ...(init?.headers as Record<string, string> | undefined), "X-RS-Client": clientKey() } });
  } catch {
    throw new ApiError("network", KIND_MESSAGE.network);
  }
  if (!r.ok) {
    const kind = classifyStatus(r.status);
    let detail = "";
    try {
      const body = (await r.json()) as { detail?: unknown };
      if (typeof body.detail === "string") detail = body.detail;
    } catch {
      /* non-JSON body: keep the generic message */
    }
    throw new ApiError(kind, detail ? `${KIND_MESSAGE[kind]} (${detail})` : KIND_MESSAGE[kind], r.status);
  }
  return (await r.json()) as T;
}

export const api = {
  health: () => request<{ status: string; version: string }>("/api/health"),
  modelsStatus: () => request<ModelsStatus>("/api/models/status"),
  list: () => request<InvestigationListItem[]>("/api/investigations"),
  get: (id: string) => request<Investigation>(`/api/investigations/${encodeURIComponent(id)}`),
  start: async (req: InvestigationRequest) =>
    (await request<{ investigation_id: string }>("/api/investigations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(req),
    })).investigation_id,
};

/** Investigation ids are 16 hex chars (uuid4().hex[:16]); validate before putting one in a URL. */
export function isInvestigationId(id: string | null | undefined): id is string {
  return !!id && /^[0-9a-f]{16}$/.test(id);
}
