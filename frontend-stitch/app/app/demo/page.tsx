"use client";

import Link from "next/link";
import { Notice, PageHeader, Panel, Tag, btn } from "@/components/ui";
import demoCases from "@/lib/generated/demo-cases.json";
import recorded from "@/lib/generated/recorded-demo.json";

type Rec = (typeof recorded)[number]["cases"][number];

export default function DemoPage() {
  return (
    <>
      <PageHeader eyebrow="Demonstration mode" title="Demonstration cases"
        lede="Six fictional cases that exercise each mechanism, plus two frozen-benchmark cases where only the trained model can raise risk. Running one submits it to the live backend, so the result is genuine for this machine at this moment. Recorded runs from the RTX 5050 are shown separately and labelled as recorded." />
      <Notice title="All companies, people and domains in these cases are fictional">
        Live results depend on what is configured here (rules always; baseline and trained model when available). A recorded result is historical evidence, not live output.
      </Notice>
      <div className="mt-section grid grid-cols-1 gap-gutter-lg lg:grid-cols-2">
        {demoCases.map((d) => {
          const recs = recorded.map((r) => ({ phase: r.phase, note: r.note, c: r.cases.find((c: Rec) => c.case === d.id) })).filter((x) => x.c);
          return (
            <Panel key={d.id} title={d.id.replace(/^\d+_/, "").replace(/_/g, " ")} meta={<Tag tone="demo">{d.kind === "model" ? "Model contribution · fictional" : "Demo · fictional"}</Tag>}>
              <div className="flex flex-col gap-gutter-md">
                <p className="font-body text-body-md">{d.title}</p>
                {d.source && <p className="font-body text-body-sm text-light-on-surface-variant">{d.source}</p>}
                {d.expected && <p className="font-body text-body-sm text-light-on-surface-variant">Designed outcome: <span className="font-mono">{String((d.expected as { risk_category?: string }).risk_category ?? "")}</span>. {String((d.expected as { why?: string }).why ?? "")}</p>}
                <Link href={`/app/new?demo=${d.id}`} className={`${btn.primary} self-start`}>Load into a live investigation</Link>
                {recs.length > 0 && (
                  <details className="rounded-sm border border-light-outline-variant p-gutter-md">
                    <summary className="cursor-pointer font-label text-label-lg">Recorded GPU runs ({recs.length})</summary>
                    <ul className="mt-gutter-sm flex flex-col gap-gutter-md">
                      {recs.map(({ phase, note, c }) => (
                        <li key={phase} className="flex flex-col gap-gutter-xs border-l-2 border-risk-review pl-gutter-md">
                          <span className="flex flex-wrap items-center gap-gutter-sm"><Tag tone="recorded">Recorded · {phase}</Tag><span className="font-body text-body-sm text-light-on-surface-variant">{note}</span></span>
                          {c!.status === "failed" ? (
                            <span className="font-mono text-mono-sm text-on-risk-high-container">Run failed: {c!.error} (defect since fixed)</span>
                          ) : (
                            <span className="font-mono text-mono-sm">rules: {c!.rules_only ?? "—"} · trained model: {c!.trained_model_label ?? "—"} · final: {c!.final ?? "—"} · decided by {c!.decided_by ?? "—"}{c!.api_seconds ? ` · ${c!.api_seconds}s` : ""}</span>
                          )}
                          {c!.model_influence?.map((n: string) => <span key={n} className="font-mono text-mono-sm text-light-on-surface-variant">{n}</span>)}
                        </li>
                      ))}
                    </ul>
                  </details>
                )}
              </div>
            </Panel>
          );
        })}
      </div>
    </>
  );
}
