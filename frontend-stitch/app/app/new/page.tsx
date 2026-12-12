"use client";

import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useRef, useState } from "react";
import { Icon } from "@/components/Icon";
import { Notice, PageHeader, Tag, btn } from "@/components/ui";
import { ApiError, api } from "@/lib/api";
import demoCases from "@/lib/generated/demo-cases.json";
import { DIMENSIONS } from "@/lib/derive";
import { EMPTY_DRAFT, LIMITS, SOURCE_TYPES, fromRequest, toRequest, validate, type EvidenceDraft, type FormDraft } from "@/lib/request";
import { DIMENSION_LABEL, type InvestigationRequest } from "@/lib/types";

const field = "w-full rounded-sm border border-light-outline-variant bg-light-surface-container-lowest px-gutter-md py-gutter-sm font-body text-body-md text-light-on-surface placeholder:text-light-outline focus:border-light-secondary";
const label = "font-label text-label-lg text-light-on-surface";
const hint = "font-body text-body-sm text-light-on-surface-variant";

function Text({ id, l, h, value, onChange, max = LIMITS.field, type = "text", placeholder }: { id: string; l: string; h?: string; value: string; onChange: (v: string) => void; max?: number; type?: string; placeholder?: string }) {
  return (
    <div className="flex flex-col gap-gutter-xs">
      <label htmlFor={id} className={label}>{l}</label>
      <input id={id} type={type} className={field} value={value} maxLength={max} placeholder={placeholder} onChange={(e) => onChange(e.target.value)} aria-describedby={h ? `${id}-h` : undefined} />
      {h && <span id={`${id}-h`} className={hint}>{h}</span>}
    </div>
  );
}

function Area({ id, l, h, value, onChange, rows = 6, max = LIMITS.text }: { id: string; l: string; h?: string; value: string; onChange: (v: string) => void; rows?: number; max?: number }) {
  return (
    <div className="flex flex-col gap-gutter-xs">
      <div className="flex items-baseline justify-between">
        <label htmlFor={id} className={label}>{l}</label>
        <span className={`font-mono text-mono-sm tabular ${value.length > max ? "text-risk-high" : "text-light-on-surface-variant"}`}>{value.length.toLocaleString()} / {max.toLocaleString()}</span>
      </div>
      <textarea id={id} rows={rows} className={field} value={value} onChange={(e) => onChange(e.target.value)} aria-describedby={h ? `${id}-h` : undefined} />
      {h && <span id={`${id}-h`} className={hint}>{h}</span>}
    </div>
  );
}

function Section({ n, title, lede, children }: { n: string; title: string; lede: string; children: React.ReactNode }) {
  return (
    <fieldset className="grid grid-cols-1 gap-gutter-xl border-t border-light-outline-variant py-gutter-xl lg:grid-cols-[260px_1fr]">
      <legend className="sr-only">{title}</legend>
      <div className="flex flex-col gap-gutter-xs">
        <span className="font-mono text-mono-sm text-light-on-surface-variant">{n}</span>
        <h2 className="font-headline text-headline-md">{title}</h2>
        <p className={hint}>{lede}</p>
      </div>
      <div className="flex flex-col gap-gutter-lg">{children}</div>
    </fieldset>
  );
}

function NewInvestigationForm() {
  const router = useRouter();
  const params = useSearchParams();
  const demoId = params.get("demo");
  const demo = demoCases.find((d) => d.id === demoId);
  const [d, setD] = useState<FormDraft>(() => (demo ? fromRequest(demo.request as Partial<InvestigationRequest>) : EMPTY_DRAFT));
  const [problems, setProblems] = useState<string[]>([]);
  const [apiError, setApiError] = useState<ApiError | null>(null);
  const [busy, setBusy] = useState(false);
  const inFlight = useRef(false); // hard guard against double submission (double click, Enter + click)
  const set = <K extends keyof FormDraft>(k: K) => (v: FormDraft[K]) => setD((x) => ({ ...x, [k]: v }));
  const setEv = (i: number, patch: Partial<EvidenceDraft>) => setD((x) => ({ ...x, evidence: x.evidence.map((e, j) => (j === i ? { ...e, ...patch } : e)) }));

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (inFlight.current) return;
    const p = validate(d);
    setProblems(p);
    setApiError(null);
    if (p.length) return;
    inFlight.current = true;
    setBusy(true);
    try {
      if (!demo) throw new ApiError("network", "Public demonstration: select a fictional case.");
      const id = await api.start(demo.request as unknown as InvestigationRequest);
      router.push(`/app/cases/${id}`);
    } catch (err) {
      setApiError(err instanceof ApiError ? err : new ApiError("network", String(err)));
      inFlight.current = false;
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col">
      <PageHeader eyebrow="New investigation" title="Investigate a recruitment offer"
        lede="Give whatever you have. Nothing is mandatory except one starting point; missing information is reported as unresolved, never as fraud."
        aside={demo ? <div className="flex flex-col items-start gap-gutter-xs lg:items-end"><Tag tone="demo">Demonstration case · fictional</Tag><span className={hint}>{demo.title}</span></div> : undefined} />

      <Notice title="Public demonstration and privacy">
        This hosted prototype runs bundled fictional cases only.
        Do not enter personal or confidential information.
        Fictional investigation data is processed by the Azure backend
        and Hugging Face ZeroGPU for trained-model inference.
        Results are temporarily stored. Live external lookups are disabled.
        Edits to demonstration inputs are not submitted.
      </Notice>

      <Section n="01" title="Job listing" lede="The advert as you saw it, and where it was posted.">
        <Area id="job_text" l="Job description" value={d.job_text} onChange={set("job_text")} h="Paste the advert text. Quotes in the result come from what you paste here." />
        <Text id="job_url" l="Job URL (optional)" type="url" value={d.job_url} onChange={set("job_url")} placeholder="https://" />
      </Section>

      <Section n="02" title="Recruiter correspondence" lede="Messages, e-mails or call notes from the person who contacted you.">
        <Area id="recruiter_message" l="Recruiter message" value={d.recruiter_message} onChange={set("recruiter_message")} />
        <div className="grid grid-cols-1 gap-gutter-lg md:grid-cols-2">
          <Text id="rname" l="Recruiter name" value={d.recruiter_name} onChange={set("recruiter_name")} />
          <Text id="remail" l="Recruiter e-mail" type="email" value={d.recruiter_email} onChange={set("recruiter_email")} h="The domain is compared with the company's official domain." />
          <Text id="rphone" l="Recruiter phone" value={d.recruiter_phone} onChange={set("recruiter_phone")} />
          <Text id="rprofile" l="Recruiter profile URL" type="url" value={d.recruiter_profile_url} onChange={set("recruiter_profile_url")} placeholder="https://" h="Recorded only; profiles are never scraped." />
        </div>
      </Section>

      <Section n="03" title="Company, vacancy and offer" lede="Who the role is supposedly with, and what is being offered.">
        <div className="grid grid-cols-1 gap-gutter-lg md:grid-cols-2">
          <Text id="cname" l="Company name" value={d.company_name} onChange={set("company_name")} />
          <Text id="cdomain" l="Company website domain" value={d.company_domain} onChange={set("company_domain")} placeholder="example.com" />
          <Text id="vtitle" l="Vacancy title" value={d.vacancy_title} onChange={set("vacancy_title")} />
          <Text id="vloc" l="Vacancy location" value={d.vacancy_location} onChange={set("vacancy_location")} />
        </div>
        <Text id="salary" l="Salary or offer as stated" value={d.salary_text} onChange={set("salary_text")} placeholder="e.g. ₹45,000 per month" />
      </Section>

      <Section n="04" title="Supporting evidence (optional)" lede="Checks you did yourself. They are labelled 'reported by you' and are never treated as independent verification.">
        {d.evidence.length === 0 && <p className={hint}>No evidence items added.</p>}
        {d.evidence.map((e, i) => (
          <div key={i} className="flex flex-col gap-gutter-md rounded-sm border border-light-outline-variant bg-light-surface-container-low p-gutter-lg">
            <div className="flex items-center justify-between">
              <span className="font-mono text-mono-sm">EVIDENCE {String(i + 1).padStart(2, "0")}</span>
              <button type="button" className="font-label text-label-lg text-light-primary hover:underline" onClick={() => setD((x) => ({ ...x, evidence: x.evidence.filter((_, j) => j !== i) }))}>Remove</button>
            </div>
            <div className="grid grid-cols-1 gap-gutter-md md:grid-cols-3">
              <div className="flex flex-col gap-gutter-xs"><label className={label} htmlFor={`ed${i}`}>About</label>
                <select id={`ed${i}`} className={field} value={e.dimension} onChange={(v) => setEv(i, { dimension: v.target.value as EvidenceDraft["dimension"] })}>
                  {DIMENSIONS.map((dm) => <option key={dm} value={dm}>{DIMENSION_LABEL[dm]}</option>)}</select></div>
              <div className="flex flex-col gap-gutter-xs"><label className={label} htmlFor={`es${i}`}>It…</label>
                <select id={`es${i}`} className={field} value={e.stance} onChange={(v) => setEv(i, { stance: v.target.value as EvidenceDraft["stance"] })}>
                  <option value="supports">supports it</option><option value="contradicts">contradicts it</option><option value="neutral">is relevant but neutral</option></select></div>
              <div className="flex flex-col gap-gutter-xs"><label className={label} htmlFor={`et${i}`}>Source</label>
                <select id={`et${i}`} className={field} value={e.source_type} onChange={(v) => setEv(i, { source_type: v.target.value })}>
                  {SOURCE_TYPES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></div>
            </div>
            <Area id={`etext${i}`} l="What you found (quote it)" rows={3} max={LIMITS.evidenceText} value={e.supporting_text} onChange={(v) => setEv(i, { supporting_text: v })} />
            <Text id={`eurl${i}`} l="Where (URL, optional)" type="url" value={e.source_url} onChange={(v) => setEv(i, { source_url: v })} placeholder="https://" />
          </div>
        ))}
        <button type="button" disabled={d.evidence.length >= LIMITS.evidenceItems} className={`${btn.secondary} self-start`}
          onClick={() => setD((x) => ({ ...x, evidence: [...x.evidence, { dimension: "company_existence", stance: "supports", source_type: "user_reported", source_url: "", supporting_text: "" }] }))}>
          <Icon name="add" /> Add evidence item
        </button>
      </Section>

      <Section n="05" title="Live lookups" lede="Optional public checks (company website, DNS, public job boards). Off by default; the investigation works fully offline.">
        <label className="flex items-start gap-gutter-sm">
          <input type="checkbox" className="mt-1 h-4 w-4 accent-light-secondary" checked={d.live_providers} onChange={(e) => set("live_providers")(e.target.checked)} />
          <span className={hint}>Allow RecruitShield to contact public sources for this investigation. Restricted sites (LinkedIn, Naukri) are reported as access-restricted, never bypassed.</span>
        </label>
      </Section>

      <div className="sticky bottom-0 flex flex-col gap-gutter-md border-t border-light-outline-variant bg-light-surface py-gutter-lg">
        {problems.length > 0 && (
          <Notice kind="warning" title="Please check the following">
            <ul className="list-disc pl-5">{problems.map((p) => <li key={p}>{p}</li>)}</ul>
          </Notice>
        )}
        {apiError && <Notice kind="error" title={apiError.kind === "busy" ? "The service is busy" : apiError.kind === "too_large" ? "Submission too large" : "Submission failed"}>{apiError.message}</Notice>}
        <div className="flex flex-wrap items-center gap-gutter-md">
          <button type="submit" className={btn.primary} disabled={busy} aria-busy={busy}>
            {busy ? "Submitting…" : <>Start investigation <Icon name="arrow_forward" className="h-4 w-4" /></>}
          </button>
          <span className={hint}>The result is a risk assessment with its evidence, not an accusation.</span>
        </div>
      </div>
    </form>
  );
}

export default function NewInvestigationPage() {
  return <Suspense fallback={null}><NewInvestigationForm /></Suspense>;
}
