"use client";

import { useMemo, useState } from "react";
import { RequireCompleted } from "@/components/CaseContext";
import { Empty, Panel, Tag } from "@/components/ui";
import { TONE_META, relationshipGraph, type GNode } from "@/lib/derive";
import { DIMENSION_LABEL, type Dimension, type Investigation } from "@/lib/types";

const EDGE = { supports: "#006963", contradicts: "#93000A", neutral: "#727370", groups: "#B9B7B0" } as const;

/** Layered SVG: evidence → independent origin → pillar. Every node and edge comes from origin_groups in the record. */
function Graph({ inv }: { inv: Investigation }) {
  const { nodes, edges } = useMemo(() => relationshipGraph(inv), [inv]);
  const [sel, setSel] = useState<string | null>(null);
  if (nodes.filter((n) => n.kind !== "dimension").length === 0)
    return <Empty title="No source relationships to draw">This case has no evidence items, so there are no origins or source dependencies to connect. The four pillars are shown on the workspace.</Empty>;
  const cols: GNode["kind"][] = ["evidence", "origin", "dimension"];
  const byCol = cols.map((k) => nodes.filter((n) => n.kind === k));
  const rowH = 64, W = 960, colX = [130, 480, 830];
  const TOP = 64; // header band above the first row of nodes
  const H = Math.max(...byCol.map((c) => c.length)) * rowH + TOP;
  const pos = new Map<string, { x: number; y: number }>();
  byCol.forEach((c, ci) => c.forEach((n, i) => pos.set(n.id, { x: colX[ci], y: TOP + i * rowH + (H - TOP - c.length * rowH) / 2 })));
  const related = (id: string) => sel === null || id === sel || edges.some((e) => (e.from === sel && e.to === id) || (e.to === sel && e.from === id));
  return (
    <div className="flex flex-col gap-gutter-md">
      <div className="overflow-x-auto">
        <svg viewBox={`0 0 ${W} ${H}`} className="min-w-[720px]" role="group" aria-label="Relationship graph of evidence, origins and verification pillars">
          {["Evidence items", "Independent origins", "Verification pillars"].map((t, i) => <text key={t} x={colX[i]} y={18} textAnchor="middle" className="fill-[#5A5C5A] font-mono text-[12px] uppercase">{t}</text>)}
          {edges.map((e, i) => {
            const a = pos.get(e.from)!, b = pos.get(e.to)!;
            const on = sel === null || e.from === sel || e.to === sel;
            return <path key={i} d={`M${a.x + 95},${a.y} C${(a.x + b.x) / 2},${a.y} ${(a.x + b.x) / 2},${b.y} ${b.x - 95},${b.y}`} fill="none" stroke={EDGE[e.stance]}
              strokeWidth={e.stance === "groups" ? 1.2 : 2.2} strokeDasharray={e.stance === "neutral" ? "4 4" : undefined} opacity={on ? 1 : 0.15} />;
          })}
          {nodes.map((n) => {
            const p = pos.get(n.id)!;
            const stroke = n.kind === "dimension" ? TONE_META[n.tone ?? "unresolved"].stroke : n.kind === "origin" ? "#59112A" : "#B9B7B0";
            const label = n.kind === "dimension" ? DIMENSION_LABEL[n.label as Dimension] : n.label;
            return (
              <g key={n.id} transform={`translate(${p.x - 95},${p.y - 22})`} opacity={related(n.id) ? 1 : 0.25} className="cursor-pointer" tabIndex={0} role="button"
                aria-label={`${n.kind}: ${label}${n.sub ? `, ${n.sub}` : ""}`} aria-pressed={sel === n.id}
                onClick={() => setSel(sel === n.id ? null : n.id)} onKeyDown={(ev) => (ev.key === "Enter" || ev.key === " ") && setSel(sel === n.id ? null : n.id)}>
                <rect width={190} height={44} rx={3} fill="#FFFFFF" stroke={stroke} strokeWidth={sel === n.id ? 2.5 : 1.3} />
                <text x={10} y={18} className="fill-[#2D2F2E] text-[12px] font-semibold">{label.length > 26 ? label.slice(0, 25) + "…" : label}</text>
                {n.sub && <text x={10} y={34} className="fill-[#5A5C5A] font-mono text-[10.5px]">{n.sub.length > 30 ? n.sub.slice(0, 29) + "…" : n.sub}</text>}
              </g>
            );
          })}
        </svg>
      </div>
      <div className="flex flex-wrap gap-gutter-md font-mono text-mono-sm">
        {(["supports", "contradicts", "neutral", "groups"] as const).map((k) => (
          <span key={k} className="flex items-center gap-gutter-xs"><span aria-hidden className="inline-block h-[3px] w-6" style={{ background: EDGE[k] }} />{k === "groups" ? "merged into one origin" : k}</span>
        ))}
        <Tag>Select a node to isolate its paths</Tag>
      </div>
      <details className="rounded-sm border border-light-outline-variant p-gutter-md">
        <summary className="cursor-pointer font-label text-label-lg">Text alternative: all relationships</summary>
        <ul className="mt-gutter-sm flex flex-col gap-gutter-xs font-body text-body-sm">
          {edges.map((e, i) => <li key={i}><span className="font-mono">{e.from}</span> → <span className="font-mono">{e.to}</span>: {e.label}</li>)}
        </ul>
      </details>
    </div>
  );
}

export default function RelationshipsPage() {
  return (
    <RequireCompleted>{(inv) => (
      <Panel title="Relationship explorer" meta="Built only from recorded origin groups">
        <Graph inv={inv} />
      </Panel>
    )}</RequireCompleted>
  );
}
