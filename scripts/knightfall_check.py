"""KNIGHTFALL executable contingency checks (no GPU, no network). Exercises the fallbacks instead of only documenting them.

    python scripts/knightfall_check.py          -> reports/knightfall/check.json, exit 1 if any check fails

B  trained model fails to load      -> investigation completes on rules; trained channel unavailable, no label, no fake verdict
C  GPU / checkpoint unavailable     -> rules-only mode, clearly labelled; /api/models/status says not configured
D  short live demo case exists      -> demo case 06 prompt is short (training-aligned) and the rules-only answer is ready as fallback
E  internet unavailable             -> all six demo cases complete with every network call failing
F  release states preserved         -> fallback tags exist and point where the release docs say
H  recovery manifest present        -> docs/status/RECOVERY_MANIFEST.md
(A, the frontend gate, is run separately: python scripts/frontend_gate.py frontend --skip-install)
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
OUT = ROOT / "reports" / "knightfall" / "check.json"
DEMO = sorted((ROOT / "demo" / "cases").glob("*.json"))


def _client(tmp: Path):  # noqa: ANN202
    from fastapi.testclient import TestClient

    from recruitshield.api import main
    from recruitshield.storage.db import Store

    main.set_store(Store(tmp / "kf.sqlite3"))
    return TestClient(main.app)


def _run(c, req: dict) -> dict:  # noqa: ANN001
    r = c.post("/api/investigations", json=req)
    assert r.status_code == 202, r.text
    return c.get(f"/api/investigations/{r.json()['investigation_id']}").json()


def check_b(tmp: Path) -> dict:
    from recruitshield.adaption import inference

    bad = tmp / "broken_ckpt"
    bad.mkdir()
    (bad / "adapter_config.json").write_text(json.dumps({"base_model_name_or_path": "does-not-exist/model", "peft_type": "LORA", "r": 32}))
    (bad / "adapter_model.safetensors").write_bytes(b"not a tensor file")
    os.environ["RECRUITSHIELD_ADAPTION_CHECKPOINT"] = str(bad)
    os.environ["RECRUITSHIELD_ADAPTION_BASE_MODEL"] = "does-not-exist/model"
    os.environ["HF_HUB_OFFLINE"] = "1"
    inference.configured_advisor.cache_clear()
    try:
        inv = _run(_client(tmp), json.loads(DEMO[2].read_text(encoding="utf-8"))["request"])
    finally:
        for k in ("RECRUITSHIELD_ADAPTION_CHECKPOINT", "RECRUITSHIELD_ADAPTION_BASE_MODEL"):
            os.environ.pop(k, None)
        inference.configured_advisor.cache_clear()
    ch = next((m for m in inv["models"] if m["inference_mode"] == "adaption_trained"), None)
    ok = inv["status"] == "completed" and inv["risk"]["decided_by"] == "rules" and ch is not None and not ch["available"] and ch["label"] is None
    return {"ok": ok, "status": inv["status"], "decided_by": inv["risk"]["decided_by"], "trained_channel": ch}


def check_c(tmp: Path) -> dict:
    from recruitshield.adaption import inference

    os.environ.pop("RECRUITSHIELD_ADAPTION_CHECKPOINT", None)
    os.environ.pop("RECRUITSHIELD_ADAPTION_MODE", None)
    inference.configured_advisor.cache_clear()
    c = _client(tmp)
    status = c.get("/api/models/status").json()
    inv = _run(c, json.loads(DEMO[0].read_text(encoding="utf-8"))["request"])
    ch = next((m for m in inv["models"] if m["inference_mode"] == "adaption_trained"), None)
    ok = (not status["adaption"]["trained_model"]["available"] and inv["status"] == "completed" and ch is not None and not ch["available"]
          and inv["risk"]["decided_by"] == "rules")
    return {"ok": ok, "status_detail": status["adaption"]["trained_model"]["detail"], "decided_by": inv["risk"]["decided_by"],
            "category": inv["risk"]["category"]}


def check_d() -> dict:
    from recruitshield.adaption.inference import build_prompt
    from recruitshield.assessment.pipeline import run_investigation
    from recruitshield.core.schemas import InvestigationRequest

    case = json.loads((ROOT / "demo" / "cases" / "06_model_contribution_pending.json").read_text(encoding="utf-8"))
    req = InvestigationRequest.model_validate(case["request"])
    p = build_prompt(req, "")
    rules = run_investigation(req, use_model=False)
    words = len(p.split())
    return {"ok": words < 400 and rules.status == "completed", "prompt_words": words, "rules_only_category": rules.risk.category if rules.risk else None,
            "recorded_trained_result": "reports/demo/phase4/summary.json (case 06: rules insufficient_evidence -> hybrid high_risk_indicators)"}


def check_e(tmp: Path) -> dict:
    import httpx

    real_send = httpx.Client.send

    def offline(self, request, **kw):  # noqa: ANN001, ANN003
        raise httpx.ConnectError("network disabled by KNIGHTFALL check", request=request)

    from recruitshield.assessment.pipeline import run_investigation
    from recruitshield.core.schemas import InvestigationRequest

    httpx.Client.send = offline  # type: ignore[method-assign]  # every outbound HTTP call fails (the pipeline is what the API runs)
    try:
        res = []
        for p in DEMO:
            req = json.loads(p.read_text(encoding="utf-8"))["request"]
            inv = run_investigation(InvestigationRequest.model_validate({**req, "live_providers": True}), use_model=False)  # live lookups requested
            base = run_investigation(InvestigationRequest.model_validate({**req, "live_providers": False}), use_model=False)
            res.append({"case": p.stem, "status": inv.status, "category": inv.risk.category if inv.risk else None,
                        "same_as_offline_mode": (inv.risk.category if inv.risk else None) == (base.risk.category if base.risk else None),
                        "provider_statuses": sorted({r.status.value for r in inv.provider_runs})})
    finally:
        httpx.Client.send = real_send  # type: ignore[method-assign]
    # failed lookups must never change a verdict (missing evidence is not evidence)
    return {"ok": all(r["status"] == "completed" and r["same_as_offline_mode"] for r in res), "cases": res}


def check_f() -> dict:
    def ref(t: str) -> str | None:
        r = subprocess.run(["git", "rev-list", "-n", "1", t], cwd=ROOT, capture_output=True, text=True)
        return r.stdout.strip()[:7] or None

    tags = {t: ref(t) for t in ("stable-fallback-v0.2", "v0.3.0", "dataset-final-049031fb")}
    return {"ok": all(tags.values()), "tags": tags}


def check_h() -> dict:
    p = ROOT / "docs" / "status" / "RECOVERY_MANIFEST.md"
    return {"ok": p.exists(), "path": str(p.relative_to(ROOT))}


def main() -> int:
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        results = {}
        for name, fn in (("B_model_load_failure", lambda: check_b(tmp / "b")), ("C_rules_only_mode", lambda: check_c(tmp / "c")),
                         ("D_short_live_case", check_d), ("E_offline", lambda: check_e(tmp / "e")), ("F_release_tags", check_f),
                         ("H_recovery_manifest", check_h)):
            (tmp / name[0].lower()).mkdir(exist_ok=True)
            t0 = time.time()
            try:
                results[name] = fn() | {"seconds": round(time.time() - t0, 2)}
            except Exception as exc:  # noqa: BLE001
                results[name] = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
            print(f"{'PASS' if results[name]['ok'] else 'FAIL'}  {name}")
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps({"time": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "results": results}, indent=2, default=str), encoding="utf-8")
    ok = all(r["ok"] for r in results.values())
    print(f"KNIGHTFALL CHECK: {'PASS' if ok else 'FAIL'} -> {OUT.relative_to(ROOT)}")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
