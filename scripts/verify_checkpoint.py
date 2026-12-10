"""Verify an exported Adaption checkpoint against the recorded AutoScientist recipe BEFORE loading it on the GPU.

    python scripts/verify_checkpoint.py <checkpoint.tar.gz | adapter_dir> [--recipe configs/adaption/autoscientist_recipe_2026-12-11.json]

Checks (all read from files; nothing is downloaded or executed):
  * adapter_config.json: base_model_name_or_path, peft_type, r, lora_alpha, lora_dropout, target_modules
  * they match the recipe (base model id, rank, alpha, dropout, modules)
  * whether target module paths reach into the vision tower (then only Gemma3ForConditionalGeneration can host the adapter)
  * tokenizer files and a chat template are present or absent (decides whether generate() wraps prompts in a template)
Writes reports/gpu/checkpoint_verification.json. Exit code 1 on any mismatch.
"""

from __future__ import annotations

import json
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def adapter_dir(p: Path, tmp: Path) -> Path:
    if p.is_dir():
        base = p
    else:
        with tarfile.open(p, "r:gz") as tf:
            for m in tf.getmembers():
                if m.name.startswith(("/", "\\")) or ".." in Path(m.name).parts or m.issym() or m.islnk():
                    raise SystemExit(f"unsafe member in archive: {m.name}")
            tf.extractall(tmp, **({"filter": "data"} if hasattr(tarfile, "data_filter") else {}))
        base = tmp
    cfg = next(base.rglob("adapter_config.json"), None)
    if cfg is None:
        raise SystemExit("adapter_config.json not found")
    return cfg.parent


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    recipe_path = Path(sys.argv[sys.argv.index("--recipe") + 1]) if "--recipe" in sys.argv else \
        ROOT / "configs" / "adaption" / "autoscientist_recipe_2026-12-11.json"
    recipe = json.loads(recipe_path.read_text(encoding="utf-8"))
    hp = recipe["sdk_mapping_adaption_0_21_0"]["hyperparams"]
    with tempfile.TemporaryDirectory() as td:
        d = adapter_dir(Path(sys.argv[1]), Path(td))
        cfg = json.loads((d / "adapter_config.json").read_text(encoding="utf-8"))
        tok_cfg = d / "tokenizer_config.json"
        chat_template = bool(tok_cfg.exists() and json.loads(tok_cfg.read_text(encoding="utf-8")).get("chat_template")) or \
            (d / "chat_template.jinja").exists()
        files = sorted(p.name for p in d.iterdir())
    targets = cfg.get("target_modules")
    tlist = sorted(targets) if isinstance(targets, list) else [str(targets)]
    want_modules = sorted(hp["lora_trainable_modules"].split(","))
    checks = {
        "base_model": {"checkpoint": cfg.get("base_model_name_or_path"), "recipe_ui": recipe["ui_recipe"]["base_model"]},
        "peft_type": cfg.get("peft_type"),
        "rank": {"checkpoint": cfg.get("r"), "recipe": hp["lora_r"]},
        "alpha": {"checkpoint": cfg.get("lora_alpha"), "recipe": hp["lora_alpha"]},
        "dropout": {"checkpoint": cfg.get("lora_dropout"), "recipe": hp["lora_dropout"]},
        "target_modules": {"checkpoint": tlist, "recipe": want_modules},
        "vision_tower_targeted": any("vision" in str(t) for t in tlist) or "vision" in str(cfg.get("target_modules", "")),
        "tokenizer_files": [f for f in files if f.startswith("tokenizer") or f.endswith(".jinja")],
        "chat_template_present": chat_template,
    }
    mism = []
    if checks["base_model"]["checkpoint"] != checks["base_model"]["recipe_ui"]:
        mism.append("base_model")
    for k in ("rank", "alpha", "dropout"):
        if checks[k]["checkpoint"] is not None and float(checks[k]["checkpoint"]) != float(checks[k]["recipe"]):
            mism.append(k)
    if isinstance(targets, list) and sorted(t.split(".")[-1] for t in tlist) != want_modules and not all(
            t.split(".")[-1] in want_modules for t in tlist):
        mism.append("target_modules")
    out = {"checks": checks, "mismatches": mism, "loader_class": "Gemma3ForConditionalGeneration" if
           "gemma-3" in str(checks["base_model"]["checkpoint"]) else "AutoModelForCausalLM",
           "note": "Prompt wrapping must match training: if a chat template is present, generate() applies it to base and adapter alike."}
    dest = ROOT / "reports" / "gpu"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "checkpoint_verification.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))
    return 1 if mism else 0


if __name__ == "__main__":
    raise SystemExit(main())
