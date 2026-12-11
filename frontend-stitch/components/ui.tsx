import type { ReactNode } from "react";
import { RISK_META, TONE_META, type RiskCategory } from "@/lib/derive";
import { Icon } from "./Icon";

/** Risk pill: colour AND text (never colour-only). */
export function RiskBadge({ category, size = "sm" }: { category: RiskCategory | "pending" | "failed"; size?: "sm" | "lg" }) {
  const m = RISK_META[category];
  return (
    <span className={`inline-flex items-center gap-gutter-xs rounded-sm ${m.container} ${m.ink} ${size === "lg" ? "px-gutter-md py-gutter-sm" : "px-gutter-sm py-[2px]"}`}>
      <span aria-hidden className={`h-2 w-2 rounded-full ${m.dot}`} />
      <span className={`font-label ${size === "lg" ? "text-title-md" : "text-label-sm uppercase"}`}>{m.label}</span>
    </span>
  );
}

export function ToneBadge({ tone, text }: { tone: keyof typeof TONE_META; text?: string }) {
  const m = TONE_META[tone];
  return (
    <span className={`inline-flex items-center gap-gutter-xs rounded-sm px-gutter-sm py-[2px] ${m.container} ${m.ink}`}>
      <span aria-hidden className={`h-1.5 w-1.5 rounded-full ${m.dot}`} />
      <span className="font-label text-label-sm uppercase">{text ?? m.label}</span>
    </span>
  );
}

export function Tag({ children, tone = "neutral" }: { children: ReactNode; tone?: "neutral" | "demo" | "recorded" | "live" }) {
  const cls = {
    neutral: "border-light-outline-variant text-light-on-surface-variant",
    demo: "border-light-primary/40 text-light-primary",
    recorded: "border-risk-review/50 text-on-risk-review-container",
    live: "border-light-secondary/50 text-light-secondary",
  }[tone];
  return <span className={`inline-flex items-center rounded-xs border px-gutter-sm py-[1px] font-mono text-mono-sm uppercase ${cls}`}>{children}</span>;
}

export function Panel({ title, meta, children, className = "", id }: { title?: ReactNode; meta?: ReactNode; children: ReactNode; className?: string; id?: string }) {
  return (
    <section id={id} className={`print-break-avoid min-w-0 rounded-sm border border-light-outline-variant bg-light-surface-container-lowest [overflow-wrap:anywhere] ${className}`}>
      {(title || meta) && (
        <header className="flex flex-wrap items-baseline justify-between gap-gutter-sm border-b border-light-outline-variant px-gutter-xl py-gutter-md">
          {title && <h2 className="font-headline text-headline-md text-light-on-surface">{title}</h2>}
          {meta && <span className="font-mono text-mono-sm text-light-on-surface-variant">{meta}</span>}
        </header>
      )}
      <div className="p-gutter-xl">{children}</div>
    </section>
  );
}

export function PageHeader({ eyebrow, title, lede, aside }: { eyebrow?: ReactNode; title: ReactNode; lede?: ReactNode; aside?: ReactNode }) {
  return (
    <header className="mb-section flex flex-col gap-gutter-lg border-b border-light-outline-variant pb-gutter-xl lg:flex-row lg:items-end lg:justify-between">
      <div className="flex max-w-3xl flex-col gap-gutter-sm">
        {eyebrow && <span className="font-mono text-mono-sm uppercase text-light-on-surface-variant">{eyebrow}</span>}
        <h1 className="font-display text-display-md-mobile text-light-on-surface md:text-display-md">{title}</h1>
        {lede && <p className="font-body text-body-md text-light-on-surface-variant">{lede}</p>}
      </div>
      {aside}
    </header>
  );
}

export function Loading({ label }: { label: string }) {
  return (
    <div role="status" aria-live="polite" className="flex items-center gap-gutter-md rounded-sm border border-light-outline-variant bg-light-surface-container-lowest p-gutter-xl">
      <span aria-hidden className="h-2 w-2 animate-pulse rounded-full bg-light-secondary" />
      <span className="font-body text-body-md text-light-on-surface-variant">{label}</span>
    </div>
  );
}

export function Notice({ kind = "info", title, children, action }: { kind?: "info" | "error" | "warning"; title: ReactNode; children?: ReactNode; action?: ReactNode }) {
  const cls = { info: "bg-light-surface-container-low border-light-outline-variant", error: "bg-risk-high-container border-risk-high/30 text-on-risk-high-container", warning: "bg-risk-review-container border-risk-review/30 text-on-risk-review-container" }[kind];
  return (
    <div role={kind === "error" ? "alert" : "status"} className={`flex flex-col gap-gutter-sm rounded-sm border p-gutter-lg ${cls}`}>
      <div className="flex items-center gap-gutter-sm">
        <Icon name={kind === "error" ? "error" : "info"} />
        <span className="font-title text-title-md">{title}</span>
      </div>
      {children && <div className="font-body text-body-sm">{children}</div>}
      {action}
    </div>
  );
}

export function Empty({ title, children, action }: { title: ReactNode; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-start gap-gutter-sm rounded-sm border border-dashed border-light-outline-variant bg-light-surface-container-low p-gutter-xl">
      <span className="font-headline text-headline-md">{title}</span>
      {children && <p className="max-w-xl font-body text-body-sm text-light-on-surface-variant">{children}</p>}
      {action}
    </div>
  );
}

export function KV({ k, v }: { k: ReactNode; v: ReactNode }) {
  return (
    <div className="flex flex-col gap-[2px]">
      <dt className="font-label text-label-sm uppercase text-light-on-surface-variant">{k}</dt>
      <dd className="font-body text-body-md text-light-on-surface">{v}</dd>
    </div>
  );
}

export const btn = {
  primary: "inline-flex items-center justify-center gap-gutter-sm rounded-sm bg-light-primary px-gutter-lg py-gutter-sm font-label text-label-lg text-light-on-primary transition-colors duration-[120ms] hover:bg-light-primary-container disabled:cursor-not-allowed disabled:opacity-50",
  secondary: "inline-flex items-center justify-center gap-gutter-sm rounded-sm border border-light-outline-variant bg-light-surface-container-lowest px-gutter-lg py-gutter-sm font-label text-label-lg text-light-on-surface transition-colors duration-[120ms] hover:bg-light-surface-container-low disabled:opacity-50",
  ghost: "inline-flex items-center gap-gutter-xs font-label text-label-lg text-light-primary hover:underline",
};
