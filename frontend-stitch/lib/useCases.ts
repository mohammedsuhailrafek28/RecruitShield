"use client";

import { useCallback, useEffect, useState } from "react";
import { ApiError, api } from "./api";
import type { Investigation, InvestigationListItem } from "./types";

export interface CaseRow {
  item: InvestigationListItem;
  inv: Investigation | null; // full record (null if it could not be loaded)
}

/**
 * Real case history: GET /api/investigations (newest first, limit set by the backend) + each record's details for title
 * and assessment. Nothing is cached or invented; an empty backend is an empty list.
 */
export function useCases(): { rows: CaseRow[] | null; error: ApiError | null; reload: () => void } {
  const [rows, setRows] = useState<CaseRow[] | null>(null);
  const [error, setError] = useState<ApiError | null>(null);
  const [n, setN] = useState(0);
  const reload = useCallback(() => setN((x) => x + 1), []);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const list = await api.list();
        const out: CaseRow[] = list.map((item) => ({ item, inv: null }));
        const queue = [...out];
        const worker = async () => {
          for (let r = queue.shift(); r; r = queue.shift()) {
            try {
              r.inv = await api.get(r.item.investigation_id);
            } catch {
              r.inv = null;
            }
          }
        };
        await Promise.all(Array.from({ length: 4 }, worker));
        if (alive) { setRows(out); setError(null); }
      } catch (e) {
        if (alive) setError(e instanceof ApiError ? e : new ApiError("network", String(e)));
      }
    })();
    return () => { alive = false; };
  }, [n]);

  return { rows, error, reload };
}
