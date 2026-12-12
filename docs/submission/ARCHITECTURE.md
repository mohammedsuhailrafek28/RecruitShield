# Architecture

```
 Browser ── Next.js 16 (frontend-stitch, :3100) ──/api/* rewrite──► FastAPI (:8000) ──► SQLite (investigations)
             landing (Three.js, lazy)                               │
             workspace / evidence / relationships /                 ▼
             decision / report / archive / research          Investigation pipeline (background task)
                                                              claims → providers → fusion → identity → risk → model fusion
                                                                                                        │
                                                                         rules decide ◄─────────────────┤
                                                                         EMSCAD baseline (context only) │
                                                                         Gemma 3 4B PT + Adaption LoRA ─┘ (local GPU, 4-bit)
```

## Request lifecycle

1. **`POST /api/investigations`** receives a job text and/or recruiter message, plus optional company, domain, vacancy,
   recruiter details and user-reported evidence.
   - Limits: 413 for oversize input, 422 for empty input, 429 when too many investigations are active.
   - It returns `202 {investigation_id, status: "pending"}` and runs the pipeline as a background task.
2. **Claims** (`core/claims.py`): company name, vacancy title and location are extracted, together with mechanism
   signals such as fees, credential requests and payment redirection.
3. **Providers** (`providers/`): each source returns an explicit status: `success`, `no_evidence`, `unavailable`,
   `access_restricted`, `not_configured` or `skipped`.
   - Live lookups (official site, careers page, Greenhouse/Lever boards, RDAP, DNS) are **opt-in per investigation**.
   - They run behind an SSRF guard: global-address check, IP pinning, re-validated redirects, size, type and time caps.
   - LinkedIn and Naukri are never fetched, so the user enters what they observed there by hand.
4. **Evidence fusion** (`evidence/origins.py`, `evidence/authority.py`): observations are grouped into **independent
   origins** using upstream ids, canonical URLs, near-duplicate text and declared dependencies. Copies cannot corroborate
   each other. Authority is claim-specific.
5. **Identity decomposition** (`identity/`): four dimensions are assessed separately (company existence, vacancy
   existence, recruiter identity, recruiter authorisation). Look-alike domains and other contradictions are detected
   and kept distinct from uncertainty. Support never transfers between dimensions.
6. **Selective risk assessment** (`assessment/selective.py`): there are four categories (high-risk indicators, review
   required, no major indicators observed, insufficient evidence), with explicit abstention, evidence coverage,
   uncertainty text and next steps.
7. **Model channels.** The pipeline calls these with a bounded timeout (`RECRUITSHIELD_MODEL_TIMEOUT_S`); on timeout the
   generation is cancelled and the rules result stands.
   - **EMSCAD baseline** (`ml/baseline.py`): word and character TF-IDF with a calibrated linear SVM, trained on real
     postings. Context only; never decides. If its optional dependencies are missing it reports "unavailable", and since
     `591fb0b` it can no longer fail an investigation.
   - **Trained model** (`adaption/inference.py`): Gemma 3 4B PT with the Adaption LoRA (r32, α64) in NF4 4-bit on the
     RTX 5050.
     - The prompt is training-aligned and the output is a structured contract (`adaption/contract.py`).
     - It is loaded once (optional preload) and runs one generation at a time.
8. **Model fusion** (`assessment/model_fusion.py`): safeguards E1–E6.
   - **E1:** every cited span must occur verbatim in the submitted material.
   - **E6:** a span must describe a suspicious mechanism (not negated) to raise risk.
   - **E3:** the model can never lower an evidence-based category.
   - **E4:** the model can never create support for a pillar (it cannot "verify" anyone).
   - **E2:** escalation is capped at "review required" when all four pillars are independently supported.
   - Every applied or rejected effect is recorded in `risk.model_influence`, with the cited text.
9. **`GET /api/investigations/{id}`** returns the full record: progress steps, claims, evidence, provider runs,
   identity, contradictions, models, risk and limitations. The frontend polls it with backoff (1–8 s).

## Why a hybrid, and why this direction of authority

- On the measured subset, rules are precise but brittle: 0/20 on scams worded without their trigger vocabulary.
- The trained model generalises (19/20 alone) but quotes inexactly: only 34/139 of its quotes are verbatim.
- Letting the model **only escalate, only with verbatim mechanism quotes** gave 13/20 unseen catches with 0/20 false
  escalations and 13/13 correct changes.
- An escalation can always be checked by a person against the quoted text. A model "verification" could not be, so
  verification is never delegated to the model.

## Frontend

The frontend is in `frontend-stitch/`, built from the Google Stitch design export.

- **Pages:** landing; overview; new investigation (form limits mirror the server's); processing (real pipeline steps,
  no fake percentages); workspace; evidence (text-only rendering, http(s)-only links); relationship explorer (built only
  from recorded origin groups); decision comparison; printable report; case archive; demonstration cases; research
  (figures compiled at build time from committed reports, each with its source path); system status.
- **Landing page:** a Three.js kinetic atrium with nine stair assemblies on a shared spine.
  - Collision-free at every scroll position, checked by tests.
  - Renders on demand, is lazy-loaded only on `/`, and falls back to a static drawing on mobile, without WebGL or after a
    lost context.
- **Quality checks:** axe-core finds 0 WCAG 2.1 AA violations on all 12 routes.

## Deployment shape

The system is single-machine and offline-capable:

- one uvicorn process holding the model;
- one Next.js server proxying `/api/*` to it;
- no credentials in the browser bundle and no outbound calls unless live lookups are enabled;
- startup through `scripts/start-release.ps1`, described in `docs/release/WINDOWS_STARTUP.md`.

The original `frontend/` and the tagged `v0.3.0` remain as fallbacks (KNIGHTFALL).
