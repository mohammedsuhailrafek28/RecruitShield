"use client";

import { useEffect, useRef, useState } from "react";
import { Icon } from "@/components/Icon";
import type { Callout, Engine, Tone } from "@/lib/landing/engine";

/** Restrained status colours for the architectural callouts (match the scene's accent tones). */
const TONE_INK: Record<Tone, string> = { supported: "#0A7A72", contradicted: "#7A1A36", unresolved: "#A8711F", bronze: "#7A5631", stone: "#5A5C5A" };

/** Static architectural drawing: reduced-motion, no-WebGL, context-loss and mobile fallback. */
export function StaticAtrium({ note }: { note?: string }) {
  const steps = Array.from({ length: 12 }, (_, i) => i);
  return (
    <figure className="relative flex h-full w-full flex-col items-center justify-center bg-light-surface-container-low p-gutter-xl">
      <svg viewBox="0 0 400 420" className="h-full max-h-[70vh] w-full" role="img" aria-label="Line drawing of a ten-level atrium with staircases crossing a central void">
        <g fill="none" stroke="#B8AC97" strokeWidth="1.2">
          {Array.from({ length: 10 }, (_, l) => <path key={l} d={`M40 ${400 - l * 38} L360 ${400 - l * 38}`} opacity={0.6} />)}
          <path d="M40 20 V400 M360 20 V400 M120 20 V400 M280 20 V400" />
        </g>
        {[[70, 362, 1, "#0A7A72"], [210, 286, -1, "#0A7A72"], [90, 210, 1, "#C0862A"], [230, 134, -1, "#7A1A36"], [110, 58, 1, "#C0862A"]].map(([x, y, dir, c], k) => (
          <g key={k} stroke="#8A6A3E" strokeWidth="1">
            {steps.map((i) => <rect key={i} x={(x as number) + (dir === 1 ? i * 9 : (11 - i) * 9)} y={(y as number) + 36 - i * 3.1} width="9" height="3.1" fill="#D9CFBD" />)}
            <line x1={x as number} y1={(y as number) + 36} x2={(x as number) + 108} y2={(y as number) + (dir === 1 ? 0 : 36)} stroke={c as string} strokeWidth="2" />
          </g>
        ))}
        <rect x="176" y="190" width="48" height="48" fill="none" stroke="#8A6A3E" strokeWidth="1.5" />
      </svg>
      {note && <figcaption className="mt-gutter-sm font-mono text-mono-sm text-light-on-surface-variant">{note}</figcaption>}
    </figure>
  );
}

interface Placed { c: Callout; side: 1 | -1; lx: number; ly: number; title: string; status: string }

/**
 * Callout layout: each label sits to the side of its anchor (away from the frame centre), joined by a fine elbow leader.
 * Labels on the same side are spread vertically so they never overlap, and kept inside a safe frame (clear of the
 * chapter index top-left and the settings control bottom-right).
 */
function layout(cs: Callout[], w: number, h: number): Placed[] {
  const GAP = 38, OUT = 70, TOP = 150, BOTTOM = h - 64;
  const placed: Placed[] = cs.filter((c) => c.visible).map((c) => {
    // "Subject · status" labels show the status in its tone colour; other labels keep their full text
    const cut = c.text.lastIndexOf(" · "), isStatus = cut > 0 && c.tone && c.tone !== "bronze" && c.tone !== "stone" && c.text.split(" · ").length === 2;
    const title = isStatus ? c.text.slice(0, cut) : c.text, status = isStatus ? c.text.slice(cut + 3) : "";
    const side: 1 | -1 = c.x > w * 0.5 ? 1 : -1;
    return { c, side, lx: Math.min(w - 24, Math.max(24, c.x + side * OUT)), ly: Math.min(BOTTOM, Math.max(TOP, c.y - 26)), title, status };
  });
  for (const side of [1, -1] as const) {
    const col = placed.filter((p) => p.side === side).sort((a, b) => a.ly - b.ly);
    for (let i = 1; i < col.length; i++) if (col[i].ly - col[i - 1].ly < GAP) col[i].ly = col[i - 1].ly + GAP;
    const over = col.length ? col[col.length - 1].ly - BOTTOM : 0;
    if (over > 0) col.forEach((p) => { p.ly = Math.max(TOP, p.ly - over); });
  }
  return placed;
}

export function Labyrinth({ progress, chapterLabel }: { progress: number; chapterLabel?: string }) {
  const wrap = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const engine = useRef<Engine | null>(null);
  const [mode, setMode] = useState<"loading" | "live" | "fallback">("loading");
  const [why, setWhy] = useState("");
  const [light, setLight] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [callouts, setCallouts] = useState<Callout[]>([]);
  const [size, setSize] = useState({ w: 1, h: 1 });

  useEffect(() => {
    const cv = canvas.current, el = wrap.current;
    if (!cv || !el) return;
    let disposed = false;
    const reduced = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const onLost = (e: Event) => { e.preventDefault(); engine.current?.dispose(); engine.current = null; setWhy("The graphics context was lost. The illustration below replaces the live scene."); setMode("fallback"); };
    cv.addEventListener("webglcontextlost", onLost);
    let io: IntersectionObserver | null = null, ro: ResizeObserver | null = null;
    const onVis = () => engine.current?.setActive(!document.hidden);
    (async () => {
      const mod = await import("@/lib/landing/engine");
      if (disposed) return;
      if (!mod.webglAvailable()) { setWhy("WebGL is not available in this browser, so a static drawing is shown."); setMode("fallback"); return; }
      try {
        engine.current = mod.createEngine(cv, { lightweight: light, reducedMotion: reduced, onLabels: setCallouts });
      } catch {
        setWhy("The 3D scene could not start on this device, so a static drawing is shown."); setMode("fallback"); return;
      }
      setMode("live");
      io = new IntersectionObserver(([e]) => engine.current?.setActive(e.isIntersecting && !document.hidden), { threshold: 0.01 });
      io.observe(el);
      ro = new ResizeObserver(() => { engine.current?.resize(); setSize({ w: el.clientWidth, h: el.clientHeight }); });
      ro.observe(el);
      setSize({ w: el.clientWidth, h: el.clientHeight });
      document.addEventListener("visibilitychange", onVis);
    })();
    return () => {
      disposed = true;
      io?.disconnect(); ro?.disconnect();
      document.removeEventListener("visibilitychange", onVis);
      cv.removeEventListener("webglcontextlost", onLost);
      engine.current?.dispose(); // leaving the landing page releases the GPU context entirely
      engine.current = null;
    };
  }, [light]);

  useEffect(() => { engine.current?.setProgress(progress); }, [progress, mode]);

  const placed = mode === "live" ? layout(callouts, size.w, size.h) : [];

  return (
    <div ref={wrap} className="relative h-full w-full overflow-hidden border-l border-light-outline-variant bg-[#F3EFE7]">
      <canvas ref={canvas} className={`block h-full w-full ${mode === "fallback" ? "hidden" : ""}`} aria-hidden="true" />
      {mode === "fallback" && <div className="absolute inset-0"><StaticAtrium note={why} /></div>}
      {/* soft vignette: separates the architecture from the frame edge without post-processing */}
      {mode === "live" && <div aria-hidden className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_center,transparent_55%,rgba(60,48,32,0.10)_100%)]" />}
      {mode === "live" && placed.length > 0 && (
        <div aria-hidden className="pointer-events-none absolute inset-0" style={{ opacity: placed[0].c.alpha, transition: "opacity 160ms linear" }}>
          <svg className="absolute inset-0 h-full w-full" width={size.w} height={size.h}>
            {placed.map((p) => {
              const ink = TONE_INK[p.c.tone ?? "stone"];
              const elbowX = p.lx - p.side * 14;
              return (
                <g key={p.c.text}>
                  <polyline points={`${p.c.x},${p.c.y} ${elbowX},${p.ly} ${p.lx},${p.ly}`} fill="none" stroke={ink} strokeWidth={0.9} strokeOpacity={0.75} />
                  <circle cx={p.c.x} cy={p.c.y} r={5} fill="none" stroke={ink} strokeOpacity={0.45} strokeWidth={0.8} />
                  <circle cx={p.c.x} cy={p.c.y} r={2} fill={ink} />
                </g>
              );
            })}
          </svg>
          {placed.map((p) => {
            const ink = TONE_INK[p.c.tone ?? "stone"];
            return (
              <div key={p.c.text} data-callout={p.c.text} className="absolute flex -translate-y-1/2 flex-col gap-[1px] whitespace-nowrap bg-[#FAF8F3]/88 px-[7px] py-[3px] backdrop-blur-[2px]"
                style={{ left: p.side === 1 ? p.lx + 4 : undefined, right: p.side === -1 ? size.w - p.lx + 4 : undefined, top: p.ly, borderLeft: p.side === 1 ? `1.5px solid ${ink}` : undefined, borderRight: p.side === -1 ? `1.5px solid ${ink}` : undefined, textAlign: p.side === 1 ? "left" : "right" }}>
                <span className="font-mono text-[10.5px] uppercase leading-[14px] tracking-[0.08em] text-[#2F302E]">{p.title}</span>
                {p.status && <span className="font-mono text-[10px] uppercase leading-[13px] tracking-[0.08em]" style={{ color: ink }}>{p.status}</span>}
              </div>
            );
          })}
        </div>
      )}
      {mode === "live" && chapterLabel && <span className="sr-only" aria-live="polite">{chapterLabel}</span>}
      <div className="absolute bottom-gutter-md right-gutter-md flex flex-col items-end gap-gutter-xs">
        {mode === "loading" && <span role="status" className="font-mono text-mono-sm text-light-on-surface-variant">Loading the atrium…</span>}
        {mode === "live" && settingsOpen && (
          <div id="gfx-settings" role="group" aria-label="Graphics settings" className="w-[248px] border border-light-outline-variant bg-[#FAF8F3]/95 p-gutter-md shadow-[0_6px_24px_rgba(40,32,20,0.08)]">
            <p className="font-mono text-[10.5px] uppercase tracking-[0.08em] text-light-on-surface-variant">Graphics</p>
            {[[false, "Full quality", "Shadows, antialiasing, high resolution"], [true, "Lightweight", "No shadows, lower resolution"]].map(([v, t, d]) => (
              <label key={String(t)} className="mt-gutter-sm flex cursor-pointer items-start gap-gutter-sm">
                <input type="radio" name="gfx" className="mt-[3px] accent-[#59112A]" checked={light === v} onChange={() => setLight(v as boolean)} />
                <span className="flex flex-col"><span className="font-body text-body-sm text-light-on-surface">{t as string}</span><span className="font-body text-[12px] text-light-on-surface-variant">{d as string}</span></span>
              </label>
            ))}
            <p className="mt-gutter-sm font-body text-[12px] text-light-on-surface-variant">Motion follows your system&apos;s reduced-motion setting.</p>
          </div>
        )}
        {mode === "live" && (
          <button type="button" onClick={() => setSettingsOpen((v) => !v)} aria-expanded={settingsOpen} aria-controls="gfx-settings" aria-label="Graphics settings"
            className="flex h-8 w-8 items-center justify-center rounded-full border border-light-outline-variant bg-[#FAF8F3]/85 text-light-on-surface-variant hover:text-light-on-surface">
            <Icon name="tune" className="h-4 w-4" />
          </button>
        )}
      </div>
    </div>
  );
}
