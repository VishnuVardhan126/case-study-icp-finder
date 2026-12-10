"""Tests for Phase 4 rules that need no internet: evidence checks, customer
merging, CSV output, caching and skipping. Gemini is replaced by a fake."""

import csv
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import extractor  # noqa: E402
from extractor import (CaseStudy, merge_rows, name_key, quote_on_page,  # noqa: E402
                       same_customer, to_row)

PAGE_TEXT = ("Sealy Posturepedic is a leading manufacturer of premium mattresses. "
             "The company has 700+ employees. ~25% increase in ticket handling by agents.")


def answer(**over) -> dict:
    base = dict(
        is_case_study=True, is_case_study_reason="One customer's story.",
        customer_name="Sealy", industry_raw="mattress manufacturer",
        industry_category="Manufacturing & Industrial", size_label="unknown", company_size_bucket="201-1000",
        region="APAC", buyer_job_title="Head of CX", buyer_department="Support",
        problem_before="Slow email support.", trigger="Growth", previous_tool="unknown",
        products_used=["Zendesk Suite"],
        key_metrics=[{"value": "~25%", "meaning": "increase in ticket handling"}],
        industry_evidence="leading manufacturer of premium mattresses",
        size_evidence="700+ employees",
        metrics_evidence="~25% increase in ticket handling by agents",
    )
    base.update(over)
    return base


def page(url="https://z.com/customer/sealy", words=500, status="ok", text=PAGE_TEXT):
    return {"competitor": "Zendesk", "url": url, "title": "t", "text": text,
            "word_count": words, "status": status}


class EvidenceTests(unittest.TestCase):
    def test_exact_quote_found(self):
        self.assertTrue(quote_on_page("700+ employees", PAGE_TEXT))

    def test_quote_with_different_quotes_and_spacing(self):
        self.assertTrue(quote_on_page("Leading  manufacturer of premium mattresses.", PAGE_TEXT))

    def test_made_up_quote_is_caught(self):
        self.assertFalse(quote_on_page("over 2,000 employees worldwide", PAGE_TEXT))

    def test_unknown_needs_no_quote(self):
        self.assertTrue(quote_on_page("unknown", PAGE_TEXT))

    def test_row_flags_bad_quote(self):
        row = to_row(page(), answer(size_evidence="5,000 employees"))
        self.assertIn("size_evidence", row["evidence_check"])

    def test_quote_from_page_title_counts(self):
        # Real case: Intercom/HubSpot headlines hold the main metric.
        p = {**page(), "title": "Otus drives 97% CSAT and resolves over 22% of customer queries automatically"}
        row = to_row(p, answer(metrics_evidence="Otus drives 97% CSAT and resolves over 22% of customer queries automatically"))
        self.assertEqual(row["evidence_check"], "ok")

    def test_size_band_from_quote(self):
        from extractor import size_bucket_from_quote as b
        self.assertEqual(b("Employees 700+"), "201-1000")
        self.assertEqual(b("Now standing at over 7,000 employees"), "5000+")
        self.assertEqual(b("a team of 45 people"), "1-50")
        self.assertEqual(b("12k employees worldwide"), "5000+")
        self.assertEqual(b("Founded in 1998 with 150 staff"), "51-200")
        self.assertEqual(b("Employees 1,000+"), "1001-5000")        # real case: Lucid
        self.assertEqual(b("more than 200 employees"), "201-1000")
        self.assertEqual(b("Employees 1,000"), "201-1000")
        self.assertEqual(b("With more than 500 employees"), "201-1000")  # real case: Finalsite
        self.assertEqual(b("Employees 2000+"), "1001-5000")         # real case: Mimecast (not a year)
        self.assertEqual(b("Employees 2,000"), "1001-5000")
        self.assertEqual(b("Founded in 2005, now 80 employees"), "51-200")
        self.assertIsNone(b("unknown"))
        self.assertIsNone(b("a fast-growing team"))

    def test_support_team_size_is_not_company_size(self):
        # Real cases: BGL "Support team members 29", Deputy "Support team members 60".
        row = to_row(page(), answer(company_size_bucket="51-200", size_evidence="Support team members 60"))
        self.assertEqual(row["company_size_bucket"], "unknown")
        self.assertIn("one team", row["notes"])
        row = to_row(page(), answer(company_size_bucket="1-50", size_evidence="a team of 40 people worldwide"))
        self.assertEqual(row["company_size_bucket"], "1-50", "a whole-company team is fine")

    def test_wrong_size_is_corrected(self):
        # Real case: Sealy page quoted "Employees 700+" but Gemini answered 5000+.
        row = to_row(page(), answer(company_size_bucket="5000+", size_evidence="700+ employees"))
        self.assertEqual(row["company_size_bucket"], "201-1000")
        self.assertIn("corrected", row["notes"])

    def test_size_without_evidence_becomes_unknown(self):
        row = to_row(page(), answer(company_size_bucket="5000+", size_evidence="unknown"))
        self.assertEqual(row["company_size_bucket"], "unknown")

    def test_self_story(self):
        from extractor import is_self_story
        self.assertTrue(is_self_story("HubSpot", "Hubspot"))
        self.assertFalse(is_self_story("Inter", "Intercom"))
        self.assertFalse(is_self_story("unknown", "Zendesk"))


TABOOLA_HEADER = ("Marketing & Advertising\nEnterprise\n~$100K\nsaved annually on outsourced agency work\n"
                  "15%\npipeline increase from buyer intent")
TABOOLA_TEXT = ("Taboola was paying the agency ±$100,000 a year. Buyer intent increased Taboola's "
                "pipeline by 15 percent within a few months.")
# Real Sealy page: the facts card sits next to the result stats.
SEALY_TEXT = ("Company founded\n1923\nEmployees\n700+\nSupport agents\n55\n3-4 Months\nROI\n90%\nCSAT\n"
              "~30%\nIncrease in ticket capacity. Sealy saw inquiries rise by more than 200 per cent.")


def taboola_page():
    return {**page("https://h.com/case-studies/taboola", text=TABOOLA_TEXT), "header": TABOOLA_HEADER,
            "competitor": "Hubspot"}


class MetricCheckTests(unittest.TestCase):
    def test_numbers_match_in_any_format(self):
        from extractor import numbers_in, numbers_missing
        nums = numbers_in(TABOOLA_HEADER + "\n" + TABOOLA_TEXT + " 1.2 million users, 1,400 chats, 30 per cent")
        for ok in ("~$100K", "$100,000", "15%", "$1.2M", "1.4k", "30%"):
            self.assertEqual(numbers_missing(ok, nums), [], ok)
        self.assertEqual(numbers_missing("55", nums), ["55"])
        self.assertEqual(numbers_missing("3-4 months", nums), ["3", "4"])
        self.assertEqual(numbers_missing("Days", nums), [], "no number, nothing to check")
        # Real case: Dental Intelligence page says "a maximum of three", Gemini wrote "3".
        self.assertEqual(numbers_missing("3", numbers_in("they could handle a maximum of three.")), [])

    def test_made_up_metric_number_is_removed(self):
        row = to_row(page(), answer(key_metrics=[{"value": "~25%", "meaning": "increase in ticket handling"},
                                                 {"value": "55%", "meaning": "fewer tickets"}]))
        self.assertEqual(row["key_metrics"], ["~25% - increase in ticket handling"])
        self.assertIn("55% fewer tickets' removed: 55 not on page", row["notes"])

    def test_company_facts_are_not_results(self):
        # Real case: Sealy "55 Support agents" IS on the page (facts card), but it is not a result.
        metrics = [{"value": "55", "meaning": "Support agents"}, {"value": "700+", "meaning": "Employees"},
                   {"value": "90%", "meaning": "CSAT"}, {"value": "~30%", "meaning": "Increase in ticket capacity"}]
        row = to_row(page(text=SEALY_TEXT), answer(key_metrics=metrics))
        self.assertEqual(row["key_metrics"], ["90% - CSAT", "~30% - Increase in ticket capacity"])
        self.assertIn("company fact", row["notes"])
        from extractor import is_fact_metric
        self.assertFalse(is_fact_metric("customer retention rate"))
        self.assertTrue(is_fact_metric("Zendesk customer since"))

    def test_header_stat_box_counts_as_on_page(self):
        # Real case: Taboola's "~$100K saved annually" is only in the header stat box.
        row = to_row(taboola_page(), answer(
            customer_name="Taboola", key_metrics=[{"value": "~$100K", "meaning": "saved annually on agency work"}],
            industry_evidence="Marketing & Advertising", size_evidence="unknown",
            metrics_evidence="~$100K saved annually on outsourced agency work"))
        self.assertEqual(row["key_metrics"], ["~$100K - saved annually on agency work"])
        self.assertEqual(row["evidence_check"], "ok", "header text counts for quotes too")


class LabelTests(unittest.TestCase):
    def test_size_label_kept_when_on_page(self):
        row = to_row(taboola_page(), answer(size_label="Enterprise", company_size_bucket="unknown",
                                            size_evidence="unknown"))
        self.assertEqual(row["size_label"], "Enterprise")
        self.assertEqual(row["company_size_bucket"], "unknown", "a tag is not an employee count")

    def test_size_label_not_on_page_is_dropped(self):
        row = to_row(page(), answer(size_label="Mid-Market"))
        self.assertEqual(row["size_label"], "unknown")
        self.assertIn("not on page", row["notes"])

    def test_size_label_must_name_a_size(self):
        # Real case: Otus got size_label "EdTech platform" (on the page, but not a size).
        p = {**page(), "header": "EdTech platform\nSmall Business"}
        self.assertEqual(to_row(p, answer(size_label="EdTech platform"))["size_label"], "unknown")
        self.assertEqual(to_row(p, answer(size_label="Small Business"))["size_label"], "Small Business")

    def test_industry_basis_one_rule_everywhere(self):
        from extractor import industry_basis as basis
        self.assertEqual(basis("Marketing & Advertising", "Media, Entertainment & Gaming", TABOOLA_HEADER), "page label")
        self.assertEqual(basis("mattress manufacturer", "Manufacturing & Industrial", ""), "stated")
        # Real case: Canva, the page never names an industry, Gemini picked Software & SaaS.
        self.assertEqual(basis("unknown", "Software & SaaS", ""), "inferred")
        self.assertEqual(basis("unknown", "unknown", ""), "unknown")

    def test_merge_prefers_page_label_over_inferred(self):
        inferred = to_row(page("https://z.com/a", 900), answer(industry_raw="unknown",
                                                              industry_evidence="unknown"))
        labelled = to_row({**page("https://z.com/b", 100), "header": "Manufacturing"},
                          answer(industry_raw="Manufacturing", industry_evidence="Manufacturing"))
        r = merge_rows([inferred, labelled])[0]
        self.assertEqual((r["industry_raw"], r["industry_basis"]), ("Manufacturing", "page label"))


class MergeTests(unittest.TestCase):
    def test_name_rules(self):
        self.assertEqual(name_key("Acme, Inc."), "acme")
        self.assertTrue(same_customer("Sealy", "Sealy Posturepedic"))
        self.assertTrue(same_customer("Stonegate Group", "Stonegate"))
        self.assertFalse(same_customer("Code for America", "Code Climate"))
        self.assertFalse(same_customer("unknown", "unknown"))

    def test_two_sealy_stories_become_one_row(self):
        long_ = to_row(page("https://z.com/customer/sealy-of-australia", 1179,
                            text=PAGE_TEXT + " 98% faster email replies."),
                       answer(customer_name="Sealy Posturepedic", region="unknown",
                              key_metrics=[{"value": "98%", "meaning": "faster email replies"}]))
        short = to_row(page("https://z.com/customer/sealy-video", 96, "low quality"), answer())
        rows = merge_rows([short, long_])
        self.assertEqual(len(rows), 1)
        r = rows[0]
        self.assertEqual(r["customer_name"], "Sealy")
        self.assertEqual(r["source_count"], 2)
        self.assertEqual(set(r["case_study_urls"]),
                         {"https://z.com/customer/sealy-of-australia", "https://z.com/customer/sealy-video"})
        self.assertEqual(r["region"], "APAC", "unknown filled in from the other story")
        self.assertEqual(len(r["key_metrics"]), 2, "metrics from both stories")
        self.assertFalse(r["low_quality"], "one source was a good page")

    def test_same_name_other_competitor_not_merged(self):
        a = to_row(page(), answer())
        b = {**to_row(page(), answer()), "competitor": "Intercom"}
        self.assertEqual(len(merge_rows([a, b])), 2)

    def test_low_quality_only_source_keeps_flag(self):
        r = merge_rows([to_row(page(status="low quality", words=96), answer())])[0]
        self.assertTrue(r["low_quality"])


class RunTests(unittest.TestCase):
    """Whole run with a fake Gemini, in a temporary folder."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        pages = self.tmp / "pages" / "zendesk"
        pages.mkdir(parents=True)
        import json
        for name, text in [("sealy", PAGE_TEXT), ("guidelines", "Guest blogging guidelines. " * 40),
                           ("blocked", "")]:
            p = page(f"https://z.com/customer/{name}", text=text,
                     status="blocked" if name == "blocked" else "ok")
            (pages / f"{name}.json").write_text(json.dumps(p), encoding="utf-8")
        self.patches = [
            mock.patch.object(extractor, "PAGES_DIR", self.tmp / "pages"),
            mock.patch.object(extractor, "EXTRACT_CACHE", self.tmp / "cache"),
            mock.patch.object(extractor.config, "DATA_DIR", self.tmp),
        ]
        for p in self.patches:
            p.start()
        (self.tmp / "cache").mkdir()
        self.calls = 0

    def tearDown(self):
        for p in self.patches:
            p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def fake_gemini(self, prompt, schema, temperature):
        self.calls += 1
        self.assertEqual(temperature, 0)
        self.assertIs(schema, CaseStudy)
        if "Guest blogging" in prompt:
            return CaseStudy(**answer(is_case_study=False, is_case_study_reason="Blogging guidelines, not a story.",
                                      customer_name="unknown"))
        return CaseStudy(**answer())

    def test_run_writes_csvs_skips_and_caches(self):
        out = extractor.run(["zendesk"], ask=self.fake_gemini)
        self.assertEqual(len(out["rows"]), 1)
        self.assertEqual(out["skipped"][0]["reason"], "Blogging guidelines, not a story.")
        self.assertEqual(out["not_sent"][0]["reason"], "page status blocked")
        self.assertEqual(self.calls, 2, "blocked page is never sent to Gemini")

        with open(self.tmp / "case_studies.csv", encoding="utf-8-sig") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(rows[0]["customer_name"], "Sealy")
        self.assertEqual(rows[0]["products_used"], "Zendesk Suite")
        self.assertTrue((self.tmp / "case_studies_zendesk.csv").exists())
        self.assertTrue((self.tmp / "skipped_pages.csv").exists())

        extractor.run(["zendesk"], ask=self.fake_gemini)  # second run: all from cache
        self.assertEqual(self.calls, 2, "cached pages are never sent twice")

    def test_only_selected_pages_are_used(self):
        out_dir = self.tmp / "run"
        out = extractor.run(["zendesk"], ask=self.fake_gemini, urls={"zendesk": ["https://z.com/customer/sealy"]},
                            out_dir=out_dir)
        self.assertEqual(self.calls, 1, "the other saved pages were not chosen, so they are not sent")
        self.assertEqual([r["customer_name"] for r in out["rows"]], ["Sealy"])
        self.assertTrue((out_dir / "case_studies.csv").exists(), "CSVs go to the analysis folder")
        self.assertFalse((self.tmp / "case_studies.csv").exists())

    def test_old_answer_reused_only_when_page_has_no_header(self):
        import json
        from extractor import REUSABLE_OLD_VERSION, cache_key, extract_page
        plain, with_header = page("https://z.com/a"), {**page("https://z.com/b"), "header": "Enterprise"}
        old = {k: v for k, v in answer().items() if k != "size_label"}  # a v1 answer had no size_label
        for p in (plain, with_header):
            (self.tmp / "cache" / f"{cache_key(p, REUSABLE_OLD_VERSION)}.json").write_text(json.dumps(old))
        ans, cached = extract_page(plain, ask=self.fake_gemini)
        self.assertTrue(cached)
        self.assertEqual(ans["size_label"], "unknown")
        self.assertEqual(self.calls, 0, "same input as before: no Gemini call")
        prompts = []
        extract_page(with_header, ask=lambda pr, s, temperature: prompts.append(pr) or CaseStudy(**answer()))
        self.assertEqual(len(prompts), 1, "new header = new input: Gemini is asked again")
        self.assertIn("<<<HEADER\nEnterprise\nHEADER>>>", prompts[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
