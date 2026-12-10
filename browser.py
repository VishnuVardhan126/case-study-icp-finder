"""Playwright fallback: open a page in a real (headless) Chromium browser.

Used when plain `requests` is blocked or gets an empty page because the site
draws its content with JavaScript. Same answer shape as discover_urls.fetch(),
plus "method": "playwright". Results are cached in cache/browser.

We do not solve CAPTCHAs or hide that we are a bot: the browser keeps its normal
user agent with our project name added. If a site still blocks it, the page is
marked "blocked" and we move on.
"""

import atexit
import hashlib
import json
from urllib.parse import urlparse

import config  # sets PLAYWRIGHT_BROWSERS_PATH before playwright is imported
import polite

BROWSER_CACHE = config.CACHE_DIR / "browser"
BROWSER_CACHE.mkdir(parents=True, exist_ok=True)

_pw = _browser = _context = None


def available() -> bool:
    """True when the browser fallback can be used: Playwright installed, not in the cloud."""
    if config.IS_CLOUD:
        return False
    try:
        import playwright.sync_api  # noqa: F401
    except ImportError:
        return False
    return config.PLAYWRIGHT_BROWSERS_PATH is None or config.PLAYWRIGHT_BROWSERS_PATH.exists()


def _get_context():
    global _pw, _browser, _context
    if _context is None:
        from playwright.sync_api import sync_playwright
        _pw = sync_playwright().start()
        _browser = _pw.chromium.launch(headless=True)
        page = _browser.new_page()
        base_ua = page.evaluate("navigator.userAgent")
        page.close()
        _context = _browser.new_context(
            user_agent=f"{base_ua} {config.USER_AGENT.split(' ')[0]}",  # + CaseStudyICPFinder/0.1
            locale="en-US",
            viewport={"width": 1366, "height": 900},
        )
    return _context


def close() -> None:
    global _pw, _browser, _context
    try:
        if _browser:
            _browser.close()
        if _pw:
            _pw.stop()
    except Exception:
        pass
    _pw = _browser = _context = None


atexit.register(close)


def fetch_browser(url: str, refresh: bool = False) -> dict:
    key = hashlib.sha1(url.encode()).hexdigest()
    meta_file, body_file = BROWSER_CACHE / f"{key}.json", BROWSER_CACHE / f"{key}.body"
    if meta_file.exists() and not refresh:
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        meta["body"] = body_file.read_bytes() if body_file.exists() else b""
        return meta

    from playwright.sync_api import Error as PWError
    from playwright.sync_api import TimeoutError as PWTimeout

    host = urlparse(url).netloc
    polite.wait(host)
    meta = {"url": url, "final_url": url, "status": None, "error": None, "method": "playwright"}
    body = b""
    try:
        page = _get_context().new_page()
    except Exception as e:   # Chromium not installed or cannot start: treat like a failed fetch
        polite.done(host)
        meta["error"] = f"browser not available ({str(e).splitlines()[0][:100]})"
        meta["body"] = body
        return meta
    try:
        resp = page.goto(url, wait_until="domcontentloaded", timeout=config.BROWSER_TIMEOUT_MS)
        ctype = (resp.headers.get("content-type", "") if resp else "").lower()
        if "xml" in ctype or "text/plain" in ctype:   # sitemaps, robots.txt
            body = resp.body()
        else:
            page.wait_for_timeout(config.BROWSER_SETTLE_MS)
            body = page.content().encode("utf-8")
        meta.update(status=resp.status if resp else None, final_url=page.url)
    except PWTimeout:
        meta["error"] = "timeout (no answer, browser)"
    except PWError as e:
        meta["error"] = f"browser error ({str(e).splitlines()[0][:100]})"
    finally:
        page.close()
        polite.done(host)

    if meta["status"] is not None and meta["status"] < 500 and meta["status"] != 429:
        meta_file.write_text(json.dumps(meta), encoding="utf-8")
        body_file.write_bytes(body)
    meta["body"] = body
    return meta
