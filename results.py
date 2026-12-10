"""One JSON for the website's results page (Phase 8).

build_payload(run_dir) turns a finished analysis folder (run.json, facts.json,
report_parts.json, rows.csv) into one dict. The demo export and the API (Phase C)
both use it, so the demo and real runs are drawn by the same page.

Nothing here is new analysis: every number is copied from facts.json (counted by
code in analysis.py). This file only reshapes it for the browser and writes the
plain-English "How confident is this" bullets.
"""

from __future__ import annotations

import re
from pathlib import Path

import analysis as an
import pipeline
import report
from extractor import SIZE_BUCKETS, UNKNOWN

PAYLOAD_VERSION = 1
ROW_COLUMNS = ("competitor", "customer_name", "industry_category", "size_group", "size_source", "region",
               "buyer_job_title", "buyer_department", "problem_theme", "trigger_theme", "previous_tool", "url")
TABLES = ("industry", "region", "department", "seniority", "job_titles", "problem_theme", "trigger_theme",
          "metric_types", "previous_tool")
SECTION_TITLES = {"industries": "Target industries", "sizes": "Company sizes", "regions": "Regions",
                  "personas": "Buyer personas", "pains": "Pain points and triggers", "proof": "Proof points",
                  "competitors": "Competitor strengths", "gaps": "Gaps and opportunities"}
DOWNLOADS = (("report.pdf", "PDF report", "Ready to print or share"),
             ("report.md", "Markdown", "For docs and wikis"),
             ("report.html", "Web page (HTML)", "Opens in any browser"),
             ("case_studies.csv", "Data (CSV)", "Every case study, for Excel"),
             ("charts.zip", "Charts (ZIP)", "Interactive chart files"))


def _table(t: dict) -> dict:
    return {"n": t["n"], "unknown": t["unknown"],
            "rows": [{k: r.get(k) for k in ("value", "count", "pct", "label", "weak", "examples")} for r in t["rows"]]}


def split_size(size: dict) -> dict:
    """Company size as two groups that are never mixed in one list: employee bands
    (from a number on the page) and the page's own size labels ("Enterprise").
    A row is in at most one group (band first), so band + label + unknown = n."""
    rows = size["rows"]
    bands = [r for r in rows if r["value"] in SIZE_BUCKETS and r["value"] != UNKNOWN]
    labels = [r for r in rows if r["value"] in an.SIZE_LABEL_ORDER]
    n = size["n"]
    nb, nl = sum(r["count"] for r in bands), sum(r["count"] for r in labels)
    return {"n": n, "unknown": size["unknown"], "unknown_label": an.fmt(size["unknown"], n),
            "bands": {"known": nb, "known_label": an.fmt(nb, n), "rows": [_row(r) for r in bands]},
            "labels": {"known": nl, "known_label": an.fmt(nl, n), "rows": [_row(r) for r in labels]}}


def _row(r: dict) -> dict:
    return {k: r.get(k) for k in ("value", "count", "pct", "label", "weak", "examples")}


def confidence_points(facts: dict, info: dict, parts: dict) -> list[str]:
    """3-4 plain-English sentences for the top of "How confident is this".
    Field names, file names, flags and row ids stay in the technical details."""
    comps = list(facts["per_competitor"])
    n = facts["n"]
    pts = [f"These are {n} public case studies that {_join(comps)} chose to publish. They show who "
           "competitors like to show off, not their whole customer list."]
    blocked = [s["competitor"] for s in info.get("sampling", []) if s.get("status") != "ok"]
    capped = [s for s in info.get("sampling", []) if s.get("used") and s.get("found", 0) > s["used"]]
    missing = []
    if blocked:
        missing.append(f"{_join(blocked)} could not be read (the site blocks automated visitors), so "
                       "those customers are missing")
    if capped:
        missing.append(f"we read at most {max(s['used'] for s in capped)} stories per competitor (newest or "
                       "most relevant first), so small groups could change with more data")
    if missing:
        pts.append("; ".join(missing)[0].upper() + "; ".join(missing)[1:] + ".")
    sk = facts["size_known"]
    pts.append(f"Company size is known for {sk['label']}. " +
               ("That is enough for size advice." if sk["enough_for_strong_advice"] else
                "Treat size advice as a hint, not a rule."))
    fixed, flagged = parts.get("fixed", []), parts.get("flagged", [])
    pts.append("Every number was counted by code, and every number and customer name in the AI's sentences "
               "was checked against the data: " +
               ("nothing needed fixing." if not fixed and not flagged else
                f"{len(fixed)} corrected, {len(flagged)} marked as unverified (see the details)."))
    return pts


def _join(xs: list[str]) -> str:
    xs = list(xs)
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1] if xs else ""


def build_payload(run_dir: Path, downloads: dict[str, str] | None = None) -> dict:
    """downloads = {file name: URL} for the files the page may offer (the demo: files
    copied next to the JSON). Files not in it are not offered."""
    d = pipeline.load_run(Path(run_dir))
    info, facts, parts, rows = d["info"], d["facts"], d["parts"], d["rows"]
    text = parts["text"]
    own = pipeline.default_own_names(info["company"], info.get("website", ""))
    sw = pipeline.switch_stories(rows, own, pipeline.competitor_match_names(info))
    sections = [{"key": k, "title": SECTION_TITLES[k], "shows": text.get(k, ""),
                 "means": text.get(k + report.ADVICE_SUFFIX, "")} for k in report.SECTIONS]
    blocked = [{"competitor": s["competitor"], "notes": s.get("notes", "")}
               for s in info.get("sampling", []) if s.get("status") != "ok"]
    out_rows = []
    for r in rows.to_dict("records"):
        out_rows.append({c: r.get(c, "") for c in ROW_COLUMNS}
                        | {"urls": [u for u in re.split(r";\s*", r.get("case_study_urls", "")) if u]})
    return {
        "version": PAYLOAD_VERSION,
        "company": info["company"], "about": info.get("about", ""), "website": info.get("website", ""),
        "made_at": info.get("made_at", ""), "competitors": info["competitors"],
        "per_competitor": facts["per_competitor"], "n": facts["n"], "blocked": blocked,
        "sampling": info.get("sampling", []), "keywords": info.get("keywords", []),
        "size_known": facts["size_known"],
        "summary": text["summary"], "sections": sections,
        "tables": {k: _table(facts[k]) for k in TABLES if k in facts},
        "theme_descriptions": facts.get("theme_descriptions", {}),
        "size": split_size(facts["size"]),
        "industry_by_competitor": facts["industry_by_competitor"],
        "department_by_competitor": facts["department_by_competitor"],
        "competitor_tops": {c: {k: v for k, v in x.items() if k in ("n", "industry", "department", "region",
                                                                   "size", "size_known", "metric_type")}
                            for c, x in facts["competitors"].items()},
        "strongest_metrics": facts["strongest_metrics"],
        "gaps": facts["gaps"], "weak_min": an.WEAK_SIGNAL_MIN,
        "switch": sw.to_dict("records"),
        "rows": out_rows,
        "confidence": {"points": confidence_points(facts, info, parts), "technical_md": parts["confidence_md"],
                       "fixed": parts.get("fixed", []), "flagged": parts.get("flagged", [])},
        "downloads": [{"file": f, "label": lab, "desc": desc, "url": downloads[f]}
                      for f, lab, desc in DOWNLOADS if downloads and f in downloads],
    }
