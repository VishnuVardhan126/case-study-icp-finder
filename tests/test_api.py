"""Tests for the website's API (api/main.py): fake pipeline and fake Gemini, no internet.

Key rules (design/PLAN.md section 2): the key never appears in a response, a log line or a
file; no key = 401 before any site is visited; job lifecycle; error mapping; CORS; private
addresses refused; the result has the demo's shape."""

import io
import logging
import shutil
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient  # noqa: E402

import api.main as api  # noqa: E402
import results  # noqa: E402
from competitors import Competitor  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demo" / "freshdesk"
KEY = "AQ.TESTtestTESTtestTESTtest1234567890abcdefghijklmno"   # the newer key format; not a real key
OLD_KEY = "AIzaTESTtestTESTtestTESTtest1234567"                   # the older format
H = {"X-Gemini-Key": KEY}
ORIGIN = "https://case-study-icp-finder.vercel.app"


class GeminiError(Exception):
    def __init__(self, code):
        super().__init__(f"HTTP {code} with {KEY} inside")   # even if an error carried the key...
        self.code = code


def job_body(**kw):
    return {"company": "Freshdesk", "about": "help desk software",
            "competitors": [{"name": "Zendesk", "website": "https://www.zendesk.com"}], **kw}


class ApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.calls = []
        self.gate = None          # threading.Event: the fake run waits on it (for cancel tests)
        self.raise_code = None
        self.patches = [
            mock.patch.object(api, "JOBS_ROOT", self.tmp / "jobs"),
            mock.patch.object(api.pipeline, "run_analysis", self.fake_run),
            mock.patch.object(api, "suggest_competitors", self.fake_suggest),
            mock.patch.object(api.relevance, "suggest_keywords", self.fake_keywords),
            mock.patch.object(api, "public_site", self.fake_public),
        ]
        for p in self.patches:
            p.start()
        api.JOBS.clear()
        self.log = io.StringIO()
        self.handler = logging.StreamHandler(self.log)
        for name in ("", "api", "uvicorn.access"):
            logging.getLogger(name).addHandler(self.handler)
        self.client = TestClient(api.app)
        self.client.__enter__()

    def tearDown(self):
        self.client.__exit__(None, None, None)
        for name in ("", "api", "uvicorn.access"):
            logging.getLogger(name).removeHandler(self.handler)
        for p in self.patches:
            p.stop()
        api.JOBS.clear()
        shutil.rmtree(self.tmp, ignore_errors=True)

    # ---- fakes -----------------------------------------------------------
    def fake_public(self, url):
        return "" if any(x in url for x in ("127.0.0.1", "localhost", "10.0.0.")) else url

    def fake_suggest(self, name, website=None, description=None):
        self.calls.append(("suggest", api.gemini_client._session_key.get()))
        return [Competitor(name="Zendesk", website="https://www.zendesk.com", reason="Help desk", reachable=True)]

    def fake_keywords(self, company, about, website, names):
        self.calls.append(("keywords", api.gemini_client._session_key.get()))
        return {"keywords": ["help desk"], "broad": ["support"]}

    def fake_run(self, company, competitors, website="", about="", limit=10, mode="relevant",
                 exclude_inferred=False, keywords=None, screen=60, on_event=None, png=True, broad=None,
                 out_root=None):
        self.calls.append(("run", api.gemini_client._session_key.get(), png))
        on_event("stage", stage="links", state="start", message="Finding case study links")
        on_event("competitor", slug="zendesk", name="Zendesk", status="ok", detail="29 links", found=29)
        on_event("stage", stage="links", state="done", message="")
        on_event("stage", stage="download", state="start", message="")
        on_event("progress", stage="download", i=1, total=2, text="Zendesk: page 1 of 2")
        if self.gate:
            self.gate.wait(5)
            on_event("progress", stage="download", i=2, total=2, text="")   # a cancel lands here
        if self.raise_code:
            raise GeminiError(self.raise_code)
        for s in ("download", "ai", "analysis"):
            on_event("stage", stage=s, state="done", message="")
        out = out_root / "freshdesk"
        shutil.copytree(DEMO, out)
        return out

    # ---- helpers ---------------------------------------------------------
    def wait(self, job_id, states=("done", "error", "cancelled"), timeout=10):
        end = time.time() + timeout
        while time.time() < end:
            st = self.client.get(f"/api/jobs/{job_id}").json()
            if st["state"] in states:
                return st
            time.sleep(0.05)
        self.fail(f"job stuck: {st}")

    def assert_no_key_anywhere(self, *texts):
        for t in texts:
            self.assertNotIn(KEY, t)
        self.assertNotIn(KEY, self.log.getvalue(), "no key in any log line")
        for f in self.tmp.rglob("*"):
            if f.is_file():
                self.assertNotIn(KEY.encode(), f.read_bytes(), f"no key in {f.name}")

    # ---- tests -----------------------------------------------------------
    def test_health(self):
        r = self.client.get("/api/health").json()
        self.assertTrue(r["ok"])
        self.assertIn("limit_max", r["limits"])

    def test_no_key_401_before_any_work(self):
        for path, body in (("/api/competitors", {"company": "Freshdesk"}),
                           ("/api/keywords", {"company": "Freshdesk"}), ("/api/jobs", job_body())):
            r = self.client.post(path, json=body)
            self.assertEqual(r.status_code, 401, path)
            self.assertEqual(r.json()["kind"], "need_key")
            r = self.client.post(path, json=body, headers={"X-Gemini-Key": "not a key"})
            self.assertEqual((r.status_code, r.json()["kind"]), (401, "invalid_key"))
        self.assertEqual(self.calls, [], "nothing ran, no site visited")

    def test_competitors_and_keywords_use_the_key_for_that_request_only(self):
        r = self.client.post("/api/competitors", json={"company": "Freshdesk"}, headers=H)
        self.assertEqual(r.json()["competitors"][0]["name"], "Zendesk")
        r2 = self.client.post("/api/keywords", json={"company": "Freshdesk", "competitors": ["Zendesk"]}, headers=H)
        self.assertEqual(r2.json(), {"keywords": ["help desk"], "broad": ["support"]})
        self.assertEqual([c[1] for c in self.calls], [KEY, KEY])
        self.assertIsNone(api.gemini_client._session_key.get(), "not left behind")
        self.assert_no_key_anywhere(r.text, r2.text)

    def test_job_lifecycle_result_and_files(self):
        r = self.client.post("/api/jobs", json=job_body(), headers=H)
        self.assertEqual(r.status_code, 202)
        jid = r.json()["job_id"]
        st = self.wait(jid)
        self.assertEqual((st["state"], st["percent"]), ("done", 100))
        self.assertEqual(st["competitors"][0]["name"], "Zendesk")
        self.assertEqual(self.calls[0], ("run", KEY, False), "key set inside the job; no PNG/PDF on the server")
        self.assertIsNone(api.JOBS[jid].key, "key dropped when the job ends")
        res = self.client.get(f"/api/jobs/{jid}/result")
        payload = res.json()
        same = results.build_payload(DEMO)
        self.assertEqual(payload["summary"], same["summary"], "same shape and content as the demo")
        self.assertEqual(payload["n"], 88)
        files = {d["file"]: d["url"] for d in payload["downloads"]}
        self.assertEqual(set(files), {"report.md", "report.html", "case_studies.csv", "charts.zip"}, "no PDF")
        texts = [r.text, res.text]
        for f, url in files.items():
            got = self.client.get(url)
            self.assertEqual(got.status_code, 200, f)
            if f == "charts.zip":
                self.assertTrue(zipfile.ZipFile(io.BytesIO(got.content)).namelist())
            else:
                texts.append(got.text)
        self.assertEqual(self.client.get(f"/api/jobs/{jid}/files/run.json").status_code, 404, "only listed files")
        self.assert_no_key_anywhere(*texts)
        # delete = gone
        self.client.delete(f"/api/jobs/{jid}")
        r = self.client.get(f"/api/jobs/{jid}")
        self.assertEqual((r.status_code, r.json()["kind"]), (404, "not_found"))

    def test_errors_in_plain_english(self):
        for code, kind in ((429, "quota"), (400, "invalid_key"), (503, "busy")):
            self.raise_code = code
            jid = self.client.post("/api/jobs", json=job_body(), headers=H).json()["job_id"]
            st = self.wait(jid)
            self.assertEqual((st["state"], st["error"]["kind"]), ("error", kind))
            self.assertEqual(st["error"]["message"], api.MESSAGES[kind])
        self.assert_no_key_anywhere(str(st))
        self.assertIn(api.HIDDEN, self.log.getvalue(), "the failure WAS logged, with the key hidden")
        self.assertEqual(api.explain(RuntimeError(f"failed for {KEY}"))[1], api.MESSAGES["error"],
                         "a message carrying a key is never passed on")
        self.assertIn("could be read", api.explain(RuntimeError("None of the competitors' case studies "
                                                                "could be read."))[1])

    def test_cancel_a_running_job(self):
        import threading
        self.gate = threading.Event()
        jid = self.client.post("/api/jobs", json=job_body(), headers=H).json()["job_id"]
        self.wait(jid, states=("running",))
        self.client.delete(f"/api/jobs/{jid}")
        self.gate.set()
        st = self.wait(jid)
        self.assertEqual(st["state"], "cancelled")
        self.assertFalse((self.tmp / "jobs" / jid).exists(), "files deleted")

    def test_private_addresses_refused(self):
        body = job_body(competitors=[{"name": "Inside", "website": "http://127.0.0.1:8080"},
                                     {"name": "Zendesk", "website": "zendesk.com"}])
        r = self.client.post("/api/jobs", json=body, headers=H)
        self.assertEqual((r.status_code, r.json()["kind"]), (422, "bad_website"))
        self.assertIn("Inside", r.json()["message"])
        self.assertEqual(self.calls, [])

    def test_real_public_site_check(self):
        real = self.patches[-1].temp_original
        self.assertEqual(real("http://localhost:8000"), "")
        self.assertEqual(real("http://127.0.0.1"), "")
        self.assertEqual(real("http://169.254.169.254/latest"), "", "cloud metadata address")
        self.assertEqual(real("http://10.0.0.5"), "")
        self.assertEqual(real("ftp://example.com"), "")

    def test_queue_limit(self):
        import threading
        self.gate = threading.Event()
        ids = [self.client.post("/api/jobs", json=job_body(), headers=H) for _ in range(api.MAX_WAITING + 1)]
        self.assertTrue(all(r.status_code == 202 for r in ids))
        r = self.client.post("/api/jobs", json=job_body(), headers=H)
        self.assertEqual((r.status_code, r.json()["kind"]), (503, "server_busy"))
        queued = self.client.get(f"/api/jobs/{ids[-1].json()['job_id']}").json()
        self.assertEqual(queued["state"], "queued")
        self.assertGreaterEqual(queued["queue_position"], 1)
        for x in ids:
            self.client.delete(f"/api/jobs/{x.json()['job_id']}")
        self.gate.set()

    def test_input_limits(self):
        too_many = job_body(competitors=[{"name": f"C{i}", "website": f"c{i}.com"} for i in range(6)])
        self.assertEqual(self.client.post("/api/jobs", json=too_many, headers=H).status_code, 422)
        self.assertEqual(self.client.post("/api/jobs", json=job_body(limit=999), headers=H).status_code, 422)
        self.assertEqual(self.client.get("/api/jobs/../../etc").status_code, 404)

    def test_cors_only_the_site(self):
        ok = self.client.options("/api/jobs", headers={"Origin": ORIGIN, "Access-Control-Request-Method": "POST",
                                                       "Access-Control-Request-Headers": "x-gemini-key,content-type"})
        self.assertEqual(ok.headers.get("access-control-allow-origin"), ORIGIN)
        bad = self.client.get("/api/health", headers={"Origin": "https://evil.example"})
        self.assertIsNone(bad.headers.get("access-control-allow-origin"))

    def test_old_jobs_cleaned_up(self):
        jid = self.client.post("/api/jobs", json=job_body(), headers=H).json()["job_id"]
        self.wait(jid)
        self.assertTrue((self.tmp / "jobs" / jid).exists())
        api.janitor_once(now=time.time() + api.JOB_TTL + 1)
        self.assertNotIn(jid, api.JOBS)
        self.assertFalse((self.tmp / "jobs" / jid).exists())

    def test_log_filter_hides_both_key_formats(self):
        for k in (KEY, OLD_KEY):
            rec = logging.LogRecord("api", logging.INFO, "", 0, "key=%s", (k,), None)
            api.HideKeys().filter(rec)
            self.assertNotIn(k, rec.getMessage())
            self.assertIn(api.HIDDEN, rec.getMessage())
        job = "GET /api/jobs/0123456789abcdef0123456789abcdef"
        self.assertEqual(api.KEY_RE.sub(api.HIDDEN, job), job, "job ids stay readable in logs")

    def test_old_key_format_accepted_too(self):
        r = self.client.post("/api/competitors", json={"company": "Freshdesk"}, headers={"X-Gemini-Key": OLD_KEY})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self.calls[-1], ("suggest", OLD_KEY))


if __name__ == "__main__":
    unittest.main()
