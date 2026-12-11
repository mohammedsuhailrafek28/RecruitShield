"""Frontend integration gate (Phase 3A). Run it on ANY frontend directory (e.g. the teammate's branch checked out as a
separate worktree) before that frontend goes into the submission build. It never modifies the frontend.

    python scripts/frontend_gate.py <frontend_dir> [--skip-install] [--backend-port 8010] [--frontend-port 3010]

Gates (all must pass):
  F1 npm ci            F2 lint             F3 typecheck        F4 production build
  F5 the built app serves "/" (HTTP 200)   F6 /api/* is proxied to the backend (health through the frontend)
  F7 full API contract check (all demo cases) run THROUGH the frontend proxy
  F8 static check: the source references every field group a judge must see (contracts/frontend_fields_v1.json)
It starts its own backend and frontend on non-default ports and stops only those processes. Report:
reports/frontend_gate/<dir-name>.json. Exit code 1 if any gate fails.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WIN = sys.platform == "win32"
# field groups a judge must be able to see, and source patterns that show the frontend renders them
FIELD_GROUPS = {
    "risk assessment": r"risk\.category|risk\?\.category",
    "four identity dimensions": r"\.identity\b",
    "supporting evidence": r"\.evidence\b|supporting_text",
    "contradictions": r"contradictions",
    "source dependencies (observations vs independent origins)": r"raw_observations|independent_supporting_origins|origin_groups|depends_on",
    "salary assessment": r"\.salary\b",
    "uncertainty / missing evidence": r"uncertainty|insufficient_evidence|abstain",
    "model inference status": r"inference_mode|models/status|\.models\b",
    "mock is labelled as mock": r"adaption_mock_offline|mock",
}


def run(cmd: str, cwd: Path, timeout: int = 1200) -> tuple[bool, str]:
    p = subprocess.run(cmd, cwd=cwd, shell=True, capture_output=True, text=True, timeout=timeout)
    return p.returncode == 0, (p.stdout + p.stderr)[-1500:]


def http(url: str, timeout: float = 5) -> int:
    try:
        with urllib.request.urlopen(url, timeout=timeout) as r:  # noqa: S310 - localhost only
            return int(r.status)
    except Exception:  # noqa: BLE001
        return 0


def wait(url: str, seconds: int) -> bool:
    end = time.time() + seconds
    while time.time() < end:
        if http(url) == 200:
            return True
        time.sleep(1)
    return False


def stop(proc: subprocess.Popen[bytes]) -> None:
    """Stop a process this script started (and its children), waiting until it has really exited."""
    if proc.poll() is not None:
        return
    if WIN:
        subprocess.run(f"taskkill /PID {proc.pid} /T /F", shell=True, capture_output=True)
    else:
        os.killpg(proc.pid, 15)
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        if not WIN:
            os.killpg(proc.pid, 9)
        proc.wait(timeout=10)


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    fe = Path(sys.argv[1]).resolve()
    bport = int(sys.argv[sys.argv.index("--backend-port") + 1]) if "--backend-port" in sys.argv else 8010
    fport = int(sys.argv[sys.argv.index("--frontend-port") + 1]) if "--frontend-port" in sys.argv else 3010
    res: dict[str, dict[str, object]] = {}
    if not (fe / "package.json").exists():
        print(f"{fe} has no package.json")
        return 2
    for port in (bport, fport):
        if http(f"http://127.0.0.1:{port}/") or http(f"http://127.0.0.1:{port}/api/health"):
            print(f"Port {port} is busy; choose free ports with --backend-port/--frontend-port")
            return 2
    if "--skip-install" not in sys.argv:
        ok, log = run("npm ci --no-audit --no-fund", fe)
        res["F1_npm_ci"] = {"pass": ok, "log": log if not ok else ""}
    for gate, cmd in (("F2_lint", "npm run lint"), ("F3_typecheck", "npx --no-install tsc --noEmit")):
        ok, log = run(cmd, fe)
        res[gate] = {"pass": ok, "log": log if not ok else ""}
    env = {**os.environ, "RECRUITSHIELD_API_URL": f"http://127.0.0.1:{bport}"}
    p = subprocess.run("npx --no-install next build", cwd=fe, shell=True, capture_output=True, text=True, env=env, timeout=1800)
    res["F4_build"] = {"pass": p.returncode == 0, "log": "" if p.returncode == 0 else (p.stdout + p.stderr)[-1500:]}

    py = sys.executable
    kw: dict[str, object] = {"start_new_session": True} if not WIN else {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP}  # type: ignore[attr-defined]
    backend = subprocess.Popen([py, "-m", "uvicorn", "recruitshield.api.main:app", "--host", "127.0.0.1", "--port", str(bport)],
                               cwd=ROOT / "backend", stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                               env={**os.environ, "RECRUITSHIELD_CORS": f"http://127.0.0.1:{fport}"}, **kw)  # type: ignore[call-overload]
    frontend = None
    try:
        if res["F4_build"]["pass"]:
            frontend = subprocess.Popen(f"npx --no-install next start -p {fport}", cwd=fe, shell=True, env=env,
                                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)  # type: ignore[call-overload]
            up = wait(f"http://127.0.0.1:{fport}/", 90)
            res["F5_serves_root"] = {"pass": up}
            res["F6_api_proxy"] = {"pass": up and wait(f"http://127.0.0.1:{fport}/api/health", 30)}
            if res["F6_api_proxy"]["pass"]:
                ok, log = run(f"\"{py}\" scripts/api_contract.py check --base http://127.0.0.1:{fport}", ROOT, timeout=600)
                res["F7_contract_through_frontend"] = {"pass": ok and "CONTRACT CHECK: PASS" in log, "log": log}
            else:
                res["F7_contract_through_frontend"] = {"pass": False, "log": "proxy not reachable"}
        else:
            for g in ("F5_serves_root", "F6_api_proxy", "F7_contract_through_frontend"):
                res[g] = {"pass": False, "log": "skipped: build failed"}
    finally:
        if frontend is not None:
            stop(frontend)
        stop(backend)
    src = "\n".join(f.read_text(encoding="utf-8", errors="ignore") for f in fe.rglob("*")
                    if f.suffix in (".ts", ".tsx", ".js", ".jsx") and "node_modules" not in f.parts and ".next" not in f.parts)
    missing = [k for k, pat in FIELD_GROUPS.items() if not re.search(pat, src)]
    res["F8_renders_required_fields"] = {"pass": not missing, "missing": missing}
    ok_all = all(bool(v["pass"]) for v in res.values())
    dest = ROOT / "reports" / "frontend_gate"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / f"{fe.parent.name}_{fe.name}.json").write_text(json.dumps({"frontend": str(fe), "pass": ok_all, "gates": res}, indent=1), encoding="utf-8")
    for k, v in res.items():
        print(f"{'PASS' if v['pass'] else 'FAIL'}  {k}" + (f"  missing={v.get('missing')}" if v.get("missing") else ""))
    print("FRONTEND GATE:", "PASS" if ok_all else "FAIL")
    return 0 if ok_all else 1


if __name__ == "__main__":
    if shutil.which("npm") is None:
        print("npm not found on PATH")
        raise SystemExit(2)
    raise SystemExit(main())
