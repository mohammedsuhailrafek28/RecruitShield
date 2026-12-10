"""Investigation pipeline: claims -> providers -> fusion -> identity -> risk."""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable

import httpx

from ..adaption import adapter as adaption_adapter
from ..adaption import mock as adaption_mock
from ..core.claims import detect_signals, extract_claims
from ..core.schemas import (
    Dimension,
    Evidence,
    Investigation,
    InvestigationRequest,
    ModelOutput,
    ProviderStatus,
    SourceType,
    utcnow,
)
from ..identity.contradictions import detect as detect_contradictions
from ..identity.decomposition import decompose
from ..identity.derived import conduct_evidence, recruiter_domain_evidence
from ..ml import baseline
from ..providers.base import InvestigationContext, ProviderOutput, finish
from ..providers.external import default_providers
from ..providers.safety import Resolver
from ..salary.normalize import compare_salary
from .selective import assess_risk, recommended_steps

ProgressFn = Callable[[Investigation], None]

LIMITATIONS = [
    "RecruitShield reports indicators and evidence; it does not determine that any real company or recruiter is fraudulent.",
    "Company domains are supplied by the user; the system does not independently establish which domain is official.",
    "LinkedIn and Naukri are not accessed automatically (platform terms); their evidence must be entered manually.",
    "User-reported evidence is not independently fetched and is down-weighted.",
    "Domain/near-duplicate heuristics can miss paraphrased syndication or merge unrelated boilerplate.",
    "Authority weights are documented design priors, not calibrated probabilities.",
]


def _rules_output(n_signals: int) -> ModelOutput:
    return ModelOutput(inference_mode="rules", available=True, label=None,
                       detail=f"Deterministic rules and evidence fusion ({n_signals} content signal(s)). Decides the risk category.")


def run_investigation(
    req: InvestigationRequest,
    *,
    investigation_id: str | None = None,
    client: httpx.Client | None = None,
    providers: list | None = None,  # type: ignore[type-arg]
    progress: ProgressFn | None = None,
    resolver: Resolver | None = None,
) -> Investigation:
    inv = Investigation(investigation_id=investigation_id or uuid.uuid4().hex[:16], status="running")

    def step(name: str, state: str, detail: str = "") -> None:
        inv.progress.append({"step": name, "state": state, "detail": detail, "at": utcnow()})
        if progress:
            progress(inv)

    own_client = client is None
    client = client or httpx.Client(follow_redirects=True)
    try:
        step("claims", "running")
        inv.claims = extract_claims(req)
        inv.signals = detect_signals(req.job_text, SourceType.USER_SUBMISSION) + detect_signals(req.recruiter_message, SourceType.RECRUITER_MESSAGE)
        step("claims", "done", f"{len(inv.claims)} claims, {len(inv.signals)} content signals")

        ctx = InvestigationContext(request=req, claims=inv.claims, client=client)
        if resolver is not None:
            ctx.resolver = resolver
        for p in providers if providers is not None else default_providers():
            step(f"provider:{p.name}", "running")
            if getattr(p, "live", False) and not req.live_providers:
                out = finish(p.name, ProviderStatus.SKIPPED, "Live lookups disabled for this investigation.", time.perf_counter())
            else:
                try:
                    out = p.run(ctx)
                except Exception as exc:  # noqa: BLE001 - a provider failure must never abort the investigation
                    out = ProviderOutput(finish(p.name, ProviderStatus.ERROR, f"{type(exc).__name__}: {exc}", time.perf_counter()).run)
            if ctx.blocked_log:
                out.run.detail += " | blocked: " + "; ".join(ctx.blocked_log)
                ctx.blocked_log.clear()
            inv.provider_runs.append(out.run)
            inv.evidence.extend(out.evidence)
            step(f"provider:{p.name}", out.run.status.value, out.run.detail)

        derived: list[Evidence] = recruiter_domain_evidence(inv.claims) + conduct_evidence(inv.signals)
        inv.evidence.extend(derived)
        _link_claims(inv)

        step("fusion", "running")
        inv.identity = decompose(inv.evidence)
        inv.contradictions = detect_contradictions(inv.claims, inv.evidence, inv.identity)
        inv.salary = compare_salary(req.salary, req.salary_references) if (req.salary.text or req.salary.amount_min is not None) else None
        step("fusion", "done")

        inv.models = [_rules_output(len(inv.signals)), baseline.predict(req.job_text)]
        if adaption_mock.enabled():
            inv.models.append(adaption_mock.predict(req.job_text + "\n" + req.recruiter_message))
        else:
            inv.models.append(adaption_adapter.trained_model_output())

        inv.risk = assess_risk(inv.signals, inv.identity, inv.contradictions, inv.salary)
        inv.recommended_steps = recommended_steps(inv.identity, inv.signals)
        inv.explanations = _explain(inv)
        inv.limitations = LIMITATIONS + ([] if req.live_providers else ["Live lookups were disabled: only submitted material and user-reported evidence were assessed."])
        inv.status = "completed"
        step("assessment", "done", inv.risk.category)
    except Exception as exc:  # noqa: BLE001
        inv.status, inv.error = "failed", f"{type(exc).__name__}: {exc}"
        step("assessment", "failed", inv.error)
    finally:
        if own_client:
            client.close()
    return inv


def _link_claims(inv: Investigation) -> None:
    by_dim: dict[Dimension, str] = {}
    for c in inv.claims:
        if c.dimension and c.dimension not in by_dim:
            by_dim[c.dimension] = c.claim_id
    for e in inv.evidence:
        if e.claim_id is None and e.dimension in by_dim:
            e.claim_id = by_dim[e.dimension]  # type: ignore[index]


def _explain(inv: Investigation) -> list[str]:
    ev = {e.evidence_id: e for e in inv.evidence}
    out: list[str] = []
    for d in inv.identity:
        cites = []
        for g in d.origin_groups:
            if g.authority > 0:
                e = ev[g.evidence_ids[0]]
                cites.append(f"[{e.evidence_id}] {e.source_type.value} ({e.stance.value}, authority {g.authority})")
        name = d.dimension.value.replace("_", " ")
        line = f"{name}: {d.status.replace('_', ' ')}"
        line += (" — " + "; ".join(cites)) if cites else " — no authoritative evidence."
        out.append(line)
    for s in inv.signals:
        where = s.source.value.replace("_", " ")
        out.append(f"Signal {s.kind} in {where}: \"{s.quote[:100]}\"")
    if inv.salary:
        out.append(f"Salary: {inv.salary.status.replace('_', ' ')}. {inv.salary.note}")
    return out
