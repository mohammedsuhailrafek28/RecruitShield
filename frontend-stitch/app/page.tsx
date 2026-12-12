"use client";

import dynamic from "next/dynamic";
import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { Icon } from "@/components/Icon";
import { StaticAtrium } from "@/components/landing/Labyrinth";
import R from "@/lib/generated/research.json";
import { activeChapter, narrativeProgress } from "@/lib/landing/progress";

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

  // ONE progress value drives the text column, the chapter index, the 3D scene and the annotations (lib/landing/progress.ts)
  useEffect(() => {
    let ticking = false;
    const compute = () => {
      ticking = false;
      const els = refs.current.filter(Boolean) as HTMLElement[];
      const spans = els.map((el) => { const r = el.getBoundingClientRect(); return { top: r.top, bottom: r.bottom }; });
      const vh = window.innerHeight;
      setProgress(Math.min(CHAPTERS.length - 1, narrativeProgress(spans, vh * 0.5, vh * 0.12)));
    };
    const onScroll = () => { if (!ticking) { ticking = true; requestAnimationFrame(compute); } };
    compute();
    window.addEventListener("scroll", onScroll, { passive: true });
    window.addEventListener("resize", onScroll);
    return () => { window.removeEventListener("scroll", onScroll); window.removeEventListener("resize", onScroll); };
  }, []);

  const fz = R.phase4b_frozen_subset?.value;
  const hyb = fz?.systems?.hybrid_trained, rul = fz?.systems?.rules_only, trn = fz?.systems?.trained_gemma;
  const pv = (fz?.paired as Record<string, { p_value_exact?: number }> | undefined)?.hybrid_trained_vs_rules_only?.p_value_exact ?? null;
  const rb = R.rules_benchmark?.value;
  const active = activeChapter(progress);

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
              className={`relative flex flex-col justify-center gap-gutter-lg px-gutter-xl py-section transition-opacity duration-300 lg:px-section ${i === 0 ? "lg:min-h-[calc(100vh-56px)]" : i === CHAPTERS.length - 1 ? "lg:min-h-[calc(100vh-8px)]" : "lg:min-h-[54vh]"}`}>
              {/* continuity: a fine index line joins the chapters; the active chapter's segment is marked */}
              <span aria-hidden className={`absolute left-gutter-xl top-0 hidden h-full w-px lg:left-[18px] lg:block ${active === i ? "bg-light-primary" : "bg-light-outline-variant"}`} />
              <span className="font-mono text-mono-sm uppercase text-light-on-surface-variant">{c.n} / 06 · {c.k}{i === 0 && " · The architecture of uncertainty"}</span>
              {i === 0 ? <h1 className="font-display text-display-xl-mobile text-light-on-surface md:text-display-xl">{c.h}</h1>
                : <h2 className={`font-display text-display-md-mobile transition-colors duration-300 md:text-display-md ${desktop && active !== i ? "text-[#77736B]" : "text-light-on-surface"}`}>{c.h}</h2>}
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
              <Labyrinth progress={progress} chapterLabel={`Chapter ${CHAPTERS[active].n}: ${CHAPTERS[active].k}`} />
              <ol aria-hidden className="pointer-events-none absolute left-gutter-lg top-gutter-lg flex flex-col gap-[3px] bg-[#FAF8F3]/80 px-gutter-sm py-gutter-xs font-mono text-[11px] uppercase tracking-[0.08em] backdrop-blur-[2px]">
                {CHAPTERS.map((c, i) => <li key={c.n} className={i === active ? "text-light-primary" : "text-[#8E8A82]"}>{c.n}{i === active ? ` · ${c.k}` : ""}</li>)}
              </ol>
            </div>
          </div>
        )}
      </section>

      <section aria-labelledby="workspace-h" className="border-y border-light-outline-variant bg-light-surface-container-low px-gutter-xl py-20 lg:px-section">
        <div className="mx-auto flex max-w-[1240px] flex-col gap-section">
          <div className="grid grid-cols-1 items-end gap-gutter-xl lg:grid-cols-[5fr_7fr]">
            <div className="flex flex-col gap-gutter-sm">
              <span className="font-mono text-mono-sm uppercase text-light-on-surface-variant">From the atrium to the workspace</span>
              <h2 id="workspace-h" className="font-display text-display-md">Complexity, made understandable.</h2>
            </div>
            <p className="font-body text-body-md text-light-on-surface-variant">The four ascents above become four verification pillars. The contradiction becomes an isolated finding. The unresolved flight stays explicitly unresolved. This is the actual investigation workspace.</p>
          </div>
          <div className="grid grid-cols-1 items-start gap-gutter-xl lg:grid-cols-[8fr_4fr]">
          <figure className="flex flex-col gap-gutter-sm">
            <div className="overflow-hidden rounded-sm border border-light-outline-variant bg-light-surface-container-lowest shadow-[0_24px_60px_-28px_rgba(40,32,20,0.35)]">
              <div aria-hidden className="flex items-center gap-[6px] border-b border-light-outline-variant bg-[#F6F3EC] px-gutter-md py-[7px]">
                <span className="h-[7px] w-[7px] rounded-full bg-[#D8D1C4]" /><span className="h-[7px] w-[7px] rounded-full bg-[#D8D1C4]" /><span className="h-[7px] w-[7px] rounded-full bg-[#D8D1C4]" />
                <span className="ml-gutter-sm font-mono text-[10.5px] text-[#66625B]">127.0.0.1:3100/app/cases/fbe7b619873a4ded</span>
              </div>
              {/* eslint-disable-next-line @next/next/no-img-element -- a static, pre-sized screenshot; next/image adds nothing here */}
              <img src="/showcase/workspace-demo-case-01.jpg" width={1440} height={1050} loading="lazy" decoding="async" className="block h-auto w-full"
                alt="Screenshot of the RecruitShield investigation workspace for demonstration case 01: final assessment 'Review required'; company and vacancy weakly supported, recruiter identity contradicted, recruiter authorization insufficient evidence; a look-alike domain contradiction." />
            </div>
            <figcaption className="flex flex-wrap items-center gap-gutter-sm font-body text-body-sm text-light-on-surface-variant">
              <span className="rounded-xs border border-risk-review/40 bg-risk-review-container px-gutter-sm py-[1px] font-mono text-[10.5px] uppercase tracking-[0.06em] text-on-risk-review-container">Demonstration case · fictional</span>
              Actual screenshot, unedited: demonstration case 01 (the company, people and domains are invented), rules-only run in the test environment, 11 Dec 2026 23:41 UTC. Nothing in it is mock data.
            </figcaption>
          </figure>
          <div className="grid grid-cols-1 gap-gutter-lg md:grid-cols-2 lg:grid-cols-1">
            {[["/showcase/relationships-demo-case-01.jpg", 1200, 730, "Relationship explorer", "Every pillar traces back to independent origins; copies collapse into one node before anything is counted.", "Screenshot of the relationship explorer for demonstration case 01: four evidence items, four independent origins, four verification pillars."],
              ["/showcase/decision-demo-case-01.jpg", 1200, 900, "Decision comparison", "Rules, the EMSCAD statistical baseline, the trained model and the final decision side by side, with what the safeguard accepted or rejected.", "Screenshot of the decision comparison for demonstration case 01 in rules-only mode: rules review required; EMSCAD baseline shown for research comparison only; trained model unavailable on that machine; final decision review required."]].map(([src, w, h, t, d, alt]) => (
              <figure key={t as string} className="flex flex-col gap-gutter-sm">
                <div className="overflow-hidden rounded-sm border border-light-outline-variant bg-light-surface-container-lowest">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={src as string} width={w as number} height={h as number} loading="lazy" decoding="async" alt={alt as string} className="block h-auto w-full" />
                </div>
                <figcaption className="flex flex-col gap-[2px]"><span className="font-title text-title-md text-light-on-surface">{t as string}</span><span className="font-body text-body-sm text-light-on-surface-variant">{d as string} Same demonstration case, actual screenshot.</span></figcaption>
              </figure>
            ))}
          </div>
          </div>
          <div className="flex flex-wrap gap-gutter-sm">
            <Link href="/app/demo" className="inline-flex items-center gap-gutter-sm rounded-sm border border-light-outline-variant bg-light-surface-container-lowest px-gutter-lg py-gutter-sm font-label text-label-lg hover:border-light-primary">Run a demonstration case yourself <Icon name="arrow_forward" className="h-4 w-4" /></Link>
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
          <div className="flex flex-col gap-gutter-sm">
          <dl className="grid grid-cols-1 gap-px overflow-hidden rounded-sm border border-light-outline-variant bg-light-outline-variant sm:grid-cols-2">
            {([
              ["Unseen synthetic fraud mechanisms", hyb?.unseen ? `${hyb.unseen.n}/${hyb.unseen.of}` : "not evaluated", "detected by the evidence-grounded hybrid",
                [trn?.unseen ? `trained model alone ${trn.unseen.n}/${trn.unseen.of}` : "", rul?.unseen ? `rules only ${rul.unseen.n}/${rul.unseen.of}` : ""].filter(Boolean).join(" · ")],
              ["Legitimate offers wrongly escalated", hyb?.hard_negative_fp ? `${hyb.hard_negative_fp.n}/${hyb.hard_negative_fp.of}` : "not evaluated", "by the evidence-grounded hybrid",
                [trn?.hard_negative_fp ? `trained model alone ${trn.hard_negative_fp.n}/${trn.hard_negative_fp.of}` : "", rul?.hard_negative_fp ? `rules only ${rul.hard_negative_fp.n}/${rul.hard_negative_fp.of}` : ""].filter(Boolean).join(" · ")],
              ["Model-driven verdict changes", hyb?.changes ? `${hyb.changes.better} correct` : "not evaluated", hyb?.changes ? `${hyb.changes.worse} wrong, in the evidence-grounded hybrid` : "",
                pv != null ? `paired with rules only: exact McNemar p = ${pv}` : ""],
              ["Copied sources counted once", rb?.source_duplication_invariance ? `${rb.source_duplication_invariance.n}/${rb.source_duplication_invariance.of}` : "not evaluated", "source-duplication cases", "rules engine, all 132 frozen cases"],
            ] as [string, string, string, string][]).map(([k, v, q, sub]) => (
              <div key={k} className="flex flex-col gap-gutter-xs bg-light-surface-container-lowest p-gutter-xl">
                <dt className="font-label text-label-sm uppercase text-light-on-surface-variant">{k}</dt>
                <dd className="flex flex-wrap items-baseline gap-x-gutter-sm"><span className="font-display text-headline-lg">{v}</span><span className="font-body text-body-sm text-light-on-surface">{q}</span></dd>
                {sub && <dd className="font-mono text-mono-sm text-light-on-surface-variant">{sub}</dd>}
              </div>
            ))}
          </dl>
          <p className="font-body text-[12.5px] text-light-on-surface-variant">{fz ? `Selected ${fz.cases}-case subset of the ${fz.of}-case frozen benchmark (unseen mechanisms, hard negatives, missing evidence)` : "Frozen benchmark subset"}: synthetic, developer-authored cases, not real-world accuracy. The hybrid accepts a model escalation only when the model quotes the mechanism verbatim.</p>
          </div>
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
