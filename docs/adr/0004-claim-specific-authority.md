# ADR-0004 — Claim-specific source authority

Status: accepted

Authority is defined per (source type, dimension) in `evidence/authority.py`, e.g. an official careers page is
strong for vacancy existence (0.95) but weak for recruiter authorization (0.3); a job board is 0.35 for vacancy
and 0.05 for authorization; a company confirmation obtained through an independently found official channel is
0.95 for recruiter identity and authorization. Self-assertions in the material under investigation have 0.

User-reported evidence is multiplied by 0.6; derived evidence carries its own documented weight. Entity-match
confidence, when assessed, multiplies authority.

These are ordinal design priors, not calibrated probabilities. Calibration requires labelled investigations,
which do not yet exist.
