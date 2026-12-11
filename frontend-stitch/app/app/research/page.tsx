"use client";

import { Notice, PageHeader, Panel, Tag } from "@/components/ui";
import R from "@/lib/generated/research.json";

type Frac = { n: number; of: number; rate?: number | null; wilson95?: number[] | null } | null | undefined;
const frac = (f: Frac, ci = true) => (f && f.of ? `${f.n}/${f.of}${ci && f.wilson95 ? ` [${f.wilson95.map((x) => x.toFixed(2)).join("–")}]` : ""}` : "n/a");
const Src = ({ s }: { s?: { source: string } | null }) => (s ? <span className="font-mono text-mono-sm text-light-on-surface-variant">source: {s.source}</span> : <Tag>not available</Tag>);

function Row({ k, v }: { k: string; v: React.ReactNode }) {
  return <tr className="border-b border-light-outline-variant last:border-0"><th scope="row" className="py-gutter-xs pr-gutter-lg text-left font-body text-body-sm font-normal text-light-on-surface-variant">{k}</th><td className="py-gutter-xs font-mono text-mono-md tabular">{v}</td></tr>;
}

type Sys = { accuracy?: { n: number; of: number; ci?: number[] } | null; unseen?: Frac; hard_negative_fp?: Frac; json_valid?: Frac; quotes?: { total: number; verbatim_in_case: number } | null;
  abstain_missing?: Frac; latency_median_s?: number | null; changes?: { n: number; better: number; worse: number } | null; binary?: Record<string, Frac>; note?: string };

function SystemsTable({ systems }: { systems: Record<string, Sys> }) {
  const cols: [string, string][] = [["rules_only", "Rules only"], ["emscad_baseline", "EMSCAD baseline"], ["base_gemma", "Base Gemma (model only)"], ["trained_gemma", "Trained model (model only)"], ["hybrid_trained", "Hybrid: rules + trained (deployed)"]];
  const present = cols.filter(([k]) => systems[k]);
  const cell = (k: string, f: (s: Sys) => React.ReactNode) => { try { return f(systems[k]) ?? "n/a"; } catch { return "n/a"; } };
  const rows: [string, (s: Sys) => React.ReactNode][] = [
    ["Risk accuracy [95% CI]", (s) => s.accuracy ? `${s.accuracy.n}/${s.accuracy.of}${s.accuracy.ci ? ` [${s.accuracy.ci.map((x) => x.toFixed(2)).join("–")}]` : ""}` : "n/a"],
    ["Unseen mechanisms flagged", (s) => frac(s.unseen ?? s.binary?.unseen_mechanism_detected)],
    ["Hard-negative false escalations", (s) => frac(s.hard_negative_fp ?? s.binary?.hard_negative_false_positive_rate)],
    ["Abstains on missing evidence", (s) => frac(s.abstain_missing, false)],
    ["Valid structured output", (s) => frac(s.json_valid, false)],
    ["Quotes verbatim in case", (s) => (s.quotes ? `${s.quotes.verbatim_in_case}/${s.quotes.total}` : "n/a")],
    ["Model-driven verdict changes (correct / wrong)", (s) => (s.changes ? `${s.changes.n} (${s.changes.better} / ${s.changes.worse})` : "n/a")],
    ["Median model latency", (s) => (s.latency_median_s != null ? `${s.latency_median_s} s` : "n/a")],
  ];
  return (
    <div className="overflow-x-auto">
      <table className="w-full border-collapse text-left">
        <thead><tr className="border-b border-light-outline-variant"><th className="py-gutter-sm pr-gutter-md font-label text-label-sm uppercase text-light-on-surface-variant">Metric</th>
          {present.map(([k, l]) => <th key={k} scope="col" className="py-gutter-sm pr-gutter-md font-label text-label-sm uppercase text-light-on-surface-variant">{l}</th>)}</tr></thead>
        <tbody>{rows.map(([label, f]) => (
          <tr key={label} className="border-b border-light-outline-variant last:border-0"><th scope="row" className="py-gutter-xs pr-gutter-md text-left font-body text-body-sm font-normal">{label}</th>
            {present.map(([k]) => <td key={k} className="py-gutter-xs pr-gutter-md font-mono text-mono-sm tabular">{cell(k, f)}</td>)}</tr>))}</tbody>
      </table>
    </div>
  );
}

export default function Research() {
  const ds = R.dataset?.value, m = R.model?.value, rb = R.rules_benchmark?.value, em = R.emscad?.value;
  const fz = R.phase4b_frozen_subset?.value, dv = R.phase4b_dev?.value, p4 = R.phase4_partial?.value, perf = R.performance?.value;
  return (
    <>
      <PageHeader eyebrow="Research & model intelligence" title="Measured evidence"
        lede={<>Every figure below is read from a committed report at build time ({new Date(R.generated_at).toUTCString()}). Each section states what kind of measurement it is. The benchmark is synthetic and authored by the developer.</>} />
      <div className="flex flex-col gap-section">
        <Panel title="Frozen benchmark, prioritised subset" meta={<span className="flex flex-wrap gap-gutter-xs"><Tag tone="recorded">Partial: {fz ? `${fz.cases}/${fz.of} cases` : "n/a"}</Tag><Tag>Frozen benchmark</Tag></span>}>
          {fz ? (
            <div className="flex flex-col gap-gutter-md">
              <p className="font-body text-body-sm text-light-on-surface-variant">
                Categories: {fz.categories.join(", ")}. Prompt format <span className="font-mono">{fz.prompt_formats.join(", ")}</span>, chosen on development cases by a rule fixed before any result existed ({fz.choice?.chosen ?? "n/a"}).
                Invalid model outputs count as wrong. Paired test hybrid vs rules: {fz.paired?.hybrid_trained_vs_rules_only ? `${fz.paired.hybrid_trained_vs_rules_only.a_only_correct} vs ${fz.paired.hybrid_trained_vs_rules_only.b_only_correct} discordant, exact McNemar p = ${fz.paired.hybrid_trained_vs_rules_only.p_value_exact}` : "n/a"}.
              </p>
              <SystemsTable systems={fz.systems as unknown as Record<string, Sys>} />
              <Src s={R.phase4b_frozen_subset} />
            </div>
          ) : <Notice title="Not evaluated yet" />}
        </Panel>

        <Panel title="Rules engine on the complete frozen benchmark" meta={<Tag>Frozen benchmark · 132 cases</Tag>}>
          {rb ? (
            <table className="w-full"><tbody>
              <Row k="Cases passing every check" v={frac(rb.overall, false)} /><Row k="Unseen mechanisms flagged" v={frac(rb.unseen, false)} />
              <Row k="Hard-negative false escalations" v={frac(rb.hard_negative_false_escalation, false)} /><Row k="Copied-source invariance" v={frac(rb.source_duplication_invariance, false)} />
              <Row k="Abstention on missing evidence" v={frac(rb.abstention_on_missing_evidence, false)} /><Row k="Identity separation" v={frac(rb.identity_separation, false)} />
              <Row k="Counterfactual pair consistency" v={frac(rb.counterfactual_pair_consistency, false)} />
            </tbody></table>
          ) : <Notice title="Not available" />}
          <div className="mt-gutter-md"><Src s={R.rules_benchmark} /></div>
        </Panel>

        <div className="grid grid-cols-1 gap-section lg:grid-cols-2">
          <Panel title="Training data" meta={<Tag>Training set</Tag>}>
            {ds ? <table className="w-full"><tbody>
              <Row k="Training examples" v={ds.rows} /><Row k="Controlled counterfactual pairs" v={ds.counterfactual_pairs} />
              <Row k="Dataset sha256" v={`${String(ds.sha256).slice(0, 16)}…`} /><Row k="Adaption dataset id" v={ds.dataset_id} />
            </tbody></table> : <Notice title="Not available" />}
            <div className="mt-gutter-md"><Src s={R.dataset} /></div>
          </Panel>
          <Panel title="Adaption-trained adapter" meta={<Tag>Training metrics</Tag>}>
            {m ? <table className="w-full"><tbody>
              <Row k="Model" v={m.name} /><Row k="Base (served / named in adapter)" v={`${m.base_served} / ${m.base_named_in_adapter}`} />
              <Row k="LoRA" v={`r ${m.lora.r}, alpha ${m.lora.alpha}, dropout ${m.lora.dropout}, ${m.lora.modules} modules`} />
              <Row k="Schedule" v={`${m.trainer.epochs} epochs, ${m.trainer.steps} steps, peak LR ${m.trainer.peak_lr}`} />
              <Row k="Final training loss" v={m.trainer.final_train_loss} /><Row k="Verified tensors" v={m.tensors} />
            </tbody></table> : <Notice title="Not available" />}
            {m?.discrepancy && <p className="mt-gutter-md font-body text-body-sm text-light-on-surface-variant">{m.discrepancy}</p>}
            <div className="mt-gutter-md"><Src s={R.model} /></div>
          </Panel>
        </div>

        <Panel title="Adaption platform preference metric" meta={<Tag tone="recorded">Not detection accuracy</Tag>}>
          <p className="font-body text-body-md">
            Win rate on Adaption&apos;s own small holdout of our training distribution: base {m?.platform?.win_rate_rounded?.base ?? "n/a"}% vs adapted {m?.platform?.win_rate_rounded?.adapted ?? "n/a"}% (reported gain {m?.platform?.gain ?? "n/a"}).
            It shows the model learned the output contract; it says nothing about real-world fraud detection.
          </p>
        </Panel>

        <Panel title="EMSCAD statistical baseline (a different task)" meta={<Tag>Real postings · binary classification</Tag>}>
          {em ? <table className="w-full"><tbody>
            <Row k="Deployed model" v={String(em.deployed)} /><Row k="Test PR-AUC" v={em.test?.pr_auc_average_precision} /><Row k="Test fraud F1" v={em.test?.fraud_f1} />
            <Row k="Random-split inflation (PR-AUC / F1)" v={em.grouped_vs_random ? `+${em.grouped_vs_random.delta_pr_auc} / +${em.grouped_vs_random.delta_f1}` : "n/a"} />
          </tbody></table> : <Notice title="Not available" />}
          <p className="mt-gutter-md font-body text-body-sm text-light-on-surface-variant">Posting-level classification on EMSCAD job ads, not multi-claim investigation; never compared directly with the benchmark above.</p>
          <div className="mt-gutter-md"><Src s={R.emscad} /></div>
        </Panel>

        <div className="grid grid-cols-1 gap-section lg:grid-cols-2">
          <Panel title="Development comparison" meta={<Tag>Development set · debugging only</Tag>}>
            {dv ? <table className="w-full"><thead><tr className="border-b border-light-outline-variant font-label text-label-sm uppercase text-light-on-surface-variant"><th className="py-gutter-xs text-left">Configuration</th><th className="text-left">Valid output</th><th className="text-left">Hybrid correct</th><th className="text-left">tok/s</th></tr></thead>
              <tbody>{Object.entries(dv.configs as Record<string, { contract_valid: number; n: number; hybrid_correct: number; tokens_per_s: number }>).map(([k, v]) => (
                <tr key={k} className="border-b border-light-outline-variant last:border-0"><td className="py-gutter-xs font-mono text-mono-sm">{k}</td><td className="font-mono text-mono-sm">{v.contract_valid}/{v.n}</td><td className="font-mono text-mono-sm">{v.hybrid_correct}/{v.n}</td><td className="font-mono text-mono-sm">{v.tokens_per_s}</td></tr>))}</tbody></table>
              : <Notice title="Not available" />}
            <div className="mt-gutter-md"><Src s={R.phase4b_dev} /></div>
          </Panel>
          <Panel title="Inference performance (RTX 5050)" meta={<Tag>Measured once · Phase 4B profile</Tag>}>
            {perf ? <table className="w-full"><tbody>
              <Row k="Model load (cached)" v={`${perf.load_seconds} s`} /><Row k="Prefill + first token" v={`${perf.prefill_s?.trained} s`} />
              <Row k="Decode, trained / base" v={`${perf.trained_tps} / ${perf.base_tps} tok/s`} /><Row k="LoRA overhead" v={`${perf.lora_overhead_pct}%`} />
              <Row k="GPU utilisation (median, decode)" v={`${perf.gpu_util_median}%`} /><Row k="PyTorch reserved / dedicated used" v={`${perf.reserved_gib} / ${perf.dedicated_gib} GiB`} />
            </tbody></table> : <Notice title="Not available" />}
            <div className="mt-gutter-md"><Src s={R.performance} /></div>
          </Panel>
        </div>

        <Panel title="Historical: first GPU run (superseded prompt)" meta={<Tag tone="recorded">Historical · {p4 ? `${p4.cases} cases` : "n/a"}</Tag>}>
          {p4 ? <SystemsTable systems={p4.systems as unknown as Record<string, Sys>} /> : <Notice title="Not available" />}
          <p className="mt-gutter-md font-body text-body-sm text-light-on-surface-variant">Phase 4 used a prompt format absent from training; it is kept as the record of that defect, not as current performance.</p>
          <div className="mt-gutter-md"><Src s={R.phase4_partial} /></div>
        </Panel>
      </div>
    </>
  );
}
