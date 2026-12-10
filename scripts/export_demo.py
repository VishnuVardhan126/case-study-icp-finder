"""Copy the frozen demo (demo/freshdesk, the same files the live Streamlit app shows)
into the website: web/public/demo/freshdesk/results.json + the download files.

    .venv\\Scripts\\python.exe scripts\\export_demo.py

Run it again whenever demo/freshdesk changes. tests/test_results.py checks that the
exported JSON still matches demo/freshdesk, so the two can't drift apart.
"""

import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import pipeline  # noqa: E402
import results  # noqa: E402

SRC = ROOT / "demo" / "freshdesk"
DST = ROOT / "web" / "public" / "demo" / "freshdesk"
URL_BASE = "/demo/freshdesk/"


def export(src: Path = SRC, dst: Path = DST) -> dict:
    dst.mkdir(parents=True, exist_ok=True)
    for name in ("report.pdf", "report.md", "report.html", "case_studies.csv"):
        shutil.copyfile(src / name, dst / name)
    (dst / "charts.zip").write_bytes(pipeline.charts_zip(src))
    files = {f: URL_BASE + f for f, _, _ in results.DOWNLOADS if (dst / f).exists()}
    payload = results.build_payload(src, downloads=files)
    (dst / "results.json").write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")),
                                      encoding="utf-8")
    return payload


if __name__ == "__main__":
    p = export()
    print(f"Demo exported to {DST}: {p['n']} case studies, {len(p['rows'])} rows, "
          f"{len(p['switch'])} switch stories, {len(p['downloads'])} downloads")
