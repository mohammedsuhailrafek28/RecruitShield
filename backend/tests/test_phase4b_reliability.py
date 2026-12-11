"""Phase 4B/ENDGAME regression tests for defects found in the backend audit (no GPU, no network)."""

import json
import threading
import time

import pytest
from fastapi.testclient import TestClient

from recruitshield.api import main
from recruitshield.assessment import pipeline
from recruitshield.core.schemas import Investigation, InvestigationRequest, ModelAdvice
from recruitshield.storage.db import Store

GOOD = {"job_text": "Warehouse associate in Leeds.", "recruiter_message": "Please pay a registration fee of 500 to start."}


@pytest.fixture
def client(tmp_path):
    main.set_store(Store(tmp_path / "t.sqlite3"))
    return TestClient(main.app)


# D1 -------------------------------------------------------------- restart recovery
def test_restart_marks_interrupted_investigations_failed(tmp_path):
    db = tmp_path / "r.sqlite3"
    s1 = Store(db)
    req = InvestigationRequest.model_validate(GOOD)
    for iid, status in (("aaa", "pending"), ("bbb", "running"), ("ccc", "completed")):
        s1.create(Investigation(investigation_id=iid, status=status), req)
    s2 = Store(db)  # new process
    assert s2.recover_interrupted() == 2
    assert s2.get("aaa").status == "failed" and "restarted" in s2.get("aaa").error
    assert s2.get("bbb").status == "failed"
    assert s2.get("ccc").status == "completed" and s2.get("ccc").error is None
    assert s2.recover_interrupted() == 0  # idempotent


# D2 -------------------------------------------------------------- bounded requests
@pytest.mark.parametrize("patch,code", [
    ({"user_evidence": [{"dimension": "company_existence", "stance": "supports", "supporting_text": "x"}] * 51}, 413),
    ({"user_evidence": [{"dimension": "company_existence", "stance": "supports", "supporting_text": "x" * 10_001}]}, 413),
    ({"company_name": "c" * 2_001}, 413),
    ({"salary_references": [{"low": 1, "high": 2, "currency": "GBP", "period": "year"}] * 51}, 413),
    ({"job_text": "j" * 50_001}, 413),
    ({"job_text": "", "recruiter_message": ""}, 422),
])
def test_oversized_or_empty_requests_are_rejected(client, patch, code):
    r = client.post("/api/investigations", json={**GOOD, **patch})
    assert r.status_code == code, r.text


def test_normal_request_still_accepted(client):
    r = client.post("/api/investigations", json={**GOOD, "user_evidence": [{"dimension": "company_existence", "stance": "supports",
                                                                             "supporting_text": "Registered company."}] * 5})
    assert r.status_code == 202
    inv = client.get(f"/api/investigations/{r.json()['investigation_id']}").json()
    assert inv["status"] == "completed"


# D3 -------------------------------------------------------------- one advisor per process
def test_concurrent_first_requests_create_one_advisor(tmp_path, monkeypatch):
    from recruitshield.adaption import inference

    ck = tmp_path / "ckpt"
    ck.mkdir()
    (ck / "adapter_config.json").write_text(json.dumps({"base_model_name_or_path": "x/base"}))
    monkeypatch.setenv("RECRUITSHIELD_ADAPTION_CHECKPOINT", str(ck))
    inference.configured_advisor.cache_clear()
    got = []
    barrier = threading.Barrier(8)

    def call():
        barrier.wait()
        got.append(inference.configured_advisor())

    ts = [threading.Thread(target=call) for _ in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len({id(x) for x in got}) == 1 and got[0] is not None
    inference.configured_advisor.cache_clear()


# timeout -> cancel; GPU work serialized; fallback when the model is unavailable
class SlowAdvisor:
    source = "adaption_trained"

    def __init__(self, seconds):
        self.seconds, self.cancelled, self.active, self.max_active = seconds, threading.Event(), 0, 0
        self._l = threading.Lock()

    def cancel(self):
        self.cancelled.set()

    def advise(self, req, summary):
        with self._l:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        t0 = time.time()
        while time.time() - t0 < self.seconds and not self.cancelled.is_set():
            time.sleep(0.01)
        with self._l:
            self.active -= 1
        return ModelAdvice(source=self.source, parse_ok=True, risk_label="unresolved")


def test_timeout_cancels_generation_and_rules_stand(monkeypatch):
    monkeypatch.setattr(pipeline, "MODEL_TIMEOUT_S", 0.3)
    adv = SlowAdvisor(30)
    t0 = time.time()
    inv = pipeline.run_investigation(InvestigationRequest.model_validate(GOOD), advisor=adv)
    assert time.time() - t0 < 10
    assert inv.status == "completed" and inv.risk is not None
    assert adv.cancelled.wait(2)  # the GPU work was told to stop
    ch = next(m for m in inv.models if m.inference_mode == "adaption_trained")
    assert not ch.available and "timed out" in ch.detail


def test_concurrent_investigations_never_run_two_generations_at_once():
    adv = SlowAdvisor(0.2)
    req = InvestigationRequest.model_validate(GOOD)
    out = []
    ts = [threading.Thread(target=lambda: out.append(pipeline.run_investigation(req, advisor=adv))) for _ in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert len(out) == 4 and all(i.status == "completed" for i in out)
    assert adv.max_active == 1


class BrokenAdvisor:
    source = "adaption_trained"

    def advise(self, req, summary):
        raise OSError(r"C:\Users\HAIL\Downloads\recruitshield\models\adaption\38df1a96\adapter_model.safetensors: CUDA error")


def test_model_failure_falls_back_to_rules_without_leaking_paths():
    inv = pipeline.run_investigation(InvestigationRequest.model_validate(GOOD), advisor=BrokenAdvisor())
    assert inv.status == "completed" and inv.risk.decided_by == "rules"
    ch = next(m for m in inv.models if m.inference_mode == "adaption_trained")
    assert not ch.available and ch.label is None  # never a fake trained assessment
    assert "HAIL" not in ch.detail and "<path>" in ch.detail


def test_model_never_creates_verification(monkeypatch):
    """E4 end to end: a model claiming every dimension supported cannot make an unsupported dimension supported."""

    class Liar:
        source = "adaption_trained"

        def advise(self, req, summary):
            return ModelAdvice(source=self.source, parse_ok=True, risk_label="no_major_indicators",
                               dims={d: "supported" for d in ("company_existence", "vacancy_existence", "recruiter_identity", "recruiter_authorization")})

    inv = pipeline.run_investigation(InvestigationRequest.model_validate({"job_text": "Hiring now.", "recruiter_message": "Hi, interested?"}), advisor=Liar())
    assert all(d.status != "supported" for d in inv.identity)
    assert any("rejected" in n and "(E4)" in n for n in inv.risk.model_influence)


def test_server_startup_runs_recovery(tmp_path):
    s = Store(tmp_path / "s.sqlite3")
    s.create(Investigation(investigation_id="zzz", status="running"), InvestigationRequest.model_validate(GOOD))
    main.set_store(s)
    with TestClient(main.app) as c:  # lifespan startup
        assert c.get("/api/investigations/zzz").json()["status"] == "failed"


def test_missing_optional_dependency_in_baseline_never_fails_the_investigation(monkeypatch):
    """Phase 4B laptop defect: the EMSCAD artifact was present but pandas was not installed; every investigation with job
    text failed with ModuleNotFoundError. The research-only channel must degrade to 'unavailable' instead."""
    import builtins
    import sys

    from recruitshield.ml import baseline

    real_import = builtins.__import__

    def no_pandas(name, *a, **k):
        if name == "pandas" or name.startswith("pandas."):
            raise ModuleNotFoundError("No module named 'pandas'")
        return real_import(name, *a, **k)

    monkeypatch.delitem(sys.modules, "pandas", raising=False)
    monkeypatch.setattr(builtins, "__import__", no_pandas)
    monkeypatch.setattr(baseline, "_load", lambda: (object(), {"threshold": 0.5}))  # artifact present
    inv = pipeline.run_investigation(InvestigationRequest.model_validate(GOOD), use_model=False)
    assert inv.status == "completed" and inv.risk is not None
    ch = next(m for m in inv.models if m.inference_mode == "baseline_ml")
    assert not ch.available and "ModuleNotFoundError" in ch.detail and ch.label is None
