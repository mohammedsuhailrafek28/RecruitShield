"""API contract tooling (Phase 3A).

    python scripts/api_contract.py export              # write contracts/openapi_v1.json from the running code
    python scripts/api_contract.py check  [--base URL]  # run the demo cases against a LIVE backend and validate responses

`check` is the integration gate for any frontend: it confirms the backend a frontend talks to still returns every field
listed in contracts/frontend_fields_v1.json. It uses only the standard library plus httpx (already a backend dependency).
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "contracts" / "openapi_v1.json"
FIELDS = ROOT / "contracts" / "frontend_fields_v1.json"
DEMO = ROOT / "demo" / "cases"


def export() -> None:
    sys.path.insert(0, str(ROOT / "backend"))
    from recruitshield.api.main import app

    spec = app.openapi()
    spec["info"]["version"] = "contract-v1"  # decouple the contract file from the package version string
    CONTRACT.write_text(json.dumps(spec, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    print(f"wrote {CONTRACT}")


def get_path(obj: Any, path: str) -> list[Any]:
    """Resolve a dotted path where '[]' fans out over lists. Returns all reached values."""
    cur = [obj]
    for part in path.split("."):
        nxt: list[Any] = []
        many = part.endswith("[]")
        key = part[:-2] if many else part
        for c in cur:
            if isinstance(c, dict) and key in c:
                v = c[key]
                if many and isinstance(v, list):
                    nxt.extend(v)
                elif not many:
                    nxt.append(v)
        cur = nxt
    return cur


def missing_fields(inv: dict[str, Any], fields: dict[str, Any]) -> list[str]:
    out = []
    for path in fields["always"]:
        parent, _, leaf = path.rpartition(".")
        holders = get_path(inv, parent) if parent else [inv]
        if not holders:
            # an empty list is fine (e.g. no evidence submitted) as long as the list itself is present
            list_path = parent[:-2] if parent.endswith("[]") else None
            if list_path is None or not any(isinstance(x, list) for x in get_path(inv, list_path)):
                out.append(path)
        elif not all(isinstance(h, dict) and leaf in h for h in holders):
            out.append(path)
    return out


def check(base: str) -> int:
    import httpx

    fields = json.loads(FIELDS.read_text(encoding="utf-8"))
    failures: list[str] = []
    with httpx.Client(base_url=base, timeout=30) as c:
        h = c.get("/api/health").json()
        print("health:", h)
        st = c.get("/api/models/status").json()
        for k in fields["models_status"]:
            if not get_path(st, k):
                failures.append(f"models/status missing {k}")
        for case in sorted(DEMO.glob("*.json")):
            spec = json.loads(case.read_text(encoding="utf-8"))
            r = c.post("/api/investigations", json=spec["request"])
            if r.status_code != 202:
                failures.append(f"{case.name}: POST returned {r.status_code}")
                continue
            iid = r.json()["investigation_id"]
            inv: dict[str, Any] = {}
            for _ in range(120):
                inv = c.get(f"/api/investigations/{iid}").json()
                if inv.get("status") in ("completed", "failed"):
                    break
                time.sleep(0.5)
            if inv.get("status") != "completed":
                failures.append(f"{case.name}: status {inv.get('status')} {inv.get('error')}")
                continue
            miss = missing_fields(inv, fields)
            if miss:
                failures.append(f"{case.name}: missing {miss}")
            print(f"{case.name}: {inv['risk']['category']} (expected {spec['expected']['risk_category']})")
        bad = c.post("/api/investigations", json={})
        if bad.status_code != 422:
            failures.append(f"empty request returned {bad.status_code}, expected 422")
        if c.get("/api/investigations/does-not-exist").status_code != 404:
            failures.append("unknown id did not return 404")
    print("CONTRACT CHECK:", "PASS" if not failures else "FAIL")
    for f in failures:
        print("  -", f)
    return 1 if failures else 0


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "export":
        export()
    elif len(sys.argv) > 1 and sys.argv[1] == "check":
        sys.exit(check(sys.argv[sys.argv.index("--base") + 1] if "--base" in sys.argv else "http://127.0.0.1:8000"))
    else:
        print(__doc__)
