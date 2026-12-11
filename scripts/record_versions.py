"""Record exact runtime versions (Python packages, Node packages, git commit) to a JSON file.

    python scripts/record_versions.py [out.json]
"""

from __future__ import annotations

import importlib.metadata as md
import json
import platform
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = ["fastapi", "uvicorn", "pydantic", "httpx", "dnspython", "scikit-learn", "numpy", "pandas", "scipy", "adaption",
      "torch", "transformers", "peft", "accelerate", "bitsandbytes", "huggingface-hub", "pytest", "ruff", "mypy"]


def _cmd(args: list[str]) -> str:
    try:
        return subprocess.run(args, capture_output=True, text=True, timeout=20, cwd=ROOT, shell=sys.platform == "win32").stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "not found"


def main() -> None:
    pkgs = {}
    for p in PY:
        try:
            pkgs[p] = md.version(p)
        except md.PackageNotFoundError:
            pkgs[p] = None
    lock = ROOT / "frontend" / "package-lock.json"
    node_pkgs = {}
    if lock.exists():
        lk = json.loads(lock.read_text(encoding="utf-8")).get("packages", {})
        for name in ("next", "react", "react-dom", "typescript", "tailwindcss", "eslint"):
            node_pkgs[name] = lk.get(f"node_modules/{name}", {}).get("version")
    out = {"python": sys.version.split()[0], "platform": platform.platform(), "python_packages": pkgs,
           "node": _cmd(["node", "--version"]), "npm": _cmd(["npm", "--version"]), "frontend_locked_packages": node_pkgs,
           "git_commit": _cmd(["git", "rev-parse", "HEAD"])}
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "reports" / "windows" / "setup_env.json"
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
