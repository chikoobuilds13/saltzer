from pathlib import Path
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.launch()
    for width in [375, 1280]:
        page = browser.new_page(viewport={"width":width,"height":850}, reduced_motion="reduce")
        errors = []
        page.on("pageerror", lambda error: errors.append(error))
        page.goto((Path("examples/saltzer.html").resolve()).as_uri())
        for btn, outcome in [("yes","applied"),("no","rejected"),("no","stale"),("no","expired")]:
            page.click("#"+btn)
            assert page.inner_text("#outcome") == "Good call · "+outcome
            page.click("#retry")
            assert "No additional update" in page.inner_text("#retryResult")
            page.click("#conflict")
            assert "409 Conflict" in page.inner_text("#retryResult")
            assert page.evaluate("document.documentElement.scrollWidth <= innerWidth")
            page.click("#next")
        assert "4 of 4 correct" in page.inner_text("#retryResult")
        page.click("#reset")
        page.click("#no")
        assert "Take another look" in page.inner_text("#outcome")
        assert not errors, errors
        page.close()
    browser.close()
