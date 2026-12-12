"""Browser acceptance pass for frontend-stitch (Playwright, headless Chrome, software WebGL via SwiftShader).

Usage: python scripts/visual-check.py [base_url] [out_dir]
Requires the frontend (default http://127.0.0.1:3100) and the FastAPI backend behind its /api proxy.
Writes PNG screenshots plus results.json (console errors, page errors, failed requests, checks, renderer stats).
This drives a REAL investigation through the UI against the real backend: nothing is mocked.
"""

import json
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:3100"
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "../reports/frontend/visual")
OUT.mkdir(parents=True, exist_ok=True)
res: dict = {"base": BASE, "pages": {}, "checks": {}, "console_errors": [], "page_errors": [], "failed_requests": []}


def attach(page, tag):
    page.on("console", lambda m: m.type == "error" and res["console_errors"].append({"page": tag, "text": m.text[:300]}))
    page.on("pageerror", lambda e: res["page_errors"].append({"page": tag, "text": str(e)[:300]}))
    page.on("requestfailed", lambda r: res["failed_requests"].append({"page": tag, "url": r.url, "err": r.failure}))


def shot(page, name, full=False):
    page.screenshot(path=str(OUT / f"{name}.png"), full_page=full)


with sync_playwright() as p:
    browser = p.chromium.launch(executable_path="/usr/bin/google-chrome", args=["--use-angle=swiftshader", "--enable-unsafe-swiftshader", "--ignore-gpu-blocklist"])

    # ---- Landing, desktop
    ctx = browser.new_context(viewport={"width": 1440, "height": 900})
    page = ctx.new_page(); attach(page, "landing")
    t0 = time.time(); page.goto(BASE + "/", wait_until="networkidle"); res["pages"]["landing_load_s"] = round(time.time() - t0, 2)
    page.wait_for_timeout(2500)
    h1 = page.locator("h1").inner_text()
    heads = [h1] + page.locator("article h2").all_inner_texts()
    res["checks"]["chapter_headlines"] = heads
    doc_h = page.evaluate("document.documentElement.scrollHeight"); vh = page.evaluate("innerHeight")
    narrative_h = page.evaluate("document.querySelector('section[aria-label]').getBoundingClientRect().height")
    res["checks"]["page_height_vh"] = round(doc_h / vh, 2); res["checks"]["narrative_height_vh"] = round(narrative_h / vh, 2)
    res["checks"]["canvas_present"] = page.locator("canvas").count()
    res["checks"]["webgl_fallback_shown"] = page.get_by_text("static drawing").count() > 0
    # ---- narrative synchronisation: scroll each chapter to the reading line, forward then reverse, and compare
    # the article under the reading line, aria-current, the chapter rail, the scene's displayed progress and the callouts
    expected_labels = [["10-level limestone atrium"], ["Company existence · supported"], ["3 routes, 1 upstream source"],
                       ["Contradiction: the bridge does not reach"], ["Rules · trained model · evidence safeguard"], ["The path that holds up"]]
    n_art = page.locator("article").count()
    sync = []
    order = list(range(n_art)) + list(range(n_art - 2, -1, -1))
    for step, i in enumerate(order):
        # put the article's heading block on the reading line (50% of the viewport)
        page.evaluate("(i)=>{const a=document.querySelectorAll('article')[i]; const r=a.getBoundingClientRect(); scrollTo(0, scrollY + r.top + r.height/2 - innerHeight*0.5)}", i)
        page.wait_for_timeout(2600)  # engine easing; SwiftShader frames are slow
        st = page.evaluate("""()=>{const arts=[...document.querySelectorAll('article')]; const mid=innerHeight*0.5;
          const under=arts.findIndex(a=>{const r=a.getBoundingClientRect(); return r.top<=mid && mid<r.bottom});
          const cur=arts.findIndex(a=>a.getAttribute('aria-current')==='step');
          const rail=[...document.querySelectorAll('ol li')].findIndex(li=>li.textContent.includes('·'));
          const c=document.querySelector('canvas'); const sp=c? +c.dataset.sceneProgress : null;
          const labels=[...document.querySelectorAll('[data-callout]')].map(e=>e.dataset.callout);
          return {under,cur,rail,scene:sp,labels, calls:c?+c.dataset.drawCalls:null, tris:c?+c.dataset.triangles:null}}""")
        st["chapter"] = i
        st["direction"] = "forward" if step < n_art else "reverse"
        st["ok"] = (st["under"] == i and st["cur"] == i and st["rail"] == i and st["scene"] is not None and abs(st["scene"] - i) < 0.02
                    and all(l in st["labels"] for l in expected_labels[i]))
        sync.append(st)
        if step < n_art:
            res["checks"].setdefault("canvas_top_px_per_chapter", []).append(page.evaluate("Math.round(document.querySelector('canvas').getBoundingClientRect().top)"))
            res["checks"].setdefault("renderer_per_chapter", []).append({"calls": st["calls"], "triangles": st["tris"]})
            res["checks"].setdefault("labels_per_chapter", []).append(st["labels"])
            shot(page, f"landing_ch{i + 1}")
    res["checks"]["sync"] = sync
    res["checks"]["sync_all_ok"] = all(s["ok"] for s in sync)
    page.evaluate("scrollTo(0, document.body.scrollHeight)"); page.wait_for_timeout(800); shot(page, "landing_end")
    page.goto(BASE + "/", wait_until="networkidle"); shot(page, "landing_full", full=True)
    ctx.close()

    # ---- Landing, reduced motion and mobile
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, reduced_motion="reduce"); page = ctx.new_page(); attach(page, "landing-reduced")
    page.goto(BASE + "/", wait_until="networkidle"); page.wait_for_timeout(2000); shot(page, "landing_reduced_motion"); ctx.close()
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True); page = ctx.new_page(); attach(page, "landing-mobile")
    page.goto(BASE + "/", wait_until="networkidle"); page.wait_for_timeout(1000)
    res["checks"]["mobile_canvas_count"] = page.locator("canvas").count()
    res["checks"]["mobile_horizontal_overflow"] = page.evaluate("document.documentElement.scrollWidth > innerWidth")
    shot(page, "landing_mobile"); shot(page, "landing_mobile_full", full=True); ctx.close()

    # ---- Product workflow (desktop): real investigation through the UI
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}); page = ctx.new_page(); attach(page, "app")
    for route in ["/app", "/app/status", "/app/research", "/app/demo", "/app/archive"]:
        page.goto(BASE + route, wait_until="networkidle"); page.wait_for_timeout(1200)
        shot(page, "app" + route.replace("/app", "").replace("/", "_") or "app_overview", full=True)
    page.goto(BASE + "/app/new?demo=01_genuine_company_impersonating_recruiter", wait_until="networkidle"); page.wait_for_timeout(800)
    shot(page, "new_prefilled", full=True)
    page.get_by_role("button", name="Start investigation").click()
    page.wait_for_url("**/app/cases/**", timeout=15000)
    case_url = page.url; res["checks"]["case_url"] = case_url
    shot(page, "processing")
    page.get_by_text("Final assessment").first.wait_for(timeout=60000)
    page.wait_for_timeout(800); shot(page, "workspace", full=True)
    for tab in ["evidence", "relationships", "decision", "report"]:
        page.goto(case_url.rstrip("/") + "/" + tab, wait_until="networkidle"); page.wait_for_timeout(1200); shot(page, tab, full=True)
    page.goto(BASE + "/app/cases/0000000000000000", wait_until="networkidle"); page.wait_for_timeout(1500); shot(page, "case_not_found")
    page.goto(BASE + "/app/cases/not-an-id", wait_until="networkidle"); page.wait_for_timeout(800); shot(page, "case_invalid_id")
    page.goto(BASE + "/app/archive", wait_until="networkidle"); page.wait_for_timeout(1500); shot(page, "archive_after", full=True)
    res["checks"]["archive_rows"] = page.locator("tbody tr").count()
    ctx.close()

    # ---- Mobile workspace
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True); page = ctx.new_page(); attach(page, "app-mobile")
    page.goto(case_url, wait_until="networkidle"); page.wait_for_timeout(1500)
    res["checks"]["mobile_app_horizontal_overflow"] = page.evaluate("document.documentElement.scrollWidth > innerWidth")
    shot(page, "workspace_mobile", full=True); ctx.close()
    browser.close()

(OUT / "results.json").write_text(json.dumps(res, indent=2))
print(json.dumps({k: res[k] for k in ("checks", "pages")}, indent=1))
print("console_errors", len(res["console_errors"]), "page_errors", len(res["page_errors"]), "failed_requests", len(res["failed_requests"]))
for e in (res["console_errors"] + res["page_errors"])[:12]:
    print(" ", e)
