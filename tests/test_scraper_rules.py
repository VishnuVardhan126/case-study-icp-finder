"""Tests for Phase 3 rules that need no internet: which pages are picked,
and how a downloaded page is graded (ok / low quality / blocked / failed)."""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
from scraper import extract, judge, page_header, select_urls  # noqa: E402

OK = {"status": 200, "error": None}
LONG_TEXT = "word " * (config.MIN_WORDS_GOOD + 50)

STORY = ("Scroll to the bottom of an article on NBC News or Yahoo, and the row of recommended "
         "stories and ads waiting there is often Taboola's work. Taboola now works with "
         "enterprise-level teams and thousands of advertisers.")
# Shaped like the real HubSpot Taboola page: header tags + stat boxes, the story,
# then 'related stories' cards that carry tags of OTHER customers.
HUBSPOT_LIKE = f"""<html><body><nav>Products Pricing Login</nav>
<h1>Taboola Left Marketo for HubSpot</h1>
<div class="tags"><p>Marketing &amp; Advertising</p><p>Enterprise</p></div>
<script>var x = "Ignore me";</script>
<ul class="stats"><li><p>~$100K</p><p>saved annually on outsourced agency work</p></li>
<li><p>15%</p><p>pipeline increase from buyer intent</p></li></ul>
<article><p>{STORY}</p></article>
<ul class="related"><li><h3>Belkins Reduces Time Spent on Agreements by 90%</h3>
<li>Professional Services</li><li>Small Business</li></ul></body></html>"""


class SelectUrlsTests(unittest.TestCase):
    def test_newest_first_when_dates_exist(self):
        disc = {"case_study_urls": ["a", "b", "c", "d"],
                "lastmod": {"a": "2024-01-01", "b": "2026-05-01T10:00:00+00:00", "c": "2025-03-01"}}
        self.assertEqual(select_urls(disc, 3), ["b", "c", "a"])

    def test_undated_come_after_dated(self):
        disc = {"case_study_urls": ["x", "y", "z"], "lastmod": {"z": "2020-01-01"}}
        self.assertEqual(select_urls(disc, 3), ["z", "x", "y"])

    def test_sitemap_order_without_dates(self):
        disc = {"case_study_urls": [f"u{i}" for i in range(50)]}
        self.assertEqual(select_urls(disc, 30), [f"u{i}" for i in range(30)])

    def test_limit_larger_than_list(self):
        self.assertEqual(select_urls({"case_study_urls": ["a"]}, 30), ["a"])


class JudgeTests(unittest.TestCase):
    def test_good_page(self):
        self.assertEqual(judge(OK, "Acme cuts response time", LONG_TEXT)[0], "ok")

    def test_short_page_is_low_quality(self):
        self.assertEqual(judge(OK, "Acme", "word " * 80)[0], "low quality")

    def test_empty_page_is_low_quality(self):
        self.assertEqual(judge(OK, "Acme", "")[0], "low quality")

    def test_bot_wall_is_blocked(self):
        self.assertEqual(judge(OK, "Just a moment...", "Verify you are human by completing the action")[0], "blocked")

    def test_long_story_mentioning_captcha_is_ok(self):
        # A real story can mention the word; only short pages count as bot walls.
        text = "We added captcha to our signup form. " + "word " * 500
        self.assertEqual(judge(OK, "Acme", text)[0], "ok")

    def test_http_codes(self):
        self.assertEqual(judge({"status": 403, "error": None}, "", "")[0], "blocked")
        self.assertEqual(judge({"status": 429, "error": None}, "", "")[0], "blocked")
        self.assertEqual(judge({"status": 404, "error": None}, "", "")[0], "failed")
        self.assertEqual(judge({"status": None, "error": "timeout (no answer)"}, "", "")[0], "blocked")
        self.assertEqual(judge({"status": None, "error": "connection failed (SSLError)"}, "", "")[0], "failed")


class ExtractTests(unittest.TestCase):
    def test_menus_and_footer_are_dropped(self):
        story = " ".join(f"Sentence {i} about how Acme reduced support tickets by forty percent." for i in range(40))
        html = f"""<html><head><title>Acme | Customer story</title></head><body>
            <nav><a href="/">Home</a> <a href="/pricing">Pricing</a> <a href="/login">Log in</a></nav>
            <div class="cookie-banner">We use cookies. Accept all cookies</div>
            <article><h1>How Acme cut tickets</h1><p>{story}</p></article>
            <footer>Copyright 2026 Example Inc. Privacy Terms Sitemap</footer></body></html>"""
        title, text = extract(html, "https://example.com/customers/acme")
        self.assertIn("Acme", title)
        self.assertIn("reduced support tickets", text)
        for junk in ("Log in", "Accept all cookies", "Copyright 2026"):
            self.assertNotIn(junk, text)


class PageHeaderTests(unittest.TestCase):
    """trafilatura drops HubSpot/Intercom header tags + stat boxes; page_header keeps them."""

    def test_tags_and_stat_boxes_are_kept(self):
        h = page_header(HUBSPOT_LIKE, STORY).splitlines()
        self.assertEqual(h[:2], ["Marketing & Advertising", "Enterprise"],
                         "'Enterprise' is kept even though 'enterprise-level' is in the story")
        self.assertIn("~$100K", h)
        self.assertIn("saved annually on outsourced agency work", h)

    def test_stops_at_story_so_related_cards_are_not_read(self):
        h = page_header(HUBSPOT_LIKE, STORY)
        for other in ("Belkins", "Small Business", "Professional Services"):
            self.assertNotIn(other, h)
        self.assertNotIn("Taboola Left Marketo", h, "the <h1> itself is the title, not header")
        self.assertNotIn("Ignore me", h, "scripts are skipped")
        self.assertNotIn("Pricing", h, "menus before the <h1> are skipped")

    def test_facts_already_in_story_give_empty_header(self):
        # Real case: Zendesk pages already have "Employees 700+" in the story text.
        html = f"""<h1>Sealy scales CX</h1><div><h2>Employees</h2><p>700+</p></div><p>{STORY}</p>"""
        self.assertEqual(page_header(html, "Sealy scales CX\nEmployees\n700+\n" + STORY), "")

    def test_no_h1_or_no_story(self):
        self.assertEqual(page_header("<p>Enterprise</p>", STORY), "")
        self.assertEqual(page_header(HUBSPOT_LIKE, ""), "")


if __name__ == "__main__":
    unittest.main(verbosity=2)
