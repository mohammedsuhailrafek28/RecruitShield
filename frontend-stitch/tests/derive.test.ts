/* eslint-disable @typescript-eslint/no-explicit-any -- partial fixtures of backend records */
import { test } from "node:test";
import assert from "node:assert/strict";
import { caseTitle, dimensionTone, lifecycle, modelContribution, relationshipGraph, riskKey } from "../lib/derive.ts";
import { classifyStatus, isInvestigationId } from "../lib/api.ts";

const base = { investigation_id: "0123456789abcdef", created_at: "2026-12-12T00:00:00+00:00", status: "completed", progress: [], claims: [],
  evidence: [], provider_runs: [], signals: [], identity: [], contradictions: [], salary: null, models: [], risk: null, explanations: [],
  recommended_steps: [], limitations: [], error: null } as any;

test("risk key never shows a verdict before completion", () => {
  assert.equal(riskKey({ ...base, status: "running", risk: { category: "high_risk_indicators" } }), "pending");
  assert.equal(riskKey({ ...base, status: "failed" }), "failed");
  assert.equal(riskKey({ ...base, risk: { category: "review_required" } }), "review_required");
});

test("dimension tones keep contradiction distinct from uncertainty", () => {
  assert.equal(dimensionTone("contradicted"), "contradicted");
  assert.equal(dimensionTone("weakly_supported"), "supported");
  assert.equal(dimensionTone("unresolved"), "unresolved");
  assert.equal(dimensionTone("conflicting"), "conflicting");
});

test("case title comes only from claims, else the id", () => {
  assert.equal(caseTitle(base), "Investigation 0123456789abcdef");
  assert.equal(caseTitle({ ...base, claims: [{ kind: "vacancy_title", value: "Analyst" }, { kind: "company_name", value: "Orrin Labs" }] }), "Analyst — Orrin Labs");
});

test("lifecycle shows only stages with backend signals; model stage only if the backend ran it", () => {
  const inv = { ...base, status: "running", progress: [
    { step: "claims", state: "done", detail: "3 claims", at: "" },
    { step: "provider:dns", state: "running", detail: "", at: "" } ] };
  const st = lifecycle(inv);
  assert.deepEqual(st.map((s) => s.key), ["queued", "claims", "providers", "fusion", "assessment"]);
  assert.equal(st[2].state, "running");
  assert.equal(st[3].state, "waiting");
  const withModel = lifecycle({ ...inv, progress: [...inv.progress, { step: "model", state: "running", detail: "", at: "" }] });
  assert.ok(withModel.some((s) => s.key === "model" && s.state === "running"));
});

test("model contribution read from fusion notes", () => {
  const m = modelContribution({ ...base, risk: { category: "high_risk_indicators", rules_category: "insufficient_evidence",
    model_influence: ["adaption_trained: 1 cited span(s) not found in the material were discarded (E1)."] } });
  assert.equal(m.changed, true);
  assert.equal(m.rejectedSpans, true);
});

test("graph edges exist only for real origin groups", () => {
  const inv = { ...base,
    evidence: [ { evidence_id: "e1", stance: "supports", source_type: "job_board", verification_status: "user_reported" },
                { evidence_id: "e2", stance: "supports", source_type: "job_board", verification_status: "user_reported" } ],
    identity: [ { dimension: "vacancy_existence", status: "unresolved", origin_groups: [ { origin_id: "o1", evidence_ids: ["e1", "e2"], reasons: ["near duplicate text"], authority: 0.2 } ] },
                { dimension: "company_existence", status: "unresolved", origin_groups: [] } ] };
  const g = relationshipGraph(inv);
  assert.equal(g.nodes.filter((n) => n.kind === "origin").length, 1);
  assert.equal(g.edges.filter((e) => e.to === "org:o1").length, 2);
  assert.equal(g.edges.filter((e) => e.to === "dim:company_existence").length, 0);
});

test("api helpers", () => {
  assert.equal(classifyStatus(413), "too_large");
  assert.equal(classifyStatus(429), "busy");
  assert.ok(isInvestigationId("0123456789abcdef"));
  assert.ok(!isInvestigationId("../../etc"));
});
