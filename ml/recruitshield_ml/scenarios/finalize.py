"""Write the provenance/lineage manifest, the combined training file, and the gate report for Dataset V2.

    python -m recruitshield_ml.scenarios.finalize
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path

from .audit_v2 import OUT_DATA, OUT_REP
from .generate import ROOT, contract
from .policy import POLICY_VERSION

ORIGINAL_EXPORT = ROOT / "data" / "adaption" / "recruitment_fraud_assessment.jsonl"
ORIGINAL_SHA = "23fd8fc7571e3bf8d0cd003e4f2c69c8d7b922707039dcaa1e502f72e2cd6a5d"


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def main() -> None:
    full = [json.loads(x) for x in (OUT_DATA / "dataset_v2_full.jsonl").read_text(encoding="utf-8").splitlines() if x.strip()]
    legacy_p = OUT_DATA / "legacy_supplement.jsonl"
    legacy = [json.loads(x) for x in legacy_p.read_text(encoding="utf-8").splitlines() if x.strip()] if legacy_p.exists() else []
    combined = OUT_DATA / "dataset_v2_train_with_legacy.jsonl"
    with open(combined, "w", encoding="utf-8") as f:
        for r in full + legacy:
            f.write(json.dumps({"instruction": r["instruction"], "response": r["response"]}, ensure_ascii=False) + "\n")
    labels = [r["labels"]["risk_category"] for r in full + legacy]
    audit = json.loads((OUT_REP / "audit_v2.json").read_text(encoding="utf-8"))
    gen_meta = json.loads((OUT_DATA / "generation_meta.json").read_text(encoding="utf-8"))
    legacy_rep = json.loads((OUT_REP / "legacy_reassessment.json").read_text(encoding="utf-8"))
    manifest = {
        "dataset": "RecruitShield Dataset V2", "policy": POLICY_VERSION, "contract": contract.CONTRACT_VERSION,
        "files_sha256": {p.name: sha(p) for p in (OUT_DATA / "dataset_v2_train.jsonl", OUT_DATA / "dataset_v2_full.jsonl", combined,
                                                    legacy_p, OUT_DATA / "generated_full.jsonl", OUT_DATA / "adaption_enhance_upload.jsonl") if p.exists()},
        "provenance": {
            "locally_generated": {"rows": len(full), "generator": "ml/recruitshield_ml/scenarios/generate.py", "seed": gen_meta["seed"],
                                  "adaption_generated": False, "synthetic": True, "fictional_entities": True,
                                  "emscad_partition_used": gen_meta["emscad_partition_used"],
                                  "emscad_train_job_ids_used_for_titles": sorted({r["entities"]["role_source"] for r in full
                                                                                  if r["entities"]["role_source"] != "generator"}, key=int)},
            "adaption_invent_a_dataset_legacy": {"rows": len(legacy), "dataset_id": "f799cb80-38bf-480b-abd9-31074cdad92f",
                                                 "adaption_generated": True, "reassessment": "reports/adaption/phase2d/legacy_reassessment.json"},
            "adaption_enhanced": {"rows": 0, "status": "pending: requires an authorised datasets.adapt run (see PHASE2D_STATUS.md)"},
        },
        "lineage_fields_per_row": ["example_id", "family_id", "variant", "cf_of", "cf_changed", "observable", "context", "hidden_truth",
                                   "entities", "slot_sentences", "labels", "rule", "provenance"],
        "frozen_benchmark_used_for_generation": False,
        "original_export": {"path": str(ORIGINAL_EXPORT.relative_to(ROOT)), "expected_sha256": ORIGINAL_SHA,
                            "sha256_now": sha(ORIGINAL_EXPORT) if ORIGINAL_EXPORT.exists() else None},
    }
    manifest["original_export"]["unchanged"] = manifest["original_export"]["sha256_now"] == ORIGINAL_SHA
    (OUT_REP / "provenance_manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")

    share = {k: round(v / len(labels), 3) for k, v in Counter(labels).items()}
    g = audit["gates"]
    gates = {
        "G01": {"name": "at least 1,000 usable (target 1,600)", "pass": g["G01_at_least_1000_usable"]["pass"],
                "value": {"generated": len(full), "with_legacy": len(full) + len(legacy)}},
        "G02": {"name": "every category >= 15%", "pass": g["G02_each_class_at_least_15pct"]["pass"] and min(share.values()) >= 0.15,
                "value": {"generated": audit["distribution"]["risk_share"], "with_legacy": share}},
        "G03": {"name": "canonical schema", "pass": g["G03_canonical_schema"]["pass"] and all(
            not contract.validate_output(json.loads(r["response"])) for r in legacy)},
        "G04": {"name": "no detected target leakage", "pass": g["G04_no_detected_leakage"]["pass"]},
        "G05": {"name": "all quotes grounded", "pass": g["G05_quotes_grounded"]["pass"]},
        "G06": {"name": "validated single-variable counterfactual pairs", "pass": g["G06_valid_counterfactual_pairs"]["pass"],
                "value": audit["counterfactuals"]["pairs_valid"]},
        "G07": {"name": "no detected frozen-benchmark overlap", "pass": g["G07_no_benchmark_overlap"]["pass"]},
        "G08": {"name": "original export and provenance preserved", "pass": manifest["original_export"]["unchanged"]},
        "G09": {"name": "meaningful Adaption dataset-preparation workflow", "pass": None,
                "status": "PENDING: workflow implemented and documented (upload file, adapt settings, ingest audit); not run, needs authorisation"},
        "G10": {"name": "training quote, model identity, deployment requirements verified", "pass": None,
                "status": "PENDING: no API key for estimates; model id unconfirmed (gemma-3-4b-pt vs docs' 4B Instruct); GPU not executed"},
        "legacy_manual_review": legacy_rep["manual_review"],
    }
    (OUT_REP / "gates.json").write_text(json.dumps(gates, indent=1), encoding="utf-8")
    print(json.dumps({k: (v.get("pass"), v.get("value", v.get("status"))) for k, v in gates.items() if k.startswith("G")}, indent=1))


if __name__ == "__main__":
    main()
