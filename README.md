# Case Study ICP Finder

**Type your company name. Find out which companies buy from your competitors, and why, from the competitors' own public case studies.**

**▶ Live site: [case-study-icp-finder.vercel.app](https://case-study-icp-finder.vercel.app)** · the [demo report](https://case-study-icp-finder.vercel.app/demo) needs no sign-up and no API key. New analyses run on your own free Gemini key.

![The demo report: who Freshdesk's competitors win](docs/screenshots/web-2-results.png)

---

## The problem

> "My manager asks me to find new clients. Which companies actually buy from our competitors, and why?"

The answer is already public. Every B2B company publishes customer stories: *"How Acme cut response times by 40% with Zendesk"*. But there are hundreds of them per competitor, spread over many pages. Nobody has time to read them all and count.

This tool reads them for you. It finds your competitors, collects their customer stories, pulls out **who** the customer is (industry, size, region, buyer), **why** they bought (problem, trigger, the tool they left) and **what** changed (results). Then it turns all of that into charts and an ICP (Ideal Customer Profile) report. Every number links back to the story it came from.

It works for any B2B industry, not just one company.

## How it works

```mermaid
flowchart LR
    A[Your company] --> B[Competitors<br/>suggested by AI,<br/>you edit the list]
    B --> C[Sitemap links<br/>robots.txt + sitemap.xml]
    C --> D[Relevant pages<br/>scored on your keywords]
    D --> E[Clean text<br/>menus and footers removed]
    E --> F[Gemini extraction<br/>one JSON per story]
    F --> G[Validation in code<br/>quotes, numbers, sizes, names]
    G --> H[Charts + ICP report<br/>Markdown, PDF, HTML, CSV]
```

1. **Competitors:** Gemini suggests 3–5 competitors. You remove or add some.
2. **Links:** the tool reads each competitor's `robots.txt` and sitemaps and keeps only customer-story URLs (`/customers/…`, `/case-studies/…`). Blog posts, pricing pages, other languages and listing pages are filtered out, each with a reason.
3. **Relevant pages:** big competitors sell many products. HubSpot publishes stories about marketing, sales *and* support. So the tool scores pages on keywords from "what you sell" and keeps the best ones (30 per competitor in the demo).
4. **Clean text:** downloads each page politely and keeps the story text, plus the tags and stat boxes at the top of the page ("Enterprise", "Industry: Retail", "~$100K saved").
5. **Extraction:** Gemini turns each story into fixed fields. If the page doesn't say something, the answer is `unknown`. It never guesses.
6. **Validation:** code checks everything the AI returned (next sections).
7. **Report:** pandas does all the counting, then Plotly draws the charts. Gemini only writes the sentences, and code checks every number in them.

## Results: Freshdesk example

Freshdesk (help desk software) vs **Zendesk, Intercom, HubSpot and ServiceNow**: **88 public case studies** read (ServiceNow blocks automated visitors, so it was skipped).

**Top findings** (always shown as *X of N*, never a bare percent):

- **Software & SaaS** companies are the most common customers: **26 of 88 (30%)**, then Financial Services & Fintech 16 of 88 (18%).
- The buyer is usually in **Support**: **37 of 88 (42%)**, most often at **Manager / Lead** level: 25 of 88 (28%).
- **Efficiency / automation** is the most common result: **61 of 88 (69%)** of stories.
- The most common problem before buying: **fragmented systems and silos**, 32 of 88 (36%).
- Company size is stated in only **45 of 88 (51%)** stories, so the report flags size advice as thin.

**4 customers switched away from Freshdesk** to a competitor. These are the warmest leads for a sales team, because the stories explain why they left:

| Customer | Won by | Switched from (page's words) | Industry | Story |
|---|---|---|---|---|
| Camplify | HubSpot | Freshdesk and Zendesk | Travel, Hospitality & Food | [open](https://www.hubspot.com/case-studies/camplify) |
| ISSA | HubSpot | Freshdesk | Education | [open](https://www.hubspot.com/case-studies/issa-customer-agent) |
| Oolio | HubSpot | Zoho, Zendesk, ConnectWise, Freshdesk | Software & SaaS | [open](https://www.hubspot.com/case-studies/oolio) |
| Riverside Insights | HubSpot | NetSuite, Zendesk, Freshdesk, Tableau, Excel | Education | [open](https://www.hubspot.com/case-studies/riverside-insights-unified-crm) |

15 more stories show customers moving between the competitors themselves (for example, 7 Intercom customers who left Zendesk).

The full report, charts and data are in the [live demo](https://case-study-icp-finder.vercel.app/demo) and in [`demo/freshdesk/`](demo/freshdesk/) ([report.md](demo/freshdesk/report.md)).

| Who they win | Switch stories | New analysis | Phone |
|---|---|---|---|
| ![Who they win](docs/screenshots/web-3-who-they-win.png) | ![Switch stories](docs/screenshots/web-4-switch-stories.png) | ![New analysis](docs/screenshots/web-5-new-analysis.png) | ![Phone](docs/screenshots/web-6-phone.png) |

## The website

```mermaid
flowchart LR
    U[Browser<br/>your Gemini key stays here] -->|key check| G[Google Gemini]
    U -->|start a job, key in a header| W[Next.js site<br/>Vercel]
    U -->|poll progress| A[FastAPI backend<br/>Render, free]
    A -->|reads public case studies| S[Competitors' websites]
    A -->|extraction + report text| G
    A -->|finished results JSON| U
    U --> I[(Your past analyses<br/>IndexedDB in the browser)]
```

- **Frontend:** Next.js (App Router, TypeScript, Tailwind) on Vercel. A welcome page with a key check, the demo report, a 4-step wizard (company → competitors → settings → analysis) and saved results.
- **Backend:** FastAPI on Render's free plan, a thin layer over the same Python pipeline. One job at a time plus a queue of 3. Each job's folder is deleted an hour after it ends.
- **Your key:** kept in the browser tab only (`sessionStorage`). It is checked with one tiny call straight from the browser to Google, then sent to the backend in a header for each job and dropped when the job ends. It is never saved or logged, and the server has no key of its own.
- **Your results:** a free server can restart at any time and loses its files, so finished results (and the download files) are saved in your own browser. "Past analyses" are only visible to you.
- **Checked for:** phones (390 px, no sideways scrolling), keyboard use (a focus ring on every stop) and colour contrast (axe-core: 0 issues on every page).

The original Streamlit app ([`app.py`](app.py)) still runs locally. The old Streamlit Cloud address now only points to the website.

## How I made the AI trustworthy

An AI that reads 88 web pages will make mistakes. The rule here: **the AI extracts and writes, code checks.** Every check below was added because of a mistake it really caught on real data.

| What went wrong | How it was caught | The fix |
|---|---|---|
| **Wrong size bands.** Gemini put companies in the wrong employee band (Sealy, Finalsite, Unéo, Mimecast). | Gemini must quote the sentence the size comes from. Code reads the number in that quote ("700+", "over 7,000", "12k") and computes the band again. | The band computed by code wins, and a note says so. No quote means size `unknown`. |
| **Team size used as company size.** "60 support team members" became a 51–200 company (BGL, Deputy). | Quotes about one team (agents, reps, support team) are detected. | Size becomes `unknown`. |
| **A prompt example leaked into the data.** My prompt used one customer's "~$100K saved" as an example. Gemini then put "$100K" into a *different* customer's results (Sandler). | Every number in a result must appear on that customer's own page. | Real customer values were removed from the prompt. Numbers not on the page are deleted, with a note. |
| **Customer named in the wrong group.** The report text said "5000+ size segment (Envoy)", but Envoy has 51–200 employees. | A name check: each customer named in the AI's text must belong to the group named just before it. | Wrong pairs get flagged "⚠️ not in that group". The prompt now puts customers only right after their own group. |
| **"You win" framing.** The report said "You win most often in…", but these are the *competitors'* wins. | Reading the output by hand. | The prompt now says plainly that these are competitors' customers. Top findings must be facts only; advice words are flagged. |
| **Typos in names.** The AI wrote "3Commars" 9 times for the customer **3Commas**. | Names in the text are compared with the real customer list (≥ 85% alike). | Corrected automatically. Each fix is listed in the report's "How confident is this" section. |
| **A scraper bug hid page headers.** The text cleaner dropped the tags and stat boxes at the top of all 60 HubSpot and Intercom pages: industry, size, region, the buyer's job title, the headline results. | I checked 5 rows by hand against the pages. | A separate header reader. Unknown regions went from 36% to 15%, unknown job titles from 8% to 0%. |

Also always on:

- **Evidence quotes:** industry, size and results each come with a quote, and code checks that the quote is really on the page.
- **Honest counts:** always *X of N (%)*; `unknown` is its own bar in every chart; fewer than 5 stories is labelled *weak signal*.
- **Number check on the AI's sentences:** every "X of N" must match the tables. Wrong percents are corrected; any other number not in the data is flagged.
- **Not-a-case-study filter:** Gemini also says whether the page is really a customer story. Pages that aren't, and vendors' stories about themselves, are listed as skipped, with the reason.

## Ethics

- **Public pages only.** It reads `robots.txt` and never opens a page it disallows.
- **Polite:** one request every 1.5–2 seconds per site, with a clear User-Agent that names the project. Everything is cached, so a page is downloaded only once.
- **Blocks are respected.** ServiceNow blocks automated visitors, so the tool notes it and moves on. No CAPTCHA solving, no hiding that it is a bot, no tricks to get past protection.
- **No scraped pages are published.** The full page text stays on my computer (git-ignored). This repo has only the extracted facts, short evidence quotes and links back to each original story.

## Known limits and ideas

**Limits**

- **About 30 stories per competitor** (by default) for each analysis. It's a sample, not every customer.
- **Company size is unknown for about half the stories** (45 of 88 known). Many pages simply don't say, and the tool won't guess. Intercom, for example, shows no size tags at all.
- **Relevance needs reading many pages.** To find the support stories among HubSpot's 428, it has to download and score them all. Oolio, one of the 4 "switched from Freshdesk" stories, is only #259 by date.
- **Gemini free tier:** a few requests per minute and a daily limit. Long runs can pause; everything is cached, so a re-run continues where it stopped.
- **Online version:** 10 pages per competitor by default (max 30) and up to 150 pages screened, no browser fallback for JavaScript-heavy sites, and the PDF comes from your browser's print (the demo has a ready-made PDF). The free server sleeps when unused, so the first request can take about a minute. Run it locally for full runs.

**Ideas**

- Use competitors' own filter pages (`/customers?industry=retail`) to pick stories by industry, instead of reading hundreds.
- Export target accounts to a CRM (HubSpot / Salesforce CSV), with the matching story as the talking point.
- More competitors per run, and tracking how their wins change over time.

## Tech stack

- **Website:** **Next.js 16** (App Router, TypeScript, Tailwind CSS 4) on **Vercel**; **FastAPI** backend on **Render**
- **Python 3.13**, **pandas** (all counting), **Plotly** (charts), **Streamlit** (the original local app)
- **Google Gemini** (free tier, `google-genai` SDK, structured JSON output, temperature 0)
- **requests + BeautifulSoup + lxml** (sitemaps, links), **trafilatura** (clean story text)
- **Playwright** (optional: fallback for JavaScript pages, chart PNGs, PDF report)
- **unittest**: 155 tests, no internet or API key needed

## Run it locally

You need Python 3.11+ and a free Gemini API key from [aistudio.google.com/apikey](https://aistudio.google.com/apikey). The demo works without a key.

```bash
git clone https://github.com/VishnuVardhan126/case-study-icp-finder.git
cd case-study-icp-finder
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

cp .env.example .env              # Windows: copy .env.example .env, then put your key in it
streamlit run app.py
```

Optional, for JavaScript-heavy sites, chart PNGs and the PDF report:

```bash
pip install -r requirements-browser.txt
python -m playwright install chromium
```

To run the website locally instead (two terminals; Node.js 20+):

```bash
python -m uvicorn api.main:app --port 8000      # backend
cd web && npm install && npm run dev           # site on http://localhost:3000 (uses the local backend)
```

Each step also runs on its own from the command line, for example `python discover_urls.py zendesk.com`, `python scraper.py zendesk --limit 10`, `python extractor.py zendesk`, `python report.py "Freshdesk" zendesk`.

## Run the tests

```bash
python -m unittest discover -s tests -v
```

They use saved examples and a fake Gemini, so they need no internet and no API key.

## License

[MIT](LICENSE)
