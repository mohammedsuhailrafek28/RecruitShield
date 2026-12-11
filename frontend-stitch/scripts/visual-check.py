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
    arts = page.locator("article")
    for i in range(arts.count()):
        arts.nth(i).scroll_into_view_if_needed()
        page.evaluate("(i)=>{const a=document.querySelectorAll('article')[i]; scrollTo(0, a.getBoundingClientRect().top + scrollY - innerHeight*0.25)}", i)
        page.wait_for_timeout(2200)  # engine eases ~1 s; SwiftShader frames are slow
        canvas_top = page.evaluate("document.querySelector('canvas') ? Math.round(document.querySelector('canvas').getBoundingClientRect().top) : null")
        res["checks"].setdefault("canvas_top_px_per_chapter", []).append(canvas_top)
        labels = page.evaluate("[...document.querySelectorAll('canvas ~ div span')].map(s=>s.textContent)")
        res["checks"].setdefault("labels_per_chapter", []).append(labels)
        res["checks"].setdefault("renderer_per_chapter", []).append(page.evaluate("(()=>{const c=document.querySelector('canvas');return c?{calls:+c.dataset.drawCalls,triangles:+c.dataset.triangles}:null})()"))
        shot(page, f"landing_ch{i + 1}")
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
