"use client";

import Link from "next/link";
import { Icon } from "@/components/Icon";
import { KV, Notice, Panel, RiskBadge, Tag, ToneBadge, btn } from "@/components/ui";
import { DIMENSIONS, TONE_META, channel, dimensionTone, lifecycle, modelContribution, riskKey, type StageState } from "@/lib/derive";
import { DIMENSION_LABEL, MODE_LABEL, type Investigation, type ModelOutput } from "@/lib/types";

const STAGE: Record<StageState, { icon: string; text: string; cls: string }> = {
  waiting: { icon: "circle", text: "Waiting", cls: "text-light-on-surface-variant" },
  running: { icon: "pending", text: "In progress", cls: "text-light-secondary" },
  done: { icon: "check", text: "Done", cls: "text-risk-clear" },
  skipped: { icon: "circle", text: "Skipped (not requested or not configured)", cls: "text-light-on-surface-variant" },
  degraded: { icon: "info", text: "Completed with unavailable sources", cls: "text-risk-review" },
  failed: { icon: "error", text: "Failed", cls: "text-risk-high" },
};

export function ProcessingView({ inv, elapsed, reconnecting }: { inv: Investigation | null; elapsed: number; reconnecting: boolean }) {
  if (!inv) return <Notice title="Contacting the backend…" />;
  const stages = lifecycle(inv);
  const modelRunning = stages.some((s) => s.key === "model" && s.state === "running");
  return (
    <div className="grid grid-cols-1 gap-section lg:grid-cols-[1fr_320px]">
      <Panel title={inv.status === "failed" ? "Investigation failed" : "Investigation in progress"} meta={`${elapsed}s elapsed`}>
        <ol className="flex flex-col" aria-live="polite">
          {stages.map((s, i) => {
            const m = STAGE[s.state];
            return (
              <li key={s.key} className="grid grid-cols-[28px_1fr] gap-gutter-md">
                <div className="flex flex-col items-center">
                  <span className={`${m.cls} ${s.state === "running" ? "animate-pulse" : ""}`}><Icon name={m.icon} /></span>
                  {i < stages.length - 1 && <span aria-hidden className="w-px flex-1 bg-light-outline-variant" />}
                </div>
                <div className="flex flex-col gap-[2px] pb-gutter-lg">
                  <span className="font-title text-title-md">{s.label}</span>
                  <span className={`font-mono text-mono-sm ${m.cls}`}>{m.text}</span>
                  {s.detail && <span className="font-body text-body-sm text-light-on-surface-variant">{s.detail}</span>}
                </div>
              </li>
            );
          })}
        </ol>
        {inv.status === "failed" && (
          <Notice kind="error" title="The backend reported a failure" action={<Link href="/app/new" className={btn.secondary}>Submit again</Link>}>{inv.error ?? "No reason was given."}</Notice>
        )}
      </Panel>
      <div className="flex flex-col gap-gutter-lg">
        {reconnecting && <Notice kind="warning" title="Connection interrupted">Retrying automatically. The investigation continues on the server.</Notice>}
        {modelRunning && (
          <Notice title="Trained-model inference is running">
            A local 4B model can take a minute or more per case. The page stays live; the rules assessment is kept if the model times out.
          </Notice>
        )}
        {!modelRunning && elapsed > 20 && inv.status !== "failed" && <Notice title="Still processing">This is normal when live lookups or the trained model are enabled.</Notice>}
        <p className="font-body text-body-sm text-light-on-surface-variant">Stages are shown only when the backend reports them. No progress percentage is estimated.</p>
      </div>
    </div>
  );
}

function ChannelCard({ m, title }: { m: ModelOutput | null; title: string }) {
  return (
    <div className="flex flex-col gap-gutter-xs rounded-sm border border-light-outline-variant p-gutter-lg">
      <div className="flex items-center justify-between gap-gutter-sm">
        <span className="font-title text-title-sm">{title}</span>
        {m ? <Tag tone={m.available ? "live" : "neutral"}>{m.available ? "ran" : "unavailable"}</Tag> : <Tag>not run</Tag>}
      </div>
      <span className="font-mono text-mono-sm">{m?.label ?? (m?.available ? "no label" : "—")}{m?.score != null ? ` · score ${m.score}` : ""}</span>
      {m && <span className="font-body text-body-sm text-light-on-surface-variant">{m.detail}</span>}
    </div>
  );
}

export function WorkspaceView({ inv }: { inv: Investigation }) {
  const r = inv.risk!;
  const contrib = modelContribution(inv);
  const trained = channel(inv, "adaption_trained") ?? channel(inv, "adaption_mock_offline");
  const unresolved = inv.identity.filter((d) => dimensionTone(d.status) === "unresolved");
  return (
    <div className="flex flex-col gap-section">
      <section aria-labelledby="final-h" className="print-break-avoid grid grid-cols-1 gap-gutter-xl rounded-sm border border-light-outline-variant bg-light-surface-container-lowest p-gutter-xl lg:grid-cols-[1fr_300px]">
        <div className="flex flex-col gap-gutter-md">
          <span id="final-h" className="font-label text-label-sm uppercase text-light-on-surface-variant">Final assessment</span>
          <RiskBadge category={riskKey(inv)} size="lg" />
          {r.abstained && <p className="font-body text-body-md">RecruitShield abstained: missing evidence is not treated as proof of fraud or of legitimacy.</p>}
          <ul className="flex list-disc flex-col gap-gutter-xs pl-5 font-body text-body-md">{r.rationale.map((x) => <li key={x}>{x}</li>)}</ul>
        </div>
        <dl className="flex flex-col gap-gutter-md border-t border-light-outline-variant pt-gutter-md lg:border-l lg:border-t-0 lg:pl-gutter-xl lg:pt-0">
          <KV k="Decided by" v={<span className="font-mono text-mono-md">{r.decided_by}</span>} />
          <KV k="Rules-only category" v={<span className="font-mono text-mono-md">{r.rules_category ?? "—"}</span>} />
          <KV k="Evidence coverage" v={<span className="font-mono text-mono-md tabular">{Math.round(r.evidence_coverage * 100)}% of dimensions resolvable</span>} />
          <KV k="Uncertainty" v={r.uncertainty} />
        </dl>
      </section>

      <section aria-labelledby="pillars-h" className="flex flex-col gap-gutter-md">
        <div className="flex items-baseline justify-between">
          <h2 id="pillars-h" className="font-headline text-headline-lg">Four independent verification pillars</h2>
          <span className="font-mono text-mono-sm text-light-on-surface-variant">Support never transfers between pillars</span>
        </div>
        <div className="grid grid-cols-1 gap-gutter-lg md:grid-cols-2 xl:grid-cols-4">
          {DIMENSIONS.map((dim) => {
            const d = inv.identity.find((x) => x.dimension === dim);
            const tone = d ? dimensionTone(d.status) : "unresolved";
            return (
              <article key={dim} className={`print-break-avoid flex flex-col gap-gutter-sm rounded-sm border border-light-outline-variant border-t-4 bg-light-surface-container-lowest p-gutter-lg`} style={{ borderTopColor: TONE_META[tone].stroke }}>
                <span className="font-title text-title-md">{DIMENSION_LABEL[dim]}</span>
                <ToneBadge tone={tone} text={d?.status.replace(/_/g, " ")} />
                {d ? (
                  <>
                    <span className="font-mono text-mono-sm tabular text-light-on-surface-variant">
                      {d.raw_observations} observation{d.raw_observations === 1 ? "" : "s"} → {d.independent_supporting_origins} supporting / {d.independent_contradicting_origins} contradicting independent origin{d.independent_supporting_origins + d.independent_contradicting_origins === 1 ? "" : "s"}
                    </span>
                    <ul className="flex flex-col gap-gutter-xs font-body text-body-sm text-light-on-surface-variant">{d.rationale.slice(0, 3).map((x) => <li key={x}>{x}</li>)}</ul>
                  </>
                ) : <span className="font-body text-body-sm text-light-on-surface-variant">No evidence about this pillar.</span>}
              </article>
            );
          })}
        </div>
      </section>

      <div className="grid grid-cols-1 gap-section lg:grid-cols-2">
        <Panel title="Observed mechanisms" meta={`${inv.signals.length} signal${inv.signals.length === 1 ? "" : "s"}`}>
          {inv.signals.length === 0 ? <p className="font-body text-body-sm text-light-on-surface-variant">The rules found no suspicious recruitment mechanism in the submitted text.</p> : (
            <ul className="flex flex-col gap-gutter-md">
              {inv.signals.map((s, i) => (
                <li key={i} className="flex flex-col gap-gutter-xs border-l-2 border-light-primary pl-gutter-md">
                  <span className="font-mono text-mono-sm uppercase">{s.kind.replace(/_/g, " ")} · {s.severity}</span>
                  <q className="font-body text-body-md">{s.quote}</q>
                  <span className="font-body text-body-sm text-light-on-surface-variant">{s.explanation} <span className="font-mono">({s.source})</span></span>
                </li>
              ))}
            </ul>
          )}
        </Panel>
        <Panel title="Contradictions" meta={`${inv.contradictions.length}`}>
          {inv.contradictions.length === 0 ? <p className="font-body text-body-sm text-light-on-surface-variant">No contradictions were found between sources.</p> : (
            <ul className="flex flex-col gap-gutter-md">
              {inv.contradictions.map((c, i) => (
                <li key={i} className="flex flex-col gap-gutter-xs border-l-2 border-risk-high pl-gutter-md">
                  <span className="font-mono text-mono-sm uppercase text-on-risk-high-container">{c.kind.replace(/_/g, " ")}{c.dimension ? ` · ${DIMENSION_LABEL[c.dimension]}` : ""}</span>
                  <span className="font-body text-body-md">{c.description}</span>
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>

      <div className="grid grid-cols-1 gap-section lg:grid-cols-[1fr_1fr]">
        <Panel title="Unresolved questions">
          {unresolved.length === 0 && inv.limitations.length === 0 ? <p className="font-body text-body-sm text-light-on-surface-variant">Every pillar has resolvable evidence.</p> : (
            <ul className="flex list-disc flex-col gap-gutter-xs pl-5 font-body text-body-sm">
              {unresolved.map((d) => <li key={d.dimension}><strong>{DIMENSION_LABEL[d.dimension]}</strong> could not be established from the available evidence.</li>)}
              {inv.limitations.map((l) => <li key={l}>{l}</li>)}
            </ul>
          )}
        </Panel>
        <Panel title="Recommended next actions">
          <ol className="flex list-decimal flex-col gap-gutter-xs pl-5 font-body text-body-md">{inv.recommended_steps.map((s) => <li key={s}>{s}</li>)}</ol>
        </Panel>
      </div>

      <Panel title="Assessment channels" meta={<Link className={btn.ghost} href={`/app/cases/${inv.investigation_id}/decision`}>Compare decisions →</Link>}>
        <div className="grid grid-cols-1 gap-gutter-lg md:grid-cols-3">
          <ChannelCard m={channel(inv, "rules")} title="Deterministic rules" />
          <ChannelCard m={channel(inv, "baseline_ml")} title={MODE_LABEL.baseline_ml} />
          <ChannelCard m={trained} title={trained?.inference_mode === "adaption_mock_offline" ? MODE_LABEL.adaption_mock_offline : MODE_LABEL.adaption_trained} />
        </div>
        {contrib.notes.length > 0 && (
          <div className="mt-gutter-lg flex flex-col gap-gutter-xs">
            <span className="font-label text-label-sm uppercase text-light-on-surface-variant">Evidence safeguard (fusion policy notes)</span>
            <ul className="flex flex-col gap-gutter-xs font-mono text-mono-sm">{contrib.notes.map((n) => <li key={n}>{n}</li>)}</ul>
          </div>
        )}
      </Panel>

      <ProviderTable inv={inv} />
    </div>
  );
}

const PROVIDER_TONE: Record<string, "supported" | "unresolved" | "conflicting" | "contradicted"> = {
  success: "supported", no_evidence: "unresolved", skipped: "unresolved", not_configured: "unresolved", access_restricted: "conflicting", unavailable: "conflicting", timeout: "conflicting",
};

export function ProviderTable({ inv }: { inv: Investigation }) {
  return (
    <Panel title="Source availability" meta={`${inv.provider_runs.length} sources`}>
      <div className="overflow-x-auto">
        <table className="w-full border-collapse text-left">
          <thead><tr className="border-b border-light-outline-variant font-label text-label-sm uppercase text-light-on-surface-variant">
            <th scope="col" className="py-gutter-sm pr-gutter-md">Source</th><th scope="col" className="py-gutter-sm pr-gutter-md">Status</th><th scope="col" className="py-gutter-sm">Detail</th></tr></thead>
          <tbody className="divide-y divide-light-outline-variant">
            {inv.provider_runs.map((p) => (
              <tr key={p.provider}>
                <td className="py-gutter-sm pr-gutter-md font-mono text-mono-sm">{p.provider}</td>
                <td className="py-gutter-sm pr-gutter-md"><ToneBadge tone={PROVIDER_TONE[p.status] ?? "unresolved"} text={p.status.replace(/_/g, " ")} /></td>
                <td className="py-gutter-sm font-body text-body-sm text-light-on-surface-variant">{p.detail}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}
