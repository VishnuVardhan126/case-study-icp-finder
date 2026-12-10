"""Report downloads: report.md -> report.html -> report.pdf. Free, no new installs.

The Markdown is written by our own code (report.py), so a small converter for
the parts it uses is enough: headings, paragraphs, nested "- " lists, "> "
quotes, pipe tables, images, links, **bold**, *italic*. (PyPI timed out for the
`markdown` package, the same trouble as kaleido.) The PDF is printed by the
Playwright Chromium we already use for scraping and chart PNGs.
"""

import html
import re
from pathlib import Path

CSS = """
body { font-family: system-ui, -apple-system, "Segoe UI", sans-serif; color: #191919;
       max-width: 980px; margin: 32px auto; padding: 0 24px; line-height: 1.5; font-size: 14px; }
h1 { font-size: 26px; margin-bottom: 4px; } h2 { font-size: 20px; margin-top: 32px;
     border-bottom: 1px solid #e7e7e7; padding-bottom: 4px; } h3 { font-size: 16px; }
table { border-collapse: collapse; margin: 12px 0; font-size: 12.5px; width: 100%; }
th, td { border: 1px solid #e0e0e0; padding: 5px 8px; text-align: left; vertical-align: top; }
th { background: #f4f6f8; } tr { page-break-inside: avoid; }
img { max-width: 100%; page-break-inside: avoid; } a { color: #1a5fb4; }
blockquote { margin: 12px 0; padding: 8px 14px; background: #f4f6f8; border-left: 3px solid #257de0; }
@media print { body { margin: 0 auto; } a { text-decoration: none; } }
"""


def inline(s: str) -> str:
    s = html.escape(s, quote=False)
    s = re.sub(r"!\[([^\]]*)\]\(([^)\s]+)\)", r'<img alt="\1" src="\2">', s)
    s = re.sub(r"\[([^\]]+)\]\(([^)\s]+)\)", r'<a href="\2">\1</a>', s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])", r"<em>\1</em>", s)
    return s


def _cells(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def md_to_html(md: str) -> str:
    """Body HTML for the Markdown subset report.py writes."""
    out: list[str] = []
    para: list[str] = []
    list_depth = 0
    lines = md.splitlines()

    def close_para():
        if para:
            out.append("<p>" + inline(" ".join(para)) + "</p>")
            para.clear()

    def close_lists(to: int = 0):
        nonlocal list_depth
        while list_depth > to:
            out.append("</li></ul>")
            list_depth -= 1

    i = 0
    while i < len(lines):
        line = lines[i]
        if not line.strip():
            close_para()
            close_lists()
            i += 1
            continue
        if m := re.match(r"^(#{1,4}) (.*)", line):
            close_para(), close_lists()
            k = len(m.group(1))
            out.append(f"<h{k}>{inline(m.group(2))}</h{k}>")
        elif line.lstrip().startswith("|"):
            close_para(), close_lists()
            rows = []
            while i < len(lines) and lines[i].lstrip().startswith("|"):
                rows.append(lines[i])
                i += 1
            body = [r for r in rows[1:] if not re.match(r"^\s*\|[\s|:-]+\|\s*$", r)]
            t = ["<table><thead><tr>" + "".join(f"<th>{inline(c)}</th>" for c in _cells(rows[0])) + "</tr></thead><tbody>"]
            t += ["<tr>" + "".join(f"<td>{inline(c)}</td>" for c in _cells(r)) + "</tr>" for r in body]
            out.append("".join(t) + "</tbody></table>")
            continue
        elif m := re.match(r"^(\s*)- (.*)", line):
            close_para()
            depth = len(m.group(1)) // 2 + 1
            if depth > list_depth:
                while list_depth < depth:
                    out.append("<ul><li>")
                    list_depth += 1
            else:
                close_lists(depth)
                out.append("</li><li>")
            out.append(inline(m.group(2)))
        elif line.startswith(">"):
            close_para(), close_lists()
            out.append("<blockquote>" + inline(line.lstrip("> ")) + "</blockquote>")
        else:
            close_lists()
            para.append(line.strip())
        i += 1
    close_para()
    close_lists()
    return "\n".join(out)


def write_html(md_file: Path, title: str = "ICP report") -> Path:
    """report.md -> report.html next to it (chart images keep their relative paths)."""
    body = md_to_html(Path(md_file).read_text(encoding="utf-8"))
    out = Path(md_file).with_suffix(".html")
    out.write_text(f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>{html.escape(title)}'
                   f"</title><style>{CSS}</style></head><body>{body}</body></html>", encoding="utf-8")
    return out


def write_pdf(html_file: Path) -> Path | None:
    """report.html -> report.pdf with the Playwright Chromium. None if it can't run."""
    import browser as browser_mod  # noqa: F401  (config sets PLAYWRIGHT_BROWSERS_PATH)
    if not browser_mod.available():
        return None
    try:
        from playwright.sync_api import sync_playwright
        out = Path(html_file).with_suffix(".pdf")
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page()
            page.goto(Path(html_file).resolve().as_uri(), wait_until="load")
            # Links to local files (the charts' "interactive version") can't work in a PDF and would
            # print this computer's folder path into it: keep their text, drop the link.
            page.evaluate("""() => document.querySelectorAll('a[href]').forEach(a => {
                if (!/^(https?:|mailto:|#)/i.test(a.getAttribute('href'))) a.removeAttribute('href'); })""")
            page.pdf(path=str(out), format="A4", print_background=True,
                     margin={"top": "14mm", "bottom": "14mm", "left": "10mm", "right": "10mm"})
            browser.close()
        return out
    except Exception as e:  # a missing browser must not break the report
        print(f"  PDF skipped: {type(e).__name__}: {e}")
        return None
