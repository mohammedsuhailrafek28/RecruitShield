import type { Investigation, InvestigationRequest } from "./types";

async function parse<T>(r: Response): Promise<T> {
  if (!r.ok) {
    let detail = `${r.status} ${r.statusText}`;
    try {
      const body = (await r.json()) as { detail?: unknown };
      if (body.detail) detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
    } catch {
      /* non-JSON error body */
    }
    throw new Error(detail);
  }
  return (await r.json()) as T;
}

export async function startInvestigation(req: InvestigationRequest): Promise<string> {
  const r = await fetch("/api/investigations", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(req),
  });
  return (await parse<{ investigation_id: string }>(r)).investigation_id;
}

export async function getInvestigation(id: string): Promise<Investigation> {
  return parse<Investigation>(await fetch(`/api/investigations/${encodeURIComponent(id)}`, { cache: "no-store" }));
}

export async function getModelStatus(): Promise<Record<string, unknown>> {
  return parse<Record<string, unknown>>(await fetch("/api/models/status", { cache: "no-store" }));
}

/** Poll until the investigation completes or fails. */
export async function pollInvestigation(
  id: string,
  onUpdate: (inv: Investigation) => void,
  signal: AbortSignal,
  intervalMs = 600,
): Promise<Investigation> {
  for (;;) {
    if (signal.aborted) throw new DOMException("aborted", "AbortError");
    const inv = await getInvestigation(id);
    onUpdate(inv);
    if (inv.status === "completed" || inv.status === "failed") return inv;
    await new Promise((res) => setTimeout(res, intervalMs));
  }
}
