"""Relevance selection (Phase 6 step 0): keywords, scoring, ranking, and
scraper.scrape_competitor in "relevant" mode with fake pages (no internet)."""

import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import relevance as rel  # noqa: E402
import scraper  # noqa: E402

KW = ["help desk", "customer support", "ticketing", "service hub", "customer service"]


class KeywordTests(unittest.TestCase):
    def test_spelling_variants_match(self):
        rx = rel.keyword_regex("help desk")
        for s in ("a help desk", "our helpdesk", "the help-desk team", "two help desks", "Help Desk"):
            self.assertTrue(rx.search(s), s)

    def test_whole_words_only(self):
        self.assertFalse(rel.keyword_regex("chat").search("chatter about it"))
        self.assertTrue(rel.keyword_regex("ticket").search("support tickets"))
        self.assertTrue(rel.keyword_regex("ticket").search("a ticketing system"))
        self.assertTrue(rel.keyword_regex("ticketing").search("fewer support tickets"), "-ing word matched by stem")
        self.assertFalse(rel.keyword_regex("ticketing").search("ticker"))
        self.assertTrue(rel.keyword_regex("onboarding").search("onboarded in a week"))
        self.assertFalse(rel.keyword_regex("thing").search("th"), "short -ing words are kept whole")
        self.assertFalse(rel.keyword_regex("ai agents").search("email agents"))

    def test_clean_keywords_from_typed_text(self):
        self.assertEqual(rel.clean_keywords("Help Desk, ticketing\n help desk ; ai, x"),
                         ["help desk", "ticketing"])

    def test_company_names_removed(self):
        # Real case: Gemini gave "zendesk", "intercom" and "hubspot service hub" (k1 prompt).
        out = rel.drop_company_names(["help desk", "zendesk", "hubspot service hub", "intercom"],
                                     ["Freshdesk", "Zendesk", "Intercom", "HubSpot"])
        self.assertEqual(out, ["help desk", "service hub"])

    def test_suggest_keywords_cached_and_cleaned(self):
        tmp = Path(tempfile.mkdtemp())
        calls = []

        def fake(prompt, schema, temperature):
            calls.append(prompt)
            return schema(summary="Help desk software.", keywords=["Help Desk", "Zendesk", "Ticketing"],
                          broad_keywords=["Support", "ticketing"])
        try:
            with mock.patch.object(rel, "KEYWORDS_CACHE", tmp):
                a = rel.suggest_keywords("Freshdesk", "help desk", competitors=["Zendesk"], ask=fake)
                b = rel.suggest_keywords("Freshdesk", "help desk", competitors=["Zendesk"], ask=fake)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        self.assertEqual(a["keywords"], ["help desk", "ticketing"])
        self.assertEqual(a["broad"], ["support"], "a word in both lists stays strong")
        self.assertEqual(b["broad"], ["support"])
        self.assertTrue(b["cached"])
        self.assertEqual(len(calls), 1)


class ScoreTests(unittest.TestCase):
    def test_title_tags_and_url_are_strong(self):
        s = rel.score_page("https://x.com/case-studies/how-acme-uses-service-hub", "Acme scales customer support",
                           "Retail | Products | Service Hub", "", KW)
        self.assertEqual(sorted(s["strong"]), ["customer support", "service hub"])
        self.assertEqual(s["score"], 2 * rel.STRONG_WEIGHT)
        self.assertTrue(s["relevant"])

    def test_text_mentions_count_but_are_capped(self):
        s = rel.score_page("https://x.com/c/acme", "Acme grows", "", "help desk " * 50, KW)
        self.assertEqual(s["strong"], [])
        self.assertEqual(s["score"], rel.TEXT_CAP)
        one = rel.score_page("https://x.com/c/acme", "Acme grows", "", "a help desk once", KW)
        self.assertFalse(one["relevant"], "a single passing mention is not enough")

    def test_broad_words_weigh_less_and_never_match_alone(self):
        # Real case: "support" alone matched 247 of 428 HubSpot pages ("support our growth").
        strong, broad = ["help desk", "ticketing", "service hub"], ["support"]
        s = rel.score_page("https://x.com/c/acme", "Acme scales with support", "", "support " * 6, strong, broad)
        self.assertEqual(s["score"], rel.BROAD_WEIGHT + 6)
        self.assertFalse(s["relevant"], "broad words only: not a match")
        self.assertTrue(s["backup"], "but kept as a back-up page")
        t = rel.score_page("https://x.com/c/acme", "Acme scales its help desk", "", "support " * 6, strong, broad)
        self.assertTrue(t["relevant"])
        self.assertGreater(t["score"], s["score"], "a strong keyword in the title counts more than a broad one")
        three = rel.score_page("https://x.com/c/acme", "Acme", "", "ticketing, more tickets, a help desk", strong, broad)
        self.assertTrue(three["relevant"], "strong mentions in the text alone can make a match")

    def test_split_keywords(self):
        self.assertEqual(rel.split_keywords("Help desk, support", "support, Customer service"),
                         (["help desk", "support"], ["customer service"]))
        # k6 gave broad "tickets" next to strong "ticketing" (which already matches "tickets")
        self.assertEqual(rel.split_keywords("ticketing", "support, tickets"), (["ticketing"], ["support"]))

    def test_marketing_story_is_not_relevant(self):
        s = rel.score_page("https://x.com/c/taboola", "Taboola saves $100K on agency work",
                           "Marketing & Advertising | Marketing Hub", "Campaigns and landing pages.", KW)
        self.assertEqual(s["score"], 0)


def cand(url, score, date="", order=0, usable=True):
    return {"url": url, "score": score, "relevant": score >= rel.MIN_SCORE, "date": date, "order": order,
            "usable": usable}


class RankTests(unittest.TestCase):
    def test_most_relevant_first_newest_among_ties(self):
        cands = [cand("old", 6, "2025-01-01", 0), cand("new", 6, "2026-05-01", 1), cand("best", 9, "2024-01-01", 2),
                 cand("noise", 0, "2026-12-01", 3), cand("undated", 6, "", 4)]
        chosen, note = rel.rank(cands, 3)
        self.assertEqual([c["url"] for c in chosen], ["best", "new", "old"])
        self.assertIn("4 of 5 screened pages matched", note)

    def test_fewer_relevant_than_limit_no_filler(self):
        chosen, note = rel.rank([cand("a", 3), cand("b", 0), cand("c", 1)], 30)
        self.assertEqual([c["url"] for c in chosen], ["a"])
        self.assertIn("only 1 are used", note)

    def test_backup_pages_only_fill_up(self):
        # A help-desk-only vendor (Intercom) often just says "support": those pages fill up the N,
        # but never push out a page with a strong keyword.
        b1 = {**cand("broad-high", 9), "relevant": False, "backup": True}
        b2 = {**cand("broad-low", 4), "relevant": False, "backup": True}
        chosen, note = rel.rank([cand("strong", 3), b1, b2], 2)
        self.assertEqual([c["url"] for c in chosen], ["strong", "broad-high"])
        self.assertIn("1 of 3 screened pages matched", note)
        self.assertIn("1 more that match only broad words", note)
        chosen, _ = rel.rank([cand("s1", 3), cand("s2", 4), b1], 2)
        self.assertEqual([c["url"] for c in chosen], ["s2", "s1"], "no back-up page when there are enough matches")

    def test_nothing_relevant_falls_back_to_newest(self):
        chosen, note = rel.rank([cand("a", 0, "2025-01-01"), cand("b", 1, "2026-01-01")], 1)
        self.assertEqual([c["url"] for c in chosen], ["b"])
        self.assertIn("newest pages were used", note)

    def test_unreadable_pages_never_chosen(self):
        chosen, _ = rel.rank([cand("blocked", 9, usable=False), cand("ok", 3)], 5)
        self.assertEqual([c["url"] for c in chosen], ["ok"])


class ScrapeSelectionTests(unittest.TestCase):
    """scrape_competitor in both modes with fake downloads."""

    PAGES = {
        "https://h.com/case-studies/a-marketing": ("A grows leads", "Marketing Hub", "Campaigns. " * 100),
        "https://h.com/case-studies/oolio": ("Oolio moves support to HubSpot", "Products | Service Hub",
                                             "help desk tickets " * 30),
        "https://h.com/case-studies/c-sales": ("C closes deals", "Sales Hub", "Pipeline. " * 100),
        "https://h.com/case-studies/sunsail": ("Sunsail and The Moorings", "", "customer service " * 5),
    }

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        urls = list(self.PAGES)
        disc = {"competitor": "HubSpot", "final_url": "https://h.com", "final_domain": "h.com",
                "case_study_urls": urls, "lastmod": {u: f"2026-0{9 - i}-01" for i, u in enumerate(urls)}}
        (self.tmp / "urls").mkdir()
        (self.tmp / "urls" / "hubspot.json").write_text(json.dumps(disc), encoding="utf-8")

        def fake_page(url, competitor, rp, retry=False):
            title, header, text = self.PAGES[url]
            return {"url": url, "title": title, "header": header, "text": text, "status": "ok",
                    "word_count": len(text.split())}
        self.patches = [mock.patch.object(scraper.du, "OUT_DIR", self.tmp / "urls"),
                        mock.patch.object(scraper.du, "get_robots", lambda base: None),
                        mock.patch.object(scraper, "scrape_page", fake_page)]
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_relevant_mode_picks_support_stories(self):
        recs, sel = scraper.scrape_competitor("hubspot", limit=2, mode="relevant", keywords=KW, screen=10,
                                              data_dir=self.tmp)
        self.assertEqual([r["url"].rsplit("/", 1)[1] for r in recs], ["oolio", "sunsail"])
        self.assertEqual(sel["screened"], 4)
        saved = json.loads((self.tmp / "selection" / "hubspot.json").read_text(encoding="utf-8"))
        self.assertEqual(saved["mode"], "relevant")
        self.assertEqual(scraper.selected_urls("hubspot", self.tmp), [r["url"] for r in recs])
        self.assertEqual(len(saved["scores"]), 4, "every screened page's score is kept for checking")

    def test_newest_mode_unchanged(self):
        recs, sel = scraper.scrape_competitor("hubspot", limit=2, mode="newest", data_dir=self.tmp)
        self.assertEqual([r["url"].rsplit("/", 1)[1] for r in recs], ["a-marketing", "oolio"])
        self.assertEqual(sel["screened"], 2, "newest mode reads only the pages it uses")

    def test_relevant_mode_needs_keywords(self):
        with self.assertRaises(ValueError):
            scraper.scrape_competitor("hubspot", mode="relevant", keywords=[], data_dir=self.tmp)

    def test_no_selection_file_means_all_pages(self):
        self.assertIsNone(scraper.selected_urls("zendesk", self.tmp))


if __name__ == "__main__":
    unittest.main(verbosity=2)
