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

# Fake report text: each advice field names a finding its own facts field shows (r8 rule).
FACT_TEXT = {"industries": "Software & SaaS leads with 4 of 6 (67%).", "sizes": "Too thin.",
             "regions": "North America: 3 of 6 (50%).", "personas": "Support.", "pains": "Slow support.",
             "proof": "CSAT / NPS.", "competitors": "Zendesk: 3 of 3 (100%).", "gaps": "Education has 9 wins."}
ADVICE = {"industries_advice": "Show Software & SaaS stories.",
          "sizes_advice": "The size data is too thin for a strong size recommendation.",
          "regions_advice": "Start with North America.", "personas_advice": "Talk to Support.",
          "pains_advice": "Lead with Slow support stories.", "proof_advice": "Show CSAT / NPS results.",
          "competitors_advice": "Study the Zendesk stories.", "gaps_advice": "Check Education again."}


def fake_theme_answer(prompt, schema, names=("Slow support", "Growth")):
    """Fake Gemini for both theme steps: the lists, then the enum-locked assignment."""
    import re as _re
    if "assignments" in schema.model_fields:
        ids = [int(m) for m in _re.findall(r"^(\d+)\. problem:", prompt, _re.M)]
        return schema(assignments=[{"id": i, "problem_theme": names[0], "trigger_theme": names[1]} for i in ids])
    return schema(problem_themes=[{"name": names[0], "description": "Replies took too long"}],
                  trigger_themes=[{"name": names[1], "description": "More customers"}])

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
        self.assertIn("Education", f["gaps"]["not_seen_industries"], "0 wins = not seen, not an opportunity")
        self.assertNotIn("Education", [g["value"] for g in f["gaps"]["industries"]])
        self.assertTrue(all(g["count"] > 0 for g in f["gaps"]["industries"] + f["gaps"]["regions"]))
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


class ThemeEnumTests(unittest.TestCase):
    """Theme names are locked by an enum in the answer format; missing ids are asked again."""
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.p = mock.patch.object(an, "THEMES_CACHE", self.tmp)
        self.p.start()

    def tearDown(self):
        self.p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_schema_only_allows_listed_names(self):
        from pydantic import ValidationError
        S = an.assignment_schema(["Slow support"], ["Growth"])
        S(assignments=[{"id": 0, "problem_theme": "Slow support", "trigger_theme": "Growth"}])
        for bad in ("Made-up theme", "unknown"):     # "unknown" is set by code, never chosen by Gemini
            with self.assertRaises(ValidationError):
                S(assignments=[{"id": 0, "problem_theme": bad, "trigger_theme": "Growth"}])

    def test_competitor_share_is_a_real_pair(self):
        facts = an.analyze(df())
        n_zd = facts["per_competitor"]["Zendesk"]
        _, fixed, flagged = report.check_numbers(f"Zendesk: {n_zd} of {facts['n']} case studies.", facts)
        self.assertEqual(flagged, [])

    def test_missing_ids_are_retried_and_none_unmatched(self):
        asked = []

        def flaky(prompt, schema, temperature):
            if "assignments" not in schema.model_fields:
                return fake_theme_answer(prompt, schema)
            import re as _re
            ids = [int(m) for m in _re.findall(r"^(\d+)\. problem:", prompt, _re.M)]
            asked.append(ids)
            keep = ids[: max(1, len(ids) // 2)] if len(asked) == 1 else ids   # 1st answer drops half
            return schema(assignments=[{"id": i, "problem_theme": "Slow support", "trigger_theme": "Growth"}
                                       for i in keep])
        d = df()
        out, info = an.add_themes(d, flaky)
        self.assertEqual(len(asked), 2, "one retry, only for the missing ids")
        self.assertEqual(asked[1], [i for i in asked[0] if i not in asked[0][: len(asked[0]) // 2]])
        self.assertEqual(info["problems"], [])
        self.assertNotIn("Other (unmatched)", set(out["problem_theme"]) | set(out["trigger_theme"]))
        self.assertEqual(len(list(self.tmp.glob("*.json"))), 1, "complete answer cached")

    def test_incomplete_answer_is_not_cached(self):
        def lazy(prompt, schema, temperature):
            if "assignments" not in schema.model_fields:
                return fake_theme_answer(prompt, schema)
            return schema(assignments=[])
        out, info = an.add_themes(df(), lazy)
        self.assertTrue(any("not assigned" in p for p in info["problems"]), "reported, not hidden")
        self.assertEqual(list(self.tmp.glob("*.json")), [], "a re-run asks again")


class SectionSplitTests(unittest.TestCase):
    """r5: each section = facts + a separate 'What this means for you' part."""
    def test_advice_in_a_facts_field_is_flagged(self):
        facts = an.analyze(df())
        text = {"summary": ["Software: 4 of 6 (67%)."], "industries": "You should target Software & SaaS.",
                "industries_advice": "Target Software & SaaS."}
        _, _, flagged = report.check_all(text, facts)
        self.assertTrue(any(f.startswith("industries:") for f in flagged))
        self.assertFalse(any(f.startswith("industries_advice:") for f in flagged), "advice belongs there")
        ok = {"summary": [], "sizes": "The size data is too thin for a strong size recommendation.",
              "sizes_advice": "The size data is too thin for a strong size recommendation."}
        self.assertEqual(report.check_all(ok, facts)[2], [], "the required size sentence is not advice")
        self.assertEqual(report.check_facts_only(["HubSpot wins Enterprise, with a focus on IT."]), [])
        self.assertEqual(len(report.check_facts_only(["Focus on IT teams."])), 1)

    def test_lowercase_word_is_not_a_one_word_group(self):
        groups = {"Support": {"Acme"}, "Fragmented systems": {"Beta"}}
        _, flagged = report.check_names("Help teams with omnichannel support like Beta.", groups, ["Acme", "Beta"])
        self.assertEqual(flagged, [])
        _, flagged = report.check_names("Support teams such as Beta.", groups, ["Acme", "Beta"])
        self.assertEqual(len(flagged), 1, "capitalised group name still checked")


class AdviceCheckTests(unittest.TestCase):
    """r8 (decided 2026-12-10): advice must come from the data. The bad sentences are
    real r7 demo text (Freshdesk): pricing, speed, "IT dominance" at 24%, "metric type sought"."""
    ABOUT = "customer service and help desk software: ticketing, omnichannel support, self-service, AI agents"

    def setUp(self):
        self.facts = an.analyze(df())   # Software & SaaS 4 of 6; Support 3 of 6 (50%); Hubspot: Marketing 2 of 3

    def problems(self, text):
        return report.problems_list(report.advice_problems(text, self.facts, "Freshdesk", self.ABOUT))

    def test_advice_must_name_a_finding_of_its_section(self):
        ok = {"industries": "Software & SaaS leads with 4 of 6 (67%).",
              "industries_advice": "Lead with Software & SaaS stories."}
        self.assertEqual(self.problems(ok), [])
        bad = {"industries": "Software & SaaS leads.",
               "industries_advice": "Tailor your messaging to the complex workflows typical in these sectors."}
        self.assertTrue(any("does not point to a finding" in p for p in self.problems(bad)))
        other = {"industries": "Software & SaaS leads.", "regions": "Europe: 2 of 6.",
                 "industries_advice": "Run campaigns in Europe."}   # a finding, but from another section
        self.assertTrue(any("does not point to a finding" in p for p in self.problems(other)))

    def test_no_product_claims_beyond_what_you_sell(self):
        for s in ("Emphasize superior pricing models against Zendesk.",
                  "Show faster implementation times than Zendesk.",
                  "Highlight how your platform reduces Zendesk customers' workload.",
                  "Highlight your unified omnichannel support capabilities to Zendesk switchers."):
            text = {"competitors": "Zendesk: 3 of 6.", "competitors_advice": s}
            self.assertTrue(any("claim" in p for p in self.problems(text)), s)
        typed = {"competitors": "Zendesk: 3 of 6.",
                 "competitors_advice": "Show your omnichannel support and AI agents to Zendesk switchers."}
        self.assertEqual(self.problems(typed), [], "features the user typed are fine")
        pitch = {"industries": "Software & SaaS leads.",
                 "industries_advice": "Test your pitch for Software & SaaS with ticketing demos."}
        self.assertEqual(self.problems(pitch), [], '"Software" in "Software & SaaS" is a group, not a product word')
        copied = {"industries": "Software & SaaS leads.",
                  "industries_advice": f"Lead with Software & SaaS using {self.ABOUT}."}
        self.assertTrue(any("word for word" in p for p in self.problems(copied)))
        part = {"industries": "Software & SaaS leads.", "industries_advice":
                "Lead with Software & SaaS using customer service and help desk software: ticketing."}
        self.assertTrue(any("word for word" in p for p in self.problems(part)), "a 5-word piece counts too")
        feat = {"regions": "Europe: 2 of 6.", "regions_advice": "Show regional compliance capabilities in Europe."}
        self.assertTrue(any("compliance" in p for p in self.problems(feat)), "invented feature, no 'your' needed")
        named = report.advice_problems({"industries": "Software & SaaS leads, such as Acme.",
                                        "industries_advice": "Lead with Software & SaaS stories like Acme."},
                                       self.facts, "Freshdesk", self.ABOUT, ["Acme"])
        self.assertTrue(any("Acme" in p for p in report.problems_list(named)), "no customers in advice")

    def test_strong_words_need_more_than_half(self):
        weak = {"competitors": "Hubspot: 3 of 6.", "competitors_advice": "Counter Hubspot's Sales dominance."}
        self.assertTrue(any("dominance" in p for p in self.problems(weak)))   # Sales 1 of 3 at Hubspot
        strong = {"competitors": "Hubspot: 3 of 6.", "competitors_advice": "Counter Hubspot's Marketing dominance."}
        self.assertEqual(self.problems(strong), [], "Marketing is 2 of 3 (67%) at Hubspot")
        self.assertTrue(self.problems({"summary": ["Support is dominant at 3 of 6 (50%)."]}), "50% is not above half")
        self.assertEqual(self.problems({"summary": ["Software & SaaS is dominant at 4 of 6 (67%)."]}), [])

    def test_metrics_are_shown_not_sought(self):
        bad = {"summary": ["Efficiency & automation is the most common metric type sought at 4 of 6 (67%)."]}
        self.assertTrue(any("sought" in p for p in self.problems(bad)))
        self.assertEqual(self.problems({"summary": ["CSAT / NPS is the result type shown most, 3 of 6 (50%)."]}), [])

    def test_not_seen_only_for_zero_wins(self):
        zero = self.facts["gaps"]["not_seen_industries"][0]          # an industry with 0 rows
        ok = {"gaps": f"Retail & E-commerce has 1 of 6, and {zero} is not seen in this sample."}
        self.assertEqual(self.problems(ok), [])
        bad = {"gaps": "Treat Retail & E-commerce as a gap not seen in this sample."}   # it has 1 row
        self.assertTrue(any("not seen" in p for p in self.problems(bad)))

    def test_no_false_alarms_from_a_small_live_run(self):
        # Real r8 text from a 3-case-study test run (2026-12-10) that was wrongly flagged.
        self.assertEqual(self.problems({"regions": "North America: 3 of 6.", "regions_advice":
                                        "Test your messaging in North America to see which region responds best."}), [])
        zero = self.facts["gaps"]["not_seen_industries"][0]
        self.assertEqual(self.problems({"gaps": f"Retail & E-commerce has 1 of 6; {zero} is not seen.",
                                        "gaps_advice": "Explore openings in Retail & E-commerce while treating "
                                                       "unrepresented markets as not seen in this sample."}), [])

    def test_flagged_sentence_is_marked_and_retried_once(self):
        calls = []

        def ask(prompt, schema, temperature):
            calls.append(prompt)
            adv = "Emphasize superior pricing." if len(calls) == 1 else "Study the Zendesk stories."
            return schema(summary=["x"] * 5, **{**FACT_TEXT, "competitors_advice": adv},
                          **{k: v for k, v in ADVICE.items() if k != "competitors_advice"})
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(report, "REPORT_CACHE", Path(tmp)):
            text, _, _ = report.write_text("Freshdesk", self.ABOUT, self.facts, ask)
        self.assertEqual(len(calls), 2)
        self.assertIn("superior", calls[1], "the retry lists what was wrong")
        self.assertEqual(text["competitors_advice"], "Study the Zendesk stories.")
        marked, _, flagged = report.check_all({"competitors": "Zendesk: 3 of 6.",
                                               "competitors_advice": "Emphasize superior pricing."},
                                              self.facts, company="Freshdesk", about=self.ABOUT)
        self.assertIn(report.ADVICE_FLAG.strip(), marked["competitors_advice"])
        self.assertTrue(any("competitors_advice" in f for f in flagged))
        two = {"competitors": "Zendesk: 3 of 6.",
               "competitors_advice": "Study the Zendesk stories. Emphasize superior pricing."}
        out, fixed, flagged = report.check_all(two, self.facts, company="Freshdesk", about=self.ABOUT)
        self.assertEqual(out["competitors_advice"], "Study the Zendesk stories.", "bad sentence removed")
        self.assertEqual(flagged, [], "removed, so not also flagged")
        self.assertIn("1 advice sentence not backed by the data removed", report.summarize_fixes(fixed))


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

    def test_customers_after_a_list_of_groups(self):
        groups = {"North America": {"Acme"}, "Europe": {"Beta"}, "APAC": {"Gamma"}, "Enterprise": {"Delta"}}
        cust = ["Acme", "Beta", "Gamma", "Delta"]
        _, flagged = report.check_names("North America, Europe, and APAC each appear once, such as Acme, Beta and Gamma.",
                                        groups, cust)
        self.assertEqual(flagged, [], "any group of the list counts")
        _, flagged = report.check_names("Enterprise wins in APAC, such as Delta.", groups, cust)
        self.assertEqual(len(flagged), 1, "not a list ('wins in'): only the closest group counts")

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
        return fake_theme_answer(prompt, schema)

    def fake_text(self, prompt, schema, temperature):
        self.calls += 1
        self.assertNotIn("https://", prompt, "Gemini never sees links: code adds them")
        return schema(summary=["Software wins 4 of 6 (70%)."] * 5, **FACT_TEXT, **ADVICE)

    def test_report_written_checked_and_cached(self):
        out = report.run("Freshdesk", ["zendesk", "hubspot"], png=False, ask=self.fake_text,
                         themes_ask=self.fake_themes)
        md = (out["dir"] / "report.md").read_text(encoding="utf-8")
        self.assertIn("4 of 6 (67%)", md)
        self.assertIn("- Software wins 4 of 6 (67%).", md, "wrong percent fixed in the text")
        self.assertIn("> **What this means for you:** Start with North America.", md,
                      "advice shown apart from the facts")
        self.assertNotIn("not from the data", md, "advice that names its section's finding passes")
        self.assertIn("Corrected: 5 wrong percents next to a right count.", md,
                      "the fixes are one summary line in the confidence section, not one line each")
        self.assertIn("9 ⚠️[unverified] wins", md, "invented number flagged")
        self.assertIn("[Acme](https://zendesk.com/c/acme) (Zendesk)", md)
        self.assertIn("Too thin for strong size advice", md) if not out["facts"]["size_known"]["enough_for_strong_advice"] else None
        self.assertTrue((out["dir"] / "charts" / "industries.html").exists())
        self.assertEqual(self.calls, 3, "themes: list + assignment; text: 1")
        report.run("Freshdesk", ["zendesk", "hubspot"], png=False, ask=self.fake_text, themes_ask=self.fake_themes)
        self.assertEqual(self.calls, 3, "second run: themes and text from cache")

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
                          **{**FACT_TEXT, "industries": "Software & SaaS, such as Canvaa."}, **ADVICE)
        out = report.run("Freshdesk", ["zendesk", "hubspot"], png=False, ask=typo_text, themes_ask=self.fake_themes)
        cached = json.loads(next((self.tmp / "report").glob("*.json")).read_text(encoding="utf-8"))
        self.assertEqual(cached["industries"], "Software & SaaS, such as Canva.", "the SAVED text is already corrected")
        self.assertEqual(len(cached[report.NAME_FIXES_KEY]), 2)
        md = (out["dir"] / "report.md").read_text(encoding="utf-8")
        self.assertIn('Corrected: 1 misspelt customer name ("Canvaa" → "Canva", 2 places).', md)
        self.assertNotIn("Canvaa", md.split("## 9.")[0])
        # from the cache: same summary line, no second call
        out2 = report.run("Freshdesk", ["zendesk", "hubspot"], png=False, ask=typo_text, themes_ask=self.fake_themes)
        self.assertEqual(self.calls, 3, "themes 2 + text 1, nothing on the second run")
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
