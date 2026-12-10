"""Phase 2: find each competitor's case study URLs.

How it works (per competitor):
  1. Open the homepage (follows redirects, e.g. chorus.ai -> zoominfo.com).
  2. Read robots.txt: which sitemaps exist, and which pages we may not visit.
  3. Read sitemaps (also nested indexes and .xml.gz files). Sitemaps whose
     names mention customers/case studies/stories are read first.
  4. If no sitemap works, open common pages (/customers, /case-studies, ...)
     and collect their links instead.
  5. Keep only individual English case study pages; drop listing/filter pages,
     other languages, blog/pricing pages and duplicates. Every rejection gets
     a reason, so the filter can be checked by hand.

Usage:
    python discover_urls.py zendesk.com intercom.com
    python discover_urls.py "Zendesk=https://www.zendesk.com" --refresh   # redo filter only
    python discover_urls.py zendesk.com --refetch                         # download again
"""

import argparse
import gzip
import hashlib
import json
import re
import time
from collections import defaultdict
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests
from bs4 import BeautifulSoup
from lxml import etree

import config
import polite
from competitors import normalize_url, slugify

HTTP_CACHE = config.CACHE_DIR / "http"
OUT_DIR = config.DATA_DIR / "urls"
HTTP_CACHE.mkdir(parents=True, exist_ok=True)
OUT_DIR.mkdir(parents=True, exist_ok=True)

MAX_SITEMAPS = 60  # safety cap on how many sitemap files we read per site

# A URL is a case study candidate if one of its path parts is one of these.
CASE_SEGMENTS = {
    "customers", "customer", "case-studies", "case-study", "casestudies",
    "customer-stories", "customer-story", "success-stories", "success-story",
    "stories",
}
# Right after the pattern part, these words mean a listing or filter page.
LISTING_WORDS = {
    "page", "category", "categories", "industry", "industries", "tag", "tags",
    "filter", "topic", "topics", "region", "regions", "size", "company-size",
    "all", "search", "type", "index", "overview", "featured", "use-case", "use-cases",
}
# Sections that are "not a customer case study". Matched as a whole path part
# anywhere (/blog/...), and also as a word inside section names that are not the
# last part (/aapi-founders/<name>). The last part is the customer's own slug,
# so it is only matched whole: a customer called "xyz-partners" stays.
NOISE_WORDS = {
    "blog", "pricing", "careers", "jobs", "events", "event", "webinar", "webinars",
    "press", "newsroom", "news", "legal", "docs", "documentation", "help",
    "community", "podcast", "podcasts", "login", "signup",
    "founders", "founder", "partners", "partner", "unicorns",
    "integrations", "integration", "investors", "investor",
}
# Endings that mean the same story, e.g. /acme-case-study and /acme.
SLUG_SUFFIXES = ("-case-study", "-customer-story", "-success-story", "-story")
NOT_HTML = (".pdf", ".jpg", ".jpeg", ".png", ".gif", ".svg", ".webp", ".mp4", ".zip")

# Language codes seen in URL paths/subdomains (English handled separately).
# "uk" is left out on purpose: on most sites /uk/ means United Kingdom (English).
OTHER_LANGS = set(
    "fr de ja es it pt nl ko zh ru sv da no nb fi pl tr cs he ar th id vi hu ro el ms hi".split()
)
LOCALE_RE = re.compile(r"^([a-z]{2})(?:[-_]([a-z0-9]{2,4}))?$")
SITEMAP_LANG_RE = re.compile(
    r"(?:^|[/_.-])(" + "|".join(sorted(OTHER_LANGS)) + r")(?:[-_][a-z]{2,4})?(?=[/_.-]|$)"
)
SITEMAP_PRIORITY_WORDS = ("customer", "case", "stor", "success")
LISTING_PAGES = ["/customers", "/case-studies", "/customer-stories", "/success-stories", "/stories"]

# --------------------------------------------------------------------------
# Polite, cached HTTP
# --------------------------------------------------------------------------
_session = requests.Session()
_session.headers["User-Agent"] = config.USER_AGENT
# Sites where plain requests are blocked but the browser works: every later
# fetch to these hosts goes through Playwright.
BROWSER_HOSTS: set[str] = set()


def fetch(url: str, refresh: bool = False) -> dict:
    """GET a URL politely. Returns {url, final_url, status, error, body, method}.

    Successful answers and 4xx answers are cached in cache/http, so a re-run
    never downloads the same file twice. Timeouts and 5xx are not cached.
    """
    if bare_host(urlparse(url).netloc) in BROWSER_HOSTS:
        import browser
        return browser.fetch_browser(url, refresh)
    key = hashlib.sha1(url.encode()).hexdigest()
    meta_file, body_file = HTTP_CACHE / f"{key}.json", HTTP_CACHE / f"{key}.body"
    if meta_file.exists() and not refresh:
        meta = json.loads(meta_file.read_text(encoding="utf-8"))
        meta["body"] = body_file.read_bytes() if body_file.exists() else b""
        meta.setdefault("method", "requests")
        return meta

    host = urlparse(url).netloc
    polite.wait(host)
    meta = {"url": url, "final_url": url, "status": None, "error": None, "method": "requests"}
    body = b""
    try:
        r = _session.get(url, timeout=config.REQUEST_TIMEOUT, allow_redirects=True)
        meta.update(final_url=r.url, status=r.status_code)
        body = r.content
    except requests.Timeout:
        meta["error"] = "timeout (no answer)"
    except requests.RequestException as e:
        meta["error"] = f"connection failed ({type(e).__name__})"
    finally:
        polite.done(host)

    if meta["status"] is not None and meta["status"] < 500 and meta["status"] != 429:
        meta_file.write_text(json.dumps(meta), encoding="utf-8")
        body_file.write_bytes(body)
    meta["body"] = body
    return meta


META_REFRESH_RE = re.compile(
    r"<meta[^>]+http-equiv=[\"']?refresh[^>]*content=[\"'][^\"']*url=([^\"'>\s]+)", re.I)
JS_REDIRECT_RE = re.compile(
    r"(?:window\.|document\.)?location(?:\.href)?\s*=\s*[\"']([^\"']+)[\"']", re.I)


def client_redirect_target(res: dict) -> str | None:
    """Some sites redirect with a <meta refresh> tag or JavaScript instead of HTTP.
    Only small pages are checked, so normal pages with JS links don't count."""
    if res["status"] != 200 or len(res["body"]) > 20_000:
        return None
    text = res["body"].decode("utf-8", "replace")
    m = META_REFRESH_RE.search(text) or JS_REDIRECT_RE.search(text)
    return urljoin(res["final_url"], m.group(1)) if m else None


def looks_blocked(res: dict) -> bool:
    return res["error"] is not None or res["status"] in (401, 403, 429, 503)


# --------------------------------------------------------------------------
# Sitemaps
# --------------------------------------------------------------------------
def parse_sitemap(body: bytes) -> tuple[str | None, list[str], dict[str, str]]:
    """Return ("index" | "urlset" | None, [loc, ...], {loc: lastmod}).
    Handles .gz files. lastmod is the page's "last changed" date, if given."""
    if body[:2] == b"\x1f\x8b":
        try:
            body = gzip.decompress(body)
        except OSError:
            return None, [], {}
    body = body.lstrip(b"\xef\xbb\xbf \t\r\n")
    if not body:
        return None, [], {}
    parser = etree.XMLParser(recover=True, huge_tree=True, resolve_entities=False, no_network=True)
    try:
        root = etree.fromstring(body, parser=parser)
    except etree.XMLSyntaxError:
        return None, [], {}
    if root is None:
        return None, [], {}
    kind = {"sitemapindex": "index", "urlset": "urlset"}.get(etree.QName(root).localname)
    if kind is None:
        return None, [], {}
    locs, lastmods = [], {}
    for entry in root:  # <url> or <sitemap>
        if not isinstance(entry.tag, str):
            continue
        loc = lastmod = None
        for child in entry:
            if not isinstance(child.tag, str) or not child.text:
                continue
            name = etree.QName(child).localname
            if name == "loc":
                loc = child.text.strip()
            elif name == "lastmod":
                lastmod = child.text.strip()
        if loc:
            locs.append(loc)
            if lastmod:
                lastmods[loc] = lastmod
    return kind, locs, lastmods


def is_non_english_sitemap(url: str) -> bool:
    p = urlparse(url)
    if p.netloc.split(".")[0] in OTHER_LANGS:
        return True
    return bool(SITEMAP_LANG_RE.search(p.path.lower()))


def is_priority_sitemap(url: str) -> bool:
    return any(w in url.lower() for w in SITEMAP_PRIORITY_WORDS)


# --------------------------------------------------------------------------
# URL filter
# --------------------------------------------------------------------------
def bare_host(host: str) -> str:
    return host.lower().split(":")[0].removeprefix("www.")


def classify(url: str, site: str) -> tuple[str, str | int]:
    """Decide what a URL is.

    Returns ("skip", "")            not a case study candidate at all (most URLs)
            ("reject", reason)      looked like one but filtered out
            ("keep", english_rank)  an individual case study (lower rank = preferred)
    """
    p = urlparse(url.strip())
    host = bare_host(p.netloc)
    if not (host == site or host.endswith("." + site)):
        return "skip", ""
    segs = [s for s in p.path.lower().split("/") if s]
    if not any(s in CASE_SEGMENTS for s in segs):
        return "skip", ""

    sub = host.removesuffix(site).rstrip(".")
    if sub in OTHER_LANGS:
        return "reject", f"other language (subdomain {sub}.)"
    rank = 0
    m = LOCALE_RE.match(segs[0]) if segs else None
    if m and (m.group(1) in OTHER_LANGS or m.group(1) == "en"):
        if m.group(1) != "en":
            return "reject", f"other language (/{segs[0]}/)"
        rank = 1 if segs[0] == "en" else 2 if segs[0] in ("en-us", "en_us") else 3
        segs = segs[1:]

    word = noise_word(segs)
    if word:
        return "reject", f"not a customer case study (/{word}/ section)"
    if p.query:
        return "reject", "filter or search page (has ?query)"
    if p.path.lower().endswith(NOT_HTML):
        return "reject", "file, not a web page"
    # Use the LAST case-study word: /stories/customers is the customers listing.
    idx = max(i for i, s in enumerate(segs) if s in CASE_SEGMENTS)
    rest = segs[idx + 1:]
    if not rest:
        return "reject", f"listing page (ends at /{segs[idx]})"
    if rest[0] in LISTING_WORDS or rest[-1].isdigit() or "page" in rest:
        return "reject", "listing/filter page (/page/2, /industry/...)"
    return "keep", rank


def noise_word(segs: list[str]) -> str | None:
    for i, s in enumerate(segs):
        if s in NOISE_WORDS:
            return s
        if i < len(segs) - 1:  # section names: check each word in them
            for w in s.split("-"):
                if w in NOISE_WORDS:
                    return w
    return None


def path_of(url: str) -> tuple[str, str]:
    p = urlparse(url.strip())
    return bare_host(p.netloc), "/" + "/".join(s for s in p.path.lower().split("/") if s)


def dedupe_key(url: str) -> str:
    """One key per customer story on a site: the last path part (the customer
    slug) without endings like -case-study. So /en-gb/customers/acme,
    /customers/acme and /startups/stories/customers/acme all match."""
    host, path = path_of(url)
    slug = path.rsplit("/", 1)[-1]
    for suffix in SLUG_SUFFIXES:
        if slug.endswith(suffix) and len(slug) > len(suffix):
            slug = slug[: -len(suffix)]
            break
    return f"{host}/{slug}"


def filter_urls(page_urls: list[str], site: str, allowed=lambda u: True) -> tuple[list[str], dict]:
    """Turn every URL seen on a site into (case study URLs, {reason: [rejected URLs]})."""
    page_urls = list(dict.fromkeys(u.strip() for u in page_urls if u.strip()))
    # Every path that has pages below it is a category, not a single story.
    parents = set()
    for u in page_urls:
        host, path = path_of(u)
        while "/" in path.strip("/"):
            path = path.rsplit("/", 1)[0]
            parents.add((host, path))

    rejected = defaultdict(list)
    best: dict[str, tuple] = {}
    for u in page_urls:
        verdict, info = classify(u, site)
        if verdict == "skip":
            continue
        if verdict == "keep" and path_of(u) in parents:
            verdict, info = "reject", "category page (has pages below it)"
        if verdict == "keep" and not allowed(u):
            verdict, info = "reject", "robots.txt does not allow it"
        if verdict == "reject":
            rejected[info].append(u)
            continue
        # Preference: English rank, then the shortest path, then alphabetical.
        candidate = (info, len(path_of(u)[1]), u)
        k = dedupe_key(u)
        if k in best:
            rejected["duplicate (same customer, other URL kept)"].append(max(best[k], candidate)[2])
            best[k] = min(best[k], candidate)
        else:
            best[k] = candidate
    return [c[2] for c in best.values()], dict(rejected)  # sitemap order kept


def get_robots(base: str, refresh: bool = False) -> RobotFileParser:
    """robots.txt for a site (cached). Missing or unreadable = everything allowed."""
    rp = RobotFileParser()
    robots = fetch(base + "/robots.txt", refresh)
    if robots["status"] == 200:
        rp.parse(robots["body"].decode("utf-8", "replace").splitlines())
    else:
        rp.parse([])
    return rp


# --------------------------------------------------------------------------
# Main discovery
# --------------------------------------------------------------------------
def discover(name: str, website: str, refresh: bool = False, refetch: bool = False) -> dict:
    """refresh = redo the filtering (downloads still come from cache/http).
    refetch = also download every file again."""
    out_file = OUT_DIR / f"{slugify(name)}.json"
    if out_file.exists() and not (refresh or refetch):
        return json.loads(out_file.read_text(encoding="utf-8"))
    refresh = refetch  # from here on, `refresh` means "bypass the HTTP cache"

    website = normalize_url(website)
    notes: list[str] = []
    result = {
        "competitor": name, "website": website, "final_url": None, "final_domain": None,
        "redirected": False, "status": None, "needs_playwright": False, "notes": notes,
        "sitemaps_found": [], "sitemaps_read": 0, "urls_seen": 0,
        "case_study_count": 0, "case_study_urls": [],
        "rejected_counts": {}, "rejected_samples": {},
        "discovered_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
    }

    def finish(status: str) -> dict:
        result["status"] = status
        out_file.write_text(json.dumps(result, indent=2), encoding="utf-8")
        return result

    # 1. Homepage + redirects
    home = fetch(website, refresh)
    for _ in range(3):  # follow up to 3 meta-refresh / JavaScript redirects
        target = client_redirect_target(home)
        if not target:
            break
        notes.append(f"Page redirect (meta/JS) to {target}")
        home = fetch(target, refresh)
    if looks_blocked(home):
        notes.append(f"Homepage with requests: {home['error'] or 'HTTP ' + str(home['status'])}")
        import browser
        if not browser.available():
            result["needs_playwright"] = True
            return finish("blocked")
        home = browser.fetch_browser(website, refresh)
        if looks_blocked(home):
            result["needs_playwright"] = True
            notes.append(f"Homepage with browser too: {home['error'] or 'HTTP ' + str(home['status'])}")
            return finish("blocked")
        notes.append("Browser (Playwright) works: using it for this whole site.")
        BROWSER_HOSTS.update({bare_host(urlparse(website).netloc), bare_host(urlparse(home["final_url"]).netloc)})
    result["fetch_method"] = home.get("method", "requests")
    final = urlparse(home["final_url"])
    base = f"{final.scheme}://{final.netloc}"
    site = bare_host(final.netloc)
    result.update(final_url=home["final_url"], final_domain=site,
                  redirected=site != bare_host(urlparse(website).netloc))
    if result["redirected"]:
        notes.append(f"{bare_host(urlparse(website).netloc)} redirects to {site}: "
                     f"case studies below are {site}'s (the competitor may have been acquired)")

    # 2. robots.txt
    rp = get_robots(base, refresh)
    def allowed(u: str) -> bool:
        return rp.can_fetch(config.USER_AGENT, u)

    # 3. Sitemaps (priority queue: customer/case/story sitemaps first)
    start = list(rp.site_maps() or []) + [base + "/sitemap.xml", base + "/sitemap_index.xml"]
    priority_q = [u for u in start if is_priority_sitemap(u)]
    normal_q = [u for u in dict.fromkeys(start) if u not in priority_q]
    seen_sm, page_urls, candidates, blocked_sm = set(), [], 0, 0
    lastmods: dict[str, str] = {}
    from_priority = 0  # case studies found in sitemaps named customers/stories/...
    while (priority_q or normal_q) and result["sitemaps_read"] < MAX_SITEMAPS:
        if not priority_q and from_priority:
            break  # a customer sitemap already gave results; skip the generic ones
        is_priority = bool(priority_q)
        sm = (priority_q or normal_q).pop(0)
        if sm in seen_sm or not allowed(sm):
            continue
        seen_sm.add(sm)
        res = fetch(sm, refresh)
        result["sitemaps_read"] += 1
        if looks_blocked(res):
            blocked_sm += 1
            continue
        if res["status"] != 200:
            continue
        kind, locs, dates = parse_sitemap(res["body"])
        if kind:
            result["sitemaps_found"].append(sm)
        if kind == "index":
            for child in locs:
                if child in seen_sm or is_non_english_sitemap(child):
                    continue
                (priority_q if is_priority_sitemap(child) else normal_q).append(child)
        elif kind == "urlset":
            page_urls.extend(locs)
            lastmods.update(dates)
            found = sum(classify(u, site)[0] == "keep" for u in locs)
            candidates += found
            if is_priority:
                from_priority += found
    if priority_q or normal_q:
        left = len(priority_q) + len(normal_q)
        if result["sitemaps_read"] >= MAX_SITEMAPS:
            notes.append(f"Stopped after {MAX_SITEMAPS} sitemaps ({left} not read).")
        else:
            notes.append(f"Found case studies in customer sitemaps; skipped {left} other sitemaps.")
    if not result["sitemaps_found"]:
        notes.append("No sitemap found" + (" (sitemaps blocked us)" if blocked_sm else "") + ".")

    # 4. Fallback: listing pages
    if candidates == 0:
        notes.append("Trying listing pages instead: " + ", ".join(LISTING_PAGES))
        listing_blocked = 0
        for path in LISTING_PAGES:
            url = base + path
            if not allowed(url):
                continue
            res = fetch(url, refresh)
            if looks_blocked(res):
                listing_blocked += 1
                continue
            if res["status"] != 200:
                continue
            soup = BeautifulSoup(res["body"], "lxml")
            links = [urljoin(res["final_url"], a["href"]).split("#")[0] for a in soup.find_all("a", href=True)]
            page_urls.extend(links)
            notes.append(f"{path}: {len(links)} links")
        if listing_blocked:
            result["needs_playwright"] = True
            notes.append(f"{listing_blocked} listing page(s) blocked us.")

    # 5. Filter + dedupe
    result["urls_seen"] = len(set(page_urls))
    urls, rejected = filter_urls(page_urls, site, allowed)
    result.update(
        case_study_count=len(urls), case_study_urls=urls,
        lastmod={u: lastmods[u] for u in urls if u in lastmods},
        rejected_counts={r: len(v) for r, v in sorted(rejected.items(), key=lambda x: -len(x[1]))},
        rejected_samples={r: v[:10] for r, v in rejected.items()},
    )
    if urls:
        return finish("ok")
    if result["needs_playwright"]:
        return finish("blocked")
    return finish("no sitemap found" if not result["sitemaps_found"] else "no case studies found")


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def spread_sample(items: list[str], n: int = 10) -> list[str]:
    """n items spread evenly through the list (not just the first n A-words)."""
    if len(items) <= n:
        return items
    step = len(items) / n
    return [items[int(i * step)] for i in range(n)]


def print_report(r: dict) -> None:
    print(f"\n{'=' * 78}\n{r['competitor']}  ->  {r['final_domain'] or r['website']}"
          f"   status: {r['status'].upper()}" + ("   (needs Playwright later)" if r["needs_playwright"] else ""))
    print(f"Sitemaps read: {r['sitemaps_read']}  |  URLs seen: {r['urls_seen']}  |  "
          f"CASE STUDIES FOUND: {r['case_study_count']}")
    for n in r["notes"]:
        print(f"  note: {n}")
    if r["case_study_urls"]:
        print("\n  10 sample case study URLs:")
        for u in spread_sample(r["case_study_urls"]):
            print(f"    + {u}")
    if r["rejected_counts"]:
        print("\n  Rejected (count, reason, examples):")
        for reason, count in r["rejected_counts"].items():
            print(f"    - {count:>4}  {reason}")
            for u in r["rejected_samples"][reason][:3]:
                print(f"             {u}")


def display_name(slug: str, entered: str = "") -> str:
    """The competitor's name as people write it ('HubSpot', not 'Hubspot').
    A name the user typed wins unless it is all lower case (a CLI slug like
    'hubspot'); then the name saved in data/urls/<slug>.json is used."""
    if entered.strip() and entered.strip() != entered.strip().lower():
        return entered.strip()
    f = OUT_DIR / f"{slug}.json"
    if f.exists():
        saved = json.loads(f.read_text(encoding="utf-8")).get("competitor", "")
        if saved:
            return saved
    return entered.strip() or slug


def main() -> None:
    ap = argparse.ArgumentParser(description="Find competitors' case study URLs.")
    ap.add_argument("sites", nargs="+", help='domain, or "Name=https://site.com"')
    ap.add_argument("--refresh", action="store_true", help="redo the filtering (uses downloaded files)")
    ap.add_argument("--refetch", action="store_true", help="download everything again")
    args = ap.parse_args()
    for s in args.sites:
        name, _, url = s.partition("=") if "=" in s else ("", "", s)
        guess = bare_host(urlparse(normalize_url(url)).netloc).split(".")[0]
        # Keep a name saved earlier ("HubSpot"); a domain guess can only title-case it ("Hubspot").
        if not name:
            name = display_name(slugify(guess)) if (OUT_DIR / f"{slugify(guess)}.json").exists() else guess.title()
        print(f"\nDiscovering case studies for {name} ...", flush=True)
        print_report(discover(name, url, args.refresh, args.refetch))
    print(f"\nSaved per competitor in {OUT_DIR}")


if __name__ == "__main__":
    main()
