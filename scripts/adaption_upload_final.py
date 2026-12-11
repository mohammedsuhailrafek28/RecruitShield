"""Upload the final training dataset to Adaption with raw processing (Phase 3C). Never trains, never runs Adapt.

Documented workflow (docs.adaptionlabs.ai/autoscientist/run-on-non-adapted-data):
  client.datasets.upload_file(path, processing_mode="raw", column_mapping={"prompt": ..., "completion": ...})
  client.datasets.wait_for_completion(dataset_id)

    python scripts/adaption_upload_final.py                 # 1. preflight: SDK, file hash, rows, columns (no key, no network)
    python scripts/adaption_upload_final.py --check         # 2. read-only API: models, existing uploads with this name
    python scripts/adaption_upload_final.py --upload        # 3. upload (raw) + wait + verify id, status, rows, mapping
    python scripts/adaption_upload_final.py --recommend     # 4. read-only: platform hyperparams for the uploaded dataset

The API key is read from the ADAPTION_API_KEY environment variable by the SDK and is never printed or written.
Results: reports/adaption/phase3c/upload_result.json (no secrets).
"""

from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILE = ROOT / "data" / "scenarios" / "v2" / "dataset_final_train.jsonl"
EXPECTED_SHA = "049031fbf8fcd102870ca0489f5c3582c1f0be39b8835b95ae38438c8983bcdf"
EXPECTED_ROWS = 1622
NAME = "recruitshield-final-v2-049031fb"
MAPPING = {"prompt": "instruction", "completion": "response"}
RECIPE = ROOT / "configs" / "adaption" / "autoscientist_recipe_2026-12-11.json"
OUT = ROOT / "reports" / "adaption" / "phase3c"


def fail(msg: str) -> None:
    print(f"STOP: {msg}")
    raise SystemExit(1)


def preflight() -> dict[str, object]:
    try:
        import adaption
        from adaption import Adaption
    except ImportError:
        fail("Adaption SDK not installed. Run: .venv\\Scripts\\python -m pip install adaption==0.21.0")
    ver = getattr(adaption, "__version__", "unknown")
    probe = Adaption(api_key="preflight-only-not-a-key")  # builds the client offline; no request is made
    need = {"datasets": ["upload_file", "wait_for_completion", "get_status", "get", "list"],
            "autoscientist": ["list_models", "recommend_hyperparams"]}
    missing = [f"{res}.{m}" for res, ms in need.items() for m in ms if not hasattr(getattr(probe, res), m)]
    if missing:
        fail(f"SDK {ver} lacks required methods: {missing}")
    if not FILE.exists():
        fail(f"{FILE} not found")
    digest = hashlib.sha256(FILE.read_bytes()).hexdigest()
    if digest != EXPECTED_SHA:
        fail(f"file hash {digest} does not match the validated build {EXPECTED_SHA}")
    rows = [json.loads(x) for x in FILE.read_text(encoding="utf-8").splitlines() if x.strip()]
    keys = {tuple(sorted(r)) for r in rows}
    if len(rows) != EXPECTED_ROWS or keys != {("instruction", "response")}:
        fail(f"expected {EXPECTED_ROWS} rows with columns instruction/response; found {len(rows)} rows, {keys}")
    if any(not r["instruction"].strip() or not r["response"].strip() for r in rows):
        fail("empty instruction or response present")
    info = {"sdk_version": ver, "file": str(FILE), "sha256": digest, "rows": len(rows), "columns": ["instruction", "response"],
            "column_mapping": MAPPING, "processing_mode": "raw", "dataset_name": NAME,
            "api_key_set": bool(os.environ.get("ADAPTION_API_KEY"))}
    print(json.dumps(info, indent=1))
    if ver != "0.21.0":
        print(f"NOTE: SDK {ver} differs from the verified 0.21.0; method names were checked against 0.21.0.")
    return info


def client():  # noqa: ANN201
    if not os.environ.get("ADAPTION_API_KEY"):
        fail("ADAPTION_API_KEY is not set in this terminal. See docs/ops/ADAPTION_UPLOAD.md (key is set for this session only).")
    from adaption import Adaption

    return Adaption()


def existing(c) -> list[dict[str, object]]:  # noqa: ANN001
    """Datasets already uploaded under this name (the cursor paginates automatically)."""
    return [{"dataset_id": d.dataset_id, "status": d.status, "row_count": d.row_count}
            for d in c.datasets.list(q=NAME, limit=100) if d.name == NAME]


def check() -> None:
    c = client()
    models = c.autoscientist.list_models().models
    recipe_model = json.loads(RECIPE.read_text(encoding="utf-8"))["ui_recipe"]["base_model"]
    gemma = [{"id": m.id, "name": m.display_name, "size": m.api_model_size, "context": m.context_length,
              "methods": m.methods, "training_types": m.training_types} for m in models if "gemma" in (m.id + m.display_name).lower()]
    print("Gemma models offered:", json.dumps(gemma, indent=1))
    print(f"Recipe model id '{recipe_model}' offered: {any(m.id == recipe_model for m in models)}")
    prev = existing(c)
    print(f"Existing datasets named {NAME}:", prev or "none")


def upload() -> None:
    info = preflight()
    c = client()
    prev = existing(c)
    if prev:
        fail(f"a dataset named {NAME} already exists: {prev}. Not uploading a duplicate; verify it instead.")
    print("Uploading (processing_mode=raw; Adaptive Data is NOT run)...")
    up = c.datasets.upload_file(str(FILE), name=NAME, processing_mode="raw", column_mapping=MAPPING)
    dsid = up.dataset_id
    print("dataset_id:", dsid)
    st = c.datasets.wait_for_completion(dsid, timeout=1800)
    ds = c.datasets.get(dsid)
    mapping = ds.configured_column_mapping.model_dump() if getattr(ds, "configured_column_mapping", None) else None
    result = {**info, "dataset_id": dsid, "status": st.status, "row_count": st.row_count or ds.row_count, "kind": ds.kind,
              "configured_column_mapping": mapping, "error": st.error_data.model_dump() if st.error_data else None}
    result["verified"] = st.status == "succeeded" and result["row_count"] == EXPECTED_ROWS
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "upload_result.json").write_text(json.dumps(result, indent=1, default=str), encoding="utf-8")
    print(json.dumps(result, indent=1, default=str))
    print("VERIFIED" if result["verified"] else "NOT VERIFIED: see status / row_count / error above")


def recommend() -> None:
    res = json.loads((OUT / "upload_result.json").read_text(encoding="utf-8"))
    c = client()
    recipe = json.loads(RECIPE.read_text(encoding="utf-8"))
    rec = c.autoscientist.recommend_hyperparams(dataset_id=res["dataset_id"], model=recipe["ui_recipe"]["base_model"],
                                                augmentation_domain_rows=0, augmentation_general_rows=0)  # nothing is launched
    out = rec.model_dump() if hasattr(rec, "model_dump") else rec
    print("Platform recommendation (no launch, no charge per SDK docs):", json.dumps(out, indent=1, default=str))
    print("Saved recipe:", json.dumps(recipe["sdk_mapping_adaption_0_21_0"]["hyperparams"], indent=1))
    (OUT / "recommend_hyperparams.json").write_text(json.dumps(out, indent=1, default=str), encoding="utf-8")


if __name__ == "__main__":
    if "--check" in sys.argv:
        preflight()
        check()
    elif "--upload" in sys.argv:
        upload()
    elif "--recommend" in sys.argv:
        recommend()
    else:
        preflight()
