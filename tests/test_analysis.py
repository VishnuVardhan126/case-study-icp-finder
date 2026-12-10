"""Tests for Phase 5 counting and the report's number check (no internet, fake Gemini).
The fixture is small enough to count by hand: every expected number below was
counted by hand from ROWS."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import analysis as an  # noqa: E402
import report  # noqa: E402

COLUMNS = ["competitor", "customer_name", "industry_raw", "industry_category", "industry_basis",
           "company_size_bucket", "size_label", "region", "buyer_job_title", "buyer_department",
           "problem_before", "trigger", "previous_tool", "products_used", "key_metrics",
           "industry_evidence", "size_evidence", "metrics_evidence", "evidence_check", "notes",
           "low_quality", "source_count", "case_study_urls"]


def row(comp, name, industry, size="unknown", label="unknown", region="North America", dept="Support",
        title="Head of Support", prev="unknown", metrics="", basis="page label", problem="Slow replies"):
    r = dict.fromkeys(COLUMNS, "unknown")
    r.update(competitor=comp, customer_name=name, industry_category=industry, industry_basis=basis,
             company_size_bucket=size, size_label=label, region=region, buyer_department=dept,
             buyer_job_title=title, previous_tool=prev, key_metrics=metrics, problem_before=problem,
             trigger="Fast growth", case_study_urls=f"https://{comp.lower()}.com/c/{name.lower()}")
    return r


ROWS = [
    row("Zendesk", "Acme", "Software & SaaS", size="201-1000", prev="Help Scout and Zendesk",
        metrics="40% - fewer tickets; 90% - CSAT"),
    row("Zendesk", "Bolt", "Software & SaaS", label="Enterprise", prev="shared Outlook inboxes and spreadsheets",
        metrics="~$100K - saved annually on agency work"),
    row("Zendesk", "Canva", "Software & SaaS", basis="inferred", region="unknown"),
    row("Hubspot", "Delta", "Software & SaaS", size="1-50", dept="Marketing", title="CMO",
        metrics="15% - pipeline increase; 2 hours - saved per week"),
    row("Hubspot", "Echo", "Financial Services & Fintech", label="Mid-Market", dept="Marketing",
        title="VP of Marketing", region="Europe", prev="Marketo"),
    row("Hubspot", "Fox", "Retail & E-commerce", dept="Sales", title="Sales Manager", region="Europe"),
]


def df(rows=ROWS, **kw):
    tmp = Path(tempfile.mkdtemp())
    path = tmp / "cs.csv"
    pd.DataFrame(rows, columns=COLUMNS).to_csv(path, index=False)
    out = an.load(path=path, **kw)
    shutil.rmtree(tmp, ignore_errors=True)
    return out


class RuleTests(unittest.TestCase):
    def test_size_group_band_then_label_then_unknown(self):
        d = df()
        self.assertEqual(list(d["size_group"]), ["201-1000", "Enterprise", "unknown", "1-50", "Mid-Market", "unknown"])
        self.assertEqual(list(d["size_source"]), ["employee band", "size label", "unknown",
                                                  "employee band", "size label", "unknown"])

    def test_seniority(self):
        s = an.seniority
        self.assertEqual(s("Vice President of Customer Experience"), "VP")   # not "President"
        self.assertEqual(s("CEO and Co-Founder"), "C-level / Founder")
        self.assertEqual(s("Head of Digital and CX"), "Head of")
        self.assertEqual(s("Director of Demand Generation"), "Director")
        self.assertEqual(s("Support Desk Manager"), "Manager / Lead")
        self.assertEqual(s("Systems Engineer"), "Individual contributor")
        self.assertEqual(s("unknown"), "unknown")

    def test_tool_groups(self):
        self.assertEqual(an.tool_groups("Help Scout and Zendesk"), ["Help Scout", "Zendesk"])
        self.assertEqual(an.tool_groups("shared Outlook inboxes and spreadsheets"),
                         ["Email / shared inbox", "Spreadsheets / docs"])
        self.assertEqual(an.tool_groups("Salesforce CRM, Pardot"), ["Salesforce", "Pardot"])
        self.assertEqual(an.tool_groups("phone, Skype, and social media messengers"), ["Phone / chat channels"])
        self.assertEqual(an.tool_groups("unknown"), [])

    def test_metric_types(self):
        t = an.metric_type
        self.assertEqual(t("~$100K - saved annually on outsourced agency work"), "Cost saved")
        self.assertEqual(t("15% - pipeline increase from buyer intent"), "Revenue / conversion")
        self.assertEqual(t("96% - reduction in first response time"), "Time saved / speed")
        self.assertEqual(t("90% - CSAT"), "CSAT / NPS")
        self.assertEqual(t("82% - rate of automated resolution"), "Efficiency / automation")
        self.assertEqual(t("9k - dental practices using the platform"), "Other")
        self.assertEqual(an.lead_percent("~30% - more tickets"), 30.0)
        self.assertIsNone(an.lead_percent("2 hours - saved"))


class CountTests(unittest.TestCase):
    def test_count_table_counts_pct_label_unknown(self):
        t = an.count_table(df(), "industry_category")
        first = t["rows"][0]
        self.assertEqual((first["value"], first["count"], first["label"]), ("Software & SaaS", 4, "4 of 6 (67%)"))
        self.assertTrue(first["weak"], "4 rows < 5 = weak signal")
        self.assertEqual(t["rows"][-1]["value"], "unknown", "unknown is always its own row")
        self.assertEqual(t["rows"][-1]["label"], "0 of 6 (0%)")
        self.assertEqual(sum(r["count"] for r in t["rows"]), 6, "every row counted exactly once")

    def test_region_unknown_is_visible(self):
        t = an.count_table(df(), "region")
        self.assertEqual(t["unknown"], 1)
        self.assertEqual([(r["value"], r["count"]) for r in t["rows"]],
                         [("North America", 3), ("Europe", 2), ("unknown", 1)])

    def test_multi_value_counts_rows_not_mentions(self):
        t = an.count_table(df(), "prev_tools", multi=True)
        counts = {r["value"]: r["count"] for r in t["rows"]}
        self.assertEqual(counts["Zendesk"], 1)
        self.assertEqual(counts["Email / shared inbox"], 1)
        self.assertEqual(counts["unknown"], 3, "rows with no previous tool")
        self.assertEqual(t["n"], 6, "the base stays the number of case studies")

    def test_metric_types_per_row(self):
        t = an.count_table(df(), "metric_types", multi=True)
        counts = {r["value"]: r["count"] for r in t["rows"]}
        self.assertEqual(counts, {"Efficiency / automation": 1, "CSAT / NPS": 1, "Cost saved": 1,
                                  "Revenue / conversion": 1, "Time saved / speed": 1, "unknown": 3})

    def test_examples_spread_over_competitors_with_links(self):
        ex = an.count_table(df(), "industry_category")["rows"][0]["examples"]
        self.assertEqual(len(ex), 3)
        self.assertEqual({e["competitor"] for e in ex}, {"Zendesk", "Hubspot"})
        self.assertNotIn("Canva", [e["customer"] for e in ex], "inferred rows are the last choice")
        self.assertTrue(all(e["url"].startswith("https://") for e in ex))

    def test_exclude_inferred(self):
        self.assertEqual(len(df(exclude_inferred=True)), 5)
        self.assertNotIn("Canva", list(df(exclude_inferred=True)["customer_name"]))

    def test_analyze_size_rule_gaps_competitors(self):
        f = an.analyze(df())
        self.assertEqual(f["size_known"]["label"], "4 of 6 (67%)")
        self.assertTrue(f["size_known"]["enough_for_strong_advice"], "67% >= 60%")
        f2 = an.analyze(df(ROWS[:3] + [row("Hubspot", "Gus", "Education")] * 3))
        self.assertFalse(f2["size_known"]["enough_for_strong_advice"], "2 of 6 known")
        self.assertIn("Education", [g["value"] for g in f["gaps"]["industries"]])
        self.assertEqual(f["competitors"]["Zendesk"]["industry"]["label"], "3 of 3 (100%)")
        self.assertEqual(f["competitors"]["Hubspot"]["department"]["label"], "2 of 3 (67%)")
        self.assertEqual(f["unknown_rates"]["region"]["label"], "1 of 6 (17%)")
        self.assertEqual(f["industry_by_competitor"]["col_n"], {"Hubspot": 3, "Zendesk": 3})


class ThemeTests(unittest.TestCase):
    def test_bad_assignments_are_reported_not_hidden(self):
        d = df()
        keys = [(r["competitor"], r["customer_name"]) for r in d.sort_values(["competitor", "customer_name"]).to_dict("records")]
        data = {"problem_themes": [{"name": "Slow support", "description": "x"}],
                "trigger_themes": [{"name": "Growth", "description": "y"}],
                "assignments": [{"id": i, "problem_theme": "Slow support", "trigger_theme": "Growth"} for i in range(4)]
                + [{"id": 4, "problem_theme": "Made-up theme", "trigger_theme": "Growth"}]}
        mapping, info = an.apply_themes(data, keys, d)
        self.assertEqual(len(info["problems"]), 2)          # id 4 bad name, id 5 missing
        self.assertIn("Other (unmatched)", [p for p, _ in mapping.values()])
        self.assertIn("unassigned", [p for p, _ in mapping.values()])


class NumberCheckTests(unittest.TestCase):
    def setUp(self):
        self.facts = an.analyze(df())

    def test_correct_numbers_pass(self):
        text, fixed, flagged = report.check_numbers(
            "Software wins 4 of 6 (67%); Acme saved ~$100K. 3 of 3 Zendesk rows are software.", self.facts)
        self.assertEqual((fixed, flagged), ([], []))

    def test_wrong_percent_is_fixed(self):
        text, fixed, flagged = report.check_numbers("Software wins 4 of 6 (70%).", self.facts)
        self.assertEqual(text, "Software wins 4 of 6 (67%).")
        self.assertEqual(len(fixed), 1)

    def test_made_up_count_and_number_are_flagged(self):
        text, fixed, flagged = report.check_numbers("Software wins 5 of 6 (83%), and 42% of buyers.", self.facts)
        self.assertEqual(len(flagged), 2)
        self.assertIn("5 of 6 (83%) ⚠️[unverified]", text)
        self.assertIn("42% ⚠️[unverified]", text)


class NameCheckTests(unittest.TestCase):
    def setUp(self):
        self.d = df()
        self.groups = report.group_members(self.d)
        self.names = list(self.d["customer_name"])

    def test_right_group_passes(self):
        _, fl = report.check_names("Enterprise accounts such as Bolt win. Mid-Market accounts (Echo) too.",
                                   self.groups, self.names)
        self.assertEqual(fl, [])

    def test_wrong_group_is_flagged(self):
        # Real case: Gemini wrote "their 5000+ size segment (Envoy)" but Envoy is 51-200.
        text, fl = report.check_names("Europe is strong. Their Enterprise segment (Echo) is small.",
                                      self.groups, self.names)
        self.assertEqual(fl, ['"Echo" is not in "Enterprise"'])
        self.assertIn("(Echo ⚠️[not in that group])", text)

    def test_same_words_with_and_instead_of_slash(self):
        # Real case: Gemini wrote "Efficiency and automation" for the result type "Efficiency / automation",
        # and a trigger theme was also called "Efficiency and Automation".
        groups = {"Efficiency / automation": {"Acme"}, "Efficiency and Automation": {"Delta"}}
        _, fl = report.check_names("Efficiency and automation results, as at Acme and Delta.", groups, ["Acme", "Delta"])
        self.assertEqual(fl, [])
        _, fl = report.check_names("Efficiency and automation results, as at Bolt.", groups, ["Bolt"])
        self.assertEqual(fl, ['"Bolt" is not in "Efficiency / automation"'])

    def test_nearest_group_in_same_sentence_only(self):
        _, fl = report.check_names("Enterprise is rare. Acme is a good story.", self.groups, self.names)
        self.assertEqual(fl, [], "no group before Acme in its own sentence: nothing to judge")


class BestValueTests(unittest.TestCase):
    def test_ties_are_named_or_called_unclear(self):
        t = {"rows": [{"value": v, "count": c, "label": f"{c} of 9", "weak": c < 5}
                      for v, c in (("A", 1), ("B", 1), ("C", 1), ("unknown", 6))]}
        self.assertEqual(an.best_value(t)["value"], "no clear top (3 values tied)")
        t["rows"] = t["rows"][:2] + t["rows"][3:]
        self.assertEqual(an.best_value(t)["value"], "A / B")
        self.assertEqual(an.best_value(t)["label"], "1 of 9 each")
        self.assertIsNone(an.best_value({"rows": [{"value": "unknown", "count": 9, "label": "", "weak": False}]}))

    def test_time_rule_needs_whole_words(self):
        self.assertEqual(an.metric_type("99% - uptime"), "Other")
        self.assertEqual(an.metric_type("453% - Messaging volume growth"), "Other")
        self.assertEqual(an.metric_type("2 Days - Zendesk deployment"), "Time saved / speed")


class ReportRunTests(unittest.TestCase):
    """Whole report with fake Gemini calls, HTML charts only, in a temp folder."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        pd.DataFrame(ROWS, columns=COLUMNS).to_csv(self.tmp / "case_studies.csv", index=False)
        self.patches = [mock.patch.object(an.config, "DATA_DIR", self.tmp),
                        mock.patch.object(an, "THEMES_CACHE", self.tmp / "themes"),
                        mock.patch.object(report, "REPORT_CACHE", self.tmp / "report"),
                        mock.patch.object(report, "REPORTS_DIR", self.tmp / "reports"),
                        mock.patch("discover_urls.OUT_DIR", self.tmp / "urls")]   # no real data/urls names
        for p in self.patches:
            p.start()
        (self.tmp / "themes").mkdir()
        (self.tmp / "report").mkdir()
        self.calls = 0

    def tearDown(self):
        for p in self.patches:
            p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def fake_themes(self, prompt, schema, temperature):
        self.calls += 1
        n = prompt.count("problem:")
        return schema(problem_themes=[{"name": "Slow support", "description": "Replies took too long"}],
                      trigger_themes=[{"name": "Growth", "description": "More customers"}],
                      assignments=[{"id": i, "problem_theme": "Slow support", "trigger_theme": "Growth"}
                                   for i in range(n)])

    def fake_text(self, prompt, schema, temperature):
        self.calls += 1
        self.assertNotIn("https://", prompt, "Gemini never sees links: code adds them")
        return schema(summary=["Software wins 4 of 6 (70%)."] * 5, industries="Software leads with 4 of 6 (67%).",
                      sizes="Too thin.", regions="North America: 3 of 6 (50%).", personas="Support.",
                      pains="Slow support.", proof="CSAT.", competitors="Zendesk: 3 of 3 (100%).",
                      gaps="Education has 9 wins.")

    def test_report_written_checked_and_cached(self):
        out = report.run("Freshdesk", ["zendesk", "hubspot"], png=False, ask=self.fake_text,
                         themes_ask=self.fake_themes)
        md = (out["dir"] / "report.md").read_text(encoding="utf-8")
        self.assertIn("4 of 6 (67%)", md)
        self.assertIn("- Software wins 4 of 6 (67%).", md, "wrong percent fixed in the text")
        self.assertIn("Corrected: 5 wrong percents next to a right count.", md,
                      "the fixes are one summary line in the confidence section, not one line each")
        self.assertIn("9 ⚠️[unverified] wins", md, "invented number flagged")
        self.assertIn("[Acme](https://zendesk.com/c/acme) (Zendesk)", md)
        self.assertIn("Too thin for strong size advice", md) if not out["facts"]["size_known"]["enough_for_strong_advice"] else None
        self.assertTrue((out["dir"] / "charts" / "industries.html").exists())
        self.assertEqual(self.calls, 2)
        report.run("Freshdesk", ["zendesk", "hubspot"], png=False, ask=self.fake_text, themes_ask=self.fake_themes)
        self.assertEqual(self.calls, 2, "second run: themes and text from cache")

    def test_competitor_names_spelled_as_entered(self):
        # Rows were saved as "Hubspot"; the user typed "HubSpot": header, notes and "Won by" use "HubSpot".
        out = report.run("Freshdesk", ["Zendesk", "HubSpot"], png=False, ask=self.fake_text,
                         themes_ask=self.fake_themes)
        self.assertEqual(set(out["facts"]["per_competitor"]), {"Zendesk", "HubSpot"})
        rows = (out["dir"] / "rows.csv").read_text(encoding="utf-8-sig")
        self.assertNotIn("Hubspot", rows)
        info = json.loads((out["dir"] / "run.json").read_text(encoding="utf-8"))
        self.assertEqual({s["competitor"] for s in info["sampling"]}, {"Zendesk", "HubSpot"})

    def test_name_typo_fixed_once_before_saving(self):
        def typo_text(prompt, schema, temperature):
            self.calls += 1
            return schema(summary=["Canvaa is one example.", "Software: 4 of 6 (67%)."] + ["x"] * 3,
                          industries="Such as Canvaa.", sizes="", regions="", personas="", pains="", proof="",
                          competitors="", gaps="")
        out = report.run("Freshdesk", ["zendesk", "hubspot"], png=False, ask=typo_text, themes_ask=self.fake_themes)
        cached = json.loads(next((self.tmp / "report").glob("*.json")).read_text(encoding="utf-8"))
        self.assertEqual(cached["industries"], "Such as Canva.", "the SAVED text is already corrected")
        self.assertEqual(len(cached[report.NAME_FIXES_KEY]), 2)
        md = (out["dir"] / "report.md").read_text(encoding="utf-8")
        self.assertIn('Corrected: 1 misspelt customer name ("Canvaa" → "Canva", 2 places).', md)
        self.assertNotIn("Canvaa", md.split("## 9.")[0])
        # from the cache: same summary line, no second call
        out2 = report.run("Freshdesk", ["zendesk", "hubspot"], png=False, ask=typo_text, themes_ask=self.fake_themes)
        self.assertEqual(self.calls, 2)
        self.assertEqual(len(out2["fixed"]), 2)


class ChartTests(unittest.TestCase):
    TABLE = {"n": 10, "unknown": 0, "rows": [
        {"value": "A", "count": 6, "pct": 60, "label": "6 of 10 (60%)", "weak": False, "examples": []},
        {"value": "B", "count": 4, "pct": 40, "label": "4 of 10 (40%)", "weak": True, "examples": []},
        {"value": "unknown", "count": 0, "pct": 0, "label": "0 of 10 (0%)", "weak": True, "examples": []}]}

    def test_zero_bars_hidden(self):
        import charts
        fig = charts.bar_chart(self.TABLE, "T")
        self.assertEqual(list(fig.data[0].y), ["B", "A"], '"unknown 0" draws no bar')
        self.assertIn("unknown = 0", fig.layout.title.text, "but the subtitle still says it")

    def test_app_version_has_no_white_box(self):
        import charts
        fig = charts.bar_chart(self.TABLE, "T")
        dark = charts.for_app(fig, dark=True)
        self.assertEqual(dark.layout.paper_bgcolor, charts.CLEAR)
        self.assertEqual(dark.layout.plot_bgcolor, charts.CLEAR)
        self.assertEqual(dark.data[0].textfont.color, charts.DARK_INK)
        self.assertEqual(fig.layout.paper_bgcolor, "#ffffff", "the saved (PDF/PNG) chart stays light")


class FactsOnlyTests(unittest.TestCase):
    def test_advice_in_findings_is_flagged(self):
        flags = report.check_facts_only([
            "Competitors win most often in Software & SaaS, meaning you should target similar companies.",
            "Support buyers appear in 38 of 88 (43%) case studies.",
            "Consider mid-market companies."])
        self.assertEqual(len(flags), 2)
        self.assertIn("finding 1", flags[0])
        self.assertIn("finding 3", flags[1])

    def test_summary_line(self):
        fixed = ['summary: customer name "3Commars" corrected to "3Commas"'] * 9 + [
            'gaps: "4 of 6 (70%)": percent corrected 70% -> 67%']
        self.assertEqual(report.summarize_fixes(fixed),
                         '1 misspelt customer name ("3Commars" → "3Commas", 9 places); '
                         "1 wrong percent next to a right count")


if __name__ == "__main__":
    unittest.main(verbosity=2)
