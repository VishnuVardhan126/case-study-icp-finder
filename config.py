"""Project settings. Everything configurable lives here or in the .env file."""

import os
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent
load_dotenv(ROOT / ".env")

# --- Folders -------------------------------------------------------------
CACHE_DIR = ROOT / "cache"   # scraped pages + AI results (safe to delete to start fresh)
DATA_DIR = ROOT / "data"     # CSV outputs and reports
CACHE_DIR.mkdir(exist_ok=True)
DATA_DIR.mkdir(exist_ok=True)

# --- Where it runs -------------------------------------------------------
# Streamlit Community Cloud checks the repo out under /mount/src/. ICP_CLOUD=1 forces cloud mode
# (for testing it locally). Cloud mode: demo first, no browser fallback, smaller runs, and only the
# visitor's own Gemini key (a key in the environment is ignored there).
IS_CLOUD = os.getenv("ICP_CLOUD", "").strip() == "1" or ROOT.as_posix().startswith("/mount/src/")
# The website replaced the online Streamlit app (Phase 8 D): online, app.py only points there.
# On your own computer the full Streamlit app still runs. ICP_STREAMLIT_FULL=1 brings it back online.
NEW_SITE_URL = "https://case-study-icp-finder.vercel.app"
SHOW_MOVED_PAGE = IS_CLOUD and os.getenv("ICP_STREAMLIT_FULL", "").strip() != "1"

# --- Gemini --------------------------------------------------------------
GEMINI_API_KEY = "" if IS_CLOUD else os.getenv("GEMINI_API_KEY", "").strip()
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "").strip() or "gemini-3.5-flash-lite"
GEMINI_MIN_SECONDS_BETWEEN_CALLS = 4.0   # free tier allows only a few requests per minute
GEMINI_MAX_RETRIES = 5

# --- Polite scraping -----------------------------------------------------
USER_AGENT = (
    "CaseStudyICPFinder/0.1 (portfolio research project; "
    "reads public case study pages only)"
)
REQUEST_TIMEOUT = 15          # seconds
REQUEST_DELAY_SECONDS = 1.5   # pause between requests to the same site
MAX_CASE_STUDIES_PER_COMPETITOR = 30   # change here, or `scraper.py --limit N`
# Relevance mode reads (and caches) this many pages per competitor, newest first,
# to score them against the keywords. About 2 s per new page: 200 pages = ~7 min once.
RELEVANCE_SCREEN_MAX = 200
# App settings: the cloud gets smaller defaults so a free-tier run finishes in minutes.
APP_DEFAULT_LIMIT = 10 if IS_CLOUD else MAX_CASE_STUDIES_PER_COMPETITOR
APP_MAX_LIMIT = 30 if IS_CLOUD else 100
APP_DEFAULT_SCREEN = 60 if IS_CLOUD else RELEVANCE_SCREEN_MAX
APP_MAX_SCREEN = 150 if IS_CLOUD else 500

# --- Page quality (Phase 3) ----------------------------------------------
MIN_WORDS_GOOD = 150      # fewer words than this = "low quality"
JS_RETRY_WORDS = 50       # fewer words than this from requests = try the browser

# --- Playwright (optional browser fallback + chart PNGs + PDF) -------------
# Optional: `pip install -r requirements-browser.txt` then `python -m playwright install chromium`.
# To keep the browser somewhere else than Playwright's default folder, set
# PLAYWRIGHT_BROWSERS_PATH in .env (load_dotenv above puts it in the environment).
_pw_path = os.getenv("PLAYWRIGHT_BROWSERS_PATH", "").strip()
PLAYWRIGHT_BROWSERS_PATH = Path(_pw_path) if _pw_path else None
BROWSER_TIMEOUT_MS = 30_000
BROWSER_SETTLE_MS = 2_500  # wait after load so JavaScript can draw the page


class ConfigError(RuntimeError):
    """Raised when a required setting is missing."""


def require_api_key() -> str:
    if not GEMINI_API_KEY:
        raise ConfigError(
            "GEMINI_API_KEY is missing. Paste your free key from https://aistudio.google.com/apikey "
            "in the app's sidebar, or copy .env.example to .env and put it there."
        )
    return GEMINI_API_KEY
