"use client";

import Link from "next/link";
import { useMemo, useState } from "react";
import { Empty, Loading, Notice, PageHeader, RiskBadge, btn } from "@/components/ui";
import { RISK_META, caseRef, caseTitle, fmtDate, riskKey } from "@/lib/derive";
import { useCases } from "@/lib/useCases";

export default function Archive() {
  const { rows, error, reload } = useCases();
  const [q, setQ] = useState("");
  const [risk, setRisk] = useState("all");
  const [status, setStatus] = useState("all");
  const [order, setOrder] = useState<"desc" | "asc">("desc");
  const shown = useMemo(() => {
    if (!rows) return [];
    const needle = q.trim().toLowerCase();
    return rows
      .filter((r) => status === "all" || r.item.status === status)
      .filter((r) => risk === "all" || (r.inv ? riskKey(r.inv) : "pending") === risk)
      .filter((r) => !needle || r.item.investigation_id.includes(needle) || caseRef(r.item.investigation_id).toLowerCase().includes(needle) || (r.inv && caseTitle(r.inv).toLowerCase().includes(needle)))
      .sort((a, b) => (order === "desc" ? -1 : 1) * a.item.created_at.localeCompare(b.item.created_at));
  }, [rows, q, risk, status, order]);
  const sel = "rounded-sm border border-light-outline-variant bg-light-surface-container-lowest px-gutter-md py-gutter-xs font-body text-body-sm";

  return (
    <>
      <PageHeader eyebrow="Case archive" title="Case history" lede="The most recent investigations stored by this backend (the backend returns the latest 20). Only real submissions appear here." />
      <div className="mb-gutter-lg flex flex-wrap items-end gap-gutter-md">
        <label className="flex flex-col gap-gutter-xs font-label text-label-lg">Search
          <input className={`${sel} w-64`} value={q} onChange={(e) => setQ(e.target.value)} placeholder="Case id, role or company" /></label>
        <label className="flex flex-col gap-gutter-xs font-label text-label-lg">Assessment
          <select className={sel} value={risk} onChange={(e) => setRisk(e.target.value)}>
            <option value="all">All</option>{Object.entries(RISK_META).map(([k, m]) => <option key={k} value={k}>{m.label}</option>)}</select></label>
        <label className="flex flex-col gap-gutter-xs font-label text-label-lg">Status
          <select className={sel} value={status} onChange={(e) => setStatus(e.target.value)}>
            <option value="all">All</option><option value="completed">Completed</option><option value="running">Running</option><option value="pending">Pending</option><option value="failed">Failed</option></select></label>
        <label className="flex flex-col gap-gutter-xs font-label text-label-lg">Date
          <select className={sel} value={order} onChange={(e) => setOrder(e.target.value as "asc" | "desc")}><option value="desc">Newest first</option><option value="asc">Oldest first</option></select></label>
        <button type="button" className={btn.secondary} onClick={reload}>Refresh</button>
      </div>

      {error && <Notice kind="error" title="The archive could not be loaded" action={<button className={btn.secondary} onClick={reload}>Retry</button>}>{error.message}</Notice>}
      {!rows && !error && <Loading label="Loading case history…" />}
      {rows && rows.length === 0 && <Empty title="No cases yet" action={<Link className={btn.primary} href="/app/new">Start an investigation</Link>}>Completed investigations will appear here.</Empty>}
      {rows && rows.length > 0 && shown.length === 0 && <Empty title="No case matches these filters" />}
      {shown.length > 0 && (
        <div className="overflow-x-auto rounded-sm border border-light-outline-variant bg-light-surface-container-lowest">
          <table className="w-full border-collapse text-left">
            <thead className="border-b border-light-outline-variant"><tr className="font-label text-label-sm uppercase text-light-on-surface-variant">
              <th scope="col" className="px-gutter-lg py-gutter-sm">Case</th><th scope="col" className="px-gutter-lg py-gutter-sm">Role and organisation</th>
              <th scope="col" className="px-gutter-lg py-gutter-sm">Assessment</th><th scope="col" className="px-gutter-lg py-gutter-sm">Created</th><th scope="col" className="px-gutter-lg py-gutter-sm"><span className="sr-only">Actions</span></th></tr></thead>
            <tbody className="divide-y divide-light-outline-variant">
              {shown.map(({ item, inv }) => (
                <tr key={item.investigation_id} className="hover:bg-light-surface-container-low">
                  <td className="px-gutter-lg py-gutter-md font-mono text-mono-sm"><Link className="text-light-primary hover:underline" href={`/app/cases/${item.investigation_id}`}>{caseRef(item.investigation_id)}</Link></td>
                  <td className="px-gutter-lg py-gutter-md font-body text-body-sm">{inv ? caseTitle(inv) : "—"}</td>
                  <td className="px-gutter-lg py-gutter-md"><RiskBadge category={inv ? riskKey(inv) : item.status === "failed" ? "failed" : "pending"} /></td>
                  <td className="px-gutter-lg py-gutter-md font-mono text-mono-sm tabular text-light-on-surface-variant">{fmtDate(item.created_at)}</td>
                  <td className="px-gutter-lg py-gutter-md">{item.status === "completed" && <Link className={btn.ghost} href={`/app/cases/${item.investigation_id}/report`}>Report</Link>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </>
  );
}
