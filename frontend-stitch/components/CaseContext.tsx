"use client";

import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { createContext, useContext, type ReactNode } from "react";
import { Notice, RiskBadge, Tag, btn } from "@/components/ui";
import { isInvestigationId } from "@/lib/api";
import { caseRef, caseTitle, fmtDate, riskKey } from "@/lib/derive";
import { useInvestigation, type InvestigationState } from "@/lib/useInvestigation";

const Ctx = createContext<(InvestigationState & { id: string }) | null>(null);

export function useCase() {
  const v = useContext(Ctx);
  if (!v) throw new Error("useCase outside CaseProvider");
  return v;
}

const TABS = [
  ["", "Workspace"], ["/evidence", "Evidence"], ["/relationships", "Relationships"], ["/decision", "Decision comparison"], ["/report", "Report"],
] as const;

export function CaseProvider({ children }: { children: ReactNode }) {
  const { id } = useParams<{ id: string }>();
  const valid = isInvestigationId(id);
  const state = useInvestigation(valid ? id : null);
  const path = usePathname();
  if (!valid) return <Notice kind="error" title="Invalid case link">Case identifiers are 16 hexadecimal characters.</Notice>;
  if (state.error?.kind === "not_found")
    return <Notice kind="error" title="Case not found" action={<Link href="/app/archive" className={btn.secondary}>Open the archive</Link>}>{state.error.message}</Notice>;
  const inv = state.inv;
  const done = inv?.status === "completed";
  return (
    <Ctx.Provider value={{ ...state, id }}>
      <div className="no-print mb-gutter-xl flex flex-col gap-gutter-md border-b border-light-outline-variant pb-gutter-lg">
        <div className="flex flex-wrap items-center gap-gutter-sm">
          <span className="font-mono text-mono-sm text-light-on-surface-variant">CASE {caseRef(id)}</span>
          <span className="font-mono text-mono-sm text-light-on-surface-variant">· {id}</span>
          {inv && <span className="font-mono text-mono-sm text-light-on-surface-variant">· {fmtDate(inv.created_at)}</span>}
          {inv && <RiskBadge category={riskKey(inv)} />}
          {state.reconnecting && <Tag tone="recorded">Reconnecting to backend…</Tag>}
        </div>
        {inv && <h1 className="font-display text-display-md-mobile md:text-display-md">{caseTitle(inv)}</h1>}
        {done && (
          <nav aria-label="Case sections" className="flex flex-wrap gap-gutter-xs">
            {TABS.map(([suffix, label]) => {
              const href = `/app/cases/${id}${suffix}`;
              const active = path === href;
              return (
                <Link key={suffix} href={href} aria-current={active ? "page" : undefined}
                  className={`rounded-sm border px-gutter-md py-gutter-xs font-label text-label-lg ${active ? "border-light-primary bg-light-surface-container-lowest text-light-primary" : "border-light-outline-variant text-light-on-surface-variant hover:bg-light-surface-container-low"}`}>
                  {label}
                </Link>
              );
            })}
          </nav>
        )}
      </div>
      {children}
    </Ctx.Provider>
  );
}

/** Wrap a case sub-page that needs a completed investigation. */
export function RequireCompleted({ children }: { children: (inv: NonNullable<InvestigationState["inv"]>) => ReactNode }) {
  const { inv, id } = useCase();
  if (!inv) return <Notice title="Loading case…" />;
  if (inv.status !== "completed")
    return <Notice title="This section is available when the investigation completes" action={<Link className={btn.secondary} href={`/app/cases/${id}`}>View progress</Link>} />;
  return <>{children(inv)}</>;
}
