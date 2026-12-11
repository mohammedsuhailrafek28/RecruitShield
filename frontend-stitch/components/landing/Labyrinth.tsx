"use client";

import { useEffect, useRef, useState } from "react";
import type { Engine, Tone } from "@/lib/landing/engine";

const TONE_CLASS: Record<string, string> = {
  supported: "border-risk-clear text-on-risk-clear-container bg-risk-clear-container/95",
  contradicted: "border-risk-high text-on-risk-high-container bg-risk-high-container/95",
  unresolved: "border-risk-review text-on-risk-review-container bg-risk-review-container/95",
  bronze: "border-[#8a6a3e] text-light-on-surface bg-light-surface-container-lowest/95",
  stone: "border-light-outline-variant text-light-on-surface bg-light-surface-container-lowest/95",
};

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

export function Labyrinth({ progress }: { progress: number }) {
  const wrap = useRef<HTMLDivElement>(null);
  const canvas = useRef<HTMLCanvasElement>(null);
  const engine = useRef<Engine | null>(null);
  const [mode, setMode] = useState<"loading" | "live" | "fallback">("loading");
  const [why, setWhy] = useState("");
  const [light, setLight] = useState(false);
  const [labels, setLabels] = useState<{ text: string; x: number; y: number; tone?: Tone; visible: boolean }[]>([]);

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
        engine.current = mod.createEngine(cv, { lightweight: light, reducedMotion: reduced, onLabels: setLabels });
      } catch {
        setWhy("The 3D scene could not start on this device, so a static drawing is shown."); setMode("fallback"); return;
      }
      setMode("live");
      io = new IntersectionObserver(([e]) => engine.current?.setActive(e.isIntersecting && !document.hidden), { threshold: 0.01 });
      io.observe(el);
      ro = new ResizeObserver(() => engine.current?.resize());
      ro.observe(el);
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

  return (
    <div ref={wrap} className="relative h-full w-full overflow-hidden border-l border-light-outline-variant bg-[#F3EFE7]">
      <canvas ref={canvas} className={`block h-full w-full ${mode === "fallback" ? "hidden" : ""}`} aria-hidden="true" />
      {mode === "fallback" && <div className="absolute inset-0"><StaticAtrium note={why} /></div>}
      {mode === "live" && (
        <div aria-hidden className="pointer-events-none absolute inset-0">
          {labels.filter((l) => l.visible).map((l) => (
            <span key={l.text} className={`absolute -translate-x-1/2 -translate-y-full whitespace-nowrap rounded-xs border px-gutter-sm py-[2px] font-mono text-mono-sm transition-opacity duration-200 ${TONE_CLASS[l.tone ?? "stone"]}`}
              style={{ left: l.x, top: l.y }}>{l.text}</span>
          ))}
        </div>
      )}
      <div className="absolute bottom-gutter-md right-gutter-md flex items-center gap-gutter-sm">
        {mode === "loading" && <span role="status" className="font-mono text-mono-sm text-light-on-surface-variant">Loading the atrium…</span>}
        {mode === "live" && (
          <button type="button" onClick={() => setLight((v) => !v)} aria-pressed={light}
            className="rounded-sm border border-light-outline-variant bg-light-surface-container-lowest/90 px-gutter-sm py-[2px] font-mono text-mono-sm text-light-on-surface-variant hover:text-light-on-surface">
            {light ? "Lightweight rendering: on" : "Lightweight rendering: off"}
          </button>
        )}
      </div>
    </div>
  );
}
