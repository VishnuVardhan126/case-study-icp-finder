"""Phase 1: suggest a company's competitors with Gemini.

Usage:
    python competitors.py "Freshworks"
    python competitors.py "Freshworks" --website freshworks.com --description "helpdesk + CRM software"
    python competitors.py "Freshworks" --refresh     # ignore the cache and ask Gemini again
"""

import argparse
import json
import re
from urllib.parse import urlparse

import requests
from pydantic import BaseModel, Field

import config
from gemini_client import generate_json

CACHE = config.CACHE_DIR / "competitors"
CACHE.mkdir(parents=True, exist_ok=True)


class Competitor(BaseModel):
    name: str
    website: str = Field(description="Homepage URL, e.g. https://www.example.com")
    reason: str = Field(description="One short sentence: why it competes")
    reachable: bool | None = None  # filled in by check_website, not by the AI


class CompetitorList(BaseModel):
    competitors: list[Competitor]


PROMPT = """You are a B2B market analyst.

Company: {name}
Website: {website}
What they sell: {description}

List the {n} most direct competitors of this company: companies that sell a
similar product to the same kind of B2B buyer. Prefer well-known competitors
that are likely to publish customer case studies on their website.

Rules:
- Only real companies you are confident exist. Do not invent names or URLs.
- website = the competitor's official homepage (https://...).
- Do not include the company itself.
- reason = one short sentence on why it competes.
"""


def slugify(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "company"


def normalize_url(url: str) -> str:
    url = url.strip()
    if url and not url.startswith(("http://", "https://")):
        url = "https://" + url
    p = urlparse(url)
    return f"{p.scheme}://{p.netloc}" if p.netloc else url


def check_website(url: str) -> bool:
    """True if the homepage answers. AI sometimes makes up URLs, so we check."""
    try:
        r = requests.get(url, headers={"User-Agent": config.USER_AGENT},
                         timeout=config.REQUEST_TIMEOUT, allow_redirects=True)
        return r.status_code < 400 or r.status_code in (401, 403)  # 403 = exists but blocks bots
    except requests.RequestException:
        return False


def suggest_competitors(name: str, website: str | None = None,
                        description: str | None = None, n: int = 5,
                        refresh: bool = False) -> list[Competitor]:
    cache_file = CACHE / f"{slugify(name)}.json"
    if cache_file.exists() and not refresh:
        data = json.loads(cache_file.read_text(encoding="utf-8"))
        return [Competitor(**c) for c in data]

    prompt = PROMPT.format(name=name, website=website or "unknown",
                           description=description or "unknown", n=n)
    result: CompetitorList = generate_json(prompt, CompetitorList)

    own_domain = urlparse(normalize_url(website)).netloc.removeprefix("www.") if website else ""
    seen, competitors = set(), []
    for c in result.competitors:
        c.website = normalize_url(c.website)
        domain = urlparse(c.website).netloc.removeprefix("www.")
        if not domain or domain in seen or domain == own_domain or c.name.lower() == name.lower():
            continue
        seen.add(domain)
        c.reachable = check_website(c.website)
        competitors.append(c)

    cache_file.write_text(json.dumps([c.model_dump() for c in competitors], indent=2),
                          encoding="utf-8")
    return competitors


def main() -> None:
    ap = argparse.ArgumentParser(description="Suggest competitors for a B2B company.")
    ap.add_argument("name")
    ap.add_argument("--website")
    ap.add_argument("--description")
    ap.add_argument("-n", type=int, default=5)
    ap.add_argument("--refresh", action="store_true", help="ignore cache")
    args = ap.parse_args()

    try:
        comps = suggest_competitors(args.name, args.website, args.description, args.n, args.refresh)
    except (config.ConfigError, RuntimeError) as e:
        raise SystemExit(f"Setup problem: {e}")

    print(f"\nCompetitors of {args.name}:\n")
    for i, c in enumerate(comps, 1):
        status = "OK " if c.reachable else "?? "
        print(f"{i}. [{status}] {c.name:<22} {c.website}\n          {c.reason}")
    print("\nOK = website answered, ?? = check this URL by hand.")


if __name__ == "__main__":
    main()
