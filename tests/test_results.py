"""results.py: the website's JSON (Phase 8). Uses the committed demo; no internet."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import results  # noqa: E402

DEMO = ROOT / "demo" / "freshdesk"
WEB_JSON = ROOT / "web" / "public" / "demo" / "freshdesk" / "results.json"


class PayloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = results.build_payload(DEMO)
        cls.facts = json.loads((DEMO / "facts.json").read_text(encoding="utf-8"))

    def test_numbers_are_copied_not_recomputed(self):
        self.assertEqual(self.p["n"], self.facts["n"])
        self.assertEqual([(r["value"], r["count"]) for r in self.p["tables"]["industry"]["rows"]],
                         [(r["value"], r["count"]) for r in self.facts["industry"]["rows"]])

    def test_size_groups_never_mixed_and_add_up(self):
        s = self.p["size"]
        bands = {r["value"] for r in s["bands"]["rows"]}
        labels = {r["value"] for r in s["labels"]["rows"]}
        self.assertFalse(bands & labels)
        self.assertTrue(labels <= {"Small Business", "Mid-Market", "Enterprise", "Large Enterprise"})
        self.assertEqual(s["bands"]["known"] + s["labels"]["known"] + s["unknown"], s["n"])

    def test_sections_split_facts_and_advice(self):
        self.assertEqual(len(self.p["sections"]), 8)
        for sec in self.p["sections"]:
            self.assertTrue(sec["shows"] and sec["means"], sec["key"])

    def test_gaps_have_wins_and_zero_is_not_seen(self):
        g = self.p["gaps"]
        self.assertTrue(all(0 < x["count"] < self.p["weak_min"] for x in g["industries"] + g["regions"]))
        self.assertIn("Real Estate & Construction", g["not_seen_industries"])

    def test_confidence_points_are_plain_english(self):
        pts = self.p["confidence"]["points"]
        self.assertTrue(3 <= len(pts) <= 4, pts)
        for pt in pts:
            self.assertNotRegex(pt, r"\w_\w|\.csv|\.py|--\w|\bid \d", "no field/file names, flags or row ids")
        self.assertIn("skipped_pages.csv", self.p["confidence"]["technical_md"], "details keep the specifics")

    def test_no_theme_left_unmatched(self):
        values = {r["value"] for k in ("problem_theme", "trigger_theme") for r in self.p["tables"][k]["rows"]}
        self.assertFalse({v for v in values if "unmatched" in v or v == "unassigned"})

    def test_every_row_has_a_story_link(self):
        self.assertEqual(len(self.p["rows"]), self.p["n"])
        self.assertTrue(all(re.match(r"https?://", r["url"]) for r in self.p["rows"]))

    def test_no_local_paths(self):
        blob = json.dumps(self.p)
        self.assertNotRegex(blob, r"[A-Za-z]:\\\\|file:///|/Users/")

    @unittest.skipUnless(WEB_JSON.exists(), "website not exported")
    def test_website_demo_matches_the_frozen_demo(self):
        """One frozen dataset: the site's JSON must equal a fresh build from demo/freshdesk
        (run scripts/export_demo.py after changing the demo)."""
        web = json.loads(WEB_JSON.read_text(encoding="utf-8"))
        web.pop("downloads")
        fresh = json.loads(json.dumps(results.build_payload(DEMO), ensure_ascii=False))
        fresh.pop("downloads")
        self.assertEqual(web, fresh)


if __name__ == "__main__":
    unittest.main()
