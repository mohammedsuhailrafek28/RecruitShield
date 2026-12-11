"use client";

import Link from "next/link";
import { RequireCompleted } from "@/components/CaseContext";
import { Notice, Panel, RiskBadge, Tag, btn } from "@/components/ui";
import { RISK_META, channel, modelContribution, riskKey, type RiskCategory } from "@/lib/derive";
import { MODE_LABEL, type Investigation, type ModelOutput } from "@/lib/types";

const MODEL_TO_RISK: Record<string, RiskCategory> = {
  high_risk_indicator: "high_risk_indicators", review_required: "review_required", no_major_indicators: "no_major_indicators_observed", unresolved: "insufficient_evidence",
};

function Column({ title, role, m, verdict, children }: { title: string; role: string; m?: ModelOutput | null; verdict: React.ReactNode; children?: React.ReactNode }) {
  return (
    <article className="print-break-avoid flex flex-col gap-gutter-md rounded-sm border border-light-outline-variant bg-light-surface-container-lowest p-gutter-lg">
      <div className="flex flex-col gap-gutter-xs">
        <span className="font-label text-label-sm uppercase text-light-on-surface-variant">{role}</span>
        <h3 className="font-headline text-headline-md">{title}</h3>
      </div>
      <div>{verdict}</div>
      {m !== undefined && (m ? <span className="font-body text-body-sm text-light-on-surface-variant">{m.detail}</span> : <Tag>Did not run for this case</Tag>)}
      {m?.warnings?.length ? <ul className="flex list-disc flex-col gap-[2px] pl-5 font-body text-body-sm text-light-on-surface-variant">{m.warnings.map((w) => <li key={w}>{w}</li>)}</ul> : null}
      {children}
    </article>
  );
}

function Comparison({ inv }: { inv: Investigation }) {
  const r = inv.risk!;
  const base = channel(inv, "baseline_ml");
  const trained = channel(inv, "adaption_trained");
  const mock = channel(inv, "adaption_mock_offline");
  const c = modelContribution(inv);
  const trainedRisk = trained?.label ? MODEL_TO_RISK[trained.label] : undefined;
  return (
    <div className="flex flex-col gap-section">
      <div className="grid grid-cols-1 gap-gutter-lg md:grid-cols-2 xl:grid-cols-4 [&>*]:min-w-0 [overflow-wrap:anywhere]">
        <Column title="Deterministic rules" role="Decides the category" verdict={r.rules_category ? <RiskBadge category={r.rules_category as RiskCategory} /> : <Tag>none</Tag>}>
          <span className="font-body text-body-sm text-light-on-surface-variant">Evidence fusion over independent origins, explicit abstention.</span>
        </Column>
        <Column title={MODE_LABEL.baseline_ml} role="Research comparison only" m={base}
          verdict={base?.available && base.label ? <span className="font-mono text-mono-md">{base.label}{base.score != null ? ` (score ${base.score})` : ""}</span> : <Tag>{base?.available ? "no score" : "unavailable"}</Tag>}>
          <span className="font-body text-body-sm text-light-on-surface-variant">A different task: binary classification of a job posting (EMSCAD). Not comparable to the four-pillar assessment.</span>
        </Column>
        <Column title={mock ? MODE_LABEL.adaption_mock_offline : MODE_LABEL.adaption_trained} role="Guarded advisory channel" m={trained ?? mock ?? null}
          verdict={trainedRisk ? <RiskBadge category={trainedRisk} /> : trained?.available ? <Tag>no valid label</Tag> : <Tag>unavailable</Tag>}>
          {mock && <Notice kind="warning" title="Offline stub">This output is a mock for interface testing, not the trained model.</Notice>}
        </Column>
        <Column title="Final hybrid decision" role="What the user sees" verdict={<RiskBadge category={riskKey(inv)} />}>
          <span className="font-mono text-mono-sm">decided by: {r.decided_by}</span>
        </Column>
      </div>

      <Panel title="Model contribution">
        <dl className="grid grid-cols-1 gap-gutter-lg md:grid-cols-3">
          <div><dt className="font-label text-label-sm uppercase text-light-on-surface-variant">Escalation accepted</dt>
            <dd className="font-title text-title-md">{c.changed ? `Yes: ${RISK_META[r.rules_category as RiskCategory]?.label ?? r.rules_category} → ${RISK_META[r.category].label}` : "No: the final category equals the rules category"}</dd></div>
          <div><dt className="font-label text-label-sm uppercase text-light-on-surface-variant">Unsupported evidence rejected</dt>
            <dd className="font-title text-title-md">{c.rejectedSpans ? "Yes (see notes)" : trained?.available ? "Nothing was rejected" : "Model did not run"}</dd></div>
          <div><dt className="font-label text-label-sm uppercase text-light-on-surface-variant">Can the model verify identity?</dt>
            <dd className="font-title text-title-md">Never. Verification comes only from evidence (policy E4).</dd></div>
        </dl>
        {c.notes.length > 0 ? (
          <ul className="mt-gutter-lg flex flex-col gap-gutter-xs border-t border-light-outline-variant pt-gutter-md font-mono text-mono-sm">{c.notes.map((n) => <li key={n}>{n}</li>)}</ul>
        ) : <p className="mt-gutter-lg font-body text-body-sm text-light-on-surface-variant">No model notes: the trained model was not configured or did not run for this case.</p>}
      </Panel>

      <Panel title="Why decisions can differ">
        <ul className="flex list-disc flex-col gap-gutter-xs pl-5 font-body text-body-sm">
          <li>The model can <strong>raise</strong> risk only by quoting text from the submission that describes a concrete mechanism (E1, E6).</li>
          <li>It can never <strong>lower</strong> an evidence-based category (E3) or create support for a pillar (E4).</li>
          <li>If the model is unavailable, slow or returns invalid output, the rules decision stands and the channel says so.</li>
          <li>The unadapted base model is not run for investigations; it appears only in research comparisons.</li>
        </ul>
        <Link href="/app/research" className={`${btn.ghost} mt-gutter-md`}>Measured comparisons on the frozen benchmark →</Link>
      </Panel>
    </div>
  );
}

export default function DecisionPage() {
  return <RequireCompleted>{(inv) => <Comparison inv={inv} />}</RequireCompleted>;
}
