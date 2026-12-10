# ADR-0010 — Shared inference contract and the mechanism check (E6)

Status: accepted (Phase 2B)

**Contract.** `backend/recruitshield/adaption/contract.py` (version `rs-contract-1.0`) fixes the prompt template,
decoding settings (greedy, 384 new tokens) and output JSON schema. The same contract is used to build training
rows (`ml/.../adaption_data/transform.py`), to prompt the unadapted base model, and to prompt the trained model,
so evaluation differences come from weights alone. Evidence is placed in an `<evidence>` block marked as untrusted data.

**E6 mechanism check.** A model may only raise risk with a grounded span that (a) describes an actionable mechanism
(request or obligation involving money/value, codes/credentials, identity or bank documents, accounts, SIMs, devices,
purchases, installation or forwarding), (b) is directed at the candidate (second person, obligation word, imperative
opening, or passive obligation), and (c) is not negated. Harmless quotes ("we never charge any fee", "travel is
reimbursed", "interns receive a stipend paid by bank transfer") cannot escalate. The lexicon was developed on
development cases (`benchmark/dev_cases_v1`); its author also wrote RECRUIT-BENCH v1, which is a disclosed limitation
for any later model result on that benchmark. E1–E5 are unchanged.
