"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { ModelsStatus } from "@/lib/types";

/** Live operational line from GET /api/models/status. "Configured" ≠ "loaded": the backend says so per investigation. */
export function useModelsStatus(): { status: ModelsStatus | null; error: string | null } {
  const [status, setStatus] = useState<ModelsStatus | null>(null);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    let alive = true;
    api.modelsStatus().then((s) => alive && setStatus(s)).catch((e: Error) => alive && setError(e.message));
    return () => { alive = false; };
  }, []);
  return { status, error };
}

export function ModelStatusLine({ compact = false }: { compact?: boolean }) {
  const { status, error } = useModelsStatus();
  const dot = (ok: boolean | null) => <span aria-hidden className={`inline-block h-1.5 w-1.5 rounded-full ${ok === null ? "bg-risk-unresolved" : ok ? "bg-risk-clear" : "bg-risk-review"}`} />;
  if (error) return <span className="flex items-center gap-gutter-xs font-mono text-mono-sm text-on-risk-review-container">{dot(false)} Backend unreachable</span>;
  if (!status) return <span className="font-mono text-mono-sm text-light-on-surface-variant">Checking services…</span>;
  const trained = status.adaption.trained_model;
  const items: [string, boolean][] = [["Rules", status.rules.available], ["Baseline", status.baseline_ml.available], [status.adaption.mode === "mock" ? "Model: MOCK" : "Trained model", trained.available]];
  return (
    <span className={`flex ${compact ? "flex-col" : "flex-wrap"} gap-x-gutter-md gap-y-gutter-xs font-mono text-mono-sm text-light-on-surface-variant`}>
      {items.map(([k, ok]) => (
        <span key={k} className="flex items-center gap-gutter-xs">{dot(ok)} {k}: {ok ? (k === "Trained model" ? "configured" : "ready") : "unavailable"}</span>
      ))}
    </span>
  );
}
