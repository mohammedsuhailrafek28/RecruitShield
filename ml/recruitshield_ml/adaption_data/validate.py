"""Import, validate and split the Adaption-generated `recruitment_fraud_assessment` dataset.

The exact row format of the generated dataset is not known until the job
finishes, so the validator is tolerant about *where* fields live (column
aliases, JSON inside the response, fenced JSON) and strict about *what* must
hold. It reports each requirement separately instead of failing on the first.

Usage:
    python -m recruitshield_ml.adaption_data.validate data/adaption/recruitment_fraud_assessment.jsonl
"""

from __future__ import annotations

import csv
import difflib
import hashlib
import json
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[3]
OUT_DIR = REPO / "data" / "adaption"

PROMPT_KEYS = ("instruction", "prompt", "input", "question", "messages")
RESPONSE_KEYS = ("response", "completion", "output", "answer", "target")
RISK_LABELS = {"high_risk_indicator", "review_required", "unresolved"}
DIM_ALIASES = {
    "company_existence": ("company_existence", "company", "company_status"),
    "vacancy_existence": ("vacancy_existence", "vacancy", "vacancy_status"),
    "recruiter_identity": ("recruiter_identity", "recruiter", "recruiter_status"),
    "recruiter_authorization": ("recruiter_authorization", "authorization", "authorization_status"),
}
SFT_MIN_ROWS = 1000  # https://docs.adaptionlabs.ai/autoscientist/supported-models/ (SFT minimum, all models)

# Real employers / brands that must not appear as *entities* in synthetic scenarios (warning-level check).
REAL_ENTITY_WATCHLIST = (
    "google", "microsoft", "amazon", "meta", "apple", "netflix", "tcs", "tata consultancy", "infosys", "wipro", "hcl",
    "accenture", "cognizant", "deloitte", "capgemini", "ibm", "oracle", "flipkart", "zomato", "swiggy", "paytm",
    "reliance", "tech mahindra", "ltimindtree", "byju", "ola", "uber", "linkedin", "naukri", "indeed",
)
_FENCE = re.compile(r"```(?:json)?\s*(\{.*?\})\s*```", re.S)


def load_rows(path: Path) -> list[dict[str, Any]]:
    if path.suffix == ".jsonl":
        return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    if path.suffix == ".json":
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else data.get("rows", data.get("data", []))
    if path.suffix == ".csv":
        with open(path, encoding="utf-8", newline="") as f:
            return list(csv.DictReader(f))
    raise ValueError(f"Unsupported format: {path.suffix} (download with file_format='jsonl')")


def _first(row: dict[str, Any], keys: tuple[str, ...]) -> tuple[str | None, Any]:
    for k in keys:
        if k in row and row[k] not in (None, ""):
            return k, row[k]
    return None, None


def _as_text(v: Any) -> str:
    if isinstance(v, list):  # chat messages
        return "\n".join(str(m.get("content", "")) if isinstance(m, dict) else str(m) for m in v)
    return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)


def parse_target(v: Any) -> dict[str, Any] | None:
    if isinstance(v, dict):
        return v
    if not isinstance(v, str):
        return None
    s = v.strip()
    m = _FENCE.search(s)
    if m:
        s = m.group(1)
    try:
        obj = json.loads(s)
    except json.JSONDecodeError:
        i, j = s.find("{"), s.rfind("}")
        if i < 0 or j <= i:
            return None
        try:
            obj = json.loads(s[i : j + 1])
        except json.JSONDecodeError:
            return None
    return obj if isinstance(obj, dict) else None


def _find(obj: Any, names: tuple[str, ...]) -> Any:
    """Depth-first search for the first key in `names` within nested dicts."""
    if isinstance(obj, dict):
        for n in names:
            if n in obj:
                return obj[n]
        for v in obj.values():
            r = _find(v, names)
            if r is not None:
                return r
    elif isinstance(obj, list):
        for v in obj:
            r = _find(v, names)
            if r is not None:
                return r
    return None


def _spans(target: dict[str, Any]) -> list[str]:
    raw = _find(target, ("supporting_spans", "evidence_spans", "spans", "supporting_text_spans"))
    out: list[str] = []
    if isinstance(raw, list):
        for s in raw:
            if isinstance(s, str):
                out.append(s)
            elif isinstance(s, dict):
                t = s.get("text") or s.get("span") or s.get("quote")
                if isinstance(t, str):
                    out.append(t)
    elif isinstance(raw, dict):
        for v in raw.values():
            if isinstance(v, str):
                out.append(v)
            elif isinstance(v, list):
                out += [x for x in v if isinstance(x, str)]
    return out


def normalize_row(i: int, row: dict[str, Any]) -> dict[str, Any]:
    pk, pv = _first(row, PROMPT_KEYS)
    rk, rv = _first(row, RESPONSE_KEYS)
    prompt = _as_text(pv) if pv is not None else ""
    target = parse_target(rv) if rv is not None else None
    scenario = row.get("scenario_id") or (target and _find(target, ("scenario_id",)))
    variant = row.get("variant") or row.get("variant_id") or (target and _find(target, ("variant", "variant_id", "counterfactual_role")))
    prov = row.get("provenance") or row.get("synthetic") or (target and _find(target, ("provenance", "synthetic", "data_provenance", "source")))
    dims = {d: (_find(target, aliases) if target else None) for d, aliases in DIM_ALIASES.items()}
    dims = {d: (v.get("status") if isinstance(v, dict) else v) for d, v in dims.items()}
    risk = _find(target, ("risk_category", "risk", "label", "decision")) if target else None
    if isinstance(risk, dict):
        risk = risk.get("category") or risk.get("label")
    return {"index": i, "prompt_key": pk, "response_key": rk, "prompt": prompt, "response_raw": rv, "target": target,
            "scenario_id": str(scenario) if scenario is not None else None, "variant": variant, "provenance": prov,
            "risk": risk, "dims": dims, "spans": _spans(target) if target else []}


def validate(rows: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    norm = [normalize_row(i, r) for i, r in enumerate(rows)]
    n = len(norm)
    issues: dict[str, list[int]] = defaultdict(list)
    for r in norm:
        if not r["prompt"]:
            issues["missing_prompt"].append(r["index"])
        if r["target"] is None:
            issues["response_not_json"].append(r["index"])
            continue
        if r["risk"] not in RISK_LABELS:
            issues["invalid_or_missing_risk_label"].append(r["index"])
        for d, v in r["dims"].items():
            if v is None:
                issues[f"missing_{d}"].append(r["index"])
        if not r["spans"]:
            issues["no_evidence_spans"].append(r["index"])
        elif any(s.strip().lower() not in r["prompt"].lower() for s in r["spans"]):
            issues["span_not_found_in_prompt"].append(r["index"])
        if not r["scenario_id"]:
            issues["missing_scenario_id"].append(r["index"])
        prov = str(r["provenance"]).lower() if r["provenance"] is not None else ""
        if not prov or prov in ("false", "0", "real"):
            issues["synthetic_provenance_not_labelled"].append(r["index"])
        low = r["prompt"].lower()
        if any(re.search(rf"\b{re.escape(w)}\b", low) for w in REAL_ENTITY_WATCHLIST):
            issues["possible_real_entity_mentioned"].append(r["index"])

    prompts = Counter(hashlib.sha256(r["prompt"].strip().lower().encode()).hexdigest() for r in norm)
    dup = sum(c - 1 for c in prompts.values() if c > 1)

    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in norm:
        if r["scenario_id"]:
            groups[r["scenario_id"]].append(r)
    pair_report = {"scenario_groups": len(groups), "groups_with_2plus": 0, "minimal_pairs": 0, "pairs_identical_prompt": 0,
                   "pairs_too_different": 0, "pairs_same_target": 0, "similarity_threshold": 0.8}
    for members in groups.values():
        if len(members) < 2:
            continue
        pair_report["groups_with_2plus"] += 1
        for a in range(len(members)):
            for b in range(a + 1, len(members)):
                x, y = members[a], members[b]
                sim = difflib.SequenceMatcher(None, x["prompt"], y["prompt"], autojunk=False).ratio()
                same_target = (x["risk"], tuple(x["dims"].values())) == (y["risk"], tuple(y["dims"].values()))
                if x["prompt"] == y["prompt"]:
                    pair_report["pairs_identical_prompt"] += 1
                elif sim < pair_report["similarity_threshold"]:
                    pair_report["pairs_too_different"] += 1
                elif same_target:
                    pair_report["pairs_same_target"] += 1
                else:
                    pair_report["minimal_pairs"] += 1

    report = {
        "rows": n,
        "meets_autoscientist_sft_minimum_rows": n >= SFT_MIN_ROWS,
        "sft_minimum_rows": SFT_MIN_ROWS,
        "parse_rate": round(1 - len(issues["response_not_json"]) / n, 4) if n else 0.0,
        "risk_label_distribution": dict(Counter(str(r["risk"]) for r in norm)),
        "dimension_status_values": {d: dict(Counter(str(r["dims"][d]) for r in norm)) for d in DIM_ALIASES},
        "exact_duplicate_prompts": dup,
        "counterfactual_pairs": pair_report,
        "issues": {k: {"count": len(v), "examples": v[:10]} for k, v in sorted(issues.items())},
        "column_keys_seen": sorted({k for r in rows for k in r.keys()}),
    }
    return norm, report


def group_split(norm: list[dict[str, Any]], fractions: tuple[float, float, float] = (0.8, 0.1, 0.1), salt: str = "recruitshield-2026") -> dict[int, str]:
    """Deterministic, group-disjoint split by scenario_id (rows without one are their own group)."""
    out = {}
    for r in norm:
        key = r["scenario_id"] or f"row-{r['index']}"
        h = int(hashlib.sha256(f"{salt}:{key}".encode()).hexdigest()[:8], 16) / 0xFFFFFFFF
        out[r["index"]] = "train" if h < fractions[0] else "validation" if h < fractions[0] + fractions[1] else "test"
    return out


def check_pairs_within_partition(norm: list[dict[str, Any]], assign: dict[int, str]) -> int:
    by: dict[str, set[str]] = defaultdict(set)
    for r in norm:
        if r["scenario_id"]:
            by[r["scenario_id"]].add(assign[r["index"]])
    return sum(1 for s in by.values() if len(s) > 1)


def export(norm: list[dict[str, Any]], assign: dict[int, str], out_dir: Path = OUT_DIR) -> dict[str, Any]:
    """Write per-partition JSONL plus an instruction/response CSV in the column layout the
    Adaption quickstart uploads with `processing_mode="raw"` and
    `column_mapping={"prompt": "instruction", "completion": "response"}`."""
    out_dir.mkdir(parents=True, exist_ok=True)
    counts: Counter[str] = Counter()
    files = {s: open(out_dir / f"{s}.jsonl", "w", encoding="utf-8") for s in ("train", "validation", "test")}
    try:
        for r in norm:
            s = assign[r["index"]]
            counts[s] += 1
            files[s].write(json.dumps({"instruction": r["prompt"], "response": r["response_raw"] if isinstance(r["response_raw"], str) else json.dumps(r["response_raw"]),
                                       "scenario_id": r["scenario_id"], "split": s, "provenance": "synthetic:adaption_adaptive_data"}, ensure_ascii=False) + "\n")
    finally:
        for f in files.values():
            f.close()
    with open(out_dir / "train_instruction_response.csv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["instruction", "response"])
        for r in norm:
            if assign[r["index"]] == "train" and r["target"] is not None:
                w.writerow([r["prompt"], r["response_raw"] if isinstance(r["response_raw"], str) else json.dumps(r["response_raw"])])
    return dict(counts)


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("path", type=Path)
    ap.add_argument("--no-export", action="store_true")
    a = ap.parse_args(argv)
    rows = load_rows(a.path)
    norm, report = validate(rows)
    assign = group_split(norm)
    report["split_counts"] = dict(Counter(assign.values()))
    report["scenario_groups_crossing_partitions"] = check_pairs_within_partition(norm, assign)
    report["train_rows_after_holdout_meet_sft_minimum"] = report["split_counts"].get("train", 0) >= SFT_MIN_ROWS
    if not a.no_export:
        export(norm, assign)
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / "validation_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
