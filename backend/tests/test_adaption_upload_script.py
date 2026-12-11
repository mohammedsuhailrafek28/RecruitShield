"""Phase 3C: the upload script's flow against a stub client (no network, no key, no Adaption account touched)."""

import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("up", ROOT / "scripts" / "adaption_upload_final.py")
up = importlib.util.module_from_spec(spec)
spec.loader.exec_module(up)
pytest.importorskip("adaption")
pytestmark = pytest.mark.skipif(not up.FILE.exists(), reason="final dataset not built locally")


class _Model(SimpleNamespace):
    def model_dump(self):  # noqa: ANN201
        return dict(self.__dict__)


class _Stub:
    def __init__(self, existing=(), status="succeeded", rows=1622):  # noqa: ANN001
        self.calls = []
        ex, self_ = list(existing), self
        self.datasets = SimpleNamespace(
            list=lambda **kw: [SimpleNamespace(**e) for e in ex],
            upload_file=lambda path, **kw: (self_.calls.append(("upload_file", kw)), SimpleNamespace(dataset_id="ds_123", status="pending"))[1],
            wait_for_completion=lambda dsid, **kw: SimpleNamespace(status=status, row_count=rows, error_data=None),
            get=lambda dsid: SimpleNamespace(row_count=rows, kind="uploaded",
                                             configured_column_mapping=_Model(prompt="prompt", completion="completion", context=[])),
            adapt=lambda *a, **k: (_ for _ in ()).throw(AssertionError("adapt must never be called")))
        self.autoscientist = SimpleNamespace(create=lambda *a, **k: (_ for _ in ()).throw(AssertionError("training must never be launched")))


def test_upload_uses_raw_mode_and_verifies(monkeypatch, tmp_path):
    stub = _Stub()
    monkeypatch.setattr(up, "client", lambda: stub)
    monkeypatch.setattr(up, "OUT", tmp_path)
    up.upload()
    name, kw = stub.calls[0]
    assert kw == {"name": up.NAME, "processing_mode": "raw", "column_mapping": {"prompt": "instruction", "completion": "response"}}
    res = json.loads((tmp_path / "upload_result.json").read_text(encoding="utf-8"))
    assert res["dataset_id"] == "ds_123" and res["verified"] is True and res["row_count"] == 1622
    assert "api_key" not in json.dumps(res).lower().replace("api_key_set", "")


def test_upload_refuses_duplicate_and_flags_wrong_row_count(monkeypatch, tmp_path):
    monkeypatch.setattr(up, "OUT", tmp_path)
    monkeypatch.setattr(up, "client", lambda: _Stub(existing=[{"name": up.NAME, "dataset_id": "ds_old", "status": "succeeded", "row_count": 1622}]))
    with pytest.raises(SystemExit):
        up.upload()
    monkeypatch.setattr(up, "client", lambda: _Stub(rows=1500))
    up.upload()
    assert json.loads((tmp_path / "upload_result.json").read_text(encoding="utf-8"))["verified"] is False
