"""Phase 3: download case study pages and save the clean story text.

For each competitor (from data/urls/<name>.json, made by discover_urls.py):
  1. Pick up to N case studies (default 30): newest first if the sitemap gave
     <lastmod> dates, otherwise in sitemap order.
  2. Download each page politely (robots.txt, 1.5-2 s gap, clear User-Agent).
  3. Pull out only the main story text with trafilatura (no menus, footers,
     cookie banners, "related stories"). Separately keep the page header
     (tags like "Enterprise", stat boxes) that trafilatura drops on some sites.
  4. If requests is blocked or the text is (almost) empty, because the page is
     drawn with JavaScript, try again in a real browser (Playwright).
  5. Grade the page: ok / low quality / blocked / failed.
  6. Save one JSON file per page in data/pages/<competitor>/. Pages already
     saved are skipped, so a stopped run resumes where it left off.

Usage:
    python scraper.py zendesk intercom hubspot          # names = files in data/urls/
    python scraper.py hubspot --limit 10
    python scraper.py servicenow --retry                # try non-ok pages again
    python scraper.py hubspot --reextract               # re-read page headers from the cache
"""

import argparse
import hashlib
import json
import re
from datetime import datetime, timezone
from urllib.parse import urlparse

import trafilatura
from bs4 import BeautifulSoup, NavigableString

import browser
import config
import discover_urls as du
from competitors import slugify

PAGES_DIR = config.DATA_DIR / "pages"
PAGES_DIR.mkdir(parents=True, exist_ok=True)

STATUS_RANK = {"ok": 0, "low quality": 1, "blocked": 2, "failed": 3}

# Text that means "we got a bot wall or an error page, not the story".
BLOCK_MARKERS = (
    "access denied", "verify you are human", "are you a robot", "captcha",
    "please enable javascript", "enable javascript and cookies", "request blocked",
    "attention required", "just a moment...", "cloudflare ray id", "unusual traffic",
    "pardon our interruption", "you have been blocked", "403 forbidden",
)


# --------------------------------------------------------------------------
# Choosing which pages to download
# --------------------------------------------------------------------------
def select_urls(discovery: dict, limit: int) -> list[str]:
    """Newest `limit` URLs by sitemap <lastmod>; URLs without a date come after,
    in sitemap order. With no dates at all, this is simply the first `limit`."""
    urls = discovery.get("case_study_urls", [])
    dates = discovery.get("lastmod", {})
    order = {u: i for i, u in enumerate(urls)}
    dated = sorted((u for u in urls if u in dates), key=lambda u: (dates[u][:19], -order[u]), reverse=True)
    undated = [u for u in urls if u not in dates]
    return (dated + undated)[:limit]


# --------------------------------------------------------------------------
# Text extraction + quality
# --------------------------------------------------------------------------
def extract(html: str, url: str) -> tuple[str, str]:
    """(title, main text). Empty strings if nothing useful is found."""
    if not html.strip():
        return "", ""
    text = trafilatura.extract(
        html, url=url, favor_precision=True, include_comments=False,
        include_tables=True, include_links=False, include_images=False, deduplicate=True,
    ) or ""
    title = ""
    meta = trafilatura.extract_metadata(html)
    if meta and meta.title:
        title = meta.title
    if not title:
        tag = BeautifulSoup(html, "lxml").title
        title = tag.get_text(strip=True) if tag else ""
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return title.strip(), text


HEADER_MAX_WORDS = 120
HEADER_STOP_CHARS = 80   # a line this long that is in the story = a paragraph: the story has begun
HEADER_SKIP_TAGS = {"script", "style", "noscript", "svg", "template", "button", "nav", "form", "h1"}


def _squash(s: str) -> str:
    return " ".join(s.lower().replace("’", "'").split())


def page_header(html: str, body_text: str) -> str:
    """The short visible bits between the page's <h1> and the start of the story
    text that trafilatura kept: tags ("Marketing & Advertising", "Enterprise") and
    stat boxes ("~$100K / saved annually ..."). trafilatura drops these on some
    sites (HubSpot). Stops at the first long line that is already in the story,
    so the 'related stories' cards further down are never read. Lines already
    in the story text are left out. Empty string if there is nothing new."""
    if not html.strip() or not body_text.strip():
        return ""
    soup = BeautifulSoup(html, "lxml")
    h1 = soup.find("h1")
    if h1 is None:
        return ""
    body = _squash(body_text)
    body_lines = {_squash(x) for x in body_text.splitlines()}
    lines, words = [], 0
    for s in h1.next_elements:
        if type(s) is not NavigableString:
            continue
        if any(p.name in HEADER_SKIP_TAGS for p in s.parents):
            continue
        t = " ".join(s.split())
        if not t:
            continue
        n = _squash(t)
        if len(t) >= HEADER_STOP_CHARS and n in body:
            break                # a paragraph of the story: the story text has started
        if n in body_lines or (len(t) >= 25 and n in body):
            continue             # already in the story text (e.g. a stat caption repeated below)
        lines.append(t)
        words += len(t.split())
        if words >= HEADER_MAX_WORDS:
            break
    return "\n".join(lines)


def word_count(text: str) -> int:
    return len(text.split())


def judge(res: dict, title: str, text: str) -> tuple[str, str]:
    """(status, note) for one download."""
    if res.get("error"):
        return ("blocked" if "timeout" in res["error"] else "failed"), res["error"]
    code = res.get("status")
    if code in (401, 403, 429, 503):
        return "blocked", f"HTTP {code}"
    if code is None or code >= 400:
        return "failed", f"HTTP {code}"
    words = word_count(text)
    sample = (title + " " + text[:1500]).lower()
    if words < 400 and any(m in sample for m in BLOCK_MARKERS):
        return "blocked", "bot check / blocked page text"
    if words == 0:
        return "low quality", "no story text found (JavaScript page?)"
    if words < config.MIN_WORDS_GOOD:
        return "low quality", f"only {words} words (< {config.MIN_WORDS_GOOD})"
    return "ok", ""


def _attempt(url: str, res: dict) -> dict:
    html = res.get("body", b"").decode("utf-8", "replace")
    title, text = extract(html, res.get("final_url") or url)
    status, note = judge(res, title, text)
    return {"url": url, "final_url": res.get("final_url"), "title": title, "text": text,
            "header": page_header(html, text),
            "word_count": word_count(text), "method": res.get("method", "requests"),
            "status": status, "http_status": res.get("status"), "note": note}


def cached_html(url: str, method: str) -> str | None:
    """The saved download of a page (never goes online). None if not cached."""
    folder = browser.BROWSER_CACHE if method == "playwright" else du.HTTP_CACHE
    body = folder / f"{hashlib.sha1(url.encode()).hexdigest()}.body"
    return body.read_bytes().decode("utf-8", "replace") if body.exists() else None


def add_headers(slug: str) -> tuple[int, int, int]:
    """Fill in `header` for pages saved before it existed, from the cached
    download only (no internet). The story text is not touched, so cached
    Gemini answers for pages with no new header stay valid.
    Returns (pages, pages with a header, pages with no cached download)."""
    pages = with_header = missing = 0
    for f in sorted((PAGES_DIR / slug).glob("*.json")):
        rec = json.loads(f.read_text(encoding="utf-8"))
        pages += 1
        html = cached_html(rec["url"], rec.get("method", "requests"))
        if html is None:
            missing += 1
            continue
        rec["header"] = page_header(html, rec["text"])
        with_header += bool(rec["header"])
        f.write_text(json.dumps(rec, indent=2, ensure_ascii=False), encoding="utf-8")
    return pages, with_header, missing


def page_file(competitor_slug: str, url: str):
    last = [s for s in urlparse(url).path.split("/") if s]
    name = slugify(last[-1] if last else "page")[:60]
    return PAGES_DIR / competitor_slug / f"{name}-{hashlib.sha1(url.encode()).hexdigest()[:8]}.json"


def scrape_page(url: str, competitor: str, rp, retry: bool = False) -> dict:
    out = page_file(slugify(competitor), url)
    if out.exists():
        saved = json.loads(out.read_text(encoding="utf-8"))
        if saved["status"] == "ok" or not retry:
            saved["from_cache"] = True
            return saved

    if not rp.can_fetch(config.USER_AGENT, url):
        rec = {"url": url, "final_url": url, "title": "", "text": "", "header": "", "word_count": 0,
               "method": "none", "status": "blocked", "http_status": None,
               "note": "robots.txt does not allow it"}
    else:
        rec = _attempt(url, du.fetch(url))
        needs_browser = rec["status"] == "blocked" or (
            rec["status"] in ("ok", "low quality") and rec["word_count"] < config.JS_RETRY_WORDS)
        if rec["method"] == "requests" and needs_browser and browser.available():
            second = _attempt(url, browser.fetch_browser(url))
            second["note"] = (second["note"] + "; " if second["note"] else "") + \
                f"browser retry (requests: {rec['status']}, {rec['word_count']} words)"
            if (STATUS_RANK[second["status"]], -second["word_count"]) < \
               (STATUS_RANK[rec["status"]], -rec["word_count"]):
                rec = second
            else:
                rec["note"] += "; browser retry did not help"

    rec.update(competitor=competitor, fetched_at=datetime.now(timezone.utc).isoformat(timespec="seconds"))
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(rec, indent=2, ensure_ascii=False), encoding="utf-8")  # saved at once = resumable
    return rec


MODES = ("relevant", "newest")


def selection_file(slug: str, data_dir=None):
    """Which pages of this competitor are in the analysis (written by scrape_competitor)."""
    return (data_dir or config.DATA_DIR) / "selection" / f"{slug}.json"


def selected_urls(slug: str, data_dir=None) -> list[str] | None:
    """The chosen URLs from the last scrape, or None if there is no selection file
    (then every saved page of the competitor is used, as before Phase 6)."""
    f = selection_file(slug, data_dir)
    if not f.exists():
        return None
    return [p["url"] for p in json.loads(f.read_text(encoding="utf-8"))["selected"]]


def scrape_competitor(slug: str, limit: int = config.MAX_CASE_STUDIES_PER_COMPETITOR,
                      retry: bool = False, progress=None, mode: str = "newest",
                      keywords: list[str] | None = None, screen: int | None = None,
                      data_dir=None, broad: list[str] | None = None) -> tuple[list[dict], dict]:
    """Scrape one competitor and choose its pages. Returns (chosen records, selection).

    mode "newest":   the newest `limit` pages (sitemap dates), as in Phase 3.
    mode "relevant": read the newest `screen` pages (default RELEVANCE_SCREEN_MAX),
                     score each against `keywords` (relevance.py) and keep the top `limit`.
    The selection (with every screened page's score) is saved to
    <data_dir>/selection/<slug>.json. `progress(i, total, record)` is called after each page."""
    import relevance
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    disc_file = du.OUT_DIR / f"{slug}.json"
    if not disc_file.exists():
        raise FileNotFoundError(f"{disc_file} not found: run discover_urls.py first")
    disc = json.loads(disc_file.read_text(encoding="utf-8"))
    if disc.get("fetch_method") == "playwright":
        du.BROWSER_HOSTS.add(disc["final_domain"])
    keywords, broad = relevance.split_keywords(keywords, broad)
    if mode == "relevant" and not keywords:
        raise ValueError("relevant mode needs (strong) keywords")
    n_read = limit if mode == "newest" else (screen or config.RELEVANCE_SCREEN_MAX)
    urls = select_urls(disc, n_read)
    selection = {"competitor": disc["competitor"], "slug": slug, "mode": mode, "limit": limit,
                 "keywords": keywords if mode == "relevant" else [],
                 "broad_keywords": broad if mode == "relevant" else [], "found": len(disc.get("case_study_urls", [])),
                 "screened": len(urls), "dated": bool(disc.get("lastmod")), "note": "", "selected": [],
                 "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    records = []
    if urls:
        final = urlparse(disc["final_url"])
        rp = du.get_robots(f"{final.scheme}://{final.netloc}")
        for i, url in enumerate(urls, 1):
            rec = scrape_page(url, disc["competitor"], rp, retry)
            records.append(rec)
            if progress:
                progress(i, len(urls), rec)
    dates, order = disc.get("lastmod", {}), {u: i for i, u in enumerate(disc.get("case_study_urls", []))}
    by_url = {r["url"]: r for r in records}
    if mode == "newest":
        chosen = [{"url": r["url"], "title": r.get("title", ""), "date": dates.get(r["url"], "")}
                  for r in records]
    else:
        cands = []
        for r in records:
            s = relevance.score_page(r["url"], r.get("title", ""), r.get("header", ""), r.get("text", ""),
                                     keywords, broad)
            cands.append({"url": r["url"], "title": r.get("title", ""), "date": dates.get(r["url"], ""),
                          "order": order.get(r["url"], 0), "usable": r["status"] in ("ok", "low quality"), **s})
        chosen, selection["note"] = relevance.rank(cands, limit)
        selection["relevant"] = sum(c["relevant"] for c in cands if c["usable"])
        selection["backup"] = sum(c["backup"] for c in cands if c["usable"])
        selection["scores"] = [{k: c[k] for k in ("url", "score", "strong", "text_hits", "relevant", "backup")}
                               for c in sorted(cands, key=lambda c: -c["score"])]
    selection["selected"] = [{k: c[k] for k in c if k in ("url", "title", "date", "score", "strong", "text_hits")}
                             for c in chosen]
    out = selection_file(slug, data_dir)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(selection, indent=2, ensure_ascii=False), encoding="utf-8")
    return [by_url[c["url"]] for c in chosen], selection


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def first_words(text: str, n: int = 150) -> str:
    words = text.split()
    return " ".join(words[:n]) + (" ..." if len(words) > n else "")


def main() -> None:
    ap = argparse.ArgumentParser(description="Download case study pages and save clean text.")
    ap.add_argument("competitors", nargs="+", help="names of files in data/urls/ (e.g. zendesk)")
    ap.add_argument("--limit", type=int, default=config.MAX_CASE_STUDIES_PER_COMPETITOR)
    ap.add_argument("--retry", action="store_true", help="try pages that were not ok again")
    ap.add_argument("--reextract", action="store_true",
                    help="only re-read the page header (tags, stat boxes) of saved pages from the cache")
    ap.add_argument("--mode", choices=MODES, default="newest",
                    help="newest = newest N pages; relevant = the N pages that best match the keywords")
    ap.add_argument("--keywords", default="", help='relevant mode, strong keywords: "help desk, ticketing, ..."')
    ap.add_argument("--broad", default="", help='relevant mode, broad keywords (weigh less): "support"')
    ap.add_argument("--company", default="", help="relevant mode without --keywords: ask Gemini for keywords")
    ap.add_argument("--about", default="", help="relevant mode: what the company sells")
    ap.add_argument("--screen", type=int, default=config.RELEVANCE_SCREEN_MAX,
                    help="relevant mode: how many pages to read and score (newest first)")
    args = ap.parse_args()

    if args.reextract:
        for slug in map(slugify, args.competitors):
            pages, with_header, missing = add_headers(slug)
            print(f"{slug}: {pages} pages, {with_header} with a header"
                  + (f", {missing} not in the cache" if missing else ""))
        return

    keywords = broad = None
    if args.mode == "relevant":
        import relevance
        keywords, broad = relevance.split_keywords(args.keywords, args.broad)
        if not keywords:
            if not args.company:
                raise SystemExit("relevant mode needs --keywords or --company (+ --about)")
            kw = relevance.suggest_keywords(args.company, args.about)
            keywords, broad = kw["keywords"], kw["broad"]
            print(f"Keywords ({'cache' if kw['cached'] else 'Gemini'}): strong {', '.join(keywords)}"
                  f" | broad {', '.join(broad) or '-'}")

    for slug in args.competitors:
        slug = slugify(slug)
        print(f"\n=== {slug} ===", flush=True)

        def show(i, total, r):
            src = "cache" if r.get("from_cache") else r["method"]
            print(f"  [{i:>3}/{total}] {r['status']:<11} {r['word_count']:>5} words  "
                  f"{src:<10} {r['url']}", flush=True)

        try:
            records, sel = scrape_competitor(slug, args.limit, args.retry, show, args.mode, keywords, args.screen,
                                             broad=broad)
        except FileNotFoundError as e:
            print(f"  {e}")
            continue
        if not records:
            print("  No case study URLs to scrape (discovery found none).")
            continue
        if args.mode == "relevant":
            print(f"  SELECTED {len(records)} of {sel['screened']} screened: {sel['note']}")
            for p in sel["selected"]:
                print(f"    score {p['score']:>2}  {', '.join(p['strong']) or '(text only)':<40} {p['url']}")
        counts = {s: sum(r["status"] == s for r in records) for s in STATUS_RANK}
        ok = [r for r in records if r["status"] == "ok"]
        avg = round(sum(r["word_count"] for r in ok) / len(ok)) if ok else 0
        print(f"  SUMMARY: " + ", ".join(f"{k}: {v}" for k, v in counts.items())
              + f"  |  avg words (ok pages): {avg}")
    print(f"\nPages saved in {PAGES_DIR}")


if __name__ == "__main__":
    main()
