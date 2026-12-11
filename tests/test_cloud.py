"""Cloud mode (Streamlit Community Cloud): demo first, no browser, no PDF, no server key.

No internet and no Gemini calls. The app itself is run headless with Streamlit's AppTest.
Run: .venv\\Scripts\\python.exe -m unittest tests.test_cloud -v
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import browser  # noqa: E402
import charts  # noqa: E402
import config  # noqa: E402
import export  # noqa: E402
import pipeline  # noqa: E402
import report  # noqa: E402

CLOUD = {"IS_CLOUD": True, "SHOW_MOVED_PAGE": False, "GEMINI_API_KEY": "", "APP_DEFAULT_LIMIT": 10, "APP_MAX_LIMIT": 30,
         "APP_DEFAULT_SCREEN": 60, "APP_MAX_SCREEN": 150}


def cloud():
    return mock.patch.multiple(config, **CLOUD)


class CloudBrowserTest(unittest.TestCase):
    def test_browser_off_in_cloud(self):
        with cloud():
            self.assertFalse(browser.available())

    def test_no_pngs_no_pdf_in_cloud(self):
        with cloud(), tempfile.TemporaryDirectory() as tmp:
            html = Path(tmp) / "a.html"
            html.write_text("<html></html>", encoding="utf-8")
            self.assertEqual(charts.save_pngs([html]), [])
            self.assertIsNone(export.write_pdf(html))

    def test_report_links_charts_when_no_pngs(self):
        self.assertEqual(report.chart_md("industries", pngs=False),
                         "[Chart: industries (interactive version)](charts/industries.html)")
        self.assertTrue(report.chart_md("industries").startswith("![industries](charts/industries.png)"))

    def test_app_finds_both_chart_forms(self):
        for pngs in (True, False):
            m = report.CHART_RE.search(report.chart_md("buyers", pngs=pngs))
            self.assertEqual(Path(m.group(1) or m.group(2)).stem, "buyers")


class CloudRunsTest(unittest.TestCase):
    def test_session_runs_are_separate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            mine = pipeline.run_dir_for("Freshdesk", "relevant", False, root / "abc")
            self.assertEqual(mine, root / "abc" / "freshdesk")
            (mine).mkdir(parents=True)
            (mine / "run.json").write_text('{"company": "Freshdesk", "n": 3}', encoding="utf-8")
            self.assertEqual(len(pipeline.list_runs(root / "abc")), 1)
            self.assertEqual(pipeline.list_runs(root / "other"), [])
            self.assertEqual(pipeline.list_runs(root), [])   # session folders are not runs


class CloudAppTest(unittest.TestCase):
    """The real app.py, headless."""

    def run_app(self):
        from streamlit.testing.v1 import AppTest
        at = AppTest.from_file(str(ROOT / "app.py"), default_timeout=120)
        return at.run()

    def test_cloud_opens_on_demo_with_all_tabs(self):
        with cloud():
            at = self.run_app()
        self.assertFalse(at.exception, [e.value for e in at.exception])
        self.assertIn("Freshdesk", at.title[0].value)
        self.assertEqual([t.label for t in at.tabs],
                         ["Summary", "Charts", "ICP report", "Data", "Switch stories"])
        self.assertTrue(any("Running online" in c.value for c in at.sidebar.caption))
        # the key box is shown (no server key in the cloud)
        self.assertEqual(len(at.sidebar.text_input), 1)

    def test_no_key_asks_for_key_before_any_work(self):
        with cloud(), mock.patch("competitors.suggest_competitors") as suggest:
            at = self.run_app()
            at.sidebar.button[1].click().run()          # New analysis
            next(t for t in at.text_input if t.label.startswith("Company name")).input("Freshdesk")
            next(b for b in at.button if b.label == "Suggest competitors").click().run()
        self.assertFalse(at.exception)
        self.assertTrue(any("Gemini API key" in e.value for e in at.error))
        suggest.assert_not_called()

    def test_cloud_shows_moved_page_by_default(self):
        with mock.patch.multiple(config, **{**CLOUD, "SHOW_MOVED_PAGE": True}):
            at = self.run_app()
        self.assertFalse(at.exception)
        self.assertEqual(at.title[0].value, "Case Study ICP Finder has moved")
        self.assertEqual(len(at.tabs), 0)                 # nothing else runs
        self.assertEqual(len(at.sidebar.text_input), 0)   # no key box

    def test_moved_page_flag(self):
        import importlib
        for env, want in [({"ICP_CLOUD": "1"}, True), ({"ICP_CLOUD": "1", "ICP_STREAMLIT_FULL": "1"}, False),
                          ({"ICP_CLOUD": ""}, False)]:
            with mock.patch.dict("os.environ", env):
                self.assertEqual(importlib.reload(config).SHOW_MOVED_PAGE, want, env)
        importlib.reload(config)   # back to the real settings for the other tests

    def test_local_opens_on_input(self):
        at = self.run_app()
        self.assertFalse(at.exception)
        self.assertEqual(at.title[0].value, "Who do your competitors win?")


if __name__ == "__main__":
    unittest.main()
