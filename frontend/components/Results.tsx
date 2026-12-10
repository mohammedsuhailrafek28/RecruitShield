"use client";

import type { DimensionAssessment, Evidence, Investigation, ModelOutput, ProviderStatus } from "@/lib/types";
import { DIMENSION_LABEL, MODE_LABEL } from "@/lib/types";

const RISK_STYLE: Record<string, { label: string; cls: string; blurb: string }> = {
  high_risk_indicators: { label: "High-risk indicators present", cls: "bg-contra text-white", blurb: "The material itself contains strong fraud indicators." },
  review_required: { label: "Review required", cls: "bg-caution text-white", blurb: "Specific inconsistencies need human verification." },
  insufficient_evidence: { label: "Insufficient evidence — abstaining", cls: "bg-muted text-white", blurb: "Not enough independent evidence. Missing evidence is not treated as fraud or legitimacy." },
  no_major_indicators_observed: { label: "No major indicators observed", cls: "bg-support text-white", blurb: "Not a certification of legitimacy." },
};

const STATUS_STYLE: Record<string, string> = {
  supported: "bg-support/15 text-support",
  weakly_supported: "bg-support/10 text-support",
  contradicted: "bg-contra/15 text-contra",
  weakly_contradicted: "bg-contra/10 text-contra",
  conflicting: "bg-caution/15 text-caution",
  insufficient_evidence: "bg-rule/60 text-muted",
};

const PROVIDER_STYLE: Record<ProviderStatus, string> = {
  success: "bg-support/15 text-support",
  no_evidence: "bg-rule/60 text-muted",
  unavailable: "bg-rule/60 text-muted",
  access_restricted: "bg-caution/15 text-caution",
  not_configured: "bg-rule/60 text-muted",
  skipped: "bg-rule/40 text-muted",
  error: "bg-contra/15 text-contra",
};

const pretty = (s: string) => s.replaceAll("_", " ");

function Section({ title, children, aside }: { title: string; children: React.ReactNode; aside?: React.ReactNode }) {
  return (
    <section className="card">
      <div className="mb-3 flex items-baseline justify-between gap-2">
        <h3 className="text-sm font-semibold uppercase tracking-wide text-muted">{title}</h3>
        {aside}
      </div>
      {children}
    </section>
  );
}

function ModelChannel({ m }: { m: ModelOutput }) {
  const mock = m.inference_mode === "adaption_mock_offline";
  return (
    <div className={`rounded-md border p-3 ${mock ? "border-caution bg-caution/5" : "border-rule"}`}>
      <div className="flex items-center justify-between gap-2">
        <span className="text-sm font-semibold">{MODE_LABEL[m.inference_mode]}</span>
        <span className={`chip ${m.available ? "bg-support/15 text-support" : "bg-rule/60 text-muted"}`}>{m.available ? "available" : "not available"}</span>
      </div>
      {(m.label || m.score !== null) && (
        <p className="mt-1 font-mono text-xs">
          {m.label && <>label: {m.label} </>}
          {m.score !== null && <>score: {m.score.toFixed(3)}</>}
        </p>
      )}
      <p className="mt-1 text-xs text-muted">{m.detail}</p>
      {m.warnings.map((w) => (
        <p key={w} className={`mt-1 text-xs ${mock ? "font-semibold text-caution" : "text-caution"}`}>⚠ {w}</p>
      ))}
    </div>
  );
}

function IdentityCard({ d, evidence }: { d: DimensionAssessment; evidence: Map<string, Evidence> }) {
  return (
    <div className="rounded-md border border-rule p-3">
      <div className="flex items-start justify-between gap-2">
        <span className="text-sm font-semibold">{DIMENSION_LABEL[d.dimension]}</span>
        <span className={`chip ${STATUS_STYLE[d.status] ?? "bg-rule text-muted"}`}>{pretty(d.status)}</span>
      </div>
      <dl className="mt-2 grid grid-cols-3 gap-1 font-mono text-[11px] text-muted">
        <div><dt>support</dt><dd className="text-ink">{d.support_weight.toFixed(2)}</dd></div>
        <div><dt>contra</dt><dd className="text-ink">{d.contradiction_weight.toFixed(2)}</dd></div>
        <div><dt>obs → origins</dt><dd className="text-ink">{d.raw_observations} → {d.independent_supporting_origins + d.independent_contradicting_origins}</dd></div>
      </dl>
      {d.origin_groups.length > 0 && (
        <ul className="mt-2 space-y-1">
          {d.origin_groups.map((g) => {
            const first = evidence.get(g.evidence_ids[0]);
            return (
              <li key={g.origin_id} className="rounded bg-paper px-2 py-1 text-[11px]">
                <span className={first?.stance === "contradicts" ? "text-contra" : "text-support"}>{first?.stance}</span>{" "}
                · {g.evidence_ids.length} item(s) · authority {g.authority.toFixed(2)}
                {g.evidence_ids.length > 1 && <span className="block text-muted">merged: {g.reasons.join("; ")}</span>}
              </li>
            );
          })}
        </ul>
      )}
      {d.rationale.map((r) => <p key={r} className="mt-1 text-xs text-muted">{r}</p>)}
    </div>
  );
}

function EvidenceCard({ e, groupSize }: { e: Evidence; groupSize: number }) {
  const stanceCls = e.stance === "supports" ? "border-l-support" : e.stance === "contradicts" ? "border-l-contra" : "border-l-rule";
  return (
    <article className={`rounded-md border border-rule border-l-4 ${stanceCls} bg-white p-3`}>
      <header className="flex flex-wrap items-center gap-1.5">
        <span className="chip bg-ink/5 text-ink">{pretty(e.source_type)}</span>
        <span className="chip bg-ink/5 text-ink">{pretty(e.verification_status)}</span>
        {e.dimension && <span className="chip bg-accent/10 text-accent">{DIMENSION_LABEL[e.dimension]}</span>}
        <span className="chip bg-ink/5 text-ink">{e.stance}</span>
        {groupSize > 1 && <span className="chip bg-caution/15 text-caution">shares origin with {groupSize - 1} other(s)</span>}
      </header>
      <p className="mt-2 text-sm">{e.supporting_text || <span className="text-muted">(no text)</span>}</p>
      <footer className="mt-2 space-y-0.5 font-mono text-[11px] text-muted">
        <div>id {e.evidence_id} · provider {e.provider}{e.claim_id && <> · claim {e.claim_id}</>}</div>
        {e.source_url && <div className="truncate">url {e.source_url}</div>}
        {e.upstream_source_id && <div>upstream {e.upstream_source_id}</div>}
        <div>retrieved {e.retrieval_timestamp}{e.entity_match_confidence !== null && <> · entity match {e.entity_match_confidence}</>}</div>
      </footer>
    </article>
  );
}

export function Results({ inv }: { inv: Investigation }) {
  const evidence = new Map(inv.evidence.map((e) => [e.evidence_id, e]));
  const groupSize = new Map<string, number>();
  inv.identity.forEach((d) => d.origin_groups.forEach((g) => g.evidence_ids.forEach((id) => groupSize.set(id, g.evidence_ids.length))));
  const risk = inv.risk ? RISK_STYLE[inv.risk.category] : null;

  return (
    <div className="space-y-4">
      {inv.risk && risk && (
        <section className={`rounded-lg p-4 ${risk.cls}`}>
          <p className="text-xs font-semibold uppercase tracking-widest opacity-80">
            Risk assessment · decided by {inv.risk.decided_by.replaceAll("_", " ")}
            {inv.risk.decided_by.includes("mock") && " (MOCK — not a trained model)"}
          </p>
          <h2 className="text-2xl font-bold">{risk.label}</h2>
          <p className="text-sm opacity-90">{risk.blurb}</p>
          <div className="mt-3 flex flex-wrap gap-4 text-xs">
            <span>Evidence coverage: <b>{Math.round(inv.risk.evidence_coverage * 100)}%</b></span>
            <span>Abstained: <b>{inv.risk.abstained ? "yes" : "no"}</b></span>
          </div>
          <p className="mt-2 text-xs opacity-90">Uncertainty: {inv.risk.uncertainty}</p>
          <ul className="mt-2 list-disc space-y-0.5 pl-5 text-sm">
            {inv.risk.rationale.map((r) => <li key={r}>{r}</li>)}
          </ul>
          {inv.risk.model_influence.length > 0 && (
            <div className="mt-3 rounded bg-black/15 p-2 text-xs">
              <p className="font-semibold">Model influence (evidence-constrained){inv.risk.rules_category && inv.risk.rules_category !== inv.risk.category ? ` — rules alone: ${pretty(inv.risk.rules_category)}` : ""}</p>
              <ul className="list-disc pl-5">{inv.risk.model_influence.map((m) => <li key={m}>{m}</li>)}</ul>
            </div>
          )}
        </section>
      )}

      <Section title="Recommended verification steps">
        <ol className="list-decimal space-y-1 pl-5 text-sm">{inv.recommended_steps.map((s) => <li key={s}>{s}</li>)}</ol>
      </Section>

      <Section title="Inference channels" aside={<span className="text-xs text-muted">Rules decide from evidence; the Adaption model can raise the category only with grounded spans</span>}>
        <div className="grid gap-2 md:grid-cols-3">{inv.models.map((m) => <ModelChannel key={m.inference_mode} m={m} />)}</div>
      </Section>

      <Section title="Four-dimensional identity assessment">
        <div className="grid gap-2 md:grid-cols-2">{inv.identity.map((d) => <IdentityCard key={d.dimension} d={d} evidence={evidence} />)}</div>
      </Section>

      {inv.signals.length > 0 && (
        <Section title="Content signals">
          <ul className="space-y-2">
            {inv.signals.map((s) => (
              <li key={s.kind + s.source} className="text-sm">
                <span className={`chip mr-2 ${s.severity === "high" ? "bg-contra/15 text-contra" : s.severity === "medium" ? "bg-caution/15 text-caution" : "bg-rule text-muted"}`}>{s.severity}</span>
                <b>{pretty(s.kind)}</b> in {pretty(s.source)}: <q className="font-mono text-xs">{s.quote}</q>
                <p className="text-xs text-muted">{s.explanation}</p>
              </li>
            ))}
          </ul>
        </Section>
      )}

      <Section title="Contradictions">
        {inv.contradictions.length === 0 ? <p className="text-sm text-muted">None detected in the available evidence.</p> : (
          <ul className="space-y-1 text-sm">
            {inv.contradictions.map((c) => (
              <li key={c.kind + c.evidence_ids.join()}><b>{pretty(c.kind)}</b>: {c.description} <span className="font-mono text-[11px] text-muted">[{c.evidence_ids.join(", ")}]</span></li>
            ))}
          </ul>
        )}
      </Section>

      {inv.salary && (
        <Section title="Salary context" aside={<span className="chip bg-rule text-muted">{pretty(inv.salary.status)}</span>}>
          <div className="grid grid-cols-3 gap-2 font-mono text-xs">
            <div>offer/month<br /><b>{inv.salary.offer_monthly?.toLocaleString() ?? "—"} {inv.salary.currency ?? ""}</b></div>
            <div>reference/month<br /><b>{inv.salary.reference_low_monthly?.toLocaleString() ?? "—"} – {inv.salary.reference_high_monthly?.toLocaleString() ?? "—"}</b></div>
            <div>ratio<br /><b>{inv.salary.deviation_ratio ?? "—"}</b></div>
          </div>
          {inv.salary.reasons.map((r) => <p key={r} className="mt-1 text-xs">{r}</p>)}
          {inv.salary.assumptions.map((a) => <p key={a} className="mt-1 text-xs text-muted">Assumption: {a}</p>)}
          <p className="mt-2 text-xs font-semibold text-caution">{inv.salary.note}</p>
        </Section>
      )}

      <Section title={`Evidence (${inv.evidence.length})`} aside={<span className="text-xs text-muted">grouped by claim dimension</span>}>
        <div className="space-y-2">
          {[...inv.evidence].sort((a, b) => (a.dimension ?? "z").localeCompare(b.dimension ?? "z")).map((e) => (
            <EvidenceCard key={e.evidence_id} e={e} groupSize={groupSize.get(e.evidence_id) ?? 1} />
          ))}
        </div>
      </Section>

      <Section title="Sources consulted">
        <table className="w-full text-left text-xs">
          <thead className="text-muted"><tr><th className="py-1">Provider</th><th>Status</th><th>Detail</th></tr></thead>
          <tbody>
            {inv.provider_runs.map((p) => (
              <tr key={p.provider} className="border-t border-rule align-top">
                <td className="py-1 pr-2 font-mono">{p.provider}</td>
                <td className="pr-2"><span className={`chip ${PROVIDER_STYLE[p.status]}`}>{pretty(p.status)}</span></td>
                <td className="text-muted">{p.detail}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Section>

      <Section title="Claims extracted">
        <ul className="space-y-1 text-xs">
          {inv.claims.map((c) => <li key={c.claim_id}><span className="font-mono text-muted">{c.claim_id}</span> {pretty(c.kind)}: <b>{c.value}</b> <span className="text-muted">({pretty(c.source)})</span></li>)}
        </ul>
      </Section>

      <Section title="Limitations">
        <ul className="list-disc space-y-0.5 pl-5 text-xs text-muted">{inv.limitations.map((l) => <li key={l}>{l}</li>)}</ul>
      </Section>
    </div>
  );
}
