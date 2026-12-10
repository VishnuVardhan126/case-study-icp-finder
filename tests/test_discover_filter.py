"""Regression tests for the case study URL filter (discover_urls.filter_urls).

Real links from Zendesk, Intercom and HubSpot (checked by hand on 2026-12-08),
plus made-up links for rules those sites don't exercise (languages, ?filters).
If a future filter change breaks something that works today, a test fails.

Run from the project folder:
    .venv\\Scripts\\python.exe -m unittest -v
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from discover_urls import filter_urls  # noqa: E402


def run(site: str, good: list[str], bad: list[str]):
    """Filter good + bad together (the way they appear in a real sitemap)."""
    kept, rejected = filter_urls(good + bad, site)
    rejected_urls = {u for urls in rejected.values() for u in urls}
    return set(kept), rejected_urls


class FilterTests(unittest.TestCase):
    def check(self, site, good, bad, also_absent=()):
        kept, rejected = run(site, good, bad)
        for u in good:
            self.assertIn(u, kept, f"should be KEPT: {u}")
        for u in bad:
            self.assertNotIn(u, kept, f"should be REJECTED: {u}")
            self.assertIn(u, rejected, f"rejected URLs need a reason: {u}")
        for u in also_absent:
            self.assertNotIn(u, kept)
        return kept

    def test_zendesk(self):
        self.check(
            "zendesk.com",
            good=[
                "https://www.zendesk.com/customer/opentable/",
                "https://www.zendesk.com/customer/unity/",
                "https://www.zendesk.com/customer/abbyy/",
                "https://www.zendesk.com/customer/major-media-company/",
            ],
            bad=["https://www.zendesk.com/customer/"],
        )

    def test_intercom(self):
        self.check(
            "intercom.com",
            good=[
                "https://www.intercom.com/customers/atlassian",
                "https://www.intercom.com/customers/3commas",
                "https://www.intercom.com/customers/dental-intelligence",
            ],
            bad=["https://www.intercom.com/customers"],
        )

    def test_hubspot(self):
        self.check(
            "hubspot.com",
            good=[
                "https://www.hubspot.com/case-studies/docplanner",
                "https://www.hubspot.com/case-studies/pleo",
                "https://www.hubspot.com/case-studies/brauer",
                "https://www.hubspot.com/case-studies/smash-my-trash-case-study",
                "https://www.hubspot.com/startups/stories/customers/darwinbox",
                "https://www.hubspot.com/startups/stories/customers/vendr",
            ],
            bad=[
                # listing / category pages
                "https://www.hubspot.com/case-studies",
                "https://www.hubspot.com/stories",
                "https://www.hubspot.com/customer",
                "https://www.hubspot.com/startups/stories",
                "https://www.hubspot.com/startups/stories/customers",
                "https://www.hubspot.com/startups/stories/unicorns",
                "https://www.hubspot.com/startups/stories/aapi-founders",
                "https://www.hubspot.com/startups/stories/women-founders",
                "https://www.hubspot.com/startups/stories/diverse-founders/women-founders",
                # founder profiles, partner pages
                "https://www.hubspot.com/startups/stories/aapi-founders/palash-soni",
                "https://www.hubspot.com/startups/stories/women-founders/serene-cai",
                "https://www.hubspot.com/startups/stories/women-founders/dannie-herzberg",
                "https://www.hubspot.com/startups/stories/diverse-founders/women-founders/dawn-dickson",
                "https://www.hubspot.com/startups/stories/partners/techstars",
                # partner-app (integration) case studies
                "https://www.hubspot.com/integrations/typeform/case-study",
                "https://www.hubspot.com/integrations/wistia/case-study",
            ],
        )

    def test_same_customer_twice_kept_once(self):
        a = "https://www.hubspot.com/startups/customer-stories/goldcast"
        b = "https://www.hubspot.com/startups/stories/customers/goldcast"
        kept, rejected = run("hubspot.com", [a, b], [])
        self.assertEqual(len(kept & {a, b}), 1, "goldcast must be kept exactly once")
        self.assertIn(a, kept, "the shorter URL is preferred")
        self.assertIn(b, rejected)

    def test_english_versions_kept_once(self):
        urls = ["https://www.x.com/customers/acme",
                "https://www.x.com/en-gb/customers/acme",
                "https://www.x.com/uk/customers/acme"]
        kept, _ = run("x.com", urls, [])
        self.assertEqual(kept, {"https://www.x.com/customers/acme"})

    def test_customer_named_partners_is_kept(self):
        # Reject words only count whole in the last part (the customer's slug).
        self.check("x.com", good=["https://www.x.com/customers/insight-partners"], bad=[])

    def test_general_rules(self):
        self.check(
            "x.com",
            good=["https://www.x.com/resources/case-studies/acme-corp",
                  "https://www.x.com/about/case-studies/fujitsu"],
            bad=[
                "https://www.x.com/fr/customers/acme",
                "https://www.x.com/pt-br/customers/acme",
                "https://ja.x.com/customers/acme",
                "https://www.x.com/customers?industry=retail",
                "https://www.x.com/customers/page/2",
                "https://www.x.com/customers/industry/healthcare",
                "https://www.x.com/case-studies/3",
                "https://www.x.com/blog/customers/acme",
                "https://www.x.com/customers/acme.pdf",
                "https://www.x.com/events/customer-stories/summit",
                "https://www.x.com/webinars/case-studies/q3",
                "https://www.x.com/podcast/stories/episode-12",
            ],
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
