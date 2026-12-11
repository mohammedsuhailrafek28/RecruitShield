"""FastAPI application."""

from __future__ import annotations

import os
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from .. import __version__
from ..adaption import adapter as adaption_adapter
from ..adaption import mock as adaption_mock
from ..assessment.pipeline import run_investigation
from ..core.schemas import Investigation, InvestigationRequest
from ..ml import baseline
from ..storage.db import Store


@asynccontextmanager
async def _lifespan(_app: FastAPI) -> AsyncIterator[None]:
    _recover_interrupted()
    _preload_model()
    yield


app = FastAPI(title="RecruitShield API", version=__version__, lifespan=_lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.environ.get("RECRUITSHIELD_CORS", "http://localhost:3000,http://127.0.0.1:3000").split(","),
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

def _preload_model() -> None:
    """RECRUITSHIELD_ADAPTION_PRELOAD=1: load the trained model once, in the background, when the server starts, so the first
    investigation does not pay the cold load (Phase 4: ~200 s of case 01's 242 s). The API is usable meanwhile; an investigation
    that arrives during loading waits for it (bounded by RECRUITSHIELD_MODEL_TIMEOUT_S, after which the rules result stands)."""
    if os.environ.get("RECRUITSHIELD_ADAPTION_PRELOAD") != "1":
        return
    import threading

    from ..adaption.inference import configured_advisor

    adv = configured_advisor()
    if adv is not None and hasattr(adv, "ensure_loaded"):
        threading.Thread(target=adv.ensure_loaded, name="model-preload", daemon=True).start()


def _recover_interrupted() -> None:
    store().recover_interrupted()
    days = os.environ.get("RECRUITSHIELD_RETENTION_DAYS")
    if days:
        store().purge_older_than(float(days))


_store: Store | None = None
MAX_TEXT = 50_000
# Bounds on the rest of the request (Phase 4B audit: only job_text/recruiter_message were limited). Generous for real use,
# small enough to stop one request from exhausting memory/CPU. Enforced here so the OpenAPI contract is unchanged.
MAX_FIELD = 2_000
MAX_EVIDENCE_ITEMS = 50
MAX_EVIDENCE_TEXT = 10_000
MAX_SALARY_REFS = 50
MAX_ACTIVE = int(os.environ.get("RECRUITSHIELD_MAX_ACTIVE", "20"))  # pending+running investigations before new ones get 429


def _too_large(req: InvestigationRequest) -> str | None:
    if len(req.job_text) > MAX_TEXT or len(req.recruiter_message) > MAX_TEXT:
        return "Text too long"
    short = [req.job_url, req.company_name, req.company_domain, req.vacancy_title, req.vacancy_location, req.greenhouse_board, req.lever_company,
             req.recruiter.name, req.recruiter.email, req.recruiter.phone, req.recruiter.profile_url, req.salary.text]
    if any(x is not None and len(x) > MAX_FIELD for x in short):
        return f"A field exceeds {MAX_FIELD} characters"
    if len(req.user_evidence) > MAX_EVIDENCE_ITEMS:
        return f"Too many evidence items (max {MAX_EVIDENCE_ITEMS})"
    if any(len(e.supporting_text) > MAX_EVIDENCE_TEXT or len(e.source_url or "") > MAX_FIELD for e in req.user_evidence):
        return f"An evidence item exceeds {MAX_EVIDENCE_TEXT} characters"
    if len(req.salary_references) > MAX_SALARY_REFS:
        return f"Too many salary references (max {MAX_SALARY_REFS})"
    return None


def store() -> Store:
    global _store
    if _store is None:
        _store = Store()
    return _store


def set_store(s: Store) -> None:
    global _store
    _store = s


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


@app.get("/api/models/status")
def models_status() -> dict[str, object]:
    b = baseline.predict("")
    return {
        "rules": {"available": True, "decides_risk_category": True},
        "baseline_ml": {"available": b.available, "detail": b.detail},
        "adaption": {
            "mode": "mock" if adaption_mock.enabled() else "real",
            "sdk_installed": adaption_adapter.sdk_available(),
            "api_key_configured": bool(os.environ.get("ADAPTION_API_KEY")),
            "trained_model": adaption_adapter.trained_model_output().model_dump(),
        },
    }


def _run(investigation_id: str, req: InvestigationRequest) -> None:
    s = store()
    result = run_investigation(req, investigation_id=investigation_id, progress=s.update)
    s.update(result)


@app.post("/api/investigations", status_code=202)
def create_investigation(req: InvestigationRequest, background: BackgroundTasks) -> dict[str, str]:
    if (problem := _too_large(req)) is not None:
        raise HTTPException(413, problem)
    if not (req.job_text.strip() or req.recruiter_message.strip() or req.company_name or req.job_url):
        raise HTTPException(422, "Provide at least a job description, recruiter message, company name or job URL.")
    if store().active_count() >= MAX_ACTIVE:
        raise HTTPException(429, "Too many investigations in progress; try again shortly.")
    inv = Investigation(investigation_id=uuid.uuid4().hex[:16], status="pending")
    store().create(inv, req)
    background.add_task(_run, inv.investigation_id, req)
    return {"investigation_id": inv.investigation_id, "status": "pending"}


@app.get("/api/investigations/{investigation_id}", response_model=Investigation)
def get_investigation(investigation_id: str) -> Investigation:
    inv = store().get(investigation_id)
    if inv is None:
        raise HTTPException(404, "Not found")
    return inv


@app.get("/api/investigations")
def list_investigations() -> list[dict[str, str]]:
    return store().list()
