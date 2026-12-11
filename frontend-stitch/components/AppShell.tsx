"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useState, type ReactNode } from "react";
import { Icon } from "./Icon";
import { ModelStatusLine } from "./ModelStatusLine";

const NAV = [
  { href: "/app", label: "Overview", icon: "dashboard", exact: true },
  { href: "/app/new", label: "New investigation", icon: "add" },
  { href: "/app/archive", label: "Case archive", icon: "archive" },
  { href: "/app/demo", label: "Demonstration cases", icon: "school" },
  { href: "/app/research", label: "Research & model", icon: "biotech" },
  { href: "/app/status", label: "System status", icon: "dns" },
];

function NavLinks({ onNavigate }: { onNavigate?: () => void }) {
  const path = usePathname();
  return (
    <nav aria-label="Application" className="flex flex-col gap-gutter-xs">
      {NAV.map((n) => {
        const active = n.exact ? path === n.href : path === n.href || path.startsWith(n.href + "/") || (n.href === "/app/archive" && path.startsWith("/app/cases"));
        return (
          <Link key={n.href} href={n.href} onClick={onNavigate} aria-current={active ? "page" : undefined}
            className={`flex items-center gap-gutter-sm rounded-sm border px-gutter-md py-gutter-sm font-label text-label-lg transition-colors duration-[120ms] ${
              active ? "border-light-outline-variant bg-light-surface-container-lowest font-medium text-light-on-surface"
                : "border-transparent text-light-on-surface-variant hover:bg-light-surface-container hover:text-light-on-surface"}`}>
            <Icon name={n.icon} />
            {n.label}
          </Link>
        );
      })}
    </nav>
  );
}

export function AppShell({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="min-h-screen bg-light-surface text-light-on-surface">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:left-2 focus:top-2 focus:z-50 focus:bg-light-surface-container-lowest focus:p-2">Skip to content</a>
      <header className="no-print sticky top-0 z-30 flex h-14 items-center justify-between gap-gutter-lg border-b border-light-outline-variant bg-light-surface-container-lowest px-gutter-xl">
        <div className="flex items-center gap-gutter-md">
          <button type="button" className="rounded-sm p-1 lg:hidden" aria-label={open ? "Close navigation" : "Open navigation"} aria-expanded={open} onClick={() => setOpen((o) => !o)}>
            <Icon name={open ? "close" : "menu"} />
          </button>
          <Link href="/" className="flex items-center gap-gutter-sm text-light-primary">
            <Icon name="architecture" className="h-5 w-5" />
            <span className="font-title text-title-md tracking-wide">RECRUITSHIELD</span>
          </Link>
          <span aria-hidden className="hidden h-5 w-px bg-light-outline-variant md:block" />
          <span className="hidden font-mono text-mono-sm uppercase text-light-on-surface-variant md:block">Investigation workspace</span>
        </div>
        <Link href="/app/new" className="inline-flex items-center gap-gutter-sm rounded-sm bg-light-primary px-gutter-md py-gutter-xs font-label text-label-lg text-light-on-primary hover:bg-light-primary-container">
          <Icon name="add" /> <span className="hidden sm:inline">New investigation</span>
        </Link>
      </header>
      <div className="flex">
        <aside className={`no-print ${open ? "fixed inset-x-0 top-14 bottom-0 z-20 flex" : "hidden"} w-full shrink-0 flex-col justify-between gap-gutter-xl border-r border-light-outline-variant bg-light-surface-container-low p-gutter-lg lg:sticky lg:top-14 lg:flex lg:h-[calc(100vh-56px)] lg:w-60`}>
          <div className="flex flex-col gap-gutter-md">
            <span className="px-gutter-md font-label text-label-sm uppercase text-light-on-surface-variant">Platform</span>
            <NavLinks onNavigate={() => setOpen(false)} />
          </div>
          <div className="flex flex-col gap-gutter-xs px-gutter-md">
            <ModelStatusLine compact />
            <span className="font-body text-body-sm text-light-on-surface-variant">Risk assessment support, not an accusation or guarantee.</span>
          </div>
        </aside>
        <main id="main" className="min-w-0 flex-1 p-gutter-xl lg:p-section">
          <div className="mx-auto max-w-[1360px]">{children}</div>
        </main>
      </div>
    </div>
  );
}
