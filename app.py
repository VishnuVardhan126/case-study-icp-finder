"""Phase 6: Case Study ICP Finder, the Streamlit app.

Run:  .venv\\Scripts\\python.exe -m streamlit run app.py

Flow: 1. your company -> 2. competitors + settings -> 3. run (progress per stage
and per competitor) -> 4. results in tabs (Summary, Charts, ICP report, Data,
Switch stories) + downloads. "View demo" opens the saved Freshdesk analysis with
no API key and no scraping. Past analyses open instantly from their folder.
"""

import re
import uuid
from pathlib import Path

import pandas as pd
import streamlit as st

import charts
import config
import gemini_client
import pipeline
import relevance
import report
from competitors import suggest_competitors

st.set_page_config(page_title="Case Study ICP Finder", page_icon="🎯", layout="wide")

if config.SHOW_MOVED_PAGE:
    # Online, the Streamlit app has been replaced by the website: one short page that points there.
    _, mid, _ = st.columns([1, 2, 1])
    with mid:
        st.title("Case Study ICP Finder has moved")
        st.write("The tool now lives on its own website: same analysis, a cleaner report, "
                 "and your past analyses saved in your browser.")
        a, b = st.columns(2)
        a.link_button("Open the new website", config.NEW_SITE_URL, type="primary", use_container_width=True)
        b.link_button("See the demo report", config.NEW_SITE_URL + "/demo", use_container_width=True)
        st.caption("You still need your own free Gemini API key for new analyses. The demo needs none. "
                   "The code is on [GitHub](https://github.com/VishnuVardhan126/case-study-icp-finder).")
    st.stop()

st.markdown("""<style>
.block-container {max-width: 1180px; padding-top: 2.2rem;}
div[data-testid="stMetricValue"] {font-size: 1.6rem;}
/* Long values ("Software & SaaS") wrap instead of being cut to "Software …" on narrow screens. */
div[data-testid="stMetricValue"], div[data-testid="stMetricValue"] *,
[data-testid="stMetricLabel"], [data-testid="stMetricLabel"] * {
  white-space: normal !important; overflow: visible !important; text-overflow: clip !important;
  line-height: 1.25;}
div[data-testid="stDownloadButton"] button {padding-left: 0.35rem !important; padding-right: 0.35rem !important;}
/* Sidebar buttons: explicit colors, so they never show as empty boxes whatever the visitor's theme. */
section[data-testid="stSidebar"] button[kind="primary"] {background:#C53948 !important; border-color:#C53948 !important;}
section[data-testid="stSidebar"] button[kind="primary"] * {color:#FFFFFF !important;}
section[data-testid="stSidebar"] button[kind="secondary"] {background:#FFFFFF !important; border:1px solid #D6D3CE !important;}
section[data-testid="stSidebar"] button[kind="secondary"] * {color:#2F2D2B !important;}
</style>""", unsafe_allow_html=True)

ss = st.session_state
# Online (Streamlit Cloud) the app opens on the demo, so a visitor sees results with no key.
_start = ({"step": "results", "run_dir": pipeline.DEMO_DIR / pipeline.DEMO_NAME, "is_demo": True}
          if config.IS_CLOUD else {"step": "input", "run_dir": None, "is_demo": False})
for k, v in {**_start, "company": "", "website": "", "about": "", "comps": [], "keywords_text": "",
             "broad_text": "", "run_args": None, "error": None,
             "session_id": uuid.uuid4().hex[:12]}.items():
    ss.setdefault(k, v)

CLOUD_NOTE = ("Running online: new analyses use fewer pages per competitor (so they finish in a few minutes), "
              "skip sites that need a real browser, and offer the report as HTML, Markdown and CSV (no PDF). "
              "The demo has every download. For full runs, run the app on your own computer (see the README).")

MODE_LABELS = {"relevant": "Most relevant to what I sell", "newest": "Newest"}
RESULT_MODE = {"relevant": "most relevant case studies", "newest": "newest case studies",
               "mixed": "relevance-filtered where needed (see How confident is this)"}
STATUS_ICONS = {"ok": "🔗", "finding links": "🔎", "downloading": "⬇️", "read": "📄", "done": "✅",
                "blocked": "🚫", "no case studies found": "➖", "no website": "➖", "error": "⚠️"}


def go(step: str, **kw):
    ss.step = step
    for k, v in kw.items():
        ss[k] = v
    st.rerun()


def api_key() -> str | None:
    return ss.get("api_key") or None


def has_key() -> bool:
    return bool(api_key() or config.GEMINI_API_KEY)


NEED_KEY = "Paste your free Gemini API key in the sidebar first (the demo works without one)."


def explain_error(e: Exception) -> str:
    if isinstance(e, config.ConfigError):
        return "A Gemini API key is needed for this step. Paste your free key in the sidebar."
    code = getattr(e, "code", None)
    if code in (500, 502, 503, 504):
        return ("Gemini is overloaded right now (it said 'high demand'). Nothing is lost: everything finished "
                "so far is cached. Please try again in a few minutes.")
    if code == 429 or "quota" in str(e).lower():
        return ("The Gemini free-tier limit is reached. Everything finished so far is cached; "
                "run it again later (or tomorrow) to continue.")
    if code in (400, 401, 403):
        return "Gemini did not accept the API key. Check the key in the sidebar."
    msg = str(e)
    return msg if len(msg) < 300 else msg[:300] + "..."


# --------------------------------------------------------------------------
# Sidebar
# --------------------------------------------------------------------------
with st.sidebar:
    st.markdown("### 🎯 Case Study ICP Finder")
    st.caption("Finds who your competitors win, from their public customer case studies.")
    if st.button("View demo", type="primary", width="stretch",
                 help="Saved results for Freshdesk: no API key, no scraping"):
        go("results", run_dir=pipeline.DEMO_DIR / pipeline.DEMO_NAME, is_demo=True)
    if st.button("New analysis", width="stretch"):
        go("input", run_dir=None, is_demo=False, comps=[], keywords_text="", broad_text="", error=None)

    st.divider()
    st.markdown("**Gemini API key**")
    if config.GEMINI_API_KEY:
        st.success("Found in .env", icon="🔑")
    else:
        st.text_input("Gemini API key", type="password", key="api_key", label_visibility="collapsed",
                      placeholder="Paste your key", help="Kept only in this browser session. Never saved or shown.")
        st.caption("Free key: [aistudio.google.com/apikey](https://aistudio.google.com/apikey). "
                   "Only kept for this session. Not needed for the demo or past analyses.")
    if config.IS_CLOUD:
        st.caption("ℹ️ " + CLOUD_NOTE)

    # Online, visitors share one server: show only the analyses made in this browser session.
    runs = pipeline.list_runs(pipeline.runs_dir() / ss.session_id if config.IS_CLOUD else None)
    if runs:
        st.divider()
        st.markdown("**Past analyses**")
        pick = st.selectbox("Past analyses", runs, format_func=lambda r: r["label"], label_visibility="collapsed")
        if st.button("Open", width="stretch"):
            go("results", run_dir=pick["dir"], is_demo=False)


# --------------------------------------------------------------------------
# 1. Company
# --------------------------------------------------------------------------
def input_screen():
    st.title("Who do your competitors win?")
    st.write("Type your company. The app finds your competitors, reads their public customer case "
             "studies and shows which industries, sizes and buyers they win, with every number counted "
             "by code and linked to its source.")
    with st.form("company_form"):
        company = st.text_input("Company name *", ss.company, placeholder="e.g. Freshdesk")
        website = st.text_input("Website (optional)", ss.website, placeholder="e.g. freshworks.com/freshdesk")
        about = st.text_area("What you sell (optional, but it makes the results more relevant)", ss.about,
                             placeholder="e.g. help desk and customer support software for small and mid-size teams",
                             height=80)
        c1, c2, _ = st.columns([1, 1, 1.4])
        suggest = c1.form_submit_button("Suggest competitors", type="primary", width="stretch")
        manual = c2.form_submit_button("Add my own", width="stretch",
                                       help="Skip the AI and type the competitors yourself")
    if not (suggest or manual):
        return
    if not company.strip():
        st.error("Please type your company name.")
        return
    ss.company, ss.website, ss.about = company.strip(), website.strip(), about.strip()
    ss.keywords_text = ss.broad_text = ""
    if manual:
        go("competitors", comps=[{"name": "", "website": "", "reason": ""}])
    if not has_key():
        st.error(NEED_KEY, icon="🔑")
        return
    try:
        with st.spinner("Asking the AI for competitors and checking their websites..."), gemini_client.use_key(api_key()):
            found = suggest_competitors(ss.company, ss.website or None, ss.about or None)
    except Exception as e:
        st.error(explain_error(e))
        return
    go("competitors", comps=[{"name": c.name, "website": c.website,
                              "reason": c.reason + ("" if c.reachable else " (website did not answer: check it)")}
                             for c in found])


# --------------------------------------------------------------------------
# 2. Competitors + settings
# --------------------------------------------------------------------------
def competitor_screen():
    st.title(f"Competitors of {ss.company}")
    st.write("Remove the ones that don't fit (select the row, then the bin icon) or add rows at the bottom. "
             "A website is needed to find case studies.")
    edited = st.data_editor(
        pd.DataFrame(ss.comps, columns=["name", "website", "reason"]), num_rows="dynamic", hide_index=True,
        width="stretch", key="comp_editor",
        column_config={"name": st.column_config.TextColumn("Competitor", required=True, width="small"),
                       "website": st.column_config.TextColumn("Website", width="medium"),
                       "reason": st.column_config.TextColumn("Why it competes (AI)", disabled=True)})

    st.subheader("Settings")
    c1, c2, c3 = st.columns([1, 1.4, 1.2])
    limit = c1.number_input("Case studies per competitor", 5, config.APP_MAX_LIMIT, config.APP_DEFAULT_LIMIT,
                            step=5)
    mode = c2.radio("Which case studies", list(MODE_LABELS), format_func=MODE_LABELS.get,
                    help="Competitors that sell many products publish stories about all of them. "
                         "'Most relevant' reads more pages and keeps the ones that match what you sell.")
    exclude_inferred = c3.checkbox("Leave out inferred industries",
                                   help="Rows where the page never names an industry and the AI picked it "
                                        "from what the company does.")
    keywords, broad, screen = [], [], config.APP_DEFAULT_SCREEN
    if mode == "relevant":
        k1, k2 = st.columns([2.2, 1])
        with k1:
            ss.keywords_text = st.text_area(
                "Strong keywords (comma separated)", ss.keywords_text, height=80,
                placeholder="Leave both empty: the AI picks them from what you sell when you click Analyze",
                help="Words that clearly mean your kind of product: category, features, competitors' product "
                     "names (help desk, ticketing, service hub). They count 3× in a page's URL, title or tags.")
            ss.broad_text = st.text_input(
                "Broad keywords (count less)", ss.get("broad_text", ""), placeholder="e.g. support",
                help="Everyday words that many unrelated stories also use. They count 1×, and a page that "
                     "only has these is used just to fill up when there are too few strong matches.")
            if st.button("Suggest keywords"):
                try:
                    with st.spinner("Choosing keywords..."), gemini_client.use_key(api_key()):
                        kw = relevance.suggest_keywords(ss.company, ss.about, ss.website,
                                                        [n for n in edited["name"] if str(n).strip()])
                    ss.keywords_text, ss.broad_text = ", ".join(kw["keywords"]), ", ".join(kw["broad"])
                    st.rerun()
                except Exception as e:
                    st.error(explain_error(e))
        with k2:
            screen = st.slider("Pages to read per competitor to judge relevance", 30, config.APP_MAX_SCREEN,
                               config.APP_DEFAULT_SCREEN, step=10)
            st.caption(f"About 2 s per new page, so up to ~{round(screen * 2 / 60)} min per competitor the "
                       "first time. Pages are cached: later runs are fast.")
        keywords, broad = relevance.split_keywords(ss.keywords_text, ss.broad_text)

    b1, b2, _ = st.columns([1, 1, 3])
    if b2.button("← Back", width="stretch"):
        go("input")
    if b1.button("Analyze", type="primary", width="stretch"):
        comps = [{"name": str(r["name"]).strip(), "website": str(r["website"] or "").strip()}
                 for _, r in edited.iterrows() if str(r["name"] or "").strip() and str(r["name"]) != "None"]
        if not comps:
            st.error("Add at least one competitor.")
            return
        if not has_key():   # check before any site is visited, not after the downloads
            st.error(NEED_KEY, icon="🔑")
            return
        ss.comps = [{**c, "reason": ""} for c in comps]
        go("running", run_args={"company": ss.company, "competitors": comps, "website": ss.website,
                                "about": ss.about, "limit": int(limit), "mode": mode,
                                "exclude_inferred": exclude_inferred, "keywords": keywords, "broad": broad,
                                "screen": int(screen),
                                "out_root": pipeline.runs_dir() / ss.session_id if config.IS_CLOUD else None})


# --------------------------------------------------------------------------
# 3. Run
# --------------------------------------------------------------------------
SPANS = {"links": (0.0, 0.1), "download": (0.1, 0.6), "ai": (0.6, 0.92), "analysis": (0.92, 1.0)}


def run_screen():
    args = ss.run_args
    st.title(f"Analyzing {args['company']}'s competitors")
    st.caption("Everything is cached: if you leave this page, running it again picks up where it stopped.")
    stage_ph, bar, now_ph = st.empty(), st.progress(0.0), st.empty()
    st.markdown("**Competitors**")
    comp_ph, notes_ph = st.empty(), st.container()
    state = {"stages": {k: "waiting" for k in pipeline.STAGES}, "comps": {}, "dl_index": -1,
             "dl_total": sum(1 for _ in args["competitors"])}

    def draw_stages():
        icon = {"waiting": "⏳", "running": "▶️", "done": "✅"}
        stage_ph.markdown("  \n".join(f'{icon[s]} {pipeline.STAGES[k]}' for k, s in state["stages"].items()))

    def draw_comps():
        rows = [{"Competitor": c["name"], "Status": f'{STATUS_ICONS.get(c["status"], "•")} {c["status"]}',
                 "Details": c.get("detail", "")} for c in state["comps"].values()]
        comp_ph.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

    def on_event(kind, **d):
        if kind == "stage":
            state["stages"][d["stage"]] = "running" if d["state"] == "start" else "done"
            a, b = SPANS[d["stage"]]
            bar.progress(a if d["state"] == "start" else b, text=d["message"])
            draw_stages()
        elif kind == "competitor":
            if d["status"] == "downloading":
                state["dl_index"] += 1
            state["comps"][d["slug"]] = d
            draw_comps()
        elif kind == "progress":
            a, b = SPANS[d["stage"]]
            frac = d["i"] / max(d["total"], 1)
            if d["stage"] == "download":
                frac = (max(state["dl_index"], 0) + frac) / max(state["dl_total"], 1)
            bar.progress(min(a + (b - a) * frac, b), text=pipeline.STAGES[d["stage"]])
            now_ph.caption(d["text"])
        elif kind == "info":
            notes_ph.info(d["message"], icon="🔑")
        elif kind == "warning":
            notes_ph.warning(d["message"])

    draw_stages()
    try:
        with gemini_client.use_key(api_key()):
            out = pipeline.run_analysis(**args, on_event=on_event)
    except Exception as e:
        st.error(explain_error(e))
        if st.button("← Back"):
            go("competitors")
        return
    go("results", run_dir=out, is_demo=False)


# --------------------------------------------------------------------------
# 4. Results
# --------------------------------------------------------------------------
@st.cache_data(show_spinner=False)
def load(path: str, mtime: float) -> dict:
    return pipeline.load_run(Path(path))


def is_dark() -> bool:
    try:
        return st.context.theme.type == "dark"
    except Exception:   # older Streamlit or no browser yet
        return False


@st.cache_resource(show_spinner=False)
def figures(path: str, mtime: float, dark: bool) -> dict:
    """The run's charts, colored for the app's light or dark theme (no white boxes)."""
    figs = charts.build_all(pipeline.load_run(Path(path))["facts"])
    return {name: charts.for_app(f, dark) for name, f in figs.items()}




def show_report_md(md: str, d: Path, figs: dict):
    """report.md with its charts shown in place: the themed interactive chart
    (the PNG in report.md has a white background, for the PDF)."""
    pos = 0
    for m in report.CHART_RE.finditer(md):
        st.markdown(md[pos:m.start()])
        src = m.group(1) or m.group(2)
        name = Path(src).stem
        if name in figs:
            st.plotly_chart(figs[name], width="stretch", config={"displayModeBar": False}, key=f"report-{name}")
        elif src.endswith(".png") and (d / src).exists():
            st.image(str(d / src), width="stretch")
        pos = m.end()
    st.markdown(md[pos:])


def results_screen():
    d = Path(ss.run_dir)
    if not (d / "run.json").exists():
        st.error(f"No saved analysis in {d}.")
        return
    data = load(str(d), (d / "run.json").stat().st_mtime)
    info, parts, facts, rows = data["info"], data["parts"], data["facts"], data["rows"]
    company = info["company"]

    st.title(f"Who {company}'s competitors win")
    read = {k: v for k, v in facts["per_competitor"].items()}
    st.caption(f'{facts["n"]} public case studies from ' + ", ".join(f"{c} ({n})" for c, n in read.items())
               + f' · {RESULT_MODE.get(info.get("mode", "newest"), "newest case studies")}'
               + (" · inferred industries left out" if info.get("exclude_inferred") else "")
               + f' · made {info.get("made_at", "")}')
    if ss.is_demo:
        st.info("**Demo:** saved results for Freshdesk (help desk software) vs Zendesk, Intercom, HubSpot and "
                "ServiceNow. No API key or scraping needed. Start your own with **New analysis** in the sidebar.",
                icon="👋")
    for s in parts.get("sampling", []):
        if not s["used"]:
            why = (pipeline.BLOCKED_TEXT if s["status"] == "blocked"
                   else "No case studies could be found or read on this site.")
            st.warning(f'**{s["competitor"]}:** {why}', icon="🚫")

    # Short labels so they never wrap or get cut in a narrow window; the help says what each one is.
    st.caption("Download")
    dl = st.columns(5, gap="small")
    files = [("report.md", "Markdown", "text/markdown", "The ICP report as Markdown"),
             ("report.pdf", "PDF", "application/pdf", "The ICP report as PDF"),
             ("report.html", "HTML", "text/html", "The ICP report as a web page"),
             ("case_studies.csv", "CSV", "text/csv", "Every case study row (opens in Excel)")]
    for col, (name, label, mime, help_) in zip(dl, files):
        if (d / name).exists():
            col.download_button(label, (d / name).read_bytes(), file_name=f"{d.name}-{name}", mime=mime,
                                width="stretch", help=help_)
        elif name == "report.pdf":   # made without a browser (online): say why instead of hiding it
            col.button(label, disabled=True, width="stretch", key="pdf-missing",
                       help="PDF needs a browser on the server, which the online version doesn't have. "
                            "Download the HTML and use your browser's Print → Save as PDF.")
    dl[4].download_button("Charts", pipeline.charts_zip(d), file_name=f"{d.name}-charts.zip",
                          mime="application/zip", width="stretch", help="All charts (HTML + PNG) in a ZIP")

    figs = figures(str(d), (d / "run.json").stat().st_mtime, is_dark())
    tabs = st.tabs(["Summary", "Charts", "ICP report", "Data", "Switch stories"])
    with tabs[0]:
        summary_tab(facts, parts, rows, info)
    with tabs[1]:
        for name, fig in figs.items():
            st.plotly_chart(fig, width="stretch", config={"displayModeBar": False}, key=f"chart-{name}")
    with tabs[2]:
        show_report_md(data["report_md"], d, figs)
    with tabs[3]:
        data_tab(rows, data["skipped"])
    with tabs[4]:
        switch_tab(rows, info)


def summary_tab(facts, parts, rows, info):
    sk = facts["size_known"]
    m = st.columns(4)
    m[0].metric("Case studies analyzed", facts["n"])
    m[1].metric("Competitors read", f'{len(facts["per_competitor"])} of {len(info.get("competitors", []))}')
    top_ind = next((r for r in facts["industry"]["rows"] if r["value"] != "unknown"), None)
    m[2].metric("Top industry", top_ind["value"] if top_ind else "–", top_ind["label"] if top_ind else None,
                delta_color="off", delta_arrow="off")
    m[3].metric("Company size known", sk["label"].split(" (")[0], sk["label"].split(" (")[-1].rstrip(")"),
                delta_color="off", delta_arrow="off")
    st.subheader("Top 5 findings")
    st.markdown("\n".join(f"{i}. {s}" for i, s in enumerate(parts["text"]["summary"], 1)))
    st.caption("Counts are always **X of N (percent)**. Numbers are counted by code; the AI only wrote the "
               "sentences, and every number in them was checked against the tables.")
    with st.container(border=True):
        st.subheader("How confident is this")
        st.markdown(parts["confidence_md"])


def data_tab(rows: pd.DataFrame, skipped: pd.DataFrame):
    f1, f2, f3, f4 = st.columns([1.6, 1, 1.2, 1])
    q = f1.text_input("Search", placeholder="customer, problem, tool, metric...")
    comp = f2.multiselect("Competitor", sorted(rows["competitor"].unique()))
    ind = f3.multiselect("Industry", sorted(rows["industry_category"].unique()))
    size = f4.multiselect("Size", sorted(rows["size_group"].unique()))
    view = rows
    if comp:
        view = view[view["competitor"].isin(comp)]
    if ind:
        view = view[view["industry_category"].isin(ind)]
    if size:
        view = view[view["size_group"].isin(size)]
    if q.strip():
        blob = view.astype(str).agg(" ".join, axis=1).str.lower()
        view = view[blob.str.contains(re.escape(q.strip().lower()))]
    cols = ["customer_name", "competitor", "industry_category", "industry_basis", "size_group", "region",
            "buyer_job_title", "buyer_department", "previous_tool", "problem_theme", "trigger_theme",
            "key_metrics", "url"]
    st.caption(f"Showing {len(view)} of {len(rows)} case studies. Click a column to sort.")
    st.dataframe(view[cols], hide_index=True, width="stretch", height=480, column_config={
        "customer_name": "Customer", "competitor": "Won by", "industry_category": "Industry",
        "industry_basis": st.column_config.TextColumn("Industry from", help="page label / stated / inferred"),
        "size_group": "Size", "region": "Region", "buyer_job_title": "Buyer title",
        "buyer_department": "Department", "previous_tool": "Switched from", "problem_theme": "Problem theme",
        "trigger_theme": "Trigger", "key_metrics": "Results",
        "url": st.column_config.LinkColumn("Case study", display_text="open ↗")})
    if len(skipped):
        with st.expander(f"Pages not used ({len(skipped)})"):
            st.dataframe(skipped, hide_index=True, width="stretch",
                         column_config={"url": st.column_config.LinkColumn("Page")})


def switch_tab(rows: pd.DataFrame, info: dict):
    st.write("Customers who left **you** or **another competitor** for the competitor that published the story. "
             "Matched on the tool the page names as used before. These are warm talking points for sales: "
             "the reasons they left are in each story.")
    own_default = ", ".join(pipeline.default_own_names(info["company"], info.get("website", "")))
    own = st.text_input("Your company's names (comma separated)", own_default,
                        help="Add product or old brand names, e.g. Freshdesk, Freshworks, Freshservice.")
    comps = pipeline.competitor_match_names(info)
    df = pipeline.switch_stories(rows, [x.strip() for x in own.split(",")], comps)
    mine = int(df["from_you"].sum())
    c1, c2 = st.columns(2)
    c1.metric(f"Switched from {info['company']}", mine)
    c2.metric("Switched from another competitor", len(df) - mine)
    if df.empty:
        st.info("No story names you or another competitor as the tool used before.")
    else:
        st.dataframe(df, hide_index=True, width="stretch", column_config={
            "from_you": st.column_config.CheckboxColumn("From you"), "customer": "Customer", "won_by": "Won by",
            "switched_from": "Switched from (page's words)", "matched": "Matched", "industry": "Industry",
            "size": "Size", "region": "Region", "url": st.column_config.LinkColumn("Case study", display_text="open ↗")})
    named = pipeline.named_previous_tools(rows)
    with st.expander(f"Every story that names a previous tool ({len(named)})"):
        st.dataframe(named, hide_index=True, width="stretch", column_config={
            "customer_name": "Customer", "competitor": "Won by", "previous_tool": "Switched from",
            "industry_category": "Industry", "url": st.column_config.LinkColumn("Case study", display_text="open ↗")})


# --------------------------------------------------------------------------
{"input": input_screen, "competitors": competitor_screen, "running": run_screen,
 "results": results_screen}[ss.step]()
