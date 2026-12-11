"use client";

import { useEffect, useState } from "react";
import { useModelsStatus } from "@/components/ModelStatusLine";
import { Notice, PageHeader, Panel, Tag, ToneBadge } from "@/components/ui";
import { api } from "@/lib/api";

function Line({ name, ok, text, detail }: { name: string; ok: boolean | null; text: string; detail?: string }) {
  return (
    <tr className="border-b border-light-outline-variant last:border-0">
      <th scope="row" className="py-gutter-md pr-gutter-lg text-left font-title text-title-sm">{name}</th>
      <td className="py-gutter-md pr-gutter-lg"><ToneBadge tone={ok === null ? "unresolved" : ok ? "supported" : "conflicting"} text={text} /></td>
      <td className="py-gutter-md font-body text-body-sm text-light-on-surface-variant">{detail}</td>
    </tr>
  );
}

export default function SystemStatus() {
  const [health, setHealth] = useState<{ status: string; version: string } | null | "down">(null);
  const { status } = useModelsStatus();
  useEffect(() => { api.health().then(setHealth).catch(() => setHealth("down")); }, []);
  const trained = status?.adaption.trained_model;
  const rulesOnly = status && !trained?.available;
  return (
    <>
      <PageHeader eyebrow="System status" title="Operational status" lede="Live answers from this backend right now. Historical benchmark measurements are on the research page, never here." />
      {health === "down" && <Notice kind="error" title="Backend unreachable">Start it with scripts\run-backend.ps1 (Windows) or ./scripts/run-backend.sh.</Notice>}
      {rulesOnly && <Notice kind="warning" title="Rules-only mode">The trained model is not available on this server. Investigations still complete with the deterministic rules and evidence fusion, and the model channel is shown as unavailable.</Notice>}
      <div className="mt-section flex flex-col gap-section">
        <Panel title="Services" meta={health && health !== "down" ? `API ${health.version}` : undefined}>
          <table className="w-full border-collapse"><tbody>
            <Line name="Backend API" ok={health === null ? null : health !== "down"} text={health === null ? "checking" : health === "down" ? "unreachable" : "available"} detail="GET /api/health" />
            <Line name="Rules engine" ok={status ? status.rules.available : null} text={status ? (status.rules.available ? "available" : "unavailable") : "checking"} detail="Decides the risk category." />
            <Line name="EMSCAD baseline" ok={status ? status.baseline_ml.available : null} text={status ? (status.baseline_ml.available ? "available" : "unavailable") : "checking"} detail={status?.baseline_ml.detail} />
            <Line name={status?.adaption.mode === "mock" ? "Model channel (MOCK)" : "Adaption-trained model"} ok={status ? !!trained?.available : null}
              text={status ? (trained?.available ? "configured" : "not available") : "checking"} detail={trained?.detail} />
          </tbody></table>
          <p className="mt-gutter-md font-body text-body-sm text-light-on-surface-variant">
            “Configured” means the checkpoint and inference libraries are present. Whether the model actually loaded and ran is reported per investigation on its decision-comparison page; files existing is not proof of a loaded model.
          </p>
        </Panel>
        <Panel title="Evidence providers" meta={<Tag>Per investigation</Tag>}>
          <p className="font-body text-body-sm">
            Live lookups are opt-in per investigation and off by default, so the system works offline. Each investigation lists every source with an explicit status
            (success, no evidence, unavailable, access restricted, not configured, skipped). LinkedIn and Naukri are always reported as access-restricted, never scraped.
          </p>
        </Panel>
      </div>
    </>
  );
}
