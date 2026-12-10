"""Screenshot the mockups (full page) at laptop and phone width."""
import os, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
import config  # noqa: E402,F401  (loads .env: PLAYWRIGHT_BROWSERS_PATH)
from playwright.sync_api import sync_playwright
here = Path(__file__).parent
out = here / "screenshots"; out.mkdir(exist_ok=True)
shots = [("welcome.html", "welcome-laptop", 1440, False), ("welcome.html", "welcome-phone", 390, False),
         ("results.html", "results-laptop", 1440, True), ("results.html?menu=1", "results-menu", 1440, False),
         ("results.html", "results-phone", 390, True)]
with sync_playwright() as p:
    b = p.chromium.launch()
    for page, name, w, full in shots:
        pg = b.new_page(viewport={"width": w, "height": 900}, device_scale_factor=2 if w < 500 else 1)
        errs = []; pg.on("pageerror", lambda e: errs.append(str(e)))
        pg.goto((here / page.split("?")[0]).as_uri() + ("?" + page.split("?")[1] if "?" in page else ""))
        pg.wait_for_load_state("networkidle"); pg.wait_for_timeout(800)
        pg.screenshot(path=str(out / f"{name}.png"), full_page=full or name.startswith("welcome"))
        print(name, "errors:", errs)
    b.close()
