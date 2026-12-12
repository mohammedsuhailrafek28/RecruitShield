// Build-time snapshot of REAL project artefacts for the UI (runs before dev/build).
// - demo-cases.json: the fictional demonstration requests from ../demo/cases (inputs only; results come from the live backend)
// - recorded-demo.json: genuine recorded end-to-end runs (reports/demo/phase4*/summary.json), labelled as recorded
// - research.json: measured results copied from committed reports, each with its source path. Missing report -> null
//   (the UI then shows "not available"), never a placeholder number.
import { existsSync, mkdirSync, readFileSync, readdirSync, writeFileSync } from "node:fs";
import { dirname, join, relative } from "node:path";
import { fileURLToPath } from "node:url";

const HERE = dirname(fileURLToPath(import.meta.url));
const ROOT = join(HERE, "..", "..");
const OUT = join(HERE, "..", "lib", "generated");
mkdirSync(OUT, { recursive: true });

const rel = (p) => relative(ROOT, p).replaceAll("\\", "/");
function read(p) {
  const f = join(ROOT, p);
  if (!existsSync(f)) return null;
  try { return JSON.parse(readFileSync(f, "utf8")); } catch { return null; }
}
const src = (p, value) => (value == null ? null : { source: p, value });

// ---- demo cases (inputs). demo/cases: the six mechanism cases. demo/model_cases: frozen-benchmark cases where only the
// trained model's grounded quote can raise risk (shown for demonstration; running one is not an evaluation).
const readDemo = (dir, kind) => existsSync(dir)
  ? readdirSync(dir).filter((f) => f.endsWith(".json")).sort().map((f) => {
      const c = JSON.parse(readFileSync(join(dir, f), "utf8"));
      return { id: f.replace(/\.json$/, ""), kind, title: c.purpose ?? f, description: c.note ?? "", source: c.source ?? null, fictional: c.fictional ?? true, expected: c.expected ?? null, request: c.request };
    })
  : [];
const demo = [...readDemo(join(ROOT, "demo", "cases"), "mechanism"), ...readDemo(join(ROOT, "demo", "model_cases"), "model")];
writeFileSync(join(OUT, "demo-cases.json"), JSON.stringify(demo, null, 2));

// ---- recorded e2e runs (genuine, historical)
const recorded = [];
for (const [phase, p, note] of [
  ["Phase 4", "reports/demo/phase4/summary.json", "RTX 5050, first prompt format (evidence lines). Recorded 2026-12-11."],
  ["Phase 4B", "reports/demo/phase4b/summary.json", "RTX 5050, training-aligned prompt. Recorded 2026-12-12. Cases with status 'failed' hit the baseline/pandas defect fixed afterwards in 591fb0b."],
]) {
  const s = read(p);
  if (s) recorded.push({ phase, source: p, note, time: s.time ?? null, cases: (s.cases ?? []).map((c) => ({
    case: c.case, status: c.status, rules_only: c.rules_only, trained_model_label: c.trained_model_label, final: c.final_with_trained,
    decided_by: c.decided_by, model_influence: c.model_influence ?? [], error: c.error ?? null, api_seconds: c.api_seconds ?? null })) });
}
writeFileSync(join(OUT, "recorded-demo.json"), JSON.stringify(recorded, null, 2));

// ---- research snapshot
const prov = read("configs/adaption/model_provenance_38df1a96.json");
const audit = read("reports/adaption/phase3b/audit_final.json");
const rules = read("reports/recruit_bench_v1/rules-endgame.json") ?? read("reports/recruit_bench_v1/rules-v0.3-phase2b.json");
const rulesPath = existsSync(join(ROOT, "reports/recruit_bench_v1/rules-endgame.json")) ? "reports/recruit_bench_v1/rules-endgame.json" : "reports/recruit_bench_v1/rules-v0.3-phase2b.json";
const emscad = read("reports/emscad/baselines.json");
const leak = read("reports/emscad/leakage_diagnostic.json");
const partial = read("reports/model_eval/phase4b/partial_10_original/comparison.json");
const frozen = read("reports/model_eval/phase4b/frozen_subset/comparison.json");
const dev = read("reports/model_eval/phase4b/dev_summary_rescored.json");
const profile = read("reports/gpu/phase4b_profile.json");
const frozenRun = read("reports/gpu/phase4b_frozen_run.json");

function sysRow(s) {
  if (!s) return null;
  const c = s.classification, b = s.binary, q = s.quality;
  return {
    accuracy: c ? { n: c.correct, of: c.n, ci: c.accuracy_wilson95 } : null,
    unseen: b?.["unseen_mechanism_detected"] ?? null,
    hard_negative_fp: b?.["hard_negative_false_positive_rate"] ?? null,
    json_valid: q?.contract_valid ?? null,
    quotes: q?.evidence_quotes ?? null,
    // model outputs report abstention directly; for rules/hybrid the scorer records it as accuracy on the
    // missing_evidence category (the only correct label there is insufficient_evidence)
    abstain_missing: q?.abstains_on_missing_evidence ?? (c?.per_category_accuracy?.missing_evidence
      ? { n: c.per_category_accuracy.missing_evidence.correct, of: c.per_category_accuracy.missing_evidence.n, rate: c.per_category_accuracy.missing_evidence.correct / c.per_category_accuracy.missing_evidence.n, ci: c.per_category_accuracy.missing_evidence.wilson95 }
      : null),
    latency_median_s: q?.latency_s?.median ?? null,
    changes: s.model_driven_changes ? { n: s.model_driven_changes.n, better: s.model_driven_changes.now_correct_was_wrong, worse: s.model_driven_changes.now_wrong_was_correct } : null,
    per_category: c?.per_category_accuracy ?? null,
  };
}
const systems = (rep) => rep ? Object.fromEntries(Object.entries(rep.systems).map(([k, v]) => [k, k === "emscad_baseline" ? { binary: v.binary, note: v.note } : sysRow(v)])) : null;

const research = {
  generated_at: new Date().toISOString(),
  dataset: src("reports/adaption/phase3b/audit_final.json", audit && prov && {
    rows: prov.dataset?.rows, sha256: prov.dataset?.sha256, dataset_id: prov.dataset?.dataset_id,
    counterfactual_pairs: audit.counterfactuals?.pairs_valid, gates: audit.gates,
  }),
  model: src("configs/adaption/model_provenance_38df1a96.json", prov && {
    name: prov.model_name, base_served: "google/gemma-3-4b-pt", base_named_in_adapter: prov.adapter_config?.base_model_name_or_path,
    lora: { r: prov.adapter_config?.r, alpha: prov.adapter_config?.lora_alpha, dropout: prov.adapter_config?.lora_dropout, modules: prov.adapter_config?.target_modules?.length },
    trainer: { epochs: prov.trainer_state?.epochs, steps: prov.trainer_state?.global_step, peak_lr: prov.trainer_state?.peak_learning_rate,
      final_train_loss: prov.trainer_state?.final_train_loss, eval_loss: prov.trainer_state?.eval_loss },
    tensors: prov.tensor_verification?.tensors, platform: prov.platform_reported, discrepancy: prov.hyperparameters_discrepancy?.explanation,
  }),
  rules_benchmark: src(rulesPath, rules && {
    benchmark: rules.benchmark ?? "RECRUIT-BENCH v1", overall: rules.summary?.overall_case_pass, unseen: rules.summary?.unseen_flagged_high_or_review,
    hard_negative_false_escalation: rules.summary?.hard_negative_false_escalation, source_duplication_invariance: rules.summary?.source_duplication_invariance,
    abstention_on_missing_evidence: rules.summary?.abstention_on_missing_evidence, identity_separation: rules.summary?.identity_separation,
    counterfactual_pair_consistency: rules.summary?.counterfactual_pair_consistency,
  }),
  emscad: src("reports/emscad/baselines.json", emscad && {
    deployed: emscad.deployed_model, test: emscad.models?.B_word_char_tfidf_calibrated_linear_svm?.test,
    grouped_vs_random: leak ? { delta_pr_auc: leak.delta_test_pr_auc_random_minus_grouped, delta_f1: leak.delta_test_f1_random_minus_grouped,
      rows_with_group_mate: leak.random_test_rows_with_group_mate_in_train, random_test_rows: leak.random_test_rows } : null,
  }),
  phase4_partial: src("reports/model_eval/phase4b/partial_10_original/comparison.json", partial && {
    cases: partial.cases_scored, categories: partial.categories_scored, prompt_formats: partial.prompt_formats, systems: systems(partial) }),
  phase4b_dev: src("reports/model_eval/phase4b/dev_summary_rescored.json", dev && { n: dev.n_cases, categories: dev.categories, configs: dev.configs, note: dev.note }),
  phase4b_frozen_subset: src("reports/model_eval/phase4b/frozen_subset/comparison.json", frozen && {
    cases: frozen.cases_scored, of: frozen.cases_in_benchmark, categories: frozen.categories_scored, prompt_formats: frozen.prompt_formats,
    choice: frozenRun?.choice ?? null, paired: frozen.paired_comparisons, systems: systems(frozen) }),
  performance: src("reports/gpu/phase4b_profile.json", profile && {
    load_seconds: profile.load?.load_seconds, prefill_s: profile.prefill_plus_1_token_s,
    trained_tps: profile.decode_64_trained_lora_fp32?.tokens_per_s, base_tps: profile.decode_64_base_adapter_disabled?.tokens_per_s,
    gpu_util_median: profile.decode_64_trained_lora_fp32?.gpu?.gpu_util_pct?.median, lora_overhead_pct: profile.lora_overhead_pct,
    reserved_gib: profile.mem_after_decode?.reserved_gib, dedicated_gib: profile.mem_after_decode?.windows?.gpu_dedicated_gib,
    shared_gib: profile.mem_after_decode?.windows?.gpu_shared_gib }),
};
writeFileSync(join(OUT, "research.json"), JSON.stringify(research, null, 2));
console.log(`sync-data: ${demo.length} demo cases, ${recorded.length} recorded runs, research sections: ${Object.entries(research).filter(([, v]) => v).length - 1}`, rel(OUT));
