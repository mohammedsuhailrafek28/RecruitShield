"use client";

import { RequireCompleted } from "@/components/CaseContext";
import { Icon } from "@/components/Icon";
import { RiskBadge, btn } from "@/components/ui";
import { DIMENSIONS, channel, caseRef, caseTitle, dimensionTone, fmtDate, modelContribution, riskKey, TONE_META } from "@/lib/derive";
import { DIMENSION_LABEL, type Investigation } from "@/lib/types";

function H({ n, children }: { n: string; children: React.ReactNode }) {
  return <h2 className="mt-section flex items-baseline gap-gutter-md border-b border-light-outline-variant pb-gutter-xs font-headline text-headline-md"><span className="font-mono text-mono-sm text-light-on-surface-variant">{n}</span>{children}</h2>;
}

function Report({ inv }: { inv: Investigation }) {
  const r = inv.risk!;
  const c = modelContribution(inv);
  const trained = channel(inv, "adaption_trained");
  return (
    <article className="mx-auto max-w-[820px] bg-light-surface-container-lowest p-gutter-xl print:max-w-none print:p-0 md:p-section">
      <div className="no-print mb-gutter-xl flex flex-wrap items-center justify-between gap-gutter-md rounded-sm border border-light-outline-variant bg-light-surface-container-low p-gutter-md">
        <span className="font-body text-body-sm">Use your browser&apos;s print dialog to print or choose “Save as PDF”.</span>
        <button type="button" className={btn.primary} onClick={() => window.print()}><Icon name="print" /> Print or save as PDF</button>
      </div>

      <header className="flex flex-col gap-gutter-sm border-b-2 border-light-on-surface pb-gutter-lg">
        <span className="font-mono text-mono-sm uppercase">RECRUITSHIELD · Investigation report · {caseRef(inv.investigation_id)}</span>
        <h1 className="font-display text-display-md">{caseTitle(inv)}</h1>
        <span className="font-mono text-mono-sm text-light-on-surface-variant">Case {inv.investigation_id} · created {fmtDate(inv.created_at)} · printed {fmtDate(new Date().toISOString())}</span>
      </header>

      <H n="01">Executive assessment</H>
      <div className="mt-gutter-md flex flex-col gap-gutter-sm">
        <RiskBadge category={riskKey(inv)} size="lg" />
        <ul className="flex list-disc flex-col gap-gutter-xs pl-5 font-body text-body-md">{r.rationale.map((x) => <li key={x}>{x}</li>)}</ul>
        <p className="font-body text-body-sm">Uncertainty: {r.uncertainty} · Decided by: <span className="font-mono">{r.decided_by}</span> · Evidence coverage {Math.round(r.evidence_coverage * 100)}%</p>
      </div>

      <H n="02">Verification pillars</H>
      <table className="mt-gutter-md w-full border-collapse text-left">
        <thead><tr className="border-b border-light-outline-variant font-label text-label-sm uppercase"><th className="py-gutter-xs">Pillar</th><th className="py-gutter-xs">Status</th><th className="py-gutter-xs">Independent origins (support / contradict)</th></tr></thead>
        <tbody className="divide-y divide-light-outline-variant font-body text-body-sm">
          {DIMENSIONS.map((d) => {
            const a = inv.identity.find((x) => x.dimension === d);
            const tone = a ? dimensionTone(a.status) : "unresolved";
            return <tr key={d}><td className="py-gutter-xs">{DIMENSION_LABEL[d]}</td><td className="py-gutter-xs"><span className="font-semibold" style={{ color: TONE_META[tone].stroke }}>{a?.status.replace(/_/g, " ") ?? "unresolved"}</span></td>
              <td className="py-gutter-xs font-mono tabular">{a ? `${a.independent_supporting_origins} / ${a.independent_contradicting_origins} (from ${a.raw_observations} observations)` : "—"}</td></tr>;
          })}
        </tbody>
      </table>

      <H n="03">Evidence and source provenance</H>
      {inv.evidence.length === 0 ? <p className="mt-gutter-md font-body text-body-sm">No evidence items; the assessment rests on the submitted text.</p> : (
        <ol className="mt-gutter-md flex list-decimal flex-col gap-gutter-sm pl-5 font-body text-body-sm">
          {inv.evidence.map((e) => <li key={e.evidence_id} className="print-break-avoid"><span className="font-semibold">{e.stance}</span> · {e.dimension ? DIMENSION_LABEL[e.dimension] : "context"} · {e.source_type.replace(/_/g, " ")} ({e.verification_status.replace(/_/g, " ")}){e.source_url ? ` · ${e.source_url}` : ""}<br /><q>{e.supporting_text}</q></li>)}
        </ol>
      )}

      <H n="04">Observed mechanisms and contradictions</H>
      <ul className="mt-gutter-md flex list-disc flex-col gap-gutter-xs pl-5 font-body text-body-sm">
        {inv.signals.map((s, i) => <li key={`s${i}`}>{s.kind.replace(/_/g, " ")} ({s.severity}): <q>{s.quote}</q></li>)}
        {inv.contradictions.map((x, i) => <li key={`c${i}`}>Contradiction: {x.description}</li>)}
        {inv.signals.length + inv.contradictions.length === 0 && <li>None found.</li>}
      </ul>

      <H n="05">Model contribution</H>
      <p className="mt-gutter-md font-body text-body-sm">
        {trained?.available ? `Adaption-trained model ran (label: ${trained.label ?? "none"}). ` : "The trained model did not run for this case. "}
        {c.changed ? "Its grounded evidence raised the final category under the safeguard policy." : "The final category equals the rules category."}
      </p>
      {c.notes.length > 0 && <ul className="mt-gutter-xs flex flex-col gap-[2px] font-mono text-mono-sm">{c.notes.map((n) => <li key={n}>{n}</li>)}</ul>}

      <H n="06">Unresolved issues</H>
      <ul className="mt-gutter-md flex list-disc flex-col gap-gutter-xs pl-5 font-body text-body-sm">
        {inv.identity.filter((d) => dimensionTone(d.status) === "unresolved").map((d) => <li key={d.dimension}>{DIMENSION_LABEL[d.dimension]} is not established.</li>)}
        {inv.limitations.map((l) => <li key={l}>{l}</li>)}
      </ul>

      <H n="07">Recommended next steps</H>
      <ol className="mt-gutter-md flex list-decimal flex-col gap-gutter-xs pl-5 font-body text-body-sm">{inv.recommended_steps.map((s) => <li key={s}>{s}</li>)}</ol>

      <H n="08">Limitations of this report</H>
      <p className="mt-gutter-md font-body text-body-sm">
        This is a risk assessment with its supporting evidence, produced to help a person decide what to check next. It is not an accusation against any
        company or individual, and it is not a guarantee of legitimacy. Evidence marked “user reported” was supplied by the user and was not independently
        verified. Unavailable or restricted sources are listed as such and are not treated as evidence either way.
      </p>
    </article>
  );
}

export default function ReportPage() {
  return <RequireCompleted>{(inv) => <Report inv={inv} />}</RequireCompleted>;
}
