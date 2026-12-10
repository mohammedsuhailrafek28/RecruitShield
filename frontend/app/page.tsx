"use client";

import { useEffect, useRef, useState } from "react";
import { InvestigationForm } from "@/components/InvestigationForm";
import { Results } from "@/components/Results";
import { pollInvestigation, startInvestigation } from "@/lib/api";
import type { Investigation, InvestigationRequest } from "@/lib/types";

function Progress({ inv }: { inv: Investigation }) {
  const latest = new Map<string, { state: string; detail: string }>();
  inv.progress.forEach((p) => latest.set(p.step, { state: p.state, detail: p.detail }));
  return (
    <section className="card">
      <h3 className="mb-2 text-sm font-semibold uppercase tracking-wide text-muted">Investigation progress</h3>
      <ol className="space-y-1 font-mono text-xs">
        {[...latest.entries()].map(([step, s]) => (
          <li key={step} className="flex gap-2">
            <span className={s.state === "running" ? "text-accent" : s.state === "failed" || s.state === "error" ? "text-contra" : "text-muted"}>
              {s.state === "running" ? "…" : "✓"}
            </span>
            <span className="w-56 shrink-0">{step}</span>
            <span className="truncate text-muted">{s.state}{s.detail ? ` — ${s.detail}` : ""}</span>
          </li>
        ))}
      </ol>
    </section>
  );
}

export default function Home() {
  const [inv, setInv] = useState<Investigation | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const abort = useRef<AbortController | null>(null);

  useEffect(() => () => abort.current?.abort(), []);

  const run = async (req: InvestigationRequest) => {
    abort.current?.abort();
    const ctrl = new AbortController();
    abort.current = ctrl;
    setBusy(true);
    setError(null);
    setInv(null);
    try {
      const id = await startInvestigation(req);
      const done = await pollInvestigation(id, setInv, ctrl.signal);
      if (done.status === "failed") setError(done.error ?? "Investigation failed");
    } catch (e) {
      if ((e as Error).name !== "AbortError") setError(`${(e as Error).message}. Is the backend running on port 8000?`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className="mx-auto max-w-7xl px-5 py-8">
      <header className="mb-6 border-b border-rule pb-4">
        <p className="font-mono text-xs uppercase tracking-[0.25em] text-accent">AI BuildFest 2026 · Track 01 · PS01</p>
        <h1 className="text-3xl font-bold tracking-tight">RecruitShield</h1>
        <p className="max-w-3xl text-sm text-muted">
          Evidence-aware recruitment fraud investigation. Separates company, vacancy, recruiter and authorization; counts duplicated
          listings once; abstains when evidence is missing. Research prototype — it never declares a real company or person fraudulent.
        </p>
      </header>
      <div className="grid gap-6 lg:grid-cols-[minmax(0,26rem)_1fr]">
        <aside><InvestigationForm onSubmit={run} busy={busy} /></aside>
        <div className="space-y-4">
          {error && <div role="alert" className="rounded-md border border-contra bg-contra/5 p-3 text-sm text-contra">{error}</div>}
          {inv && inv.status !== "completed" && <Progress inv={inv} />}
          {inv?.status === "completed" && <Results inv={inv} />}
          {!inv && !error && (
            <div className="card text-sm text-muted">
              Paste the material on the left, or load the fictional example, then run an investigation. Live lookups are off by default.
            </div>
          )}
        </div>
      </div>
    </main>
  );
}
