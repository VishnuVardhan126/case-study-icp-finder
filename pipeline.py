"""Phase 6: the whole analysis in one call (used by the Streamlit app), plus
loading saved analyses, the "switch stories" list and the demo copy.

One analysis = one folder, data/reports/<company>[-newest][-no-inferred]/, that
holds everything: selection/ (which pages were used and why), case_studies.csv,
skipped_pages.csv, rows.csv, facts.json, report_parts.json, report.md/.html/.pdf,
charts/ and run.json. Re-opening it reads only these files (no AI, no internet).
Downloads and Gemini answers are cached across analyses (cache/), so a second
run with the same competitors costs nothing.

Usage:
    python pipeline.py --demo data/reports/freshdesk     # copy an analysis to demo/freshdesk
"""

import argparse
import io
import json
import re
import shutil
import zipfile
from pathlib import Path

import pandas as pd

import config
import discover_urls as du
import extractor
import relevance
import report
import scraper
from competitors import normalize_url, slugify

DEMO_DIR = config.ROOT / "demo"
DEMO_NAME = "freshdesk"
STAGES = {"links": "Finding case study links", "download": "Downloading pages",
          "ai": "AI reading the case studies", "analysis": "Analysis, charts and report"}

BLOCKED_TEXT = "This site does not allow automated visitors, so it was skipped politely. Its customers are not in the report."


def runs_dir() -> Path:
    return report.REPORTS_DIR


def run_dir_for(company: str, mode: str, exclude_inferred: bool, root: Path | None = None) -> Path:
    return (root or runs_dir()) / (slugify(company) + ("-newest" if mode == "newest" else "")
                                   + ("-no-inferred" if exclude_inferred else ""))


def friendly_status(disc: dict) -> str:
    return {"ok": "ok", "blocked": "blocked", "no sitemap found": "no case studies found",
            "no case studies found": "no case studies found"}.get(disc.get("status"), disc.get("status") or "error")


# --------------------------------------------------------------------------
# The whole analysis
# --------------------------------------------------------------------------
def run_analysis(company: str, competitors: list[dict], website: str = "", about: str = "",
                 limit: int = config.MAX_CASE_STUDIES_PER_COMPETITOR, mode: str = "relevant",
                 exclude_inferred: bool = False, keywords: list[str] | None = None,
                 screen: int = config.RELEVANCE_SCREEN_MAX, on_event=None, png: bool = True,
                 broad: list[str] | None = None, out_root: Path | None = None) -> Path:
    """competitors = [{"name", "website"}]. Returns the analysis folder, made under
    out_root (default data/reports; online: one folder per visitor session).
    on_event(kind, **data): kind "stage" (stage, state start|done, message),
    "competitor" (slug, name, status, detail), "progress" (stage, i, total, text),
    "info" / "warning" (message)."""
    emit = on_event or (lambda kind, **data: None)
    competitors = [c for c in competitors if str(c.get("name", "")).strip()]
    if not competitors:
        raise ValueError("Add at least one competitor.")
    out = run_dir_for(company, mode, exclude_inferred, out_root)
    out.mkdir(parents=True, exist_ok=True)
    names = [c["name"].strip() for c in competitors]

    if mode == "relevant":
        keywords, broad = relevance.split_keywords(keywords, broad)
        if not keywords:
            kw = relevance.suggest_keywords(company, about, website, names)
            keywords, broad = kw["keywords"], kw["broad"]
        emit("info", message="Relevance keywords: strong " + ", ".join(keywords)
             + (" · broad " + ", ".join(broad) if broad else ""))

    # 1. Links
    emit("stage", stage="links", state="start", message=STAGES["links"])
    status: dict[str, dict] = {}
    for c in competitors:
        name, slug = c["name"].strip(), slugify(c["name"])
        site = normalize_url(c.get("website") or "")
        if not site:
            status[slug] = {"name": name, "status": "no website", "detail": "No website given, so it was skipped."}
            emit("competitor", slug=slug, **status[slug])
            continue
        emit("competitor", slug=slug, name=name, status="finding links", detail=site)
        try:
            disc = du.discover(name, site)
        except Exception as e:  # one broken site must not stop the others
            status[slug] = {"name": name, "status": "error", "detail": f"Could not read the site ({type(e).__name__})."}
            emit("competitor", slug=slug, **status[slug])
            continue
        st = friendly_status(disc)
        detail = (f"{disc['case_study_count']} case study links found" if st == "ok" else
                  BLOCKED_TEXT if st == "blocked" else "No case study pages found on this site.")
        if disc.get("redirected"):
            detail += f" (site redirects to {disc['final_domain']})"
        status[slug] = {"name": name, "status": st, "detail": detail, "found": disc.get("case_study_count", 0)}
        emit("competitor", slug=slug, **status[slug])
    emit("stage", stage="links", state="done", message=STAGES["links"])

    # 2. Download + choose pages
    emit("stage", stage="download", state="start", message=STAGES["download"])
    chosen: dict[str, list[str]] = {}
    for slug, s in status.items():
        if s["status"] != "ok":
            continue
        emit("competitor", slug=slug, name=s["name"], status="downloading", detail=s["detail"])

        def page_done(i, total, rec, slug=slug, s=s):
            emit("progress", stage="download", i=i, total=total,
                 text=f"{s['name']}: page {i} of {total}" + (" (cached)" if rec.get("from_cache") else ""))

        try:
            records, sel = scraper.scrape_competitor(slug, limit, progress=page_done, mode=mode,
                                                     keywords=keywords, screen=screen, data_dir=out,
                                                     broad=broad)
        except Exception as e:
            s.update(status="error", detail=f"Download failed ({type(e).__name__}).")
            emit("competitor", slug=slug, **s)
            continue
        readable = [r for r in records if r["status"] in ("ok", "low quality")]
        if not readable:
            s.update(status="blocked", detail=BLOCKED_TEXT)
        else:
            s.update(status="read", detail=f"{len(readable)} pages chosen" + (
                f" ({sel['note']})" if mode == "relevant" else " (newest)"))
            chosen[slug] = [r["url"] for r in records]
        emit("competitor", slug=slug, **s)
    emit("stage", stage="download", state="done", message=STAGES["download"])
    if not chosen:
        raise RuntimeError("None of the competitors' case studies could be read. Try other competitors.")

    # 3. AI extraction (cached per page)
    emit("stage", stage="ai", state="start", message=STAGES["ai"])

    def extracted(i, total, page, ans, cached):
        emit("progress", stage="ai", i=i, total=total,
             text=f"{page['competitor']}: {ans.get('customer_name', '')[:40]}" + (" (cached)" if cached else ""))

    ext = extractor.run(list(chosen), progress=extracted, urls=chosen, out_dir=out)
    if ext["stopped"]:
        emit("warning", message=ext["stopped"] + " The report below uses the pages finished so far.")
    for slug in chosen:
        n = sum(slugify(r["competitor"]) == slug for r in ext["rows"])
        status[slug].update(status="done", detail=f"{n} case studies used")
        emit("competitor", slug=slug, **status[slug])
    emit("stage", stage="ai", state="done", message=STAGES["ai"])

    # 4. Analysis + report
    emit("stage", stage="analysis", state="start", message=STAGES["analysis"])
    if not ext["rows"]:
        raise RuntimeError("The AI found no customer case studies on the chosen pages.")
    report.run(company, names, about, exclude_inferred, png=png, data_dir=out, out_dir=out,
               run_info={"website": website, "mode": mode, "limit": limit, "screen": screen,
                         "competitor_sites": competitors, "status": status})
    emit("stage", stage="analysis", state="done", message=STAGES["analysis"])
    return out


# --------------------------------------------------------------------------
# Saved analyses
# --------------------------------------------------------------------------
def list_runs(root: Path | None = None) -> list[dict]:
    """Saved analyses in root (default data/reports), newest first:
    [{"dir", "company", "n", "made_at", "label"}]."""
    out = []
    root = root or runs_dir()
    if root.exists():
        for d in root.iterdir():
            f = d / "run.json"
            if f.exists():
                info = json.loads(f.read_text(encoding="utf-8"))
                out.append({"dir": d, "company": info["company"], "n": info.get("n", 0),
                            "made_at": info.get("made_at", ""), "mtime": f.stat().st_mtime,
                            "label": f'{info["company"]} · {info.get("n", 0)} case studies · '
                                     f'{info.get("mode", "newest")}' + (" · no inferred" if info.get("exclude_inferred") else "")})
    return sorted(out, key=lambda r: -r["mtime"])


def _split(v) -> list[str]:
    return [x.strip() for x in str(v).split("; ") if x.strip()] if isinstance(v, str) and v.strip() else []


def load_run(d: Path) -> dict:
    """Everything the results screen needs, from files only."""
    d = Path(d)
    rows = pd.read_csv(d / "rows.csv", dtype=str, keep_default_na=False)
    for col in ("prev_tools", "metric_types", "metric_list"):
        rows[col] = rows[col].map(_split)
    skipped = (pd.read_csv(d / "skipped_pages.csv", dtype=str, keep_default_na=False)
               if (d / "skipped_pages.csv").exists() else pd.DataFrame(columns=["competitor", "url", "title", "reason"]))
    return {"dir": d, "info": json.loads((d / "run.json").read_text(encoding="utf-8")),
            "parts": json.loads((d / "report_parts.json").read_text(encoding="utf-8")),
            "facts": json.loads((d / "facts.json").read_text(encoding="utf-8")),
            "report_md": (d / "report.md").read_text(encoding="utf-8"), "rows": rows, "skipped": skipped}


# --------------------------------------------------------------------------
# Switch stories
# --------------------------------------------------------------------------
def default_own_names(company: str, website: str = "") -> list[str]:
    """The user's company name, plus its website name if different
    ('Freshdesk' + freshworks.com -> ['Freshdesk', 'Freshworks'])."""
    names = [company.strip()]
    host = du.bare_host(re.sub(r"^https?://", "", website or "").split("/")[0]) if website else ""
    base = host.split(".")[0] if host else ""
    if len(base) >= 3 and base.lower() not in {n.lower() for n in names}:
        names.append(base.capitalize())
    return [n for n in names if n]


def competitor_match_names(info: dict) -> list[str]:
    """Competitor names to look for in 'switched from' text: the names as entered plus
    each website's name, because Gemini may suggest 'HubSpot Service Hub' while a page
    says 'moved from HubSpot'."""
    names = list(info.get("competitors", []))
    for c in info.get("competitor_sites", []):
        names += [n for n in default_own_names(c.get("name", ""), c.get("website", ""))[1:]]
    return list(dict.fromkeys(n for n in names if n))


def _name_rx(name: str) -> re.Pattern:
    return re.compile(rf"(?<![a-z0-9]){re.escape(name.lower())}(?![a-z0-9])", re.I)


def switch_stories(rows: pd.DataFrame, own_names: list[str], competitor_names: list[str]) -> pd.DataFrame:
    """Customers whose previous tool was the user's company or one of the competitors.
    Matched on the page's own previous_tool text (whole words, any case).
    from_you = switched away from the user's company (the most useful rows for sales)."""
    own = [n for n in own_names if n.strip()]
    comps = [n for n in competitor_names if n.strip()]
    out = []
    for _, r in rows.iterrows():
        prev = r.get("previous_tool", "")
        if not prev or prev.lower() == "unknown":
            continue
        mine = [n for n in own if _name_rx(n).search(prev)]
        won_by = str(r["competitor"]).lower()
        theirs = [n for n in comps if _name_rx(n).search(prev) and n.lower() not in won_by]
        if mine or theirs:
            out.append({"from_you": bool(mine), "customer": r["customer_name"], "won_by": r["competitor"],
                        "switched_from": prev, "matched": ", ".join(mine + theirs),
                        "industry": r.get("industry_category", ""), "size": r.get("size_group", ""),
                        "region": r.get("region", ""), "url": r.get("url", "")})
    df = pd.DataFrame(out, columns=["from_you", "customer", "won_by", "switched_from", "matched",
                                    "industry", "size", "region", "url"])
    return df.sort_values(["from_you", "won_by", "customer"], ascending=[False, True, True]).reset_index(drop=True)


def named_previous_tools(rows: pd.DataFrame) -> pd.DataFrame:
    """Every row that names a previous tool (for the 'all switches' list)."""
    has = rows[rows["previous_tool"].map(lambda v: bool(v) and v.lower() != "unknown")]
    return has[["customer_name", "competitor", "previous_tool", "industry_category", "url"]].reset_index(drop=True)


# --------------------------------------------------------------------------
# Downloads + demo
# --------------------------------------------------------------------------
def charts_zip(d: Path) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted((Path(d) / "charts").iterdir()):
            z.write(f, f"charts/{f.name}")
    return buf.getvalue()


def save_demo(src: Path, name: str = DEMO_NAME) -> Path:
    """Copy a finished analysis folder to demo/<name> (committed with the code, so the
    deployed app can show it with no API key and no scraping)."""
    src, dst = Path(src), DEMO_DIR / name
    for needed in ("run.json", "report_parts.json", "facts.json", "report.md", "rows.csv"):
        if not (src / needed).exists():
            raise FileNotFoundError(f"{src / needed} missing: run the analysis first")
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    return dst


def main() -> None:
    ap = argparse.ArgumentParser(description="Analysis folders: copy one to demo/.")
    ap.add_argument("--demo", required=True, help="analysis folder to copy to demo/freshdesk")
    args = ap.parse_args()
    print(f"Demo saved: {save_demo(Path(args.demo))}")


if __name__ == "__main__":
    main()
