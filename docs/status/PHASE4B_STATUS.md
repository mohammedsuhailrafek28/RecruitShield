# Phase 4B: inference reliability and submission readiness

Branch `feat/trained-model-integration`. Every number below comes from the RTX 5050 runs of 2026-12-11, with reports in
`reports/gpu/`, `reports/model_eval/` and `reports/demo/phase4/`. Phase 4B fixes are implemented and tested on CPU. **Their GPU
effect is not measured yet**; that is the `phase4b_run.ps1` step.

## 1. Actual Phase 4 results (original configuration: evidence-lines prompt, chat serialization, greedy, 384 tokens)

| | Trained (Adaption LoRA) | Base Gemma 3 4B PT |
|---|---|---|
| Adapter attached | 476/476 tensors, 238 LoRA modules, architecture identical to export | n/a |
| Serialization probe (24 training rows) | chat NLL **0.0134** (plain 0.047) | chat NLL 0.800 |
| Smoke (6 demo cases): contract-valid JSON | **3/6** (4/6 parsed) | 0/6 (4 empty, 2 prompt echoes) |
| Deterministic repeat | 6/6 identical | 6/6 identical |
| Decode speed | 3.4–3.9 tok/s | 5.2–6.1 tok/s (when it generated) |
| First token | 0.27–0.45 s | 0.29–0.39 s |
| VRAM | 3.17 GiB allocated, 3.32 GiB peak allocated, **12.98 GiB peak reserved on a 7.96 GiB card** | same process |
| Model load (incl. first download) | 1,346 s | |

**Partial frozen benchmark: 10/132 cases, all `recruiter_impersonation`. Partial and not representative.**
Details: `reports/model_eval/phase4b/partial_10_original/`.

| | Rules only | Base | Trained (alone) | Hybrid (rules + trained) |
|---|---|---|---|---|
| Risk correct | 10/10 | 0/10 | 3/10 | 10/10 |
| JSON contract valid | n/a | 0/10 | 3/10 | n/a |
| Quotes verbatim in case | n/a | 0/0 | 0/25 | n/a |
| Model-driven verdict changes | n/a | n/a | n/a | 0 |
| Median generation | n/a | 0.34 s (empty output) | 97.8 s | n/a |

**End-to-end demo (6 cases through the API):**
- Case 06 changed from `insufficient_evidence` (rules alone) to `high_risk_indicators`. The trigger was a grounded, mechanism-bearing quote: "The amount is adjusted in your first salary, so just keep the receipt and send a photo to me."
- The other 5 cases were unchanged.
- The EMSCAD baseline column was "unavailable" because its artifact was not on the laptop. Fixed (see section 3).

## 2. Diagnosis (`reports/model_eval/phase4b/defects_phase4_original.json`; 16 trained and 16 base outputs)

| Defect (trained) | Outputs | Cause |
|---|---|---|
| Spans = source tags (`official_website/user_reported`) | 5 | Copied from the rules evidence lines |
| Spans copied from evidence lines | 4 | Same |
| Spans not verbatim in the case | 6 | Same, plus a paraphrase of rules text (demo 03) |
| Truncated at 384 tokens | 5 | Spans list grows by copying whole evidence lines |
| Malformed JSON | 3 | Copied lines without commas between them |
| Invalid status words (`supports`/`contradicts`/`neutral`) | 2 | The evidence-line stance vocabulary |
| Contract-valid | 6/16 | |

**Root cause:** none of the 1,622 training rows contains an evidence line. All training cases are rendered as a case-material
note plus plain text, with `<evidence>` set to "(none beyond the case material)". At inference, the Phase 4 prompt put the rules
engine's machine-formatted lines into `<evidence>`, which is out of distribution. The only fully clean output (demo 06) is the case
whose evidence block was empty.

**Base:** 12/16 empty (immediate end-of-sequence) and 4/16 prompt echoes. This is expected for a pretrained, non-chat model
under a chat template it was never trained on.

**Case 01 (high-risk model output, no escalation):** the model's four "quotes" were source tags that do not occur in the job
text or the recruiter message, so all were discarded (E1), and the high-risk label had no grounded mechanism (E1/E6). The
explanation claimed "a request for money or sensitive credentials", which the case does not contain. **The guard was right.**

**Case 01's 242 s:** the same case took 42 s in the smoke test. In the end-to-end run it was the first investigation, so it paid
the lazy cold model load (about 200 s) plus generation.

**Low tokens/s:** reserved VRAM exceeded physical VRAM (12.98 vs 7.96 GiB). On Windows, the driver backs the excess with shared
system RAM, so GPU memory traffic crosses PCIe. Unmerged float32 LoRA on 238 modules adds overhead on top: trained ran at
about 60–70% of base speed. The profile stage measures both.

## 3. Fixes implemented (tested on CPU; GPU effect pending)

| Fix | Where |
|---|---|
| **Training-aligned prompt** (default): submitted facts and user-reported checks as plain case material, the evidence block exactly as in training, recruiter e-mail included. The old format is still selectable and recorded on every output | `inference.build_prompt`, `RECRUITSHIELD_PROMPT_FORMAT` |
| **VRAM cap** (`set_per_process_memory_fraction(0.92)`) and `empty_cache()` after load, so the allocator cannot spill to shared memory | `LocalPeftAdvisor.load` |
| **No CPU offload**: `device_map={"": 0}` instead of `auto`; the profile reports any offloaded module | same |
| **Persistent model, preloaded at server start** (`RECRUITSHIELD_ADAPTION_PRELOAD=1`); investigations are already asynchronous (202 + polling) | `api/main.py` |
| **Timeout cancels GPU work** at the next token instead of letting it run on behind later requests (tested) | `pipeline._advise_with_timeout`, `advisor.cancel` |
| **Generation lock** (one generation at a time) and thread-safe single load | `LocalPeftAdvisor` |
| **Cheaper stop check**: full JSON-closure check only after a `}` token | same |
| **No base generation in normal use**: the app only runs the trained model; `phase4_e2e.py` runs base only with `--with-base` | `scripts/phase4_e2e.py` |
| Optional JSON prefill (`{"risk_category": "`), an identical format constraint for both systems, returned as part of the output. Off unless chosen on dev | `RECRUITSHIELD_JSON_PREFILL` |
| EMSCAD baseline artifact copied to the laptop (same file, sha256 `0e4bdefe…`) | `models/baseline/` (gitignored) |
| Defect classifier: diagnostic only, never repairs | `ml/.../model_eval/defects.py` |

**Not done, by design:**
- **Grammar-constrained decoding.** The defects come from the input format, not from free decoding. A grammar library would add a Windows dependency and per-token cost under a deadline. Revisit if contract-valid stays low after the prompt fix.
- **Normalising `supports` → `supported`.** That would silently repair model output; invalid outputs stay invalid.

## 4. Pending (needs the GPU, about 30–60 min): `scripts\phase4b_run.ps1 -QuickDev`

1. **Profile:** load time, device map and offload, VRAM, prefill, trained-vs-base decode tok/s, GPU utilisation, power, clocks.
2. **Dev comparison** (dev cases only; `-QuickDev` = 6 unseen + 6 hard negatives): training-aligned vs evidence-lines. Measures contract validity, label correctness, hybrid correctness and verdict changes.
3. **Frozen subset** with the configuration chosen by the pre-registered rule on dev: 20 unseen mechanisms, 20 hard negatives and 10 missing-evidence cases, base and trained. Scored as PARTIAL.
4. **End-to-end demo** with the model loaded once (load time reported separately).

## 5. Submission readiness

| Item | Status |
|---|---|
| Genuine Adaption-trained model running on the RTX 5050 | **Yes** (Phase 4) |
| Trained model changes a verdict with grounded evidence in the demo | **Yes**, case 06 |
| Guard blocks hallucinated escalation | **Yes**, case 01 |
| Reliable structured output | **No**: 6/16 valid under the Phase 4 prompt; fix pending GPU measurement |
| Demo latency | 35–110 s per case at 3.4–3.9 tok/s, plus a ~200 s cold load (now removable with preload); fix pending measurement |
| Unseen-mechanism and hard-negative evaluation | Not yet run |
| Full 132-case benchmark | Not run (deadline priority) |

**Verdict: CONDITIONAL.** Demonstrable now with honest labelling: case 06 shows a real model-driven, evidence-grounded
escalation, and case 01 shows the guard. Not ready to claim model accuracy: there are no representative model results yet.
`v0.3.0` remains the fallback release.
