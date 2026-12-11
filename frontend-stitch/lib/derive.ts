/**
 * Pure derivations from REAL backend records. Nothing here invents data: every value is read from an Investigation
 * (or the models-status payload); when the backend has no basis for a value, the helper returns null / "unavailable".
 */
import type { Dimension, Evidence, Investigation, ModelOutput, RiskAssessment } from "./types";

export type RiskCategory = RiskAssessment["category"];

export const RISK_META: Record<RiskCategory | "pending" | "failed", { label: string; container: string; ink: string; dot: string; short: string }> = {
  high_risk_indicators: { label: "High risk indicators", short: "HIGH RISK", container: "bg-risk-high-container", ink: "text-on-risk-high-container", dot: "bg-risk-high" },
  review_required: { label: "Review required", short: "REVIEW", container: "bg-risk-review-container", ink: "text-on-risk-review-container", dot: "bg-risk-review" },
  insufficient_evidence: { label: "Insufficient evidence", short: "ABSTAINED", container: "bg-risk-review-container", ink: "text-on-risk-review-container", dot: "bg-risk-review" },
  no_major_indicators_observed: { label: "No major indicators observed", short: "NO MAJOR", container: "bg-risk-clear-container", ink: "text-on-risk-clear-container", dot: "bg-risk-clear" },
  pending: { label: "Pending", short: "PENDING", container: "bg-risk-unresolved-container", ink: "text-on-risk-unresolved-container", dot: "bg-risk-unresolved" },
  failed: { label: "Failed", short: "FAILED", container: "bg-risk-unresolved-container", ink: "text-on-risk-unresolved-container", dot: "bg-risk-unresolved" },
};

export function riskKey(inv: Pick<Investigation, "status" | "risk">): keyof typeof RISK_META {
  if (inv.status === "failed") return "failed";
  if (inv.status !== "completed" || !inv.risk) return "pending";
  return inv.risk.category;
}

export const DIMENSIONS: Dimension[] = ["company_existence", "vacancy_existence", "recruiter_identity", "recruiter_authorization"];

/** Dimension status words come from backend fusion; map them to the four semantic tiers without changing meaning. */
export function dimensionTone(status: string): "supported" | "contradicted" | "conflicting" | "unresolved" {
  const s = status.toLowerCase();
  if (s.includes("contradict")) return "contradicted";
  if (s.includes("conflict")) return "conflicting";
  if (s.includes("support") || s === "verified") return "supported";
  return "unresolved";
}

export const TONE_META = {
  supported: { label: "Supported", container: "bg-risk-clear-container", ink: "text-on-risk-clear-container", dot: "bg-risk-clear", stroke: "#006963" },
  contradicted: { label: "Contradicted", container: "bg-risk-high-container", ink: "text-on-risk-high-container", dot: "bg-risk-high", stroke: "#93000A" },
  conflicting: { label: "Conflicting", container: "bg-risk-review-container", ink: "text-on-risk-review-container", dot: "bg-risk-review", stroke: "#9A5B13" },
  unresolved: { label: "Unresolved", container: "bg-risk-unresolved-container", ink: "text-on-risk-unresolved-container", dot: "bg-risk-unresolved", stroke: "#727370" },
} as const;

/** Case title from extracted claims (vacancy title + company name). Falls back to the case id: never invented. */
export function caseTitle(inv: Pick<Investigation, "claims" | "investigation_id">): string {
  const v = inv.claims.find((c) => c.kind === "vacancy_title")?.value;
  const c = inv.claims.find((c) => c.kind === "company_name")?.value;
  if (v && c) return `${v} — ${c}`;
  return v || c || `Investigation ${inv.investigation_id}`;
}

export function caseRef(id: string): string {
  return `RS-${id.slice(0, 4).toUpperCase()}-${id.slice(4, 8).toUpperCase()}`;
}

export function fmtDate(iso: string): string {
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return iso;
  return d.toLocaleString("en-GB", { day: "2-digit", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit", timeZone: "UTC" }) + " UTC";
}

/** Lifecycle stages backed by actual `progress` steps emitted by backend/recruitshield/assessment/pipeline.py. */
export type StageState = "waiting" | "running" | "done" | "skipped" | "degraded" | "failed";
export interface Stage { key: string; label: string; state: StageState; detail: string }

export function lifecycle(inv: Investigation): Stage[] {
  const last = new Map<string, { state: string; detail: string }>();
  for (const p of inv.progress) last.set(p.step, { state: p.state, detail: p.detail });
  const st = (step: string): StageState => {
    const p = last.get(step);
    if (!p) return "waiting";
    if (p.state === "running") return inv.status === "failed" ? "failed" : "running";
    if (p.state === "skipped") return "skipped";
    if (p.state === "unavailable" || p.state === "timeout" || p.state === "failed" || p.state === "error") return "degraded";
    return "done";
  };
  const providers = [...last.keys()].filter((k) => k.startsWith("provider:"));
  const provStates = providers.map((k) => last.get(k)!.state);
  let evState: StageState = "waiting";
  if (providers.length) {
    if (provStates.includes("running")) evState = inv.status === "failed" ? "failed" : "running";
    else if (provStates.some((s) => s === "unavailable" || s === "timeout")) evState = "degraded";
    else evState = "done";
  }
  const model = last.get("model");
  const stages: Stage[] = [
    { key: "queued", label: "Queued", state: inv.progress.length ? "done" : inv.status === "failed" ? "failed" : "running", detail: "Accepted by the backend." },
    { key: "claims", label: "Claim extraction", state: st("claims"), detail: last.get("claims")?.detail ?? "" },
    { key: "providers", label: "Evidence collection", state: evState,
      detail: providers.length ? `${providers.length} sources consulted; ${provStates.filter((s) => s === "success").length} returned evidence` : "" },
    { key: "fusion", label: "Rules assessment and source fusion", state: st("fusion"), detail: last.get("fusion")?.detail ?? "" },
  ];
  if (model) stages.push({ key: "model", label: "Trained-model inference", state: st("model"), detail: model.detail });
  stages.push({ key: "assessment", label: "Final assessment", state: inv.status === "failed" ? "failed" : st("assessment"), detail: last.get("assessment")?.detail ?? "" });
  return stages;
}

export function channel(inv: Investigation, mode: ModelOutput["inference_mode"]): ModelOutput | null {
  return inv.models.find((m) => m.inference_mode === mode) ?? null;
}

/** Model contribution, read from the fusion policy's own notes (risk.model_influence). */
export function modelContribution(inv: Investigation): { changed: boolean; rejectedSpans: boolean; notes: string[] } {
  const notes = inv.risk?.model_influence ?? [];
  return {
    changed: !!inv.risk && !!inv.risk.rules_category && inv.risk.rules_category !== inv.risk.category,
    rejectedSpans: notes.some((n) => /discarded|not applied|rejected|cannot raise/i.test(n)),
    notes,
  };
}

export function evidenceOrigin(e: Evidence): "user_reported" | "retrieved" | "derived" | "self_asserted" {
  return e.verification_status;
}

export const ORIGIN_LABEL = {
  user_reported: "Reported by the user (not independently checked)",
  retrieved: "Retrieved from the source",
  derived: "Derived by RecruitShield from the submitted material",
  self_asserted: "Asserted by the recruiter or posting itself",
} as const;

/** Graph built ONLY from real records: dimension ← origin group ← evidence (stance on the edge). */
export interface GNode { id: string; kind: "dimension" | "origin" | "evidence"; label: string; tone?: keyof typeof TONE_META; sub?: string }
export interface GEdge { from: string; to: string; label: string; stance: "supports" | "contradicts" | "neutral" | "groups" }

export function relationshipGraph(inv: Investigation): { nodes: GNode[]; edges: GEdge[] } {
  const nodes: GNode[] = [];
  const edges: GEdge[] = [];
  const evById = new Map(inv.evidence.map((e) => [e.evidence_id, e]));
  const seen = new Set<string>();
  for (const d of inv.identity) {
    const did = `dim:${d.dimension}`;
    nodes.push({ id: did, kind: "dimension", label: d.dimension, tone: dimensionTone(d.status), sub: d.status });
    for (const g of d.origin_groups) {
      const oid = `org:${g.origin_id}`;
      if (!seen.has(oid)) {
        seen.add(oid);
        nodes.push({ id: oid, kind: "origin", label: g.origin_id, sub: g.evidence_ids.length > 1 ? `${g.evidence_ids.length} observations → 1 origin` : "1 observation" });
      }
      const stances = new Set(g.evidence_ids.map((id) => evById.get(id)?.stance).filter(Boolean));
      const stance = stances.has("contradicts") ? "contradicts" : stances.has("supports") ? "supports" : "neutral";
      edges.push({ from: oid, to: did, label: stance, stance });
      for (const eid of g.evidence_ids) {
        const e = evById.get(eid);
        if (!e) continue;
        const nid = `ev:${eid}`;
        if (!seen.has(nid)) {
          seen.add(nid);
          nodes.push({ id: nid, kind: "evidence", label: e.source_type.replace(/_/g, " "), sub: e.verification_status });
        }
        edges.push({ from: nid, to: oid, label: g.reasons[0] ?? "grouped", stance: "groups" });
      }
    }
  }
  return { nodes, edges };
}
