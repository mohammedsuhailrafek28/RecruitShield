// Mirrors backend/recruitshield/core/schemas.py

export type Dimension =
  | "company_existence"
  | "vacancy_existence"
  | "recruiter_identity"
  | "recruiter_authorization";

export type Stance = "supports" | "contradicts" | "neutral";

export type ProviderStatus =
  | "success"
  | "no_evidence"
  | "unavailable"
  | "access_restricted"
  | "not_configured"
  | "skipped"
  | "error";

export interface TextSpan {
  start: number;
  end: number;
  text: string;
}

export interface Claim {
  claim_id: string;
  dimension: Dimension | null;
  kind: string;
  value: string;
  source: string;
  span: TextSpan | null;
}

export interface Evidence {
  evidence_id: string;
  claim_id: string | null;
  dimension: Dimension | null;
  stance: Stance;
  source_url: string | null;
  source_type: string;
  provider: string;
  upstream_source_id: string | null;
  retrieval_timestamp: string;
  supporting_text: string;
  verification_status: "retrieved" | "user_reported" | "self_asserted" | "derived";
  depends_on: string[];
  entity_match_confidence: number | null;
  attributes: Record<string, unknown>;
}

export interface ProviderRun {
  provider: string;
  status: ProviderStatus;
  detail: string;
  duration_ms: number;
  evidence_ids: string[];
  requests: string[];
}

export interface Signal {
  kind: string;
  severity: "high" | "medium" | "low" | "context";
  quote: string;
  source: string;
  explanation: string;
}

export interface OriginGroup {
  origin_id: string;
  evidence_ids: string[];
  reasons: string[];
  authority: number;
}

export interface DimensionAssessment {
  dimension: Dimension;
  status: string;
  support_weight: number;
  contradiction_weight: number;
  independent_supporting_origins: number;
  independent_contradicting_origins: number;
  raw_observations: number;
  origin_groups: OriginGroup[];
  rationale: string[];
}

export interface Contradiction {
  kind: string;
  description: string;
  evidence_ids: string[];
  dimension: Dimension | null;
}

export interface SalaryAssessment {
  status: string;
  offer_monthly: number | null;
  currency: string | null;
  reference_low_monthly: number | null;
  reference_high_monthly: number | null;
  deviation_ratio: number | null;
  assumptions: string[];
  reasons: string[];
  note: string;
}

export interface ModelOutput {
  inference_mode: "rules" | "baseline_ml" | "adaption_trained" | "adaption_mock_offline" | "base_unadapted";
  available: boolean;
  label: string | null;
  score: number | null;
  detail: string;
  warnings: string[];
}

export interface RiskAssessment {
  category: "high_risk_indicators" | "review_required" | "no_major_indicators_observed" | "insufficient_evidence";
  abstained: boolean;
  evidence_coverage: number;
  uncertainty: string;
  rationale: string[];
  decided_by: string;
  rules_category: string | null;
  model_influence: string[];
}

export interface Investigation {
  investigation_id: string;
  created_at: string;
  status: "pending" | "running" | "completed" | "failed";
  progress: { step: string; state: string; detail: string; at: string }[];
  claims: Claim[];
  evidence: Evidence[];
  provider_runs: ProviderRun[];
  signals: Signal[];
  identity: DimensionAssessment[];
  contradictions: Contradiction[];
  salary: SalaryAssessment | null;
  models: ModelOutput[];
  risk: RiskAssessment | null;
  explanations: string[];
  recommended_steps: string[];
  limitations: string[];
  error: string | null;
}

export interface UserEvidenceInput {
  dimension: Dimension;
  stance: Stance;
  source_url: string;
  source_type: string;
  upstream_source_id: string;
  supporting_text: string;
}

export interface SalaryReferenceInput {
  low: number;
  high: number;
  currency: string;
  period: string;
  role?: string;
  location?: string;
  source_name?: string;
  source_url?: string;
}

export interface InvestigationRequest {
  job_text: string;
  job_url: string | null;
  recruiter_message: string;
  company_name: string | null;
  company_domain: string | null;
  vacancy_title: string | null;
  vacancy_location: string | null;
  recruiter: { name: string | null; email: string | null; phone: string | null; profile_url: string | null };
  salary: { text: string | null; role: string | null; location: string | null; experience_years: number | null; employment_type: string | null };
  salary_references: SalaryReferenceInput[];
  user_evidence: (Omit<UserEvidenceInput, "upstream_source_id"> & { upstream_source_id: string | null })[];
  greenhouse_board: string | null;
  lever_company: string | null;
  live_providers: boolean;
}

export const DIMENSION_LABEL: Record<Dimension, string> = {
  company_existence: "Company existence",
  vacancy_existence: "Vacancy existence",
  recruiter_identity: "Recruiter identity",
  recruiter_authorization: "Recruiter authorization",
};

export const MODE_LABEL: Record<ModelOutput["inference_mode"], string> = {
  rules: "Rule-based assessment",
  baseline_ml: "Baseline ML (EMSCAD)",
  adaption_trained: "Adaption-trained model",
  adaption_mock_offline: "Adaption MOCK (offline stub)",
  base_unadapted: "Unadapted base model (research only)",
};

/** GET /api/investigations: newest first; backend returns id, created_at and status only. */
export interface InvestigationListItem {
  investigation_id: string;
  created_at: string;
  status: Investigation["status"];
}

/** GET /api/models/status (shape defined in backend/recruitshield/api/main.py). */
export interface ModelsStatus {
  rules: { available: boolean; decides_risk_category: boolean };
  baseline_ml: { available: boolean; detail: string };
  adaption: {
    mode: "mock" | "real";
    sdk_installed: boolean;
    api_key_configured: boolean;
    trained_model: ModelOutput;
  };
}
