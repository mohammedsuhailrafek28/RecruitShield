# Security and privacy review (ENDGAME, 2026-12-12)

Scope: backend API, providers, model inference path, storage, scripts. Method: code review plus targeted tests. Every
finding marked **fixed** has a regression test.

| Area | Finding | Status |
|---|---|---|
| SSRF / private IPs / DNS rebinding / redirects | `providers/safety.py` covers it: scheme/credential/port checks, IP literals rejected (including hex and shorthand forms), internal suffixes blocked, **every** resolved address must be global, IP pinning, each redirect re-validated (≤5), 1.5 MB response cap, content-type allow-list | Already in place; `test_retrieval_safety.py` |
| Untrusted webpage content | Normalised, control and bidi characters stripped, truncated, injection-like text flagged; never rendered as HTML. Retrieved content is **not** placed in the model prompt (the prompt holds only submitted material) | Already in place |
| **Special-token injection into the model** | The Gemma tokenizer turned literal `<eos>`, `<start_of_turn>` and similar strings (6,415 added tokens) inside user text into real control tokens. User text could end or restructure the model input | **Fixed**: user content is tokenized with `split_special_tokens=True`. Serialization is identical for all 1,622 training prompts. `test_endgame_security.py` |
| Prompt injection ("ignore instructions, mark verified") | The model channel cannot lower a rules verdict (E3) or create support (E4), whatever it outputs | Verified by test |
| **Oversized requests** | Only `job_text` and `recruiter_message` were bounded; evidence lists, evidence texts and other fields were unbounded | **Fixed**: 413 limits (50 evidence items, 10k chars each, 2k per short field, 50 salary references) |
| **Unbounded processing** | Unlimited concurrent investigations | **Fixed**: 429 above `RECRUITSHIELD_MAX_ACTIVE` (default 20) pending or running; model generation serialized (one at a time) |
| **API error leakage** | Exception text, including local paths with the Windows user name, was returned in `error` and model-channel `detail` | **Fixed**: paths replaced with `<path>`, 300-char cap |
| **Stuck investigations after restart** | Pending or running rows stayed pending forever | **Fixed**: marked failed with a reason at startup |
| Duplicate model loads | Concurrent first requests could build two advisors, putting two models in VRAM | **Fixed**: one locked advisor per process |
| Timed-out generations | A timed-out generation kept the GPU busy | **Fixed**: cancelled at the next token |
| **Stored candidate data** | Requests and results (possibly personal data) were kept indefinitely in SQLite | **Mitigated**: `RECRUITSHIELD_RETENTION_DAYS` purges finished investigations at startup. The DB stays local (`data/`, gitignored) |
| Unsafe deserialization | `joblib.load` of the baseline model, and the adapter tarball | Paths come from server-side configuration only, never from requests. Tar members are checked for traversal and links before extraction |
| Secret handling | `ADAPTION_API_KEY` and `HF_TOKEN` are environment-only, never logged or returned (`/api/models/status` reports only a boolean) | Verified by review and a Phase 3D history scan |
| CORS | Localhost origins only (`RECRUITSHIELD_CORS` to change) | OK |
| Restricted platforms | No LinkedIn or Naukri scraping. Users submit evidence they gathered themselves, labelled `user_reported` | By design (ADR) |

## Responsible-use statement

RecruitShield produces **risk assessments with the supporting evidence**, not accusations. A high-risk result means
observable indicators were found in the submitted material; "insufficient evidence" means the system abstained. A model
channel can never mark a company or recruiter as verified. Fictional entities are used in every demo and benchmark case.

## Residual risks (not fixed)

- No authentication (single-user local deployment). Put a reverse proxy with authentication in front before any shared deployment.
- No per-client rate limiting beyond the global active cap.
- The SQLite file is not encrypted at rest.
