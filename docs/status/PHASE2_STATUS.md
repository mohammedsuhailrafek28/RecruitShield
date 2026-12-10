# Phase 2 status — validation and model integration

Date: 2026-12-11. Every number below was produced by code in this repository and can be regenerated. Synthetic
benchmark results and real-world EMSCAD results are reported separately and must not be combined.

## 1. EMSCAD acquisition — DONE
- Source: Kaggle re-distribution `shivamb/real-or-fake-fake-jobposting-prediction`, licence shown on the page:
  **CC0: Public Domain**; credits the University of the Aegean EMSCAD. The original site failed TLS certificate
  validation in the browser. Downloaded in the built-in browser after the owner signed in; copied from Downloads.
- `archive.zip` SHA-256 `f16bb321da9fb38afb9a028a63a7d9d480889beda9342735927f00f4b2bd15ec`;
  `fake_job_postings.csv` SHA-256 `59253295129d8b6a27607f9904f7d4ddf4dbb0ee35e079c7eb51b58b5e62bf60`, 50,061,601 bytes.
- 17,880 rows, 866 fraudulent (4.84%) — matches the published counts. Manifest: `data/raw/MANIFEST.json`.

### Audit (`reports/emscad/audit.*`)
- 2,888 rows in 757 exact-duplicate text groups (no label conflicts); 123,262 near-duplicate description pairs
  (Jaccard ≥ 0.8), 46 with conflicting labels.
- Strong shortcut features: `company_profile` missing in 67.8% of fraudulent vs 16.0% of legitimate ads;
  `has_company_logo` 32.7% vs 81.9%.
- Geography: 10,656 US, 2,384 GB, … only 276 IN — transfer to Indian recruitment is untested.

### Splits (`reports/emscad/splits_report.json`)
4,411 groups (largest 726 — aggressive grouping via shared company profiles). Train 12,534 / validation 2,673 /
test 2,673 rows (626 / 120 / 120 fraudulent). Leakage checks: 0 groups, 0 exact texts, 0 near-duplicate pairs span splits.

### Baselines — real-world, grouped split (`reports/emscad/baselines.*`)
Hyperparameters and threshold chosen on validation only; test scored once.

| Model | Split | Precision | Recall | F1 | PR-AUC | ROC-AUC | FPR | TN/FP/FN/TP |
|---|---|---|---|---|---|---|---|---|
| A: word TF-IDF + LogReg (C=1) | validation | 0.718 | 0.700 | 0.709 | 0.681 | 0.948 | 0.013 | 2520/33/36/84 |
| A | **test** | 0.791 | 0.600 | 0.683 | **0.680** | 0.816 | 0.007 | 2534/19/48/72 |
| B: word+char TF-IDF + calibrated LinearSVC (C=0.05) | validation | 0.717 | 0.717 | 0.717 | 0.724 | 0.949 | 0.013 | 2519/34/34/86 |
| B | **test** | 0.612 | 0.617 | 0.614 | **0.654** | 0.791 | 0.018 | 2506/47/46/74 |

B was deployed (higher validation PR-AUC) but scores lower than A on test — reported as is; no re-selection on test.

### Leakage diagnostic: grouped vs ordinary random split (model A, same procedure)
| Scheme | Test precision | Test recall | Test F1 | Test PR-AUC |
|---|---|---|---|---|
| Grouped (leakage-resistant) | 0.791 | 0.600 | 0.683 | 0.680 |
| Random stratified 70/15/15 | 0.922 | 0.908 | 0.915 | 0.950 |
| **Δ (random − grouped)** | | | **+0.232** | **+0.270** |

2,194 of 2,682 random-split test rows have a near-duplicate/same-employer group mate in the training split.
Interpretation: much of the high EMSCAD performance commonly reported with random splits reflects template and
employer memorization. Caveat: company-profile grouping is deliberately strict (it simulates unseen employers),
so the grouped number is a conservative estimate.

## 2. Adaption dataset — AUDIT READY, EXPORT NOT YET PROVIDED
- Generation finished (ID `f799cb80-38bf-480b-abd9-31074cdad92f`, 1,000 rows). No API key and no export file
  were available to this session, so **no audit result exists yet**.
- `python -m recruitshield_ml.adaption_data.audit <export>` checks: schema, risk/dimension label validity and
  distributions, scenario distribution, counterfactual completeness, evidence-span accuracy, label consistency
  against deterministic indicators, exact/near duplicates (within vs across scenarios), synthetic provenance,
  language incl. Croatian detection, unsupported fraud/legitimacy conclusions and missing-evidence-as-fraud,
  real-entity mentions, and contamination with RECRUIT-BENCH v1. It never modifies the source (hash before/after)
  and writes `data/adaption/validated/` (accepted set, rejects with reasons, Adaption upload CSV, optional group splits, report).
- AutoScientist requirements re-verified from official docs: SFT ≥ 1,000 effective rows; augmented rows count;
  `datasets.augment(estimate=True)` quotes cost without running. Any rejected row puts the set under the minimum.

## 3. RECRUIT-BENCH v1 — synthetic, frozen (SHA-256 `9350485702541d0f…`, committed in `ba0913e` before evaluation)
132 fictional cases. Rules engine (`reports/recruit_bench_v1/rules-v0.1.json`; identical on current code, `rules-v0.2.json`):

| Metric | Result |
|---|---|
| Overall case pass | 110 / 132 (83.3%) |
| Recruiter impersonation / hard negatives / missing / conflicting | 24/24 · 20/20 · 10/10 · 10/10 |
| Copied-source / counterfactual | 23/24 · 23/24 |
| **Unseen fraud mechanisms flagged (high or review)** | **0 / 20** |
| Source-duplication invariance | 7 / 8 copy pairs |
| Independent sources not merged (controls) | 4 / 4 |
| Must-not-change controls (salary, WhatsApp, no-fee notice) | 3 / 3 |
| Identity separation (company+vacancy supported ⇒ recruiter/authorization not) | 24 / 24 |
| Support-transfer violations | 0 |
| Abstention on missing evidence / fraud verdicts on missing evidence | 10/10 · 0/10 |
| False abstention on fully corroborated cases | 0 / 32 |
| Coverage / risk accuracy on answered | 69/132 · 68/69 |
| Counterfactual pair consistency | 11 / 12 |
| Explanation grounding | 132 / 132 |
| Hard-negative false escalation | 0 / 20 |

Failures are genuine: (1) copies declaring a shared feed id are not linked to the un-annotated original listing;
(2) recruiter/authorization confirmed while the vacancy is unresolved yields "no major indicators".
The EMSCAD baseline, run as a diagnostic channel on the same texts, labels 1/20 unseen-mechanism cases
fraud-like (`baseline_ml_emscad_channel.json`) — strong domain shift. This 0/20 gap is the target for the trained model.

## 4. Windows validation — NOT EXECUTED (platform access)
Computer use on this machine grants terminals and the Windows shell (File Explorer, Run) in click-only mode and
routes shell commands away from the desktop, so the PowerShell scripts could not be started from this session.
The owner was away. Prepared: `scripts/windows-validate.cmd` (one double-click) runs setup, all gates, EMSCAD,
the benchmark, production servers with API and error-handling smoke tests (422/404/413/malformed JSON), and live
checks, logging to `reports/windows/`. Python 3.10 compatibility was verified on the linked computer's Linux shell
(Phase 1). **No Windows result is claimed.**

## 5. Live providers
Public responses were captured on the owner's real network through the built-in browser for **Discord, GitLab and
Airbnb** (official sites, robots.txt, careers paths, RDAP, Greenhouse boards; Stripe skipped: site approval needed)
and replayed through the provider code (`backend/tests/test_live_replay.py`, `reports/live/replay_results.json`):

| Company | Real posting | Company | Vacancy (real title) | Vacancy (made-up title) | Notes |
|---|---|---|---|---|---|
| Discord | Data Engineer | supported | supported (Greenhouse) | insufficient_evidence | careers page JS-rendered → neutral, not contradiction |
| GitLab | Associate Backend Engineer | supported | supported (Greenhouse) | insufficient_evidence | `/careers` Cloudflare challenge → restricted; `/jobs` is a user profile (now rejected) |
| Airbnb | Communications Manager, Trust | supported | supported (Greenhouse) | insufficient_evidence | `airbnb.com` → `airbnb.co.in` geo-redirect, annotated as same-brand |

Fixes from live observation: careers pages must present themselves as such; `careers.<domain>`/`jobs.<domain>`
tried; cross-domain redirects annotated. **Known residual false positive:** `gitlab.com/career` (a repository
titled "career · GitLab") passes the heuristic. The Python fetcher itself has not run against the live internet
(the build environments' allow-lists block these hosts); `scripts/live_provider_check.py` does this on Windows.

## 6. Security tests (`backend/tests/test_retrieval_safety.py`, 42 tests, all passing)
Rejected: file/ftp/gopher schemes, URL credentials, non-80/443 ports, IPv4/IPv6 literals, legacy numeric hosts
(`127.1`, `169.254`, `0x7f.1`, `2130706433`), internal suffixes, names resolving to loopback/private/link-local/
metadata/CGNAT/IPv4-mapped addresses (and mixed answers); redirect to metadata endpoint blocked before
connecting; redirect to a privately resolving name blocked; redirect loops bounded; DNS-rebinding defeated by IP
pinning (one resolution per hop, SNI = hostname); oversize (header and streamed) and disallowed content types
rejected; IP-literal company domains blocked visibly; prompt-injection text flagged; sites that don't name the
company are not treated as official; missing vacancy stays unresolved end-to-end. A real bug was found and fixed
during this work: shorthand numeric hosts passed the IP-literal check and the OS resolver turned them into addresses.

## 7. Model integration — PREPARED, BLOCKED ON TRAINING
- Evidence-constrained fusion (ADR-0009): the trained model changes the final category only with grounded spans,
  cannot de-escalate evidence, cannot create support, preserves abstention; every effect logged in `risk.model_influence`
  (`tests/test_model_fusion.py`, 10 tests with hand-built advice objects).
- PEFT LoRA loader (`adaption/inference.py`) per the standard Hugging Face API; unverified until a checkpoint exists.
- Blockers: (1) export file for audit; (2) owner authorization + credit quote for `autoscientist.create`;
  (3) base-model choice ≤ 4B for the owner's RTX 5050 8 GB; (4) the training prompt format must be mirrored in
  `RECRUITSHIELD_PROMPT_TEMPLATE`; (5) Adaption does not document serving downloaded checkpoints.

## Acceptance decisions
| Item | Decision |
|---|---|
| P0 EMSCAD acquisition, registration, baselines, leakage diagnostic | **PASS** |
| P0 Adaption dataset validation | **PARTIAL** — tooling tested; real export not yet available |
| P0 AutoScientist requirements verified | **PASS** |
| P0 RECRUIT-BENCH v1 (≥120, frozen, separate) | **PASS** (132 cases); unseen-mechanism detection **FAIL** for rules (0/20) |
| P0 Windows validation | **BLOCKED** — terminal/shell control not permitted; script ready |
| P1 Live providers ≥ 3 companies | **PARTIAL** — real responses for 3 companies replayed; live Python fetch pending Windows run |
| P1 Retrieval safety | **PASS** |
| P1 Inference readiness / meaningful model use | **PARTIAL** — fusion path implemented and tested; no trained model |
| No paid Adaption job launched | **PASS** |
