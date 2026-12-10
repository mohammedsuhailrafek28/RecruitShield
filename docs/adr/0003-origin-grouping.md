# ADR-0003 — Origin grouping before fusion (M01)

Status: accepted

Evidence for one claim dimension is grouped with union-find before any counting. Merge reasons: same
`upstream_source_id` (case-insensitive), same canonical URL (scheme/`www`/tracking params/trailing slash removed),
identical normalized text, near-duplicate text (word 5-shingle Jaccard ≥ 0.6 or containment ≥ 0.85, only for
texts of ≥ 12 tokens so short boilerplate cannot merge origins), or explicit `depends_on`.

Search results never form origins. A group's authority is the maximum member authority for that claim; group
weights are combined with noisy-OR. Thresholds were chosen on designed fixtures and are recorded here so any change is deliberate.

Known limitations: paraphrased syndication below the threshold is counted twice; identical boilerplate longer
than 12 tokens across genuinely different postings could be merged.
