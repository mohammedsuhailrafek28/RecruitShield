"""Phase 3A API contract tests: the committed OpenAPI contract matches the code, and every demo case returns every field
a frontend must render (contracts/frontend_fields_v1.json)."""

import importlib.util
import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from recruitshield.api import main
from recruitshield.storage.db import Store

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("api_contract", ROOT / "scripts" / "api_contract.py")
api_contract = importlib.util.module_from_spec(spec)
spec.loader.exec_module(api_contract)
FIELDS = json.loads((ROOT / "contracts" / "frontend_fields_v1.json").read_text(encoding="utf-8"))


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("RECRUITSHIELD_ADAPTION_MOCK", raising=False)
    main.set_store(Store(tmp_path / "t.db"))
    return TestClient(main.app)


def test_openapi_contract_has_not_drifted():
    committed = json.loads((ROOT / "contracts" / "openapi_v1.json").read_text(encoding="utf-8"))
    live = main.app.openapi()
    live["info"]["version"] = "contract-v1"
    assert json.loads(json.dumps(live, sort_keys=True)) == committed, \
        "API changed: re-run `python scripts/api_contract.py export` and review frontend impact"


def _run(client, req):
    r = client.post("/api/investigations", json=req)
    assert r.status_code == 202
    iid = r.json()["investigation_id"]
    for _ in range(100):
        inv = client.get(f"/api/investigations/{iid}").json()
        if inv["status"] in ("completed", "failed"):
            return inv
        time.sleep(0.05)
    raise AssertionError("investigation did not finish")


@pytest.mark.parametrize("case", sorted((ROOT / "demo" / "cases").glob("*.json")), ids=lambda p: p.stem)
def test_demo_cases_return_every_frontend_field(client, case):
    spec_ = json.loads(case.read_text(encoding="utf-8"))
    assert spec_["fictional"] is True
    inv = _run(client, spec_["request"])
    assert inv["status"] == "completed", inv.get("error")
    assert api_contract.missing_fields(inv, FIELDS) == []
    assert inv["risk"]["category"] in FIELDS["risk_categories"]
    assert {d["dimension"] for d in inv["identity"]} == {"company_existence", "vacancy_existence", "recruiter_identity", "recruiter_authorization"}
    assert all(m["inference_mode"] in FIELDS["inference_modes"] for m in inv["models"])
    trained = [m for m in inv["models"] if m["inference_mode"] == "adaption_trained"]
    assert trained and not trained[0]["available"]  # no checkpoint configured in tests: must say so, never pretend


def test_models_status_and_error_paths(client):
    st = client.get("/api/models/status").json()
    for path in FIELDS["models_status"]:
        assert api_contract.get_path(st, path), path
    assert client.post("/api/investigations", json={}).status_code == 422
    assert client.get("/api/investigations/nope").status_code == 404
    assert client.get("/api/health").json()["status"] == "ok"


def test_demo_case_urls_are_fictional():
    for case in (ROOT / "demo" / "cases").glob("*.json"):
        txt = json.loads(case.read_text(encoding="utf-8"))["request"]
        for ev in txt.get("user_evidence", []):
            assert ev.get("source_url", "").split("/")[2].endswith(".example"), ev["source_url"]
        email = (txt.get("recruiter") or {}).get("email")
        assert email is None or email.endswith(".example")
