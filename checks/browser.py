"""Run after installing Playwright and Chromium. Requires a free port 8765."""
import os
from pathlib import Path
import re
import subprocess
import sys
from playwright.sync_api import sync_playwright

proc = subprocess.Popen([sys.executable,"-u","-m","saltzer","--demo"],
                        stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
try:
    for line in proc.stdout:
        if line.startswith("Open "):
            url = line.strip().split()[1]
        if "Uvicorn running" in line:
            break
    else:
        raise RuntimeError("Demo startup failed")
    with sync_playwright() as p:
        browser = p.chromium.launch(executable_path=os.getenv("CHROMIUM_PATH"))
        page = browser.new_page(viewport={"width":1280,"height":840})
        errors = []
        page.on("pageerror",lambda e:errors.append(e))
        page.on("dialog",lambda dialog:dialog.accept())
        page.goto(url)
        page.wait_for_selector(".actions")
        assert "#" not in page.url
        out = Path("screenshots")
        out.mkdir(exist_ok=True)
        page.screenshot(path=out/"desktop-review.png", full_page=True)
        page.get_by_text("Approve hold",exact=True).click()
        page.locator("#notice").get_by_text(re.compile("applied")).wait_for()
        page.set_viewport_size({"width":375,"height":812})
        page.get_by_text("History",exact=True).click()
        page.locator("#list").get_by_text("WT-2103",exact=True).click()
        page.get_by_text("dispatcher · applied",exact=False).wait_for()
        page.screenshot(path=out/"mobile-history.png", full_page=True)
        assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        page.get_by_text("Lock desk").click()
        assert page.locator("#login").is_visible()
        assert not errors, errors
        for width in (320, 390, 1280):
            page.set_viewport_size({"width":width,"height":844})
            page.goto(Path("examples/story.html").resolve().as_uri())
            for label, ref in [("Refunds","RF-812"),("Deploys","DP-42"),("Freight","WT-2048")]:
                page.get_by_text(label,exact=True).click()
                page.get_by_text(ref,exact=True).wait_for()
                page.get_by_text("Replay ↻").click()
                assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
        assert not errors, errors
        browser.close()
finally:
    proc.terminate()
    proc.wait(timeout=10)
