# Audit of the Phase 1 prototype (imported unchanged)

Source: `C:\Users\HAIL\Downloads\RecruitShield_phase1` (6 files). Files are byte-identical copies:

| file | SHA-256 |
|---|---|
| README.md | f0fbfd7e8ac4fb7b9ff6657796112031644ae9f7e43f5a18a703da2d408a57ef |
| adaption_prompt.txt | 12d12649158c115ce852a428b712d547d233fe8863baf2b63f8989c6b5e336b4 |
| app.py | 8bb2ed0909451623e75a98267dc5371faf1ba4936671afebb40f17549d7a4f03 |
| engine.py | a870734b56d549361a44bf3ded5d31914de9f5261d11239512b8e3793bf55e1e |
| index.html | c9430dc15252e6ba2ed929d981b2fc625bab9d13dc68312a71a551a67eb9a6b6 |
| test_engine.py | ca0c1003ec04195168681fba362fb314c7abe6d5ce72206c63e072666a58f3f7 |

## Findings
- Tests: 5/5 pass (`python -m unittest`).
- Honest framing: the README states it is rules-only with user-supplied evidence. Kept.
- Concepts reused: four claim dimensions, declared-origin counting, salary-is-context note, no-verdict vocabulary.
- **Bug**: evidence without a declared origin is silently dropped (`if o` filter), so a contradiction entered without an
  origin disappears (probe: one `contradicts` item with empty origin → status `unresolved`). Fixed in the new engine:
  every item is kept and becomes its own origin unless grouped.
- **Gap**: fee pattern misses common phrasings, e.g. "Kindly pay Rs 2000 for laptop verification" → `unresolved`.
  Covered by the new rules (regression test `test_fee_request_detected_including_legacy_gap`).
- **Gap**: origins are only user-declared; no duplicate/syndication detection. Replaced by M01 grouping.
- **Gap**: no claim-specific authority — a job-board "supports" counted the same as an official page.
- **Gap**: salary comparison assumes monthly INR, no period/currency/context normalization.
- **False positive**: no negation handling — "No registration fee is required at any stage." → `high_risk_indicator`
  (verified probe). The new rules skip negated fee statements (regression test `test_negated_fee_statement_is_not_flagged`).
- **Gap**: no persistence and no evidence providers.
- `adaption_prompt.txt` asks for 100 pilot examples; the actual Adaption job requested 1,000.

Decision: keep as historical reference under `legacy/`; do not extend it.
