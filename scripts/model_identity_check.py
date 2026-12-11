"""Verify the exact base checkpoint BEFORE downloading model weights (metadata + config.json only).

    python scripts/model_identity_check.py [--repo google/gemma-3-4b-pt] [--expect-sha cc012e0a...] [--check-access]

Reports: resolved commit sha, gated status, architecture, presence of a chat template (instruct checkpoints ship one,
the pretrained checkpoint does not), safetensors file sizes, and whether the Hugging Face token can read the gated repo.
Writes reports/gpu/model_identity.json. Needs `huggingface_hub` (installed with requirements-inference-windows.txt) and,
for gated repos, HF_TOKEN in the environment after accepting the licence on the model page.

PT vs IT: google/gemma-3-4b-pt is the pretrained base model; google/gemma-3-4b-it is instruction-tuned. They are NOT
interchangeable: the adapter must be served on exactly the base it was trained on (read it from the exported
adapter_config.json with scripts/verify_checkpoint.py). Never substitute one for the other silently.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {  # recorded from the Hugging Face API (stored copy retrieved 2026-10-01); re-verified live by this script
    "google/gemma-3-4b-pt": {"sha": "cc012e0a6d0787b4adcc0fa2c4da74402494554d", "chat_template": False},
    "google/gemma-3-4b-it": {"sha": "093f9f388b31de276ce2de164bdc2081324b9767", "chat_template": True},
}


def main() -> int:
    try:
        from huggingface_hub import HfApi, hf_hub_download
    except ImportError:
        print("huggingface_hub is not installed: pip install -r requirements-inference-windows.txt")
        return 2
    repo = sys.argv[sys.argv.index("--repo") + 1] if "--repo" in sys.argv else "google/gemma-3-4b-pt"
    expect = sys.argv[sys.argv.index("--expect-sha") + 1] if "--expect-sha" in sys.argv else EXPECTED.get(repo, {}).get("sha")
    token = os.environ.get("HF_TOKEN")
    api = HfApi(token=token)
    info = api.model_info(repo, files_metadata=True)
    files = {s.rfilename: s.size for s in (info.siblings or [])}
    out: dict[str, object] = {
        "repo": repo, "sha": info.sha, "expected_sha": expect, "sha_matches": (expect is None) or info.sha == expect,
        "gated": getattr(info, "gated", None), "pipeline_tag": info.pipeline_tag,
        "chat_template_file": "chat_template.json" in files, "weights_gib": round(sum(v or 0 for k, v in files.items() if k.endswith(".safetensors")) / 2**30, 2),
        "files": sorted(files), "token_present": bool(token),
    }
    if "--check-access" in sys.argv:
        try:
            cfg_path = hf_hub_download(repo, "config.json", revision=info.sha, token=token)  # a few KB; never weights
            cfg = json.loads(Path(cfg_path).read_text(encoding="utf-8"))
            out.update(access="ok", architectures=cfg.get("architectures"), model_type=cfg.get("model_type"),
                       has_vision_config="vision_config" in cfg)
        except Exception as exc:  # noqa: BLE001
            out.update(access=f"failed: {type(exc).__name__}: {str(exc)[:200]}",
                       hint="Accept the licence on the model page while signed in, create a read token, set HF_TOKEN, and retry.")
    dest = ROOT / "reports" / "gpu"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "model_identity.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))
    return 0 if out["sha_matches"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
