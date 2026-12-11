"use client";

import Link from "next/link";
import { Icon } from "@/components/Icon";
import { ModelStatusLine } from "@/components/ModelStatusLine";
import { Empty, Loading, Notice, PageHeader, RiskBadge, btn } from "@/components/ui";
import { caseRef, caseTitle, fmtDate, riskKey } from "@/lib/derive";
import { useCases } from "@/lib/useCases";

export default function Overview() {
  const { rows, error, reload } = useCases();
  const review = rows?.filter((r) => r.inv?.status === "completed" && (r.inv.risk?.category === "high_risk_indicators" || r.inv.risk?.category === "review_required")) ?? [];
  const active = rows?.filter((r) => r.item.status === "pending" || r.item.status === "running") ?? [];

  return (
    <>
      <PageHeader eyebrow="Analyst overview" title="Investigation overview"
        lede="Recruitment investigations stored by this RecruitShield backend: cases needing review, work in progress and completed dossiers."
        aside={<div className="flex flex-col items-start gap-gutter-sm lg:items-end"><ModelStatusLine /><Link href="/app/new" className={btn.primary}><Icon name="add" /> Start a new investigation</Link></div>} />

      {error && <Notice kind="error" title="Cases could not be loaded" action={<button className={btn.secondary} onClick={reload}>Retry</button>}>{error.message}</Notice>}
      {!rows && !error && <Loading label="Loading cases from the backend…" />}

      {rows && rows.length === 0 && (
        <Empty title="No investigations yet" action={<div className="flex flex-wrap gap-gutter-sm"><Link href="/app/new" className={btn.primary}>Start an investigation</Link><Link href="/app/demo" className={btn.secondary}>Use a demonstration case</Link></div>}>
          Paste a job advert or a recruiter message to begin. Demonstration cases use fictional companies and are labelled as such.
        </Empty>
      )}

      {rows && rows.length > 0 && (
        <div className="flex flex-col gap-section">
          <section aria-labelledby="review-h" className="flex flex-col gap-gutter-md">
            <div className="flex items-baseline justify-between">
              <h2 id="review-h" className="font-headline text-headline-lg">Cases requiring review</h2>
              <span className="font-mono text-mono-sm text-light-on-surface-variant">{review.length} of {rows.length} recent</span>
            </div>
            {review.length === 0 ? (
              <p className="font-body text-body-sm text-light-on-surface-variant">No recent case is rated high risk or review required.</p>
            ) : (
              <div className="grid grid-cols-1 gap-gutter-lg md:grid-cols-2">
                {review.map(({ item, inv }) => (
                  <article key={item.investigation_id} className="flex flex-col justify-between gap-gutter-md rounded-sm border border-light-outline-variant bg-light-surface-container-lowest p-gutter-xl">
                    <div className="flex flex-col gap-gutter-sm">
                      <div className="flex flex-wrap items-center justify-between gap-gutter-sm">
                        <span className="font-mono text-mono-sm text-light-on-surface-variant">{caseRef(item.investigation_id)}</span>
                        <RiskBadge category={riskKey(inv!)} />
                      </div>
                      <h3 className="font-title text-title-md">{caseTitle(inv!)}</h3>
                      <p className="line-clamp-2 font-body text-body-sm text-light-on-surface-variant">{inv!.risk?.rationale[0]}</p>
                    </div>
                    <div className="flex items-center justify-between border-t border-light-outline-variant pt-gutter-md">
                      <span className="font-mono text-mono-sm text-light-on-surface-variant">{fmtDate(item.created_at)}</span>
                      <Link href={`/app/cases/${item.investigation_id}`} className={btn.ghost}>Open dossier <Icon name="arrow_forward" className="h-4 w-4" /></Link>
                    </div>
                  </article>
                ))}
              </div>
            )}
          </section>

          {active.length > 0 && (
            <Notice title={`${active.length} investigation${active.length > 1 ? "s" : ""} in progress`}>
              {active.map((r) => <Link key={r.item.investigation_id} className="mr-gutter-md font-mono text-mono-sm text-light-primary underline" href={`/app/cases/${r.item.investigation_id}`}>{caseRef(r.item.investigation_id)}</Link>)}
            </Notice>
          )}

          <section aria-labelledby="recent-h" className="flex flex-col gap-gutter-md">
            <div className="flex items-baseline justify-between">
              <h2 id="recent-h" className="font-headline text-headline-md">Recent and completed cases</h2>
              <Link href="/app/archive" className={btn.ghost}>Full archive <Icon name="arrow_forward" className="h-4 w-4" /></Link>
            </div>
            <div className="overflow-x-auto rounded-sm border border-light-outline-variant bg-light-surface-container-lowest">
              <table className="w-full border-collapse text-left">
                <thead className="border-b border-light-outline-variant">
                  <tr className="font-label text-label-sm uppercase text-light-on-surface-variant">
                    <th scope="col" className="px-gutter-lg py-gutter-sm">Case</th><th scope="col" className="px-gutter-lg py-gutter-sm">Role and organisation</th>
                    <th scope="col" className="px-gutter-lg py-gutter-sm">Assessment</th><th scope="col" className="px-gutter-lg py-gutter-sm">Created</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-light-outline-variant">
                  {rows.slice(0, 8).map(({ item, inv }) => (
                    <tr key={item.investigation_id} className="hover:bg-light-surface-container-low">
                      <td className="px-gutter-lg py-gutter-md font-mono text-mono-sm"><Link className="text-light-primary hover:underline" href={`/app/cases/${item.investigation_id}`}>{caseRef(item.investigation_id)}</Link></td>
                      <td className="px-gutter-lg py-gutter-md font-body text-body-sm">{inv ? caseTitle(inv) : "—"}</td>
                      <td className="px-gutter-lg py-gutter-md"><RiskBadge category={inv ? riskKey(inv) : item.status === "failed" ? "failed" : "pending"} /></td>
                      <td className="px-gutter-lg py-gutter-md font-mono text-mono-sm tabular text-light-on-surface-variant">{fmtDate(item.created_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>
      )}
    </>
  );
}
