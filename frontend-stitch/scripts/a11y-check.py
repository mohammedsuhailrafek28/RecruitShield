"""axe-core WCAG 2.0/2.1 A + AA scan of every frontend-stitch route (Playwright, headless Chrome).

Usage: python scripts/a11y-check.py <case_id> [path/to/axe.min.js] [base_url]
  case_id   a completed investigation id on the running backend (case routes are scanned with it)
  axe.min.js from `npm i axe-core@4` (default: ./node_modules/axe-core/axe.min.js)
Writes ../reports/frontend/visual/axe.json. Automated checks cover only part of WCAG; manual review is still needed.
"""

import json
import sys
from pathlib import Path

from playwright.sync_api import sync_playwright

case = sys.argv[1]
axe = Path(sys.argv[2] if len(sys.argv) > 2 else "node_modules/axe-core/axe.min.js").read_text()
base = sys.argv[3] if len(sys.argv) > 3 else "http://127.0.0.1:3100"
routes = ["/", "/app", "/app/new", "/app/archive", "/app/demo", "/app/research", "/app/status"] + [
    f"/app/cases/{case}{t}" for t in ("", "/evidence", "/relationships", "/decision", "/report")
]
out = {}
with sync_playwright() as p:
    b = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader"])
    pg = b.new_page(viewport={"width": 1440, "height": 900})
    for r in routes:
        pg.goto(base + r, wait_until="networkidle")
        pg.wait_for_timeout(1500)
        pg.add_script_tag(content=axe)
        res = pg.evaluate(
            "async()=>{const r=await axe.run(document,{runOnly:['wcag2a','wcag2aa','wcag21aa']});"
            "return r.violations.map(v=>({id:v.id,impact:v.impact,n:v.nodes.length,help:v.help,sample:v.nodes.slice(0,2).map(n=>n.target.join(' '))}))}"
        )
        key = r.replace(case, "{id}")
        out[key] = res
        print(key, [(v["id"], v["impact"], v["n"]) for v in res])
Path("../reports/frontend/visual/axe.json").write_text(json.dumps(out, indent=1))
