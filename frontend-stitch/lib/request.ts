import type { Dimension, InvestigationRequest, Stance } from "./types";

/** Limits mirror backend/recruitshield/api/main.py (_too_large) so the user learns before submitting. */
export const LIMITS = { text: 50_000, field: 2_000, evidenceItems: 50, evidenceText: 10_000 } as const;

export const SOURCE_TYPES = [
  ["user_reported", "Something I found myself"],
  ["official_website", "Company's official website"],
  ["official_careers_page", "Company's official careers page"],
  ["company_confirmation", "Reply from the company (via an official channel I found)"],
  ["job_board", "Job board or aggregator listing"],
  ["ats_board", "Applicant-tracking board (Greenhouse / Lever)"],
] as const;

export interface EvidenceDraft { dimension: Dimension; stance: Stance; source_type: string; source_url: string; supporting_text: string }

export interface FormDraft {
  job_text: string; job_url: string; recruiter_message: string;
  company_name: string; company_domain: string; vacancy_title: string; vacancy_location: string;
  recruiter_name: string; recruiter_email: string; recruiter_phone: string; recruiter_profile_url: string;
  salary_text: string; live_providers: boolean; evidence: EvidenceDraft[];
}

export const EMPTY_DRAFT: FormDraft = {
  job_text: "", job_url: "", recruiter_message: "", company_name: "", company_domain: "", vacancy_title: "", vacancy_location: "",
  recruiter_name: "", recruiter_email: "", recruiter_phone: "", recruiter_profile_url: "", salary_text: "", live_providers: false, evidence: [],
};

const nz = (s: string) => (s.trim() ? s.trim() : null);

/** Only fields that exist in the backend InvestigationRequest schema are sent. */
export function toRequest(d: FormDraft): InvestigationRequest {
  return {
    job_text: d.job_text, job_url: nz(d.job_url), recruiter_message: d.recruiter_message,
    company_name: nz(d.company_name), company_domain: nz(d.company_domain), vacancy_title: nz(d.vacancy_title), vacancy_location: nz(d.vacancy_location),
    recruiter: { name: nz(d.recruiter_name), email: nz(d.recruiter_email), phone: nz(d.recruiter_phone), profile_url: nz(d.recruiter_profile_url) },
    salary: { text: nz(d.salary_text), role: null, location: null, experience_years: null, employment_type: null },
    salary_references: [],
    user_evidence: d.evidence.filter((e) => e.supporting_text.trim()).map((e) => ({
      dimension: e.dimension, stance: e.stance, source_type: e.source_type, source_url: e.source_url.trim(), upstream_source_id: null, supporting_text: e.supporting_text.trim(),
    })),
    greenhouse_board: null, lever_company: null, live_providers: d.live_providers,
  };
}

/** Inverse mapping for demonstration requests (fills the form; the user still submits to the real backend). */
export function fromRequest(r: Partial<InvestigationRequest>): FormDraft {
  return {
    ...EMPTY_DRAFT,
    job_text: r.job_text ?? "", job_url: r.job_url ?? "", recruiter_message: r.recruiter_message ?? "",
    company_name: r.company_name ?? "", company_domain: r.company_domain ?? "", vacancy_title: r.vacancy_title ?? "", vacancy_location: r.vacancy_location ?? "",
    recruiter_name: r.recruiter?.name ?? "", recruiter_email: r.recruiter?.email ?? "", recruiter_phone: r.recruiter?.phone ?? "", recruiter_profile_url: r.recruiter?.profile_url ?? "",
    salary_text: r.salary?.text ?? "", live_providers: false,
    evidence: (r.user_evidence ?? []).map((e) => ({ dimension: e.dimension, stance: e.stance, source_type: e.source_type ?? "user_reported", source_url: e.source_url ?? "", supporting_text: e.supporting_text })),
  };
}

export function validate(d: FormDraft): string[] {
  const p: string[] = [];
  if (!(d.job_text.trim() || d.recruiter_message.trim() || d.company_name.trim() || d.job_url.trim()))
    p.push("Provide at least a job description, a recruiter message, a company name or a job URL.");
  if (d.job_text.length > LIMITS.text) p.push(`The job description is longer than ${LIMITS.text.toLocaleString()} characters.`);
  if (d.recruiter_message.length > LIMITS.text) p.push(`The recruiter message is longer than ${LIMITS.text.toLocaleString()} characters.`);
  const short: [string, string][] = [["Job URL", d.job_url], ["Company name", d.company_name], ["Company domain", d.company_domain], ["Vacancy title", d.vacancy_title],
    ["Vacancy location", d.vacancy_location], ["Recruiter name", d.recruiter_name], ["Recruiter e-mail", d.recruiter_email], ["Recruiter phone", d.recruiter_phone],
    ["Recruiter profile URL", d.recruiter_profile_url], ["Salary", d.salary_text]];
  for (const [k, v] of short) if (v.length > LIMITS.field) p.push(`${k} is longer than ${LIMITS.field.toLocaleString()} characters.`);
  for (const [k, v] of [["Job URL", d.job_url], ["Recruiter profile URL", d.recruiter_profile_url]] as const)
    if (v.trim() && !/^https?:\/\/[^\s]+$/i.test(v.trim())) p.push(`${k} must start with http:// or https://.`);
  if (d.recruiter_email.trim() && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(d.recruiter_email.trim())) p.push("The recruiter e-mail address does not look valid.");
  if (d.evidence.length > LIMITS.evidenceItems) p.push(`At most ${LIMITS.evidenceItems} evidence items can be submitted.`);
  d.evidence.forEach((e, i) => {
    if (e.supporting_text.length > LIMITS.evidenceText) p.push(`Evidence item ${i + 1} is longer than ${LIMITS.evidenceText.toLocaleString()} characters.`);
    if (e.source_url.trim() && !/^https?:\/\/[^\s]+$/i.test(e.source_url.trim())) p.push(`Evidence item ${i + 1}: the URL must start with http:// or https://.`);
  });
  return p;
}
