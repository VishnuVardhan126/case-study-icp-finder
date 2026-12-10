"""Phase 6: analysis folder, saved runs, switch stories, Markdown -> HTML, the
session-only API key, and the whole pipeline with fake steps (no internet, no AI)."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import analysis as an  # noqa: E402
import config  # noqa: E402
import export  # noqa: E402
import gemini_client  # noqa: E402
import pipeline  # noqa: E402
import report  # noqa: E402
from test_analysis import COLUMNS, ROWS  # noqa: E402


class MarkdownTests(unittest.TestCase):
    def test_report_subset(self):
        md = ("# Title\n*date · n*\n\n> Counts are **X of N**.\n\n## 1. Industries\nText with [Acme](https://a.com/x) "
              "& <b>.\n\n![industries](charts/industries.png)\n\n| Industry | Case studies |\n|---|---|\n"
              "| Software | 4 of 6 (67%) |\n\n- one\n  - nested\n- two\n")
        h = export.md_to_html(md)
        self.assertIn("<h1>Title</h1>", h)
        self.assertIn("<em>date · n</em>", h)
        self.assertIn("<blockquote>Counts are <strong>X of N</strong>.</blockquote>", h)
        self.assertIn('<a href="https://a.com/x">Acme</a> &amp; &lt;b&gt;.', h, "HTML in the text is escaped")
        self.assertIn('<img alt="industries" src="charts/industries.png">', h)
        self.assertIn("<th>Industry</th>", h)
        self.assertIn("<td>4 of 6 (67%)</td>", h)
        self.assertNotIn("---", h, "table separator row is not a data row")
        self.assertEqual(h.count("<ul>"), 2, "nested list")
        self.assertEqual(h.count("<ul>"), h.count("</ul>"))


class NameTypoTests(unittest.TestCase):
    CUSTOMERS = ["3Commas", "Asaas", "Santa Cruz Bicycles", "BGL", "Kaplan Early Learning Company"]

    def test_misspelled_customer_fixed(self):
        # Real case (report r3, 2026-12-09): Gemini wrote "3Commars" 9 times.
        t, fixed = report.fix_name_typos("Support teams such as ISSA, 3Commars, and BGL.", self.CUSTOMERS,
                                         {"Support"})
        self.assertEqual(t, "Support teams such as ISSA, 3Commas, and BGL.")
        self.assertEqual(fixed, ['customer name "3Commars" corrected to "3Commas"'])

    def test_group_words_and_exact_names_untouched(self):
        # Real false fix during development: "SaaS" in "Software & SaaS" became "Asaas".
        s = "Software & SaaS leads; Asaas and Santa Cruz Bicycles are examples. Rapid growth matters."
        t, fixed = report.fix_name_typos(s, self.CUSTOMERS, {"Software & SaaS"})
        self.assertEqual((t, fixed), (s, []))

    def test_multi_word_name(self):
        t, _ = report.fix_name_typos("like Santa Cruz Bicycle.", self.CUSTOMERS)
        self.assertEqual(t, "like Santa Cruz Bicycles.")


class FolderTests(unittest.TestCase):
    """report.run writes a complete folder that load_run/list_runs can open."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        pd.DataFrame(ROWS, columns=COLUMNS).to_csv(self.tmp / "case_studies.csv", index=False)
        (self.tmp / "selection").mkdir()
        (self.tmp / "selection" / "hubspot.json").write_text(json.dumps(
            {"mode": "relevant", "limit": 30, "screened": 428, "keywords": ["help desk", "service hub"],
             "note": "57 of 428 screened pages matched the keywords", "selected": []}), encoding="utf-8")
        self.patches = [mock.patch.object(an.config, "DATA_DIR", self.tmp),
                        mock.patch.object(an, "THEMES_CACHE", self.tmp / "themes"),
                        mock.patch.object(report, "REPORT_CACHE", self.tmp / "report"),
                        mock.patch.object(report, "REPORTS_DIR", self.tmp / "reports")]
        for p in self.patches:
            p.start()
        (self.tmp / "themes").mkdir()
        (self.tmp / "report").mkdir()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    @staticmethod
    def fake_themes(prompt, schema, temperature):
        n = prompt.count("problem:")
        return schema(problem_themes=[{"name": "Slow support", "description": "d"}],
                      trigger_themes=[{"name": "Growth", "description": "d"}],
                      assignments=[{"id": i, "problem_theme": "Slow support", "trigger_theme": "Growth"}
                                   for i in range(n)])

    @staticmethod
    def fake_text(prompt, schema, temperature):
        return schema(summary=["Software leads with 4 of 6 (67%)."] * 5, industries="i", sizes="s",
                      regions="r", personas="p", pains="p", proof="p", competitors="c", gaps="g")

    def test_folder_complete_and_loadable(self):
        out = report.run("Freshdesk", ["zendesk", "hubspot"], png=False, ask=self.fake_text,
                         themes_ask=self.fake_themes, run_info={"mode": "relevant", "website": "freshworks.com"})
        d = out["dir"]
        for name in ("report.md", "report.html", "facts.json", "report_parts.json", "run.json", "rows.csv",
                     "case_studies.csv", "selection/hubspot.json"):
            self.assertTrue((d / name).exists(), name)
        self.assertIsNone(out["pdf"], "no PNGs = no PDF")
        md = (d / "report.md").read_text(encoding="utf-8")
        self.assertIn("Relevance keywords", md)
        self.assertIn("read the newest 428 and scored them", md)
        run = pipeline.load_run(d)
        self.assertEqual(run["info"]["company"], "Freshdesk")
        self.assertEqual(run["info"]["mode"], "relevant")
        self.assertEqual(len(run["rows"]), 6)
        self.assertIsInstance(run["rows"]["prev_tools"][0], list, "lists come back as lists")
        self.assertEqual(len(run["parts"]["text"]["summary"]), 5)
        self.assertIn("How results were grouped", run["parts"]["confidence_md"])
        with mock.patch.object(pipeline.report, "REPORTS_DIR", self.tmp / "reports"):
            self.assertEqual([r["company"] for r in pipeline.list_runs()], ["Freshdesk"])

    def test_save_demo_copies_folder(self):
        out = report.run("Freshdesk", ["zendesk", "hubspot"], png=False, ask=self.fake_text,
                         themes_ask=self.fake_themes)
        with mock.patch.object(pipeline, "DEMO_DIR", self.tmp / "demo"):
            dst = pipeline.save_demo(out["dir"])
        self.assertTrue((dst / "run.json").exists())
        self.assertEqual(pipeline.load_run(dst)["info"]["company"], "Freshdesk")


class SwitchTests(unittest.TestCase):
    ROWS = pd.DataFrame([
        {"customer_name": "Camplify", "competitor": "Hubspot", "previous_tool": "Freshdesk and Zendesk"},
        {"customer_name": "Oolio", "competitor": "Hubspot", "previous_tool": "Zendesk, spreadsheets"},
        {"customer_name": "Acme", "competitor": "Zendesk", "previous_tool": "Zendesk Classic"},
        {"customer_name": "Beta", "competitor": "Intercom", "previous_tool": "email"},
        {"customer_name": "Gamma", "competitor": "Intercom", "previous_tool": "unknown"},
        {"customer_name": "Delta", "competitor": "Zendesk", "previous_tool": "Freshworks CRM"},
    ]).assign(industry_category="Software & SaaS", size_group="unknown", region="APAC", url="https://x")

    def test_from_you_first_then_competitors(self):
        df = pipeline.switch_stories(self.ROWS, ["Freshdesk", "Freshworks"], ["Zendesk", "Intercom", "HubSpot"])
        self.assertEqual(list(df["customer"]), ["Camplify", "Delta", "Oolio"])
        self.assertEqual(list(df["from_you"]), [True, True, False])
        self.assertEqual(df["matched"][0], "Freshdesk, Zendesk")

    def test_own_upgrade_is_not_a_switch(self):
        df = pipeline.switch_stories(self.ROWS, ["Freshdesk"], ["Zendesk"])
        self.assertNotIn("Acme", list(df["customer"]), "Zendesk Classic -> Zendesk is not a competitor switch")

    def test_product_named_competitor_matches_by_website(self):
        info = {"competitors": ["HubSpot Service Hub", "Zendesk"],
                "competitor_sites": [{"name": "HubSpot Service Hub", "website": "https://www.hubspot.com"},
                                     {"name": "Zendesk", "website": "https://www.zendesk.com"}]}
        self.assertEqual(pipeline.competitor_match_names(info), ["HubSpot Service Hub", "Zendesk", "Hubspot"])
        rows = pd.DataFrame([{"customer_name": "Q", "competitor": "Zendesk", "previous_tool": "HubSpot"},
                             {"customer_name": "R", "competitor": "HubSpot Service Hub", "previous_tool": "HubSpot CRM"}])
        df = pipeline.switch_stories(rows, ["Freshdesk"], pipeline.competitor_match_names(info))
        self.assertEqual(list(df["customer"]), ["Q"], "R stayed with HubSpot: not a switch")

    def test_default_names_include_website_brand(self):
        self.assertEqual(pipeline.default_own_names("Freshdesk", "https://www.freshworks.com/freshdesk"),
                         ["Freshdesk", "Freshworks"])
        self.assertEqual(pipeline.default_own_names("Zendesk", "zendesk.com"), ["Zendesk"])


class KeyTests(unittest.TestCase):
    def test_session_key_only_inside_block(self):
        with mock.patch.object(gemini_client.genai, "Client", side_effect=lambda api_key: ("client", api_key)), \
             mock.patch.object(gemini_client, "_clients", {}), \
             mock.patch.object(config, "GEMINI_API_KEY", ""):
            self.assertFalse(gemini_client.has_key())
            with gemini_client.use_key("pasted-key"):
                self.assertTrue(gemini_client.has_key())
                self.assertEqual(gemini_client.get_client(), ("client", "pasted-key"))
            self.assertFalse(gemini_client.has_key(), "the key is gone after the block")
            with self.assertRaises(config.ConfigError):
                gemini_client.get_client()


class PipelineTests(unittest.TestCase):
    """run_analysis wiring with fake steps: a blocked site is reported politely, not raised."""

    def test_blocked_competitor_reported_and_others_run(self):
        tmp = Path(tempfile.mkdtemp())
        events = []
        discs = {"Zendesk": {"status": "ok", "case_study_count": 359},
                 "ServiceNow": {"status": "blocked", "case_study_count": 0}}
        rec = {"url": "https://z.com/c/a", "status": "ok"}
        try:
            with mock.patch.object(pipeline.report, "REPORTS_DIR", tmp), \
                 mock.patch.object(pipeline.du, "discover", lambda name, site: discs[name]), \
                 mock.patch.object(pipeline.scraper, "scrape_competitor",
                                   lambda *a, **k: ([rec], {"note": "", "screened": 1})), \
                 mock.patch.object(pipeline.extractor, "run",
                                   lambda slugs, **k: {"rows": [{"competitor": "Zendesk"}], "stopped": None}), \
                 mock.patch.object(pipeline.report, "run", lambda *a, **k: events.append(("report", a, k))):
                out = pipeline.run_analysis("Freshdesk", [{"name": "Zendesk", "website": "zendesk.com"},
                                                          {"name": "ServiceNow", "website": "servicenow.com"}],
                                            mode="newest", on_event=lambda kind, **d: events.append((kind, d)))
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        self.assertEqual(out.name, "freshdesk-newest")
        comp = {e[1]["slug"]: e[1] for e in events if e[0] == "competitor"}
        self.assertEqual(comp["servicenow"]["status"], "blocked")
        self.assertIn("does not allow automated visitors", comp["servicenow"]["detail"])
        self.assertEqual(comp["zendesk"]["status"], "done")
        report_call = next(e for e in events if e[0] == "report")
        self.assertEqual(report_call[1][1], ["Zendesk", "ServiceNow"], "blocked sites are still listed in the report")


if __name__ == "__main__":
    unittest.main(verbosity=2)
