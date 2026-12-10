"""Phase A mockup helper: turn the Freshdesk demo into one small JS data file."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import pipeline

d = pipeline.load_run(ROOT / "demo" / "freshdesk")
f, p, info, rows = d["facts"], d["parts"], d["info"], d["rows"]
own = pipeline.default_own_names("Freshdesk", "freshworks.com")
sw = pipeline.switch_stories(rows, own, pipeline.competitor_match_names(info))
def tab(k, top=8):
    t = f[k]
    return {"n": t["n"], "rows": [{k2: r[k2] for k2 in ("value", "count", "pct", "label", "weak")} | {"examples": r.get("examples", [])[:3]} for r in t["rows"][:top]]}
out = {
    "company": info["company"], "about": info["about"], "competitors": info["competitors"],
    "n": f["n"], "per_competitor": f["per_competitor"], "size_known": f["size_known"],
    "summary": p["text"]["summary"], "text": p["text"], "confidence_md": p["confidence_md"],
    "industry": tab("industry", 12), "size": tab("size", 10), "region": tab("region"),
    "department": tab("department"), "seniority": tab("seniority"), "job_titles": tab("job_titles", 6),
    "problems": tab("problem_theme"), "triggers": tab("trigger_theme"), "metrics": tab("metric_types"),
    "previous_tool": tab("previous_tool"), "gaps": f["gaps"], "sampling": info.get("sampling", []),
    "switch": json.loads(sw.to_json(orient="records")),
    "rows": [{c: r[c] for c in ("competitor", "customer_name", "industry_category", "size_group", "region",
                                  "buyer_job_title", "buyer_department", "url")} for _, r in rows.iterrows()],
}
(Path(__file__).parent / "data.js").write_text("window.DEMO = " + json.dumps(out, ensure_ascii=False) + ";", encoding="utf-8")
print("ok", len(out["rows"]), "rows,", len(out["switch"]), "switch stories; switch cols:", list(sw.columns))
