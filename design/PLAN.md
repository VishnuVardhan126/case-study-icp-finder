# Website rebuild: plan (Phase A, 2026-12-10)

Goal: replace the Streamlit UI with a professional website. All Python logic stays as it is
(discovery, scraping, Gemini calls, checks, analysis, report). Only the UI and a thin API are new.

## 1. Architecture

```
Browser ──HTTPS──▶ Vercel: Next.js (App Router, TypeScript, Tailwind, shadcn/ui, Recharts)
   │                 ├─ /            Welcome (key card + demo button)
   │                 ├─ /demo        Results page, data from /public/demo/freshdesk/*.json (no backend)
   │                 ├─ /new         Wizard: company → competitors → review → running
   │                 └─ /results/[id]  Same Results page, data from the API
   │
   └──HTTPS──▶ Backend host: FastAPI (api/main.py) wrapping pipeline.py
                     ├─ GET  /api/health                     wake-up ping
                     ├─ POST /api/competitors                suggest 3–5 competitors
                     ├─ POST /api/keywords                   relevance keywords (Advanced)
                     ├─ POST /api/jobs                       start an analysis → {job_id}
                     ├─ GET  /api/jobs/{id}                  stage, % done, per-competitor status
                     ├─ GET  /api/jobs/{id}/result           results JSON (same shape as the demo)
                     ├─ GET  /api/jobs/{id}/files/{name}     report.md / report.html / case_studies.csv / charts.zip
                     └─ DELETE /api/jobs/{id}                cancel + delete files
```

- **One results format.** New `results.py: build_payload(run_dir)` turns a run folder (facts.json,
  report_parts.json, run.json, rows.csv) into one JSON. The API returns it, and
  `scripts/export_demo.py` writes the same JSON into `web/public/demo/freshdesk/`. So the demo and
  real runs use the same page, and the demo needs no backend.
- **Jobs.** Background thread per job, at most 1 running (+ a small queue) because the free server
  has 512 MB. Progress events from `pipeline.run_analysis` are stored on the job; the frontend polls
  every 2 s. Each job has its own temp folder, deleted 1 hour after it finishes. Job ids are random
  UUIDs. The frontend keeps the finished results in the browser (sessionStorage), because the free
  server's disk is wiped when it sleeps.
- **PDF.** No Chromium on the free server (512 MB). The PDF is made in the browser: a print
  stylesheet + "Save as PDF". The demo also offers its existing pre-made PDF.
- **Charts.** Drawn in the frontend from the facts with Recharts (horizontal bars, one accent color,
  grey "unknown", lighter + "weak" for < 5). The industry × competitor heatmap = CSS grid.
  The charts ZIP stays the server's Plotly HTML files (no PNG on the server).
- **Repo layout.** `web/` (Next.js), `api/` (FastAPI), existing modules unchanged at the root.
  Vercel builds `web/`; the backend runs `uvicorn api.main:app`.

## 2. Gemini key rules (built into the API)

- Sent only in the `X-Gemini-Key` header over HTTPS, kept in browser `sessionStorage` (gone when the
  tab closes). Never in URLs, request bodies that get logged, or responses.
- Backend: passed to `gemini_client.use_key()` for that job only; deleted from the job object when
  the job ends. Uvicorn access logs don't include headers; a logging filter also blanks anything
  that looks like a key (`AIza…`) as a second guard. Never written to disk or env.
- CORS: only the Vercel domain (+ localhost in dev).
- Errors in plain English: invalid key ("Google didn't accept this key. Check it was copied
  whole."), quota ("Your free Gemini quota for today is used up. Try again tomorrow, or use another
  key."), busy ("Gemini is busy right now. Try again in a minute."), site blocked (polite notice, not
  an error), server waking up ("Starting the server, this takes up to a minute the first time.").
- Tests (FastAPI TestClient + fake pipeline, no internet): the key never appears in any response,
  log line or file; missing key → 401 before any site is visited; job lifecycle; error mapping;
  CORS; result JSON matches the demo export.

## 3. Backend hosting (free tiers, checked 2026-12-10)

| Host | Free resources | Sleep | Card needed | Fit |
|---|---|---|---|---|
| **Render** (web service) | 512 MB RAM, 0.1 CPU, 750 h/month | after 15 min idle, ~1 min to wake | No | ✅ Recommended |
| Google Cloud Run | 2M requests, ~180–240k vCPU-s/month, up to 60-min requests | scales to zero, fast wake | **Yes** (billing account) | Best limits, but needs a card + more setup |
| Koyeb | 1 instance, 512 MB, 0.1 CPU | after 1 h idle, 1–5 s wake | Reported yes | OK, but the card |
| Hugging Face Spaces (Docker) | 2 CPU, 16 GB | 48 h | — | ❌ Docker Spaces now need PRO ($9/mo) |
| Fly.io / Railway | trial credit only | — | Yes | ❌ no lasting free tier |

Most figures come from third-party summaries plus the official docs where found; re-check on the
host's own page when signing up.

**Recommendation: Render.** No card, deploys from GitHub on every push like Streamlit Cloud, 512 MB
is enough without Playwright (pandas + trafilatura + google-genai). The work is mostly waiting
(1.5–2 s between page requests, Gemini rate limits), so 0.1 CPU matters little. Downsides we handle:
the ~1 min wake-up (the site pings `/api/health` as soon as someone pastes a key, and shows
"Starting the server…"), no Playwright fallback (same as the current cloud mode), wiped disk (results
kept in the browser + downloads). Defaults like the current cloud mode: 10 pages per competitor
(max 30), screen 60 (max 150).

## 4. Design direction

- Light SaaS: white page, slate greys, **one accent: indigo #4F46E5** (6.3:1 on white, passes AA for
  text), amber only for "skipped/blocked" notices. Inter font. Rounded 12 px cards, 1 px slate-200
  borders, very soft shadow. 4/8 px spacing scale, max width 1280 px.
- Plain English; tooltips on jargon (ICP, "weak signal", "inferred", "size known").
- Results page: sticky section menu on laptops; sections stack on phones; every chart has its
  numbers as text ("X of N (P%)"), so color is never the only cue; a searchable table holds every
  row with its link.
- Keyboard: every control reachable, visible focus rings, menus/tooltips from Radix (shadcn).
- Mockups: `design/mockups/welcome.html`, `results.html` (real demo data via `make_data.py`),
  screenshots in `design/mockups/screenshots/`.

## 5. Phases

- **B**: Next.js site with Welcome + demo Results (static JSON), deployed to Vercel. Python:
  `results.py` + `scripts/export_demo.py` + tests.
- **C**: FastAPI backend + wizard (4 steps) + live runs, deployed to the chosen host. API tests.
- **D**: polish, phone/keyboard/contrast check, README, Streamlit app replaced by a short "we moved"
  page linking to the new site.

## 6. Review decisions (2026-12-10, approved with fixes)

- **Backend: Render (free).** Free services lose their files on every redeploy, restart or
  spin-down and can restart at any time. So the server never keeps results or cache: when a job
  finishes, the full results JSON goes to the browser and is saved there (**IndexedDB**); "past
  analyses" live in the visitor's browser. The frontend keeps polling while a job runs (this also
  keeps the server awake); if the server restarts mid-job, the page says "The server restarted,
  please run again."
- **Data:** one frozen demo (`demo/freshdesk`, the same files the live app shows), exported by
  `scripts/export_demo.py`; a test fails if the site's copy drifts.
- **Themes:** names locked by an enum in the JSON schema; missing rows retried. Unmatched 13 → 0.
- **Design fixes:** every section = "What the data shows" (facts) + a separate "What this means
  for you" box; company size as two groups (employees / size label); "How confident" = 3-4
  plain bullets + collapsed technical details; 0-win groups are "not seen in this sample", never
  opportunities; table wraps long titles, "Read story" per row, cards on phones; phone: stacked
  takeaways header, 2x2 stat cards; footer "Built by Vishnu Vardhan" + GitHub / LinkedIn /
  portfolio; the Gemini key is checked with one tiny test call when Start is clicked.
