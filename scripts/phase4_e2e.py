"""Phase 4 end-to-end run: the six demo cases through the real FastAPI app with the Adaption-trained model configured.

    .venv\\Scripts\\python scripts\\phase4_e2e.py

Each case is POSTed to /api/investigations and polled exactly as the frontend does (in-process ASGI client, same code path as
the server). For comparison, the same case is also assessed rules-only, by the EMSCAD baseline channel, and with the unadapted
base model (adapter disabled on the SAME loaded weights, so only one model copy sits in VRAM).

Output: reports/demo/phase4/<case>.json (full API responses) and reports/demo/phase4/summary.json / summary.md.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
os.environ.setdefault("RECRUITSHIELD_ADAPTION_CHECKPOINT", str(ROOT / "models" / "adaption" / "38df1a96"))
os.environ.setdefault("RECRUITSHIELD_ADAPTION_BASE_MODEL", "google/gemma-3-4b-pt")
os.environ.setdefault("RECRUITSHIELD_ADAPTION_4BIT", "1")
os.environ.setdefault("RECRUITSHIELD_MODEL_TIMEOUT_S", "600")
os.environ.pop("RECRUITSHIELD_ADAPTION_MODE", None)  # never the offline mock here

OUT = ROOT / "reports" / "demo" / os.environ.get("RS_E2E_OUT", "phase4b")


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("--with-base", action="store_true", help="also generate with the unadapted base model (comparison only; doubles GPU time)")
    a = ap.parse_args(argv)
    from fastapi.testclient import TestClient

    from recruitshield.adaption.inference import configured_advisor
    from recruitshield.api.main import app, set_store
    from recruitshield.assessment.pipeline import run_investigation
    from recruitshield.core.schemas import InvestigationRequest
    from recruitshield.storage.db import Store

    OUT.mkdir(parents=True, exist_ok=True)
    set_store(Store(str(OUT / "e2e.sqlite3")))
    adv = configured_advisor()
    if adv is None:
        raise SystemExit("Trained model not configured: RECRUITSHIELD_ADAPTION_CHECKPOINT does not point to the extracted adapter.")
    t_load = time.perf_counter()
    adv.ensure_loaded()  # as the server does with RECRUITSHIELD_ADAPTION_PRELOAD=1: the cold load is not charged to case 01
    load_s = round(time.perf_counter() - t_load, 1)
    print(f"model loaded in {load_s}s (persistent for all cases)")
    client = TestClient(app)
    status = client.get("/api/models/status").json()
    summary = {"time": time.strftime("%Y-%m-%dT%H:%M:%S%z"), "models_status": status, "model_load_seconds": load_s, "with_base": a.with_base, "cases": []}
    for p in sorted((ROOT / "demo" / "cases").glob("*.json")):
        case = json.loads(p.read_text(encoding="utf-8"))
        t0 = time.perf_counter()
        r = client.post("/api/investigations", json=case["request"])
        assert r.status_code == 202, r.text
        iid = r.json()["investigation_id"]
        while True:
            inv = client.get(f"/api/investigations/{iid}").json()
            if inv["status"] in ("completed", "failed"):
                break
            time.sleep(0.5)
        api_s = round(time.perf_counter() - t0, 2)
        (OUT / f"{p.stem}.json").write_text(json.dumps(inv, indent=2, ensure_ascii=False), encoding="utf-8")
        req = InvestigationRequest.model_validate(case["request"])
        rules = run_investigation(req, use_model=False)
        base = run_investigation(req, advisor=adv.base_view()) if a.with_base else None  # type: ignore[attr-defined]
        chan = {m["inference_mode"]: m for m in inv.get("models", [])}
        base_chan = next((m for m in base.models if m.inference_mode == "base_unadapted"), None) if base else None
        row = {"case": p.stem, "status": inv["status"], "api_seconds": api_s,
               "rules_only": rules.risk.category if rules.risk else None,
               "emscad_baseline": (chan.get("baseline_ml") or {}).get("label") or ("unavailable" if not (chan.get("baseline_ml") or {}).get("available") else None),
               "base_model_label": base_chan.label if base_chan else None, "hybrid_with_base": (base.risk.category if base.risk else None) if base else "not run",
               "trained_model_label": (chan.get("adaption_trained") or {}).get("label"),
               "trained_model_available": (chan.get("adaption_trained") or {}).get("available"),
               "final_with_trained": (inv.get("risk") or {}).get("category"), "decided_by": (inv.get("risk") or {}).get("decided_by"),
               "model_influence": (inv.get("risk") or {}).get("model_influence"), "expected": case.get("expected"), "error": inv.get("error"),
               "prompt_format": os.environ.get("RECRUITSHIELD_PROMPT_FORMAT", "training_aligned"), "decoding": os.environ.get("RECRUITSHIELD_DECODING", "free"),
               }
        summary["cases"].append(row)
        print(f"{p.stem[:40]:40s} rules={row['rules_only']} trained={row['trained_model_label']} final={row['final_with_trained']} "
              f"({row['decided_by']}) base={row['base_model_label']} {api_s}s")
    summary["adapter_check"] = getattr(adv, "adapter_check", None)
    summary["serialization"] = getattr(adv, "serialization", None)
    (OUT / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    lines = ["| Case | Rules only | EMSCAD baseline | Base model | Trained model | Final (hybrid) | Decided by |", "|---|---|---|---|---|---|---|"]
    lines += [f"| {c['case']} | {c['rules_only']} | {c['emscad_baseline']} | {c['base_model_label']} | {c['trained_model_label']} | {c['final_with_trained']} | {c['decided_by']} |"
              for c in summary["cases"]]
    (OUT / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
