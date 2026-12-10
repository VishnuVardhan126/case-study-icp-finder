"""Phase 5b: Plotly charts from analysis.analyze() tables. Saved as HTML + PNG.

Every chart shows counts with percent ("12 (14%)") and the number of rows it
is based on (n = ...). "unknown" is a visible gray bar; bars under
analysis.WEAK_SIGNAL_MIN rows are lighter AND say "weak" (never color alone).
PNGs are made by opening the HTML in the Playwright Chromium we already use
for scraping (no extra download).
"""

from pathlib import Path

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from analysis import UNKNOWN, WEAK_SIGNAL_MIN

# Reference palette (dataviz skill, light mode)
BLUE, BLUE_LIGHT, ORANGE, GRAY = "#257de0", "#84b9f3", "#f47230", "#c2c2c2"
INK, INK_2, GRID = "#191919", "#666666", "#e7e7e7"
HEAT = [[0, "#ffffff"], [0.001, "#cce3fd"], [0.5, "#519ced"], [1, "#0f4a96"]]
FONT = "system-ui, -apple-system, Segoe UI, sans-serif"
WIDTH = 1000
NOTE = f"lighter bars = under {WEAK_SIGNAL_MIN} rows (weak signal) · gray = unknown"


def _layout(fig, title: str, subtitle: str, height: int):
    fig.update_layout(
        title={"text": f"{title}<br><span style='font-size:13px;color:{INK_2}'>{subtitle}</span>",
               "x": 0.01, "xanchor": "left", "font": {"size": 18, "color": INK}},
        font={"family": FONT, "color": INK, "size": 13}, width=WIDTH, height=height,
        plot_bgcolor="#ffffff", paper_bgcolor="#ffffff", margin={"l": 10, "r": 30, "t": 90, "b": 40},
        bargap=0.25, showlegend=False)
    fig.update_xaxes(showgrid=True, gridcolor=GRID, zeroline=True, zerolinecolor=GRID, tickfont={"color": INK_2})
    fig.update_yaxes(automargin=True, tickfont={"color": INK})
    return fig


def _bar_rows(table: dict, max_rows: int = 12) -> list[dict]:
    """Known values (top max_rows), then unknown. 0-count bars are left out
    ("unknown 0" draws nothing; the subtitle still says unknown = 0)."""
    known = [r for r in table["rows"] if r["value"] != UNKNOWN and r["count"] > 0][:max_rows]
    unknown = [r for r in table["rows"] if r["value"] == UNKNOWN and r["count"] > 0]
    return known + unknown


def _bar_trace(rows: list[dict], colors=None, name=None):
    rows = list(reversed(rows))  # plotly draws the first bar at the bottom
    def ex(r):
        names = ", ".join(e["customer"] for e in r.get("examples", [])[:3])
        return f"<br>e.g. {names}" if names else ""
    return go.Bar(
        y=[r["value"] for r in rows], x=[r["count"] for r in rows], orientation="h", name=name,
        marker={"color": colors or [GRAY if r["value"] == UNKNOWN else BLUE_LIGHT if r["weak"] else BLUE
                                    for r in rows], "cornerradius": 4},
        text=[f"{r['count']} ({r['pct']}%)" + (" · weak" if r["weak"] else "") for r in rows],
        textposition="outside", cliponaxis=False, textfont={"color": INK},
        customdata=[r["label"] + ex(r) for r in rows],
        hovertemplate="<b>%{y}</b><br>%{customdata}<extra></extra>")


def bar_chart(table: dict, title: str, what: str = "case studies", max_rows: int = 12, note: str = "") -> go.Figure:
    rows = _bar_rows(table, max_rows)
    fig = go.Figure(_bar_trace(rows))
    shown = len([r for r in rows if r["value"] != UNKNOWN])
    known_total = len([r for r in table["rows"] if r["value"] != UNKNOWN and r["count"] > 0])
    extra = f" · top {shown} of {known_total} shown" if shown < known_total else ""
    sub = f"n = {table['n']} {what} · unknown = {table['unknown']}{extra} · {note or NOTE}"
    fig.update_xaxes(range=[0, max([r["count"] for r in rows], default=0) * 1.25 + 1], title="case studies")
    return _layout(fig, title, sub, 140 + 34 * len(rows))


def size_chart(table: dict) -> go.Figure:
    """Employee bands (blue), then the page's size labels (orange), then unknown (gray)."""
    rows = _bar_rows(table, 20)
    bands = {"1-50", "51-200", "201-1000", "1001-5000", "5000+"}
    fig = go.Figure()
    for source, color, test in (("employee band", BLUE, lambda v: v in bands),
                                ("size label only (e.g. 'Enterprise')", ORANGE,
                                 lambda v: v not in bands and v != UNKNOWN),
                                ("unknown", GRAY, lambda v: v == UNKNOWN)):
        part = [r for r in rows if test(r["value"])]
        if part:
            t = _bar_trace(part, colors=[color] * len(part), name=source)
            t.marker.opacity = [0.55 if r["weak"] else 1 for r in reversed(part)]
            fig.add_trace(t)
    order = [r["value"] for r in reversed(rows)]
    fig.update_yaxes(categoryorder="array", categoryarray=order)
    fig.update_xaxes(range=[0, max([r["count"] for r in rows], default=0) * 1.25 + 1], title="case studies")
    sub = (f"n = {table['n']} case studies · unknown = {table['unknown']} · employee band when known, "
           f"else the page's own size label · faded = under {WEAK_SIGNAL_MIN} rows (weak signal)")
    _layout(fig, "Company size of customers won", sub, 200 + 34 * len(rows))
    fig.update_layout(showlegend=True, margin={"b": 100},
                      legend={"orientation": "h", "y": -0.2, "x": 0, "font": {"color": INK_2}})
    return fig


def heatmap(cross: dict, title: str, what: str) -> go.Figure:
    cols = [f"{c} (n = {cross['col_n'][c]})" for c in cross["cols"]]
    z = cross["counts"]
    fig = go.Figure(go.Heatmap(
        z=z, x=cols, y=cross["rows"], colorscale=HEAT, showscale=False, xgap=2, ygap=2,
        text=[[str(v) if v else "" for v in row] for row in z], texttemplate="%{text}",
        hovertemplate="%{y} · %{x}<br>%{z} case studies<extra></extra>"))
    n = sum(cross["col_n"].values())
    sub = f"n = {n} case studies · number = case studies of that {what} per competitor · blank = 0"
    fig = _layout(fig, title, sub, 160 + 30 * len(cross["rows"]))
    # after _layout (it turns the grid on): no grid lines through the cells
    fig.update_yaxes(autorange="reversed", showgrid=False)
    fig.update_xaxes(side="top", showgrid=False, zeroline=False, tickfont={"color": INK})
    fig.update_layout(margin={"t": 130})
    return fig


def buyers_chart(dept: dict, seniority: dict) -> go.Figure:
    fig = make_subplots(rows=1, cols=2, horizontal_spacing=0.18,
                        subplot_titles=("Buyer department", "Job title level"))
    for i, table in enumerate((dept, seniority), start=1):
        rows = _bar_rows(table)
        fig.add_trace(_bar_trace(rows), row=1, col=i)
        fig.update_xaxes(range=[0, max([r["count"] for r in rows], default=0) * 1.4 + 1], row=1, col=i)
    if seniority["rows"]:
        order = [r["value"] for r in reversed(_bar_rows(seniority))]
        fig.update_yaxes(categoryorder="array", categoryarray=order, row=1, col=2)
    sub = f"n = {dept['n']} case studies · unknown = {dept['unknown']} (department), {seniority['unknown']} (title) · {NOTE}"
    fig = _layout(fig, "Who buys: department and seniority of the main buyer", sub, 170 + 34 * 8)
    fig.update_layout(margin={"t": 120})
    for a in fig.layout.annotations:
        a.font = {"color": INK, "size": 14}
        a.yshift = 8
    return fig


def build_all(facts: dict) -> dict[str, go.Figure]:
    figs = {
        # All industries: the list is fixed (17), and a top-12 cut hid real ones.
        "industries": bar_chart(facts["industry"], "Industries competitors win", max_rows=20),
        "industry_heatmap": heatmap(facts["industry_by_competitor"], "Industries by competitor", "industry"),
        "company_size": size_chart(facts["size"]),
        "regions": bar_chart(facts["region"], "Customer regions (headquarters)"),
        "buyers": buyers_chart(facts["department"], facts["seniority"]),
        "switched_from": bar_chart(facts["previous_tool"], "Tools customers switched from", max_rows=12,
                                   note=f"a row can name several tools · {NOTE}"),
        "result_types": bar_chart(facts["metric_types"], "Kinds of results competitors show",
                                  note=f"a case study can show several kinds · unknown = no metric · {NOTE}"),
    }
    if "problem_theme" in facts:
        figs["problems"] = bar_chart(facts["problem_theme"], "Problems before buying (grouped into themes)")
        figs["triggers"] = bar_chart(facts["trigger_theme"], "Why they bought now (triggers, grouped)")
    return figs


DARK_INK, DARK_INK_2, DARK_GRID = "#ececec", "#a3a3a3", "#3a3d46"
CLEAR = "rgba(0,0,0,0)"


def for_app(fig: go.Figure, dark: bool) -> go.Figure:
    """A copy of a chart for the Streamlit app: no white box (see-through
    background, so the app's own color shows) and text colors that are readable
    in the app's light or dark theme. Saved files (HTML/PNG/PDF) stay light."""
    ink, ink2, grid = (DARK_INK, DARK_INK_2, DARK_GRID) if dark else (INK, INK_2, GRID)
    fig = go.Figure(fig)
    title = fig.layout.title.text or ""
    fig.update_layout(paper_bgcolor=CLEAR, plot_bgcolor=CLEAR, font_color=ink, width=None,
                      title={"text": title.replace(f"color:{INK_2}", f"color:{ink2}"), "font": {"color": ink}},
                      legend={"font": {"color": ink2}})
    fig.update_xaxes(gridcolor=grid, zerolinecolor=grid, tickfont={"color": ink2}, title_font={"color": ink2})
    fig.update_yaxes(tickfont={"color": ink})
    fig.update_traces(textfont={"color": ink}, selector={"type": "bar"})
    if dark:   # an empty heatmap cell is the background, not a white tile
        fig.update_traces(colorscale=[[0, "rgba(255,255,255,0.04)"]] + HEAT[1:], selector={"type": "heatmap"})
    for a in fig.layout.annotations:
        a.font.color = ink
    return fig


def save(figs: dict[str, go.Figure], folder: Path, png: bool = True) -> list[Path]:
    """Write <name>.html (plotly.min.js saved once in the folder, so it works
    offline) and <name>.png. Returns all written chart files."""
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    for name, fig in figs.items():
        path = folder / f"{name}.html"
        fig.write_html(path, include_plotlyjs="directory", config={"displayModeBar": False})
        written.append(path)
    if png:
        written += save_pngs([folder / f"{n}.html" for n in figs])
    return written


def save_pngs(html_files: list[Path]) -> list[Path]:
    """Screenshot each chart in the Playwright Chromium. [] when the browser is not
    available (cloud, or Playwright not installed): the HTML charts are enough."""
    import browser as browser_mod   # noqa: F401  (config sets PLAYWRIGHT_BROWSERS_PATH)
    if not browser_mod.available():
        return []
    out = []
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page(viewport={"width": WIDTH + 40, "height": 800}, device_scale_factor=2)
            for html in html_files:
                page.goto(html.resolve().as_uri())
                page.wait_for_selector(".main-svg")
                png = html.with_suffix(".png")
                page.locator(".plotly-graph-div").first.screenshot(path=str(png))
                out.append(png)
            browser.close()
    except Exception as e:   # a missing browser must not break the report
        print(f"  Chart PNGs skipped: {type(e).__name__}: {str(e)[:120]}")
    return out
