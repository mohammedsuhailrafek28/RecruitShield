"use client";

import { useState } from "react";
import type { Dimension, InvestigationRequest, SalaryReferenceInput, Stance, UserEvidenceInput } from "@/lib/types";
import { DIMENSION_LABEL } from "@/lib/types";

const SOURCE_TYPES = [
  ["official_website", "Official website"],
  ["official_careers_page", "Official careers page"],
  ["ats_board", "Public ATS board"],
  ["job_board", "Job board / portal (LinkedIn, Naukri…)"],
  ["company_confirmation", "Company confirmation via official contact"],
  ["user_reported", "Other"],
] as const;

const emptyEvidence = (): UserEvidenceInput => ({
  dimension: "vacancy_existence",
  stance: "supports",
  source_url: "",
  source_type: "job_board",
  upstream_source_id: "",
  supporting_text: "",
});

// Fictional example (".example" domains are reserved and never resolve).
const SAMPLE: Partial<InvestigationRequest> & { evidence: UserEvidenceInput[] } = {
  job_text:
    "Northwind Analytica is hiring a Data Analyst in Chennai. You will build dashboards in SQL and Python and maintain weekly reporting pipelines.",
  recruiter_message:
    "Hi, this is Priya from Northwind Analytica HR. You are shortlisted for the Data Analyst role. To confirm your slot please pay a refundable security deposit of Rs 2,500 and send your Aadhaar on WhatsApp. Reply to priya.northwind.hr@gmail.com",
  company_name: "Northwind Analytica",
  company_domain: "northwind-analytica.example",
  vacancy_title: "Data Analyst",
  vacancy_location: "Chennai",
  evidence: [
    { ...emptyEvidence(), source_url: "https://board-one.example/jobs/88", supporting_text: "Northwind Analytica is hiring a Data Analyst in Chennai. You will build dashboards in SQL and Python and maintain weekly reporting pipelines." },
    { ...emptyEvidence(), source_url: "https://board-two.example/listing/417", supporting_text: "Posted 3 days ago. Northwind Analytica is hiring a Data Analyst in Chennai. You will build dashboards in SQL and Python and maintain weekly reporting pipelines." },
    { ...emptyEvidence(), dimension: "company_existence", source_type: "official_website", source_url: "https://northwind-analytica.example/about", supporting_text: "About Northwind Analytica" },
  ],
};

function Field(props: { label: string; children: React.ReactNode; hint?: string }) {
  return (
    <label className="block">
      <span className="label">{props.label}</span>
      {props.children}
      {props.hint && <span className="mt-1 block text-xs text-muted">{props.hint}</span>}
    </label>
  );
}

export function InvestigationForm({ onSubmit, busy }: { onSubmit: (r: InvestigationRequest) => void; busy: boolean }) {
  const [jobText, setJobText] = useState("");
  const [jobUrl, setJobUrl] = useState("");
  const [message, setMessage] = useState("");
  const [company, setCompany] = useState("");
  const [domain, setDomain] = useState("");
  const [title, setTitle] = useState("");
  const [location, setLocation] = useState("");
  const [rName, setRName] = useState("");
  const [rEmail, setREmail] = useState("");
  const [salaryText, setSalaryText] = useState("");
  const [ref, setRef] = useState({ low: "", high: "", currency: "INR", period: "year", source_name: "", source_url: "" });
  const [greenhouse, setGreenhouse] = useState("");
  const [lever, setLever] = useState("");
  const [live, setLive] = useState(false);
  const [evidence, setEvidence] = useState<UserEvidenceInput[]>([]);

  const loadSample = () => {
    setJobText(SAMPLE.job_text ?? "");
    setMessage(SAMPLE.recruiter_message ?? "");
    setCompany(SAMPLE.company_name ?? "");
    setDomain(SAMPLE.company_domain ?? "");
    setTitle(SAMPLE.vacancy_title ?? "");
    setLocation(SAMPLE.vacancy_location ?? "");
    setSalaryText("₹2,40,000 per month");
    setRef({ low: "400000", high: "700000", currency: "INR", period: "year", source_name: "Fictional salary survey", source_url: "" });
    setEvidence(SAMPLE.evidence);
    setLive(false);
  };

  const submit = (e: React.FormEvent) => {
    e.preventDefault();
    const refs: SalaryReferenceInput[] =
      ref.low && ref.high
        ? [{ low: Number(ref.low), high: Number(ref.high), currency: ref.currency, period: ref.period, role: title || undefined,
             location: location || undefined, source_name: ref.source_name || undefined, source_url: ref.source_url || undefined }]
        : [];
    const n = (s: string) => (s.trim() ? s.trim() : null);
    onSubmit({
      job_text: jobText,
      job_url: n(jobUrl),
      recruiter_message: message,
      company_name: n(company),
      company_domain: n(domain),
      vacancy_title: n(title),
      vacancy_location: n(location),
      recruiter: { name: n(rName), email: n(rEmail), phone: null, profile_url: null },
      salary: { text: n(salaryText), role: n(title), location: n(location), experience_years: null, employment_type: null },
      salary_references: refs,
      user_evidence: evidence
        .filter((x) => x.supporting_text.trim() || x.source_url.trim())
        .map((x) => ({ ...x, upstream_source_id: x.upstream_source_id.trim() || null })),
      greenhouse_board: n(greenhouse),
      lever_company: n(lever),
      live_providers: live,
    });
  };

  const upd = (i: number, patch: Partial<UserEvidenceInput>) => setEvidence((ev) => ev.map((x, j) => (j === i ? { ...x, ...patch } : x)));

  return (
    <form onSubmit={submit} className="space-y-5">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">Case material</h2>
        <button type="button" onClick={loadSample} className="text-xs font-semibold text-accent underline-offset-2 hover:underline">
          Load fictional example
        </button>
      </div>

      <Field label="Job description">
        <textarea className="field min-h-28" value={jobText} onChange={(e) => setJobText(e.target.value)} placeholder="Paste the job advertisement" />
      </Field>
      <Field label="Job posting URL" hint="Fetched only if it is on the company domain or a public ATS. Job portals are never scraped.">
        <input className="field" value={jobUrl} onChange={(e) => setJobUrl(e.target.value)} placeholder="https://…" />
      </Field>
      <Field label="Recruiter communication" hint="Stays on this machine. It is never sent to search engines or third parties.">
        <textarea className="field min-h-28" value={message} onChange={(e) => setMessage(e.target.value)} placeholder="Paste the email / WhatsApp / LinkedIn message" />
      </Field>

      <div className="grid grid-cols-2 gap-3">
        <Field label="Company name"><input className="field" value={company} onChange={(e) => setCompany(e.target.value)} /></Field>
        <Field label="Company domain"><input className="field" value={domain} onChange={(e) => setDomain(e.target.value)} placeholder="company.com" /></Field>
        <Field label="Vacancy title"><input className="field" value={title} onChange={(e) => setTitle(e.target.value)} /></Field>
        <Field label="Vacancy location"><input className="field" value={location} onChange={(e) => setLocation(e.target.value)} /></Field>
        <Field label="Recruiter name"><input className="field" value={rName} onChange={(e) => setRName(e.target.value)} /></Field>
        <Field label="Recruiter email"><input className="field" value={rEmail} onChange={(e) => setREmail(e.target.value)} /></Field>
      </div>

      <fieldset className="card space-y-3">
        <legend className="label px-1">Salary</legend>
        <Field label="Offered salary" hint='e.g. "8-10 LPA", "₹45,000 per month", "$40/hr"'>
          <input className="field" value={salaryText} onChange={(e) => setSalaryText(e.target.value)} />
        </Field>
        <div className="grid grid-cols-4 gap-2">
          <input aria-label="Reference low" className="field" value={ref.low} onChange={(e) => setRef({ ...ref, low: e.target.value })} placeholder="Ref. low" inputMode="decimal" />
          <input aria-label="Reference high" className="field" value={ref.high} onChange={(e) => setRef({ ...ref, high: e.target.value })} placeholder="Ref. high" inputMode="decimal" />
          <select aria-label="Reference currency" className="field" value={ref.currency} onChange={(e) => setRef({ ...ref, currency: e.target.value })}>
            {["INR", "USD", "EUR", "GBP"].map((c) => <option key={c}>{c}</option>)}
          </select>
          <select aria-label="Reference period" className="field" value={ref.period} onChange={(e) => setRef({ ...ref, period: e.target.value })}>
            {["hour", "day", "week", "month", "year"].map((c) => <option key={c}>{c}</option>)}
          </select>
        </div>
        <div className="grid grid-cols-2 gap-2">
          <input aria-label="Reference source name" className="field" value={ref.source_name} onChange={(e) => setRef({ ...ref, source_name: e.target.value })} placeholder="Public salary source" />
          <input aria-label="Reference source URL" className="field" value={ref.source_url} onChange={(e) => setRef({ ...ref, source_url: e.target.value })} placeholder="Source URL" />
        </div>
      </fieldset>

      <fieldset className="card space-y-3">
        <legend className="label px-1">Evidence you collected</legend>
        <p className="text-xs text-muted">Recorded as user-reported (down-weighted). Copies of the same listing are detected and counted once.</p>
        {evidence.map((x, i) => (
          <div key={i} className="space-y-2 rounded-md border border-rule p-2">
            <div className="grid grid-cols-2 gap-2">
              <select aria-label="Claim" className="field col-span-2" value={x.dimension} onChange={(e) => upd(i, { dimension: e.target.value as Dimension })}>
                {Object.entries(DIMENSION_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
              <select aria-label="Stance" className="field" value={x.stance} onChange={(e) => upd(i, { stance: e.target.value as Stance })}>
                <option value="supports">supports</option>
                <option value="contradicts">contradicts</option>
                <option value="neutral">neutral</option>
              </select>
              <select aria-label="Source type" className="field" value={x.source_type} onChange={(e) => upd(i, { source_type: e.target.value })}>
                {SOURCE_TYPES.map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </div>
            <input aria-label="Source URL" className="field" value={x.source_url} onChange={(e) => upd(i, { source_url: e.target.value })} placeholder="Source URL" />
            <textarea aria-label="Supporting text" className="field min-h-14" value={x.supporting_text} onChange={(e) => upd(i, { supporting_text: e.target.value })} placeholder="What the source says" />
            <div className="flex gap-2">
              <input aria-label="Upstream source" className="field" value={x.upstream_source_id} onChange={(e) => upd(i, { upstream_source_id: e.target.value })} placeholder="Known original source (optional)" />
              <button type="button" className="rounded-md border border-rule px-3 text-xs" onClick={() => setEvidence((ev) => ev.filter((_, j) => j !== i))}>Remove</button>
            </div>
          </div>
        ))}
        <button type="button" className="rounded-md border border-rule px-3 py-1.5 text-xs font-semibold" onClick={() => setEvidence((ev) => [...ev, emptyEvidence()])}>
          + Add evidence
        </button>
      </fieldset>

      <fieldset className="card space-y-3">
        <legend className="label px-1">Live lookups</legend>
        <label className="flex items-start gap-2 text-sm">
          <input type="checkbox" className="mt-1" checked={live} onChange={(e) => setLive(e.target.checked)} />
          <span>
            Query public sources: the company website and careers page (robots.txt respected), Greenhouse/Lever public boards, RDAP and DNS.
            <span className="block text-xs text-muted">Only the domain, company name and title are used. Off by default.</span>
          </span>
        </label>
        <div className="grid grid-cols-2 gap-2">
          <input aria-label="Greenhouse board" className="field" value={greenhouse} onChange={(e) => setGreenhouse(e.target.value)} placeholder="Greenhouse board token" />
          <input aria-label="Lever company" className="field" value={lever} onChange={(e) => setLever(e.target.value)} placeholder="Lever company id" />
        </div>
      </fieldset>

      <button type="submit" disabled={busy} className="w-full rounded-md bg-ink px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-accent disabled:opacity-50">
        {busy ? "Investigating…" : "Run investigation"}
      </button>
    </form>
  );
}
