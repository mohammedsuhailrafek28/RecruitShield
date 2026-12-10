"""G09 backend side — API, storage, model-channel labelling and Adaption guards."""

from __future__ import annotations

import io
import json
import tarfile

import pytest
from fastapi.testclient import TestClient

from recruitshield.adaption import adapter, mock
from recruitshield.api import main
from recruitshield.storage.db import Store


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.delenv("RECRUITSHIELD_ADAPTION_MODE", raising=False)
    main.set_store(Store(tmp_path / "t.sqlite3"))
    return TestClient(main.app)


def test_health_and_model_status(client):
    assert client.get("/api/health").json()["status"] == "ok"
    st = client.get("/api/models/status").json()
    assert st["rules"]["decides_risk_category"] is True
    assert st["adaption"]["mode"] == "real" and st["adaption"]["trained_model"]["available"] is False


def test_investigation_roundtrip_persists_evidence(client):
    r = client.post("/api/investigations", json={
        "recruiter_message": "Pay registration fee of Rs 1500 via UPI. Contact hr.desk@gmail.com",
        "company_name": "Northwind Analytica", "company_domain": "northwind-analytica.example",
        "user_evidence": [{"dimension": "company_existence", "stance": "supports", "source_type": "official_website", "supporting_text": "About page"}],
    })
    assert r.status_code == 202
    iid = r.json()["investigation_id"]
    inv = client.get(f"/api/investigations/{iid}").json()
    assert inv["status"] == "completed"
    assert inv["risk"]["category"] == "high_risk_indicators"
    assert {p["step"] for p in inv["progress"]} >= {"claims", "fusion", "assessment"}
    assert main.store().evidence_count(iid) == len(inv["evidence"]) > 0
    assert client.get("/api/investigations").json()[0]["investigation_id"] == iid


def test_validation_and_not_found(client):
    assert client.post("/api/investigations", json={}).status_code == 422
    assert client.get("/api/investigations/nope").status_code == 404


def test_mock_mode_is_explicitly_labelled(client, monkeypatch):
    monkeypatch.setenv("RECRUITSHIELD_ADAPTION_MODE", "mock")
    iid = client.post("/api/investigations", json={"job_text": "pay fee"}).json()["investigation_id"]
    models = client.get(f"/api/investigations/{iid}").json()["models"]
    m = next(x for x in models if x["inference_mode"].startswith("adaption"))
    assert m["inference_mode"] == mock.MOCK_MODE and "MOCK" in m["warnings"][0]
    assert not any(x["inference_mode"] == "adaption_trained" for x in models)


def test_paid_training_is_blocked(monkeypatch):
    monkeypatch.setenv("ADAPTION_API_KEY", "pt_test")
    monkeypatch.delenv(adapter.PAID_GUARD_ENV, raising=False)
    with pytest.raises(adapter.PaidActionBlocked):
        adapter.launch_autoscientist("ds_1")
    with pytest.raises(adapter.PaidActionBlocked):
        adapter.launch_autoscientist("ds_1", i_authorize_credit_spend=True)


def test_no_credentials_needed_for_local_dev(monkeypatch):
    monkeypatch.delenv("ADAPTION_API_KEY", raising=False)
    with pytest.raises(adapter.AdaptionNotConfigured):
        adapter.dataset_status("ds_1")
    assert adapter.trained_model_output().available is False


def test_inspect_checkpoint_archive(tmp_path):
    p = tmp_path / "best-checkpoint.tgz"
    with tarfile.open(p, "w:gz") as tf:
        for name, data in {"ckpt/adapter_config.json": json.dumps({"base_model_name_or_path": "example/base", "peft_type": "LORA"}).encode(),
                           "ckpt/adapter_model.safetensors": b"\0", "ckpt/tokenizer.json": b"{}"}.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tf.addfile(info, io.BytesIO(data))
    info = adapter.inspect_checkpoint(p)
    assert info["is_lora_adapter"] and info["base_model"] == "example/base" and info["peft_type"] == "LORA"
