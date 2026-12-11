"use client";

import { useMemo, useState } from "react";
import { RequireCompleted } from "@/components/CaseContext";
import { ProviderTable } from "@/components/CaseViews";
import { Empty, Panel, Tag, ToneBadge } from "@/components/ui";
import { DIMENSIONS, ORIGIN_LABEL, dimensionTone } from "@/lib/derive";
import { DIMENSION_LABEL, type Evidence, type Investigation } from "@/lib/types";

/** External links: only http(s), opened without referrer or opener; the text is shown so the user sees where it goes. */
function SafeUrl({ url }: { url: string | null }) {
  if (!url) return null;
  let ok = false;
  try { ok = ["http:", "https:"].includes(new URL(url).protocol); } catch { ok = false; }
  if (!ok) return <span className="break-all font-mono text-mono-sm text-light-on-surface-variant">{url}</span>;
  return <a href={url} target="_blank" rel="noopener noreferrer nofollow" className="break-all font-mono text-mono-sm text-light-primary underline">{url} ↗</a>;
}

const STANCE_TONE = { supports: "supported", contradicts: "contradicted", neutral: "unresolved" } as const;

function EvidenceItem({ e }: { e: Evidence }) {
  return (
    <li className="print-break-avoid flex flex-col gap-gutter-sm rounded-sm border border-light-outline-variant bg-light-surface-container-lowest p-gutter-lg">
      <div className="flex flex-wrap items-center gap-gutter-sm">
        <ToneBadge tone={STANCE_TONE[e.stance]} text={e.stance} />
        <span className="font-mono text-mono-sm">{e.dimension ? DIMENSION_LABEL[e.dimension] : "Context"}</span>
        <Tag tone={e.verification_status === "user_reported" ? "recorded" : "neutral"}>{e.verification_status.replace(/_/g, " ")}</Tag>
        <span className="font-mono text-mono-sm text-light-on-surface-variant">{e.source_type.replace(/_/g, " ")} · via {e.provider}</span>
      </div>
      {/* Untrusted source content: rendered as text (React escapes it), never as HTML. */}
      <blockquote className="whitespace-pre-wrap border-l-2 border-light-outline-variant pl-gutter-md font-body text-body-md">{e.supporting_text}</blockquote>
      <div className="flex flex-col gap-[2px] font-body text-body-sm text-light-on-surface-variant">
        <span>{ORIGIN_LABEL[e.verification_status]}.</span>
        <SafeUrl url={e.source_url} />
        {e.upstream_source_id && <span className="font-mono text-mono-sm">Declared upstream source: {e.upstream_source_id}</span>}
        {e.depends_on.length > 0 && <span className="font-mono text-mono-sm">Depends on: {e.depends_on.join(", ")}</span>}
        <span className="font-mono text-mono-sm">{e.evidence_id} · {e.retrieval_timestamp}</span>
      </div>
    </li>
  );
}

function EvidenceWorkspace({ inv }: { inv: Investigation }) {
  const [dim, setDim] = useState<string>("all");
  const [origin, setOrigin] = useState<string>("all");
  const shown = useMemo(() => inv.evidence.filter((e) => (dim === "all" || (e.dimension ?? "context") === dim) && (origin === "all" || e.verification_status === origin)), [inv, dim, origin]);
  const sel = "rounded-sm border border-light-outline-variant bg-light-surface-container-lowest px-gutter-md py-gutter-xs font-body text-body-sm";
  return (
    <div className="flex flex-col gap-section">
      <Panel title="Source dependency" meta="Copies of one source count once">
        <div className="grid grid-cols-1 gap-gutter-lg md:grid-cols-2 xl:grid-cols-4">
          {DIMENSIONS.map((d) => {
            const a = inv.identity.find((x) => x.dimension === d);
            return (
              <div key={d} className="flex flex-col gap-gutter-xs">
                <span className="font-title text-title-sm">{DIMENSION_LABEL[d]}</span>
                <ToneBadge tone={a ? dimensionTone(a.status) : "unresolved"} text={a?.status.replace(/_/g, " ")} />
                <span className="font-mono text-mono-sm tabular">{a ? `${a.raw_observations} observations → ${a.origin_groups.length} independent origin${a.origin_groups.length === 1 ? "" : "s"}` : "no evidence"}</span>
                {a?.origin_groups.filter((g) => g.evidence_ids.length > 1).map((g) => (
                  <span key={g.origin_id} className="font-body text-body-sm text-light-on-surface-variant">{g.evidence_ids.length} items merged: {g.reasons.join("; ")}</span>
                ))}
              </div>
            );
          })}
        </div>
      </Panel>

      <section aria-labelledby="ev-h" className="flex flex-col gap-gutter-md">
        <div className="flex flex-wrap items-end justify-between gap-gutter-md">
          <h2 id="ev-h" className="font-headline text-headline-lg">Evidence ({shown.length} of {inv.evidence.length})</h2>
          <div className="flex flex-wrap gap-gutter-sm">
            <label className="flex items-center gap-gutter-xs font-label text-label-lg">Pillar
              <select className={sel} value={dim} onChange={(e) => setDim(e.target.value)}>
                <option value="all">All</option>{DIMENSIONS.map((d) => <option key={d} value={d}>{DIMENSION_LABEL[d]}</option>)}<option value="context">Context</option>
              </select></label>
            <label className="flex items-center gap-gutter-xs font-label text-label-lg">Origin
              <select className={sel} value={origin} onChange={(e) => setOrigin(e.target.value)}>
                <option value="all">All</option><option value="retrieved">Retrieved</option><option value="user_reported">Reported by user</option>
                <option value="derived">Derived</option><option value="self_asserted">Self-asserted</option>
              </select></label>
          </div>
        </div>
        <p className="font-body text-body-sm text-light-on-surface-variant">A search snippet or a user report is never treated as independent verification; only the fusion policy decides what counts.</p>
        {shown.length === 0 ? <Empty title="No evidence matches">{inv.evidence.length === 0 ? "This case has no evidence items: the assessment rests on the submitted text alone." : "Change the filters to see more."}</Empty>
          : <ul className="flex flex-col gap-gutter-md">{shown.map((e) => <EvidenceItem key={e.evidence_id} e={e} />)}</ul>}
      </section>

      <ProviderTable inv={inv} />
    </div>
  );
}

export default function EvidencePage() {
  return <RequireCompleted>{(inv) => <EvidenceWorkspace inv={inv} />}</RequireCompleted>;
}
