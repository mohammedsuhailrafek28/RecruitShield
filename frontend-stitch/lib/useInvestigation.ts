"use client";

import { useEffect, useRef, useState } from "react";
import { ApiError, api } from "./api";
import type { Investigation } from "./types";

export interface InvestigationState {
  inv: Investigation | null;
  error: ApiError | null;
  /** true while the last poll failed but we keep retrying (network blip, backend restart). */
  reconnecting: boolean;
  /** seconds since the investigation was created (for "still processing" messaging; not a progress estimate). */
  elapsed: number;
}

/**
 * Polls GET /api/investigations/{id} until completed/failed. Network errors keep the last good record and retry with
 * backoff (1 s → 8 s). A 404 stops polling. After a backend restart, interrupted investigations come back as "failed"
 * with the backend's own reason (startup recovery), which this hook surfaces unchanged.
 */
export function useInvestigation(id: string | null): InvestigationState {
  const [state, setState] = useState<InvestigationState>({ inv: null, error: null, reconnecting: false, elapsed: 0 });
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    if (!id) return;
    let alive = true;
    let delay = 1000;
    const tick = async () => {
      try {
        const inv = await api.get(id);
        if (!alive) return;
        delay = 1000;
        const elapsed = Math.max(0, Math.round((Date.now() - new Date(inv.created_at).getTime()) / 1000));
        setState({ inv, error: null, reconnecting: false, elapsed });
        if (inv.status === "completed" || inv.status === "failed") return;
      } catch (e) {
        if (!alive) return;
        const err = e instanceof ApiError ? e : new ApiError("network", String(e));
        if (err.kind === "not_found") {
          setState((s) => ({ ...s, error: err, reconnecting: false }));
          return;
        }
        setState((s) => ({ ...s, error: err, reconnecting: true }));
        delay = Math.min(delay * 2, 8000);
      }
      timer.current = setTimeout(tick, delay);
    };
    tick();
    return () => {
      alive = false;
      if (timer.current) clearTimeout(timer.current);
    };
  }, [id]);

  return state;
}
