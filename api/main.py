"""The website's backend: a thin FastAPI layer over pipeline.py (Phase 8 step C).

    GET    /api/health                  wake-up ping + limits
    POST   /api/competitors             suggest 3-5 competitors          (needs X-Gemini-Key)
    POST   /api/keywords                relevance keywords               (needs X-Gemini-Key)
    POST   /api/jobs                    start an analysis -> {job_id}    (needs X-Gemini-Key)
    GET    /api/jobs/{id}               stage, % done, per-competitor status
    GET    /api/jobs/{id}/result        results JSON (same shape as the demo)
    GET    /api/jobs/{id}/files/{name}  report.md / report.html / case_studies.csv / charts.zip
    DELETE /api/jobs/{id}               cancel + delete files

Key rules (design/PLAN.md section 2): the Gemini key comes only in the X-Gemini-Key header,
is used for that request or job only (gemini_client.use_key), is dropped from the job when it
ends, is never written to disk, a response or a log (a log filter hides anything key-shaped).

The free host has no lasting disk and restarts at any time, so the server keeps nothing for
long: one job runs at a time (+ a short queue), each job has its own folder, deleted
JOB_TTL seconds after it ends. The browser stores the finished results.

Local run:  .venv\\Scripts\\python.exe -m uvicorn api.main:app --port 8000
"""

from __future__ import annotations

import ipaddress
import logging
import os
import queue
import re
import shutil
import socket
import sys
import threading
import time
import traceback
import uuid
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal
from urllib.parse import urlparse

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, Response
from pydantic import BaseModel, Field

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config  # noqa: E402
import gemini_client  # noqa: E402
import pipeline  # noqa: E402
import relevance  # noqa: E402
import results  # noqa: E402
from competitors import normalize_url, suggest_competitors  # noqa: E402

# --------------------------------------------------------------------------
# Settings
# --------------------------------------------------------------------------
DEFAULT_ORIGINS = "https://case-study-icp-finder.vercel.app,http://localhost:3123,http://localhost:3000"
ALLOWED_ORIGINS = [o.strip() for o in os.getenv("ALLOWED_ORIGINS", DEFAULT_ORIGINS).split(",") if o.strip()]
JOBS_ROOT = Path(os.getenv("JOBS_DIR", str(config.DATA_DIR / "api-jobs")))
JOB_TTL = int(os.getenv("JOB_TTL_SECONDS", "3600"))   # files deleted this long after a job ends
MAX_WAITING = 3                                       # jobs waiting behind the running one
MAX_COMPETITORS = 5
FILES = {"report.md": "text/markdown; charset=utf-8", "report.html": "text/html; charset=utf-8",
         "case_studies.csv": "text/csv; charset=utf-8", "charts.zip": "application/zip"}
STAGE_SPAN = {"links": (0, 10), "download": (10, 50), "ai": (50, 90), "analysis": (90, 100)}

# --------------------------------------------------------------------------
# Plain-English errors (same wording as the website's key check)
# --------------------------------------------------------------------------
MESSAGES = {
    "need_key": "A Gemini API key is needed for this step. Go back to the start page and paste your free key.",
    "invalid_key": "Google didn't accept this key. Check it was copied whole.",
    "quota": "Your free Gemini quota is used up for now. Try again tomorrow, or use another key.",
    "busy": "Gemini is busy right now. Try again in a minute.",
    "model": "This key can't use the model the site needs. Try a key made in Google AI Studio.",
    "server_busy": "The server is busy with other analyses. Please try again in a few minutes.",
    "not_found": "This analysis is no longer on the server (it restarted, or the files expired). "
                 "Please run it again.",
    "cancelled": "The analysis was cancelled.",
    "error": "Something went wrong on the server. Please try again.",
}
# Both Gemini key formats: the old "AIza..." and the newer "<2 chars>.<...>" (e.g. "AQ.Ab8...").
KEY_RE = re.compile(r"AIza[0-9A-Za-z_\-]{20,}|\b[0-9A-Za-z]{2}\.[0-9A-Za-z_\-.]{20,}")
SHAPE_RE = re.compile(r"^[0-9A-Za-z_\-.]{20,200}$")   # loose on purpose: Google decides if it's valid
HIDDEN = "[key hidden]"


def explain(e: Exception) -> tuple[str, str]:
    """(kind, message) for any error from the pipeline or Gemini. Never the raw text of
    unknown errors (it could contain anything); the pipeline's own messages are plain English."""
    if isinstance(e, config.ConfigError):
        return "need_key", MESSAGES["need_key"]
    code = getattr(e, "code", None)
    text = str(e)
    if code in (500, 502, 503, 504):
        return "busy", MESSAGES["busy"]
    if code == 429 or "quota" in text.lower():
        return "quota", MESSAGES["quota"]
    if code in (400, 401, 403):
        return "invalid_key", MESSAGES["invalid_key"]
    if "is not available" in text and "Model" in text:
        return "model", MESSAGES["model"]
    if type(e) in (ValueError, RuntimeError) and len(text) < 300 and not KEY_RE.search(text):
        return "error", text   # pipeline messages: "None of the competitors' case studies could be read..."
    return "error", MESSAGES["error"]


def fail(status: int, kind: str, message: str | None = None):
    raise HTTPException(status, {"kind": kind, "message": message or MESSAGES[kind]})


# --------------------------------------------------------------------------
# Logs never show a key
# --------------------------------------------------------------------------
class HideKeys(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        msg = record.getMessage()
        if KEY_RE.search(msg):
            record.msg, record.args = KEY_RE.sub(HIDDEN, msg), ()
        return True


def install_log_filter() -> None:
    for name in ("", "uvicorn", "uvicorn.error", "uvicorn.access", "fastapi", "api"):
        lg = logging.getLogger(name)
        if not any(isinstance(f, HideKeys) for f in lg.filters):
            lg.addFilter(HideKeys())
        for h in lg.handlers:
            if not any(isinstance(f, HideKeys) for f in h.filters):
                h.addFilter(HideKeys())


log = logging.getLogger("api")


# --------------------------------------------------------------------------
# Only public websites (no requests into the server's own network)
# --------------------------------------------------------------------------
def public_site(url: str) -> str:
    """Normalised https://host, or "" when the address is not a public website."""
    url = normalize_url(url or "")
    p = urlparse(url)
    host = (p.hostname or "").lower()
    if p.scheme not in ("http", "https") or not host or host == "localhost" or host.endswith(".local") \
            or "." not in host:
        return ""
    try:
        addrs = {ai[4][0] for ai in socket.getaddrinfo(host, None)}
    except OSError:
        return url   # can't resolve now: discovery will just fail politely later
    for a in addrs:
        ip = ipaddress.ip_address(a.split("%")[0])
        if not ip.is_global:
            return ""
    return url


# --------------------------------------------------------------------------
# Jobs
# --------------------------------------------------------------------------
class Cancelled(BaseException):
    """BaseException on purpose: the pipeline catches Exception per competitor and would
    otherwise swallow a cancel."""


@dataclass
class Job:
    id: str
    params: dict
    key: str | None
    state: str = "queued"            # queued | running | done | error | cancelled
    stage: str | None = None
    stages: dict = field(default_factory=lambda: {s: "waiting" for s in pipeline.STAGES})
    progress: dict | None = None     # {"stage", "i", "total", "text"}
    competitors: dict = field(default_factory=dict)
    messages: list = field(default_factory=list)
    error: dict | None = None
    created: float = field(default_factory=time.time)
    started: float | None = None
    finished: float | None = None
    run_dir: Path | None = None
    cancel: threading.Event = field(default_factory=threading.Event)

    @property
    def folder(self) -> Path:
        return JOBS_ROOT / self.id

    def percent(self) -> int:
        if self.state == "done":
            return 100
        if not self.stage:
            return 0
        lo, hi = STAGE_SPAN[self.stage]
        if self.stages.get(self.stage) == "done":
            return hi
        p = self.progress
        if p and p.get("stage") == self.stage and p.get("total"):
            return int(lo + (hi - lo) * min(p["i"], p["total"]) / p["total"])
        return lo

    def public(self) -> dict:
        ahead = sum(1 for j in JOBS.values() if j.state in ("queued", "running") and j.created < self.created)
        return {"id": self.id, "state": self.state, "stage": self.stage, "stages": self.stages,
                "stage_names": pipeline.STAGES, "percent": self.percent(), "progress": self.progress,
                "competitors": list(self.competitors.values()), "messages": self.messages[-20:],
                "error": self.error, "queue_position": ahead if self.state == "queued" else 0,
                "company": self.params["company"], "elapsed": round((self.finished or time.time())
                                                                    - (self.started or time.time()))}


JOBS: dict[str, Job] = {}
LOCK = threading.Lock()
QUEUE: "queue.Queue[str]" = queue.Queue()


def on_event_for(job: Job):
    def on_event(kind, **data):
        if job.cancel.is_set():
            raise Cancelled()
        if kind == "stage":
            job.stage = data["stage"]
            job.stages[data["stage"]] = "running" if data["state"] == "start" else "done"
        elif kind == "competitor":
            job.competitors[data["slug"]] = {k: data.get(k) for k in ("slug", "name", "status", "detail", "found")}
        elif kind == "progress":
            job.progress = {k: data.get(k) for k in ("stage", "i", "total", "text")}
        elif kind in ("info", "warning"):
            job.messages.append({"kind": kind, "message": data.get("message", "")})
    return on_event


def run_job(job: Job) -> None:
    job.state, job.started = "running", time.time()
    p = job.params
    try:
        with gemini_client.use_key(job.key):
            job.run_dir = pipeline.run_analysis(
                p["company"], p["competitors"], website=p["website"], about=p["about"], limit=p["limit"],
                mode=p["mode"], exclude_inferred=p["exclude_inferred"], keywords=p["keywords"] or None,
                broad=p["broad"] or None, screen=p["screen"], on_event=on_event_for(job), png=False,
                out_root=job.folder)
        job.state = "done"
    except Cancelled:
        job.state, job.error = "cancelled", {"kind": "cancelled", "message": MESSAGES["cancelled"]}
        shutil.rmtree(job.folder, ignore_errors=True)
    except Exception as e:  # noqa: BLE001 (every error becomes a plain-English message)
        kind, msg = explain(e)
        job.state, job.error = "error", {"kind": kind, "message": msg}
        log.warning("job %s failed: %s", job.id, KEY_RE.sub(HIDDEN, traceback.format_exc()))
    finally:
        job.key = None   # the key is gone the moment the job ends
        job.finished = time.time()


def worker() -> None:
    while True:
        job_id = QUEUE.get()
        job = JOBS.get(job_id)
        if job and job.state == "queued" and not job.cancel.is_set():
            run_job(job)


def janitor_once(now: float | None = None) -> None:
    now = now or time.time()
    with LOCK:
        old = [j for j in JOBS.values() if j.finished and now - j.finished > JOB_TTL]
        for j in old:
            JOBS.pop(j.id, None)
    for j in old:
        shutil.rmtree(j.folder, ignore_errors=True)


def janitor() -> None:
    while True:
        time.sleep(300)
        janitor_once()


_threads_started = False


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _threads_started
    install_log_filter()
    if not _threads_started:   # once per process (tests open the app several times)
        shutil.rmtree(JOBS_ROOT, ignore_errors=True)   # a previous process's folders: unreachable now
        threading.Thread(target=worker, daemon=True, name="icp-worker").start()
        threading.Thread(target=janitor, daemon=True, name="icp-janitor").start()
        _threads_started = True
    JOBS_ROOT.mkdir(parents=True, exist_ok=True)
    yield


app = FastAPI(title="ICP Finder API", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, allow_credentials=False,
                   allow_methods=["GET", "POST", "DELETE"], allow_headers=["Content-Type", "X-Gemini-Key"],
                   max_age=600)


@app.exception_handler(HTTPException)
async def http_error(request: Request, exc: HTTPException):
    detail = exc.detail if isinstance(exc.detail, dict) else {"kind": "error", "message": str(exc.detail)}
    return JSONResponse(detail, status_code=exc.status_code)


@app.exception_handler(Exception)
async def any_error(request: Request, exc: Exception):
    kind, msg = explain(exc)
    log.warning("request failed: %s", KEY_RE.sub(HIDDEN, traceback.format_exc()))
    return JSONResponse({"kind": kind, "message": msg}, status_code=502 if kind != "error" else 500)


def need_key(key: str | None) -> str:
    key = (key or "").strip()
    if not key:
        fail(401, "need_key")
    if not SHAPE_RE.match(key):
        fail(401, "invalid_key")
    return key


# --------------------------------------------------------------------------
# Requests
# --------------------------------------------------------------------------
Text100 = Field(min_length=1, max_length=100)


class CompanyIn(BaseModel):
    company: str = Text100
    website: str = Field("", max_length=200)
    about: str = Field("", max_length=500)


class KeywordsIn(CompanyIn):
    competitors: list[str] = Field(default_factory=list, max_length=MAX_COMPETITORS)


class CompetitorIn(BaseModel):
    name: str = Text100
    website: str = Field(min_length=3, max_length=200)


class JobIn(CompanyIn):
    competitors: list[CompetitorIn] = Field(min_length=1, max_length=MAX_COMPETITORS)
    limit: int = Field(config.APP_DEFAULT_LIMIT, ge=1, le=config.APP_MAX_LIMIT)
    mode: Literal["relevant", "newest"] = "relevant"
    screen: int = Field(config.APP_DEFAULT_SCREEN, ge=10, le=config.APP_MAX_SCREEN)
    keywords: list[str] = Field(default_factory=list, max_length=20)
    broad: list[str] = Field(default_factory=list, max_length=5)
    exclude_inferred: bool = False


# --------------------------------------------------------------------------
# Routes
# --------------------------------------------------------------------------
@app.get("/api/health")
def health():
    running = sum(j.state == "running" for j in JOBS.values())
    waiting = sum(j.state == "queued" for j in JOBS.values())
    return {"ok": True, "running": running, "waiting": waiting, "model": config.GEMINI_MODEL,
            "limits": {"limit_default": config.APP_DEFAULT_LIMIT, "limit_max": config.APP_MAX_LIMIT,
                       "screen_default": config.APP_DEFAULT_SCREEN, "screen_max": config.APP_MAX_SCREEN,
                       "competitors_max": MAX_COMPETITORS}}


@app.post("/api/competitors")
def competitors(body: CompanyIn, x_gemini_key: str | None = Header(None)):
    key = need_key(x_gemini_key)
    with gemini_client.use_key(key):
        found = suggest_competitors(body.company.strip(), body.website.strip() or None, body.about.strip() or None)
    return {"competitors": [{"name": c.name, "website": c.website, "reason": c.reason,
                             "reachable": c.reachable} for c in found]}


@app.post("/api/keywords")
def keywords(body: KeywordsIn, x_gemini_key: str | None = Header(None)):
    key = need_key(x_gemini_key)
    with gemini_client.use_key(key):
        kw = relevance.suggest_keywords(body.company.strip(), body.about.strip(), body.website.strip(),
                                        [c.strip() for c in body.competitors if c.strip()])
    return {"keywords": kw["keywords"], "broad": kw["broad"]}


@app.post("/api/jobs", status_code=202)
def start_job(body: JobIn, x_gemini_key: str | None = Header(None)):
    key = need_key(x_gemini_key)   # before any site is visited
    comps, bad = [], []
    for c in body.competitors:
        site = public_site(c.website)
        (comps.append({"name": c.name.strip(), "website": site}) if site else bad.append(c.name.strip()))
    if bad:
        fail(422, "bad_website", "These websites can't be used (they must be public web addresses): "
             + ", ".join(bad) + ".")
    with LOCK:
        if sum(j.state in ("queued", "running") for j in JOBS.values()) > MAX_WAITING:
            fail(503, "server_busy")
        job = Job(id=uuid.uuid4().hex, key=key, params={
            "company": body.company.strip(), "website": body.website.strip(), "about": body.about.strip(),
            "competitors": comps, "limit": body.limit, "mode": body.mode, "screen": body.screen,
            "keywords": [k.strip() for k in body.keywords if k.strip()],
            "broad": [k.strip() for k in body.broad if k.strip()], "exclude_inferred": body.exclude_inferred})
        JOBS[job.id] = job
    QUEUE.put(job.id)
    return {"job_id": job.id}


def get_job(job_id: str) -> Job:
    job = JOBS.get(job_id) if re.fullmatch(r"[0-9a-f]{32}", job_id or "") else None
    if not job:
        fail(404, "not_found")
    return job


@app.get("/api/jobs/{job_id}")
def job_status(job_id: str):
    return get_job(job_id).public()


def finished_dir(job: Job) -> Path:
    if job.state != "done" or not job.run_dir or not job.run_dir.exists():
        fail(409 if job.state in ("queued", "running") else 404,
             "not_ready" if job.state in ("queued", "running") else "not_found",
             "The analysis is not finished yet." if job.state in ("queued", "running") else None)
    return job.run_dir


@app.get("/api/jobs/{job_id}/result")
def job_result(job_id: str):
    job = get_job(job_id)
    d = finished_dir(job)
    files = {f: f"/api/jobs/{job.id}/files/{f}" for f in FILES if f == "charts.zip" or (d / f).exists()}
    payload = results.build_payload(d, downloads=files)
    payload["messages"] = job.messages
    return payload


@app.get("/api/jobs/{job_id}/files/{name}")
def job_file(job_id: str, name: str):
    if name not in FILES:
        fail(404, "not_found", "No such file.")
    d = finished_dir(get_job(job_id))
    data = pipeline.charts_zip(d) if name == "charts.zip" else (d / name).read_bytes()
    return Response(data, media_type=FILES[name],
                    headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.delete("/api/jobs/{job_id}")
def cancel_job(job_id: str):
    job = get_job(job_id)
    job.cancel.set()
    if job.state == "queued":
        job.state, job.key, job.finished = "cancelled", None, time.time()
        job.error = {"kind": "cancelled", "message": MESSAGES["cancelled"]}
    elif job.state in ("done", "error", "cancelled"):
        with LOCK:
            JOBS.pop(job.id, None)
        shutil.rmtree(job.folder, ignore_errors=True)
    return {"ok": True, "state": job.state}
