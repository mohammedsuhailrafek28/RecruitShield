"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Icon } from "@/components/Icon";
import { StaticAtrium } from "@/components/landing/Labyrinth";
import R from "@/lib/generated/research.json";

// The 3D module (and three.js) loads only on the landing page, only on the client.
const Labyrinth = dynamic(() => import("@/components/landing/Labyrinth").then((m) => m.Labyrinth), { ssr: false, loading: () => <StaticAtrium /> });

const CHAPTERS = [
  { n: "01", k: "The promise", h: "Not every path leads to opportunity.", p: "Every recruitment offer is a network of identities, claims and evidence. Investigate the path before you follow it." },
  { n: "02", k: "Independent verification", h: "Legitimacy is not transferable.", p: "A real company does not guarantee a real vacancy, and a real vacancy does not prove the recruiter may fill it. Company, vacancy, recruiter identity and authorization are four separate ascents, and support on one never carries to another." },
  { n: "03", k: "Source convergence", h: "More sources do not always mean more proof.", p: "Three job boards can echo one unverified advert. Routes that look independent converge on a single upstream source, and RecruitShield counts that source once." },
  { n: "04", k: "Contradiction", h: "The contradiction changes everything.", p: "When an official source contradicts the recruiter, the bridge no longer reaches. A contradiction is evidence against; a gap is only uncertainty, and the two are shown differently." },
  { n: "05", k: "Intelligence", h: "Follow the evidence. Question the assumptions.", p: "Deterministic rules decide. An Adaption-trained model can raise risk only by quoting the submitted text that describes a concrete mechanism, and it can never verify anyone." },
  { n: "06", k: "Resolution", h: "Find the path that holds up.", p: "Verified routes align; unresolved ones stay visibly suspended. The result is a risk assessment with its evidence, never a pretence that all uncertainty has gone." },
];

export default function Landing() {
  const refs = useRef<(HTMLElement | null)[]>([]);
  const [progress, setProgress] = useState(0);
  const [desktop, setDesktop] = useState(false);

  useEffect(() => {
    const mq = window.matchMedia("(min-width: 1024px)");
    const upd = () => setDesktop(mq.matches);
    upd();
    mq.addEventListener("change", upd);
    return () => mq.removeEventListener("change", upd);
  }, []);

  useEffect(() => {
    let ticking = false;
    const compute = () => {
      ticking = false;
      const mid = window.innerHeight * 0.5;
      const els = refs.current.filter(Boolean) as HTMLElement[];
      let p = 0;
      els.forEach((el, i) => {
        const r = el.getBoundingClientRect();
        if (r.top <= mid) p = i + Math.min(1, Math.max(0, (mid - r.top) / Math.max(1, r.height))) * (i < els.length - 1 ? 1 : 0);
      });
      setProgress(Math.min(CHAPTERS.length - 1, p));
    };
    const onScroll = () => { if (!ticking) { ticking = true; requestAnimationFrame(compute); } };
    compute();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => { window.removeEventListener("scroll", onScroll); window.removeEventListener("resize", onScroll); };
  }, []);

  const fz = R.phase4b_frozen_subset?.value;
  const hyb = fz?.systems?.hybrid_trained, rul = fz?.systems?.rules_only;
  const rb = R.rules_benchmark?.value;
  const active = Math.round(progress);

  return (
    <div className="bg-light-surface text-light-on-surface">
      <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-light-outline-variant bg-light-surface-container-lowest/95 px-gutter-xl backdrop-blur-0">
        <Link href="/" className="flex items-center gap-gutter-sm text-light-primary"><Icon name="architecture" className="h-5 w-5" /><span className="font-title text-title-md tracking-wide">RECRUITSHIELD</span></Link>
        <nav aria-label="Primary" className="flex items-center gap-gutter-lg">
          <a href="#methodology" className="hidden font-label text-label-lg text-light-on-surface-variant hover:text-light-on-surface sm:inline">Methodology</a>
          <Link href="/app" className="hidden font-label text-label-lg text-light-on-surface-variant hover:text-light-on-surface sm:inline">Workspace</Link>
          <Link href="/app/new" className="inline-flex items-center gap-gutter-xs rounded-sm bg-light-primary px-gutter-md py-gutter-xs font-label text-label-lg text-light-on-primary hover:bg-light-primary-container">Investigate an offer <Icon name="arrow_forward" className="h-4 w-4" /></Link>
        </nav>
      </header>

      {/* Architectural narrative: one persistent scene in a sticky viewport, six concise chapters (~4.5 viewport heights). */}
      <section aria-label="The architecture of uncertainty" className="relative grid grid-cols-1 border-b border-light-outline-variant lg:grid-cols-[minmax(380px,5fr)_7fr]">
        <div className="relative z-10">
          {CHAPTERS.map((c, i) => (
            <article key={c.n} ref={(el) => { refs.current[i] = el; }} aria-current={active === i ? "step" : undefined}
              className={`flex flex-col justify-center gap-gutter-lg border-b border-light-outline-variant px-gutter-xl py-section lg:min-h-[76vh] lg:px-section ${i === 0 ? "lg:min-h-[calc(100vh-56px)]" : ""}`}>
              <span className="font-mono text-mono-sm uppercase text-light-on-surface-variant">{c.n} / 06 · {c.k}{i === 0 && " · The architecture of uncertainty"}</span>
              {i === 0 ? <h1 className="font-display text-display-xl-mobile text-light-on-surface md:text-display-xl">{c.h}</h1>
                : <h2 className="font-display text-display-md-mobile text-light-on-surface md:text-display-md">{c.h}</h2>}
              <p className="max-w-lg font-body text-body-md text-light-on-surface-variant">{c.p}</p>
              {i === 0 && (
                <div className="flex flex-wrap gap-gutter-sm">
                  <Link href="/app/new" className="inline-flex items-center gap-gutter-sm rounded-sm bg-light-primary px-gutter-lg py-gutter-sm font-label text-label-lg text-light-on-primary hover:bg-light-primary-container">Investigate an offer <Icon name="arrow_forward" className="h-4 w-4" /></Link>
                  <a href="#methodology" className="inline-flex items-center gap-gutter-sm rounded-sm border border-light-outline-variant px-gutter-lg py-gutter-sm font-label text-label-lg hover:bg-light-surface-container-low">Explore the methodology</a>
                </div>
              )}
              {i === 0 && !desktop && <div className="mt-gutter-md h-[320px] overflow-hidden rounded-sm border border-light-outline-variant"><StaticAtrium /></div>}
            </article>
          ))}
        </div>
        {desktop && (
          <div className="relative">
            <div className="sticky top-14 h-[calc(100vh-56px)]">
              <Labyrinth progress={progress} />
              <ol aria-hidden className="pointer-events-none absolute left-gutter-lg top-gutter-lg flex flex-col gap-gutter-xs font-mono text-mono-sm">
                {CHAPTERS.map((c, i) => <li key={c.n} className={i === active ? "text-light-primary" : "text-light-outline"}>{c.n} {i === active ? `· ${c.k}` : ""}</li>)}
              </ol>
            </div>
          </div>
        )}
      </section>

      <section aria-labelledby="workspace-h" className="border-b border-light-outline-variant bg-light-surface-container-low px-gutter-xl py-20 lg:px-section">
        <div className="mx-auto flex max-w-[1200px] flex-col gap-section">
          <div className="flex max-w-2xl flex-col gap-gutter-sm">
            <span className="font-mono text-mono-sm uppercase text-light-on-surface-variant">The investigation workspace</span>
            <h2 id="workspace-h" className="font-display text-display-md">Complexity, made understandable.</h2>
            <p className="font-body text-body-md text-light-on-surface-variant">The spatial logic above becomes a calm, evidence-first dossier: every claim linked to its source, every contradiction isolated, unresolved questions left explicit.</p>
          </div>
          <div className="grid grid-cols-1 gap-gutter-lg md:grid-cols-2 lg:grid-cols-4">
            {[["Four-pillar workspace", "Company, vacancy, recruiter identity and authorization assessed side by side.", "/app/new"],
              ["Evidence intelligence", "Verbatim evidence with provenance; reports by you are never treated as independent checks.", "/app/demo"],
              ["Relationship explorer", "Copies collapse into one origin before anything is counted.", "/app/demo"],
              ["Decision comparison", "Rules, statistical baseline, trained model and final decision, with what the safeguard rejected.", "/app/research"]].map(([t, d, h], i) => (
              <Link key={t} href={h} className="flex flex-col gap-gutter-sm rounded-sm border border-light-outline-variant bg-light-surface-container-lowest p-gutter-xl hover:border-light-primary">
                <span className="font-mono text-mono-sm text-light-on-surface-variant">0{i + 1}</span>
                <span className="font-title text-title-md">{t}</span>
                <span className="font-body text-body-sm text-light-on-surface-variant">{d}</span>
              </Link>
            ))}
          </div>
        </div>
      </section>

      <section id="methodology" aria-labelledby="method-h" className="border-b border-light-outline-variant px-gutter-xl py-20 lg:px-section">
        <div className="mx-auto grid max-w-[1200px] grid-cols-1 gap-section lg:grid-cols-[5fr_7fr]">
          <div className="flex flex-col gap-gutter-sm">
            <span className="font-mono text-mono-sm uppercase text-light-on-surface-variant">Methodology and safeguards</span>
            <h2 id="method-h" className="font-display text-display-md">Measured, not asserted.</h2>
            <p className="font-body text-body-md text-light-on-surface-variant">Figures come from a frozen, synthetic benchmark of fictional cases, written by the developer before any model was evaluated. They show design properties, not real-world accuracy.</p>
            <Link href="/app/research" className="font-label text-label-lg text-light-primary hover:underline">All measurements and their sources →</Link>
          </div>
          <dl className="grid grid-cols-1 gap-px overflow-hidden rounded-sm border border-light-outline-variant bg-light-outline-variant sm:grid-cols-2">
            {[
              ["Unseen fraud mechanisms flagged", hyb?.unseen ? `${hyb.unseen.n}/${hyb.unseen.of} with the trained model` : "not evaluated", rul?.unseen ? `rules alone: ${rul.unseen.n}/${rul.unseen.of}` : ""],
              ["Legitimate hard negatives escalated", hyb?.hard_negative_fp ? `${hyb.hard_negative_fp.n}/${hyb.hard_negative_fp.of}` : "not evaluated", "deployed hybrid system"],
              ["Model-driven verdict changes", hyb?.changes ? `${hyb.changes.better} correct, ${hyb.changes.worse} wrong` : "not evaluated", fz ? `frozen subset, ${fz.cases}/${fz.of} cases` : ""],
              ["Copied sources counted once", rb?.source_duplication_invariance ? `${rb.source_duplication_invariance.n}/${rb.source_duplication_invariance.of}` : "not evaluated", "rules, complete benchmark"],
            ].map(([k, v, s]) => (
              <div key={k} className="flex flex-col gap-gutter-xs bg-light-surface-container-lowest p-gutter-xl">
                <dt className="font-label text-label-sm uppercase text-light-on-surface-variant">{k}</dt>
                <dd className="font-display text-headline-lg">{v}</dd>
                <dd className="font-mono text-mono-sm text-light-on-surface-variant">{s}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>

      <section className="px-gutter-xl py-20 text-center lg:px-section">
        <h2 className="font-display text-display-md">Investigate before you follow.</h2>
        <div className="mt-gutter-xl flex flex-wrap justify-center gap-gutter-sm">
          <Link href="/app/new" className="inline-flex items-center gap-gutter-sm rounded-sm bg-light-primary px-gutter-lg py-gutter-sm font-label text-label-lg text-light-on-primary hover:bg-light-primary-container">Start an investigation <Icon name="arrow_forward" className="h-4 w-4" /></Link>
          <Link href="/app/demo" className="inline-flex items-center gap-gutter-sm rounded-sm border border-light-outline-variant px-gutter-lg py-gutter-sm font-label text-label-lg hover:bg-light-surface-container-low">Try a demonstration case</Link>
        </div>
        <p className="mx-auto mt-section max-w-2xl font-body text-body-sm text-light-on-surface-variant">RecruitShield provides risk assessments with their supporting evidence. It does not accuse real companies or people, and it never marks anyone as verified on a model&apos;s say-so. Demonstration cases are fictional.</p>
      </section>
    </div>
  );
}
