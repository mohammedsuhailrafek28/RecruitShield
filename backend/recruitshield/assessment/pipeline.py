"""Investigation pipeline: claims -> providers -> fusion -> identity -> risk."""

from __future__ import annotations

import os
import re
import time
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor

import httpx

from ..adaption import adapter as adaption_adapter
from ..adaption import mock as adaption_mock
from ..adaption.inference import Advisor, configured_advisor
from ..core.claims import detect_signals, extract_claims
from ..core.schemas import (
    Dimension,
    Evidence,
    Investigation,
    InvestigationRequest,
    ModelAdvice,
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
from .model_fusion import integrate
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
    advisor: Advisor | None = None,
    use_model: bool = True,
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
        advisor = (advisor if advisor is not None else _default_advisor()) if use_model else None
        advice = None
        if advisor is not None:
            step("model", "running", advisor.source)
            try:
                advice = _advise_with_timeout(advisor, req, _evidence_summary(inv))
            except TimeoutError:
                inv.models.append(ModelOutput(inference_mode=advisor.source, available=False,
                                              detail=f"Model call timed out after {MODEL_TIMEOUT_S:g}s; the rules-based assessment stands."))
            except Exception as exc:  # noqa: BLE001 - model failure must not break the investigation
                inv.models.append(ModelOutput(inference_mode=advisor.source, available=False, detail=f"Model call failed: {type(exc).__name__}: {_scrub(str(exc))}"))
            else:
                inv.models.append(_advice_output(advice))
            step("model", "done", advisor.source)
        else:
            inv.models.append(adaption_adapter.trained_model_output())

        rules_risk = assess_risk(inv.signals, inv.identity, inv.contradictions, inv.salary)
        inv.risk = integrate(rules_risk, inv.identity, advice, f"{req.job_text}\n{req.recruiter_message}")
        inv.recommended_steps = recommended_steps(inv.identity, inv.signals)
        inv.explanations = _explain(inv)
        inv.limitations = LIMITATIONS + ([] if req.live_providers else ["Live lookups were disabled: only submitted material and user-reported evidence were assessed."])
        inv.status = "completed"
        step("assessment", "done", inv.risk.category)
    except Exception as exc:  # noqa: BLE001
        inv.status, inv.error = "failed", f"{type(exc).__name__}: {_scrub(str(exc))}"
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


def _default_advisor() -> Advisor | None:
    if adaption_mock.enabled():
        return adaption_mock.MockAdvisor()
    return configured_advisor()


MODEL_TIMEOUT_S = float(os.environ.get("RECRUITSHIELD_MODEL_TIMEOUT_S", "120"))
_MODEL_POOL = ThreadPoolExecutor(max_workers=1, thread_name_prefix="rs-model")  # one generation at a time


_PATH = re.compile(r"(?:[A-Za-z]:\\|/)(?:[^\s'\"<>|:]+[\\/])+[^\s'\"<>|:]*")


def _scrub(msg: str) -> str:
    """API responses must not leak local filesystem paths (user names, folder layout) from model/library errors."""
    return _PATH.sub("<path>", msg)[:300]


def _advise_with_timeout(advisor: Advisor, req: InvestigationRequest, summary: str) -> ModelAdvice:
    """A hung or very slow generation must not block the investigation. The worker thread cannot be killed, so a timed-out
    generation is asked to stop at its next token (advisor.cancel); the single-worker pool keeps later calls from piling onto the GPU."""
    fut = _MODEL_POOL.submit(advisor.advise, req, summary)
    try:
        return fut.result(timeout=MODEL_TIMEOUT_S)
    except TimeoutError:
        cancel = getattr(advisor, "cancel", None)
        if callable(cancel):  # stop the GPU work at the next token instead of letting it run on behind later requests
            cancel()
        raise


_CHANNEL_DETAIL = {
    "adaption_trained": "LoRA adapter loaded from RECRUITSHIELD_ADAPTION_CHECKPOINT (must be an Adaption AutoScientist export; "
                        "verify with scripts/verify_checkpoint.py). Advice is applied under evidence constraints (see risk.model_influence).",
    "base_unadapted": "Unadapted base model (NOT Adaption-trained), served under the identical contract for comparison only.",
}


def _advice_output(advice: ModelAdvice) -> ModelOutput:
    if advice.source == adaption_mock.MOCK_MODE:
        return adaption_mock.as_output(advice)
    warnings = [] if advice.parse_ok else ["Model output could not be parsed."]
    if advice.parse_ok and advice.contract_errors:
        warnings.append("Output deviates from the inference contract: " + "; ".join(advice.contract_errors[:3]))
    # the channel is named by the advisor that produced it, never assumed to be the trained model
    return ModelOutput(inference_mode=advice.source, available=advice.parse_ok, label=advice.risk_label, score=advice.confidence,
                       detail=_CHANNEL_DETAIL.get(advice.source, f"Model channel '{advice.source}'."), warnings=warnings)


def _evidence_summary(inv: Investigation) -> str:
    lines = []
    for e in inv.evidence[:40]:
        dim = e.dimension.value if e.dimension else "context"
        lines.append(f"- [{e.source_type.value}/{e.verification_status.value}] {dim}: {e.stance.value} — {e.supporting_text[:200]}")
    return "\n".join(lines)
