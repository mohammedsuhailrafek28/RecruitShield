/** Local inline icons (replaces the Material Symbols CDN font used by the Stitch prototypes; works offline). */
const PATHS: Record<string, string> = {
  architecture: "M6.5 20 12 4l5.5 16M8.6 14h6.8M4 20h16",
  dashboard: "M4 4h7v9H4zM13 4h7v5h-7zM13 11h7v9h-7zM4 15h7v5H4z",
  add: "M12 5v14M5 12h14",
  folder: "M3 7h6l2 2h10v10H3z",
  fact_check: "M4 5h16v14H4zM7 9h5M7 13h4M14 13l2 2 3-4",
  biotech: "M9 3h6M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3",
  dns: "M4 4h16v6H4zM4 14h16v6H4zM8 7h.01M8 17h.01",
  hub: "M12 12m-2 0a2 2 0 1 0 4 0a2 2 0 1 0-4 0M5 5l5 5M19 5l-5 5M5 19l5-5M19 19l-5-5",
  compare: "M8 3v18M16 3v18M3 8h5M16 16h5",
  description: "M6 3h9l4 4v14H6zM9 12h7M9 16h7M9 8h3",
  archive: "M3 4h18v4H3zM5 8v12h14V8M10 12h4",
  arrow_forward: "M5 12h14M13 6l6 6-6 6",
  south: "M12 5v14M6 13l6 6 6-6",
  check: "M5 12l4 4 10-10",
  circle: "M12 12m-7 0a7 7 0 1 0 14 0a7 7 0 1 0-14 0",
  pending: "M12 12m-8 0a8 8 0 1 0 16 0a8 8 0 1 0-16 0M12 7v5l3 2",
  error: "M12 12m-8 0a8 8 0 1 0 16 0a8 8 0 1 0-16 0M12 8v5M12 16h.01",
  info: "M12 12m-8 0a8 8 0 1 0 16 0a8 8 0 1 0-16 0M12 11v5M12 8h.01",
  print: "M7 9V3h10v6M6 17H4v-6h16v6h-2M7 14h10v7H7z",
  search: "M11 11m-6 0a6 6 0 1 0 12 0a6 6 0 1 0-12 0M20 20l-4.3-4.3",
  open: "M14 4h6v6M20 4l-9 9M18 14v6H4V6h6",
  shield: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z",
  menu: "M4 7h16M4 12h16M4 17h16",
  close: "M6 6l12 12M18 6L6 18",
  school: "M2 9l10-5 10 5-10 5zM6 11v5c3 2 9 2 12 0v-5",
  upload: "M12 16V4M7 9l5-5 5 5M4 20h16",
  tune: "M4 7h9M17 7h3M15 5v4M4 17h3M11 17h9M9 15v4M4 12h16",
};

export function Icon({ name, className = "h-[18px] w-[18px]", label }: { name: keyof typeof PATHS | string; className?: string; label?: string }) {
  return (
    <svg viewBox="0 0 24 24" className={className} fill="none" stroke="currentColor" strokeWidth={1.6} strokeLinecap="round" strokeLinejoin="round"
      aria-hidden={label ? undefined : true} role={label ? "img" : undefined} aria-label={label}>
      <path d={PATHS[name] ?? PATHS.circle} />
    </svg>
  );
}
