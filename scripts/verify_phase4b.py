"""Verify that the Phase 4B frozen-subset results are preserved and reproducible from the recorded model outputs.

CPU only. Does NOT load any model and does NOT touch the GPU. It:
  1. checks SHA-256 of the frozen benchmark and of both recorded raw-output files against the release records;
  2. re-scores the recorded outputs with the current scorer into a temporary directory;
  3. compares the result field by field with the committed reports/model_eval/phase4b/frozen_subset/comparison.json
     (and cases.csv), ignoring only the raw-directory path string;
  4. asserts the headline figures quoted in the submission materials.

    python scripts/verify_phase4b.py        (from the repository root)   -> exit 0 if everything matches
"""

from __future__ import annotations

import csv
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EXPECTED = {
    "benchmark/recruit_bench_v1/cases.jsonl": "9350485702541d0f078ebe488e75fc31bb038c2edd1830241cb2b0196620641b",
    "reports/model_eval/raw_phase4b/synthetic_trained.jsonl": "37f95b097891989a",
    "reports/model_eval/raw_phase4b/synthetic_base.jsonl": "172345fd79b893a8",
}
COMMITTED = ROOT / "reports/model_eval/phase4b/frozen_subset"
HEADLINE = {  # quoted in docs/submission; selected 50-case synthetic frozen subset, not real-world accuracy
    ("rules_only", "accuracy"): (30, 50), ("trained_gemma", "accuracy"): (49, 50), ("hybrid_trained", "accuracy"): (43, 50),
    ("rules_only", "unseen_mechanism"): (0, 20), ("trained_gemma", "unseen_mechanism"): (19, 20), ("hybrid_trained", "unseen_mechanism"): (13, 20),
    ("rules_only", "hard_negative"): (20, 20), ("trained_gemma", "hard_negative"): (20, 20), ("hybrid_trained", "hard_negative"): (20, 20),
    ("rules_only", "missing_evidence"): (10, 10), ("trained_gemma", "missing_evidence"): (10, 10), ("hybrid_trained", "missing_evidence"): (10, 10),
}


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def diff(a, b, path="", out=None):  # noqa: ANN001, ANN201
    out = [] if out is None else out
    if isinstance(a, dict) and isinstance(b, dict):
        for k in sorted(set(a) | set(b)):
            if k == "raw_dir":
                continue
            if k not in a or k not in b:
                out.append(f"{path}/{k}: missing on one side")
            else:
                diff(a[k], b[k], f"{path}/{k}", out)
    elif isinstance(a, list) and isinstance(b, list) and len(a) == len(b):
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            diff(x, y, f"{path}[{i}]", out)
    elif a != b:
        out.append(f"{path}: committed={str(a)[:60]!r} rescored={str(b)[:60]!r}")
    return out


def main() -> int:
    ok = True
    for rel, want in EXPECTED.items():
        got = sha(ROOT / rel)
        good = got.startswith(want)
        ok &= good
        print(f"{'OK  ' if good else 'FAIL'} sha256 {rel}: {got[:16]}")

    with tempfile.TemporaryDirectory() as tmp:
        env = dict(os.environ, PYTHONPATH=os.pathsep.join([str(ROOT / "backend"), str(ROOT / "ml")]))
        r = subprocess.run([sys.executable, "-m", "recruitshield_ml.model_eval.phase4_score", "--raw-dir", str(ROOT / "reports/model_eval/raw_phase4b"), "--out-dir", tmp],
                           cwd=ROOT, env=env, capture_output=True, text=True)
        if r.returncode != 0:
            print("FAIL scorer:", r.stderr[-800:])
            return 1
        committed = json.loads((COMMITTED / "comparison.json").read_text(encoding="utf-8"))
        rescored = json.loads((Path(tmp) / "comparison.json").read_text(encoding="utf-8"))
        d = diff(committed, rescored)
        print(f"{'OK  ' if not d else 'FAIL'} comparison.json re-scored from recorded outputs: {len(d)} differences")
        for line in d[:20]:
            print("     ", line)
        ok &= not d
        with (COMMITTED / "cases.csv").open(encoding="utf-8") as f1, (Path(tmp) / "cases.csv").open(encoding="utf-8") as f2:
            same = list(csv.reader(f1)) == list(csv.reader(f2))
        print(f"{'OK  ' if same else 'FAIL'} cases.csv identical")
        ok &= same

    s = committed["systems"]
    for (system, metric), (n, of) in HEADLINE.items():
        c = s[system]["classification"]
        got = (c["correct"], c["n"]) if metric == "accuracy" else (c["per_category_accuracy"][metric]["correct"], c["per_category_accuracy"][metric]["n"])
        good = got == (n, of)
        ok &= good
        print(f"{'OK  ' if good else 'FAIL'} {system} {metric}: {got[0]}/{got[1]} (expected {n}/{of})")
    ch = s["hybrid_trained"]["model_driven_changes"]
    pv = committed["paired_comparisons"]["hybrid_trained_vs_rules_only"]["p_value_exact"]
    good = ch["now_correct_was_wrong"] == 13 and ch["now_wrong_was_correct"] == 0 and pv == 0.0002
    ok &= good
    print(f"{'OK  ' if good else 'FAIL'} hybrid verdict changes {ch['now_correct_was_wrong']} correct / {ch['now_wrong_was_correct']} wrong; exact McNemar p = {pv}")
    print("PHASE 4B RESULTS: " + ("VERIFIED" if ok else "MISMATCH"))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
