"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useId, useRef, useState, useSyncExternalStore } from "react";
import { api, API_URL, ApiFailure, wakeServer, WAKING, type Health, type JobRequest, type JobStatus, type Suggested } from "@/lib/api";
import { deleteRun, listRuns, saveRun, type RunSummary } from "@/lib/store";
import type { Results } from "@/lib/types";
import { Tip } from "@/components/SiteChrome";
import { KEY_STORAGE } from "@/lib/site";

const JOB_KEY = "icp.job"; // the running job's id (sessionStorage), so a reload picks it up again
const STEPS = ["Your company", "Competitors", "Settings", "Analysis"] as const;
type Row = { name: string; website: string; reason?: string; reachable?: boolean | null };

const input =
  "h-10 w-full rounded-lg border border-slate-300 bg-white px-3 text-sm outline-none placeholder:text-slate-500 focus:border-accent-500 focus:ring-4 focus:ring-accent-500/20";
const primary =
  "inline-flex h-10 items-center justify-center gap-2 rounded-lg bg-accent-600 px-5 text-sm font-medium text-white shadow-sm hover:bg-accent-700 disabled:cursor-not-allowed disabled:opacity-60";
const secondary =
  "inline-flex h-10 items-center justify-center gap-2 rounded-lg border border-slate-300 bg-white px-4 text-sm font-medium text-slate-800 hover:bg-slate-50 disabled:opacity-60";

function Spinner() {
  return (
    <svg className="h-4 w-4 animate-spin" viewBox="0 0 24 24" fill="none" aria-hidden>
      <circle cx="12" cy="12" r="9" stroke="currentColor" strokeOpacity=".25" strokeWidth="3" />
      <path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
    </svg>
  );
}

function Alert({ tone = "error", children }: { tone?: "error" | "info" | "warn"; children: React.ReactNode }) {
  const cls = {
    error: "border-red-200 bg-red-50 text-red-800",
    info: "border-accent-100 bg-accent-50 text-accent-700",
    warn: "border-amber-200 bg-amber-50 text-amber-900",
  }[tone];
  return (
    <div role={tone === "error" ? "alert" : "status"} className={`rounded-lg border px-4 py-3 text-sm ${cls}`}>
      {children}
    </div>
  );
}

function Stepper({ step }: { step: number }) {
  return (
    <ol className="flex items-center gap-2 text-xs font-medium sm:gap-3 sm:text-sm" aria-label="Steps">
      {STEPS.map((s, i) => (
        <li key={s} className="flex items-center gap-2 sm:gap-3" aria-current={i === step ? "step" : undefined}>
          <span
            className={`grid h-6 w-6 shrink-0 place-items-center rounded-full text-xs ${
              i < step ? "bg-accent-600 text-white" : i === step ? "bg-accent-50 text-accent-700 ring-2 ring-accent-600" : "bg-slate-100 text-slate-500"
            }`}
          >
            {i < step ? "✓" : i + 1}
          </span>
          <span className={`hidden sm:inline ${i === step ? "text-slate-900" : "text-slate-500"}`}>{s}</span>
          {i < STEPS.length - 1 && <span className="h-px w-4 bg-slate-300 sm:w-8" aria-hidden />}
        </li>
      ))}
    </ol>
  );
}

const noSubscribe = () => () => {};
/** A sessionStorage value: null while rendering on the server, then the stored string ("" if none). */
function useSessionValue(key: string): string | null {
  return useSyncExternalStore(noSubscribe, () => sessionStorage.getItem(key) ?? "", () => null);
}

const splitList = (s: string) =>
  s
    .split(/[,\n]/)
    .map((x) => x.trim())
    .filter(Boolean);

export function Wizard() {
  const router = useRouter();
  const id = useId();
  const storedKey = useSessionValue(KEY_STORAGE);
  const storedJob = useSessionValue(JOB_KEY); // a run still going after a page reload
  const hasKey = storedKey === null ? null : !!storedKey;
  const [stepState, setStep] = useState<number | undefined>(undefined);
  const step = stepState ?? (storedJob ? 3 : 0);
  const [health, setHealth] = useState<Health | null>(null);
  const [waking, setWaking] = useState(false);

  // step 1
  const [company, setCompany] = useState("");
  const [website, setWebsite] = useState("");
  const [about, setAbout] = useState("");
  // step 2
  const [rows, setRows] = useState<Row[]>([]);
  const [suggestedFor, setSuggestedFor] = useState("");
  // step 3
  const [limit, setLimit] = useState(10);
  const [mode, setMode] = useState<"relevant" | "newest">("relevant");
  const [screen, setScreen] = useState(60);
  const [strong, setStrong] = useState("");
  const [broad, setBroad] = useState("");
  const [kwFor, setKwFor] = useState("");
  const [excludeInferred, setExcludeInferred] = useState(false);
  // step 4
  const [jobIdState, setJobId] = useState<string | null | undefined>(undefined);
  const jobId = jobIdState === undefined ? storedJob || null : jobIdState;
  const [job, setJob] = useState<JobStatus | null>(null);
  const [saving, setSaving] = useState(false);

  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [past, setPast] = useState<RunSummary[]>([]);

  const limits = health?.limits;
  const maxComp = limits?.competitors_max ?? 5;

  // ---- start: key, wake the server, past analyses, a running job after reload ----
  useEffect(() => {
    listRuns().then(setPast).catch(() => setPast([]));
    if (!API_URL) return;
    wakeServer(() => setWaking(true))
      .then((h) => {
        setHealth(h);
        setLimit(h.limits.limit_default);
        setScreen(h.limits.screen_default);
      })
      .catch((e: ApiFailure) => setError(e.message))
      .finally(() => setWaking(false));
  }, []);

  const call = useCallback(async <T,>(label: string, fn: () => Promise<T>): Promise<T | null> => {
    setBusy(label);
    setError(null);
    try {
      return await fn();
    } catch (e) {
      setError(e instanceof ApiFailure ? e.message : "Something went wrong. Please try again.");
      return null;
    } finally {
      setBusy(null);
    }
  }, []);

  // ---- step 1 → 2: suggest competitors ----
  async function suggest() {
    const res = await call("suggest", () =>
      api<{ competitors: Suggested[] }>("/api/competitors", {
        method: "POST",
        withKey: true,
        body: JSON.stringify({ company: company.trim(), website: website.trim(), about: about.trim() }),
      }),
    );
    if (res) {
      setRows(res.competitors.slice(0, maxComp));
      setSuggestedFor(company.trim().toLowerCase());
    }
  }

  async function toStep2(e: React.FormEvent) {
    e.preventDefault();
    if (!company.trim()) return setError("Type your company's name first.");
    setStep(1);
    if (suggestedFor !== company.trim().toLowerCase()) await suggest();
  }

  // ---- step 2 → 3: keywords for "most relevant" ----
  const validRows = rows.filter((r) => r.name.trim() && r.website.trim());
  async function suggestKeywords() {
    const res = await call("keywords", () =>
      api<{ keywords: string[]; broad: string[] }>("/api/keywords", {
        method: "POST",
        withKey: true,
        body: JSON.stringify({
          company: company.trim(),
          website: website.trim(),
          about: about.trim(),
          competitors: validRows.map((r) => r.name.trim()),
        }),
      }),
    );
    if (res) {
      setStrong(res.keywords.join(", "));
      setBroad(res.broad.join(", "));
      setKwFor(company.trim().toLowerCase() + "|" + about.trim());
    }
  }

  async function toStep3() {
    if (!validRows.length) return setError("Add at least one competitor with a website.");
    if (rows.some((r) => (r.name.trim() || r.website.trim()) && !(r.name.trim() && r.website.trim())))
      return setError("Every competitor needs both a name and a website (or remove the row).");
    setRows(validRows);
    setStep(2);
    if (mode === "relevant" && kwFor !== company.trim().toLowerCase() + "|" + about.trim()) await suggestKeywords();
  }

  // ---- step 3 → 4: start the job ----
  async function start() {
    const body: JobRequest = {
      company: company.trim(),
      website: website.trim(),
      about: about.trim(),
      competitors: validRows.map((r) => ({ name: r.name.trim(), website: r.website.trim() })),
      limit,
      mode,
      screen,
      keywords: mode === "relevant" ? splitList(strong) : [],
      broad: mode === "relevant" ? splitList(broad) : [],
      exclude_inferred: excludeInferred,
    };
    const res = await call("start", () => api<{ job_id: string }>("/api/jobs", { method: "POST", withKey: true, body: JSON.stringify(body) }));
    if (res) {
      sessionStorage.setItem(JOB_KEY, res.job_id);
      setJob(null);
      setJobId(res.job_id);
      setStep(3);
    }
  }

  // ---- step 4: poll every 2 s (also keeps the free server awake) ----
  const finishing = useRef(false);
  useEffect(() => {
    if (!jobId) return;
    let stop = false;
    async function finish(st: JobStatus) {
      if (finishing.current) return;
      finishing.current = true;
      setSaving(true);
      try {
        const payload = await api<Results & { messages?: unknown }>(`/api/jobs/${jobId}/result`);
        const files: Record<string, Blob> = {};
        for (const d of payload.downloads) {
          const r = await fetch(API_URL + d.url, { cache: "no-store" });
          if (r.ok) files[d.file] = await r.blob();
        }
        await saveRun({
          id: jobId!,
          company: payload.company,
          made_at: payload.made_at,
          saved_at: Date.now(),
          n: payload.n,
          competitors: payload.competitors,
          payload,
          files,
        });
        sessionStorage.removeItem(JOB_KEY);
        api(`/api/jobs/${jobId}`, { method: "DELETE" }).catch(() => {}); // the browser has it now
        router.push(`/results/${jobId}`);
      } catch (e) {
        finishing.current = false;
        setSaving(false);
        setError(e instanceof ApiFailure ? e.message : `Couldn't save the results in this browser (${st.company}). Please run again.`);
      }
    }
    async function poll() {
      while (!stop) {
        try {
          const st = await api<JobStatus>(`/api/jobs/${jobId}`);
          if (stop) return;
          setJob(st);
          if (st.state === "done") return finish(st);
          if (st.state === "error" || st.state === "cancelled") {
            sessionStorage.removeItem(JOB_KEY);
            return;
          }
        } catch (e) {
          if (e instanceof ApiFailure && e.info.status === 404) {
            sessionStorage.removeItem(JOB_KEY);
            setJob(null);
            setError("The server restarted, so this analysis was lost. Please run it again: anything already downloaded is not saved, sorry.");
            return;
          }
          /* network hiccup: keep polling */
        }
        await new Promise((r) => setTimeout(r, 2000));
      }
    }
    poll();
    return () => {
      stop = true;
    };
  }, [jobId, router]);

  async function cancel() {
    if (!jobId) return;
    await call("cancel", () => api(`/api/jobs/${jobId}`, { method: "DELETE" }));
  }

  function backToSettings() {
    sessionStorage.removeItem(JOB_KEY);
    setJobId(null);
    setJob(null);
    setError(null);
    finishing.current = false;
    setStep(company ? 2 : 0);
  }

  // ---- render ----
  if (!API_URL) {
    return (
      <div className="mx-auto max-w-xl px-5 py-20 text-center">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">New analyses arrive in a few minutes</h1>
        <p className="mt-3 text-slate-600">The analysis server is being connected. Until then, explore the demo to see what a finished report looks like.</p>
        <div className="mt-8 flex justify-center gap-3">
          <Link href="/demo" className={primary}>
            Explore the demo
          </Link>
        </div>
      </div>
    );
  }

  if (hasKey === false) {
    return (
      <div className="mx-auto max-w-xl px-5 py-20 text-center">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900">Paste your Gemini key first</h1>
        <p className="mt-3 text-slate-600">The AI that reads the case studies runs on your own free key. It&apos;s kept only in this browser tab.</p>
        <div className="mt-8 flex justify-center gap-3">
          <Link href="/" className={primary}>
            Go to the start page
          </Link>
          <Link href="/demo" className={secondary}>
            Explore the demo
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="mx-auto w-full max-w-3xl px-5 py-10 sm:py-14">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-semibold tracking-tight text-slate-900 sm:text-3xl">New analysis</h1>
        <Stepper step={step} />
      </div>

      <div className="mt-6 space-y-3" aria-live="polite">
        {waking && !health && (
          <Alert tone="info">
            <span className="flex items-center gap-2">
              <Spinner /> {WAKING}
            </span>
          </Alert>
        )}
        {error && <Alert>{error}</Alert>}
      </div>

      <div className="mt-6 rounded-2xl border border-slate-200 bg-white p-6 shadow-card sm:p-8">
        {/* ---------------- Step 1 ---------------- */}
        {step === 0 && (
          <form onSubmit={toStep2} className="space-y-5" noValidate>
            <div>
              <h2 className="text-lg font-semibold text-slate-900">Your company</h2>
              <p className="mt-1 text-sm text-slate-500">We&apos;ll suggest your competitors, then read the case studies they publish.</p>
            </div>
            <div>
              <label htmlFor={`${id}-co`} className="block text-sm font-medium text-slate-700">
                Company name <span className="text-red-600">*</span>
              </label>
              <input id={`${id}-co`} className={`${input} mt-1.5`} value={company} onChange={(e) => setCompany(e.target.value)} maxLength={100} placeholder="e.g. Freshdesk" required />
            </div>
            <div>
              <label htmlFor={`${id}-web`} className="block text-sm font-medium text-slate-700">
                Website <span className="font-normal text-slate-500">(optional)</span>
              </label>
              <input id={`${id}-web`} className={`${input} mt-1.5`} value={website} onChange={(e) => setWebsite(e.target.value)} maxLength={200} placeholder="e.g. freshdesk.com" inputMode="url" />
            </div>
            <div>
              <label htmlFor={`${id}-about`} className="block text-sm font-medium text-slate-700">
                What you sell <span className="font-normal text-slate-500">(optional, helps a lot)</span>
              </label>
              <textarea
                id={`${id}-about`}
                className={`${input} mt-1.5 h-20 py-2`}
                value={about}
                onChange={(e) => setAbout(e.target.value)}
                maxLength={500}
                placeholder="e.g. customer service and help desk software: ticketing, live chat, self-service"
              />
              <p className="mt-1 text-xs text-slate-500">Used to find competitors and to pick the case studies about your kind of product.</p>
            </div>
            <div className="flex justify-end">
              <button type="submit" className={primary} disabled={!company.trim() || !health}>
                Find competitors
              </button>
            </div>
          </form>
        )}

        {/* ---------------- Step 2 ---------------- */}
        {step === 1 && (
          <div className="space-y-5">
            <div>
              <h2 className="text-lg font-semibold text-slate-900">Competitors</h2>
              <p className="mt-1 text-sm text-slate-500">
                Check the list: remove any that aren&apos;t real competitors, fix websites, or add your own (up to {maxComp}).
              </p>
            </div>
            {busy === "suggest" ? (
              <p className="flex items-center gap-2 text-sm text-slate-600">
                <Spinner /> Asking Gemini for {company}&apos;s competitors…
              </p>
            ) : (
              <ul className="space-y-3">
                {rows.map((r, i) => (
                  <li key={i} className="rounded-xl border border-slate-200 p-3 sm:p-4">
                    <div className="grid gap-2 sm:grid-cols-[1fr_1.3fr_auto] sm:items-center">
                      <input aria-label={`Competitor ${i + 1} name`} className={input} value={r.name} placeholder="Name" maxLength={100} onChange={(e) => setRows(rows.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))} />
                      <input
                        aria-label={`Competitor ${i + 1} website`}
                        className={input}
                        value={r.website}
                        placeholder="Website, e.g. zendesk.com"
                        maxLength={200}
                        inputMode="url"
                        onChange={(e) => setRows(rows.map((x, j) => (j === i ? { ...x, website: e.target.value, reachable: undefined } : x)))}
                      />
                      <button type="button" className={`${secondary} h-10 px-3`} onClick={() => setRows(rows.filter((_, j) => j !== i))} aria-label={`Remove ${r.name || "this competitor"}`}>
                        Remove
                      </button>
                    </div>
                    {(r.reason || r.reachable === false) && (
                      <p className="mt-2 text-xs text-slate-500">
                        {r.reason}
                        {r.reachable === false && <span className="ml-1 font-medium text-amber-700">The website didn&apos;t answer: check the address.</span>}
                      </p>
                    )}
                  </li>
                ))}
                {!rows.length && <li className="text-sm text-slate-500">No competitors yet. Add one below.</li>}
              </ul>
            )}
            <div className="flex flex-wrap gap-2">
              <button type="button" className={secondary} disabled={rows.length >= maxComp || !!busy} onClick={() => setRows([...rows, { name: "", website: "" }])}>
                Add a competitor
              </button>
              <button type="button" className={secondary} disabled={!!busy} onClick={suggest}>
                Suggest again
              </button>
            </div>
            <div className="flex justify-between gap-3 border-t border-slate-100 pt-5">
              <button type="button" className={secondary} onClick={() => setStep(0)}>
                Back
              </button>
              <button type="button" className={primary} disabled={!!busy || !validRows.length} onClick={toStep3}>
                Next: settings
              </button>
            </div>
          </div>
        )}

        {/* ---------------- Step 3 ---------------- */}
        {step === 2 && (
          <div className="space-y-6">
            <div>
              <h2 className="text-lg font-semibold text-slate-900">Settings</h2>
              <p className="mt-1 text-sm text-slate-500">
                {company} vs {validRows.map((r) => r.name).join(", ")}
              </p>
            </div>

            <fieldset>
              <legend className="text-sm font-medium text-slate-700">Which case studies to read</legend>
              <div className="mt-2 grid gap-2 sm:grid-cols-2">
                {(
                  [
                    ["relevant", "Most relevant to you", "Reads the newest pages and keeps those that match your product's keywords. Best when a competitor sells many products."],
                    ["newest", "Newest", "Simply the newest case studies. Faster, but may include other products."],
                  ] as const
                ).map(([v, label, desc]) => (
                  <label key={v} className={`cursor-pointer rounded-xl border p-3 text-sm ${mode === v ? "border-accent-600 ring-2 ring-accent-600/20" : "border-slate-200"}`}>
                    <input type="radio" name={`${id}-mode`} value={v} checked={mode === v} onChange={() => setMode(v)} className="mr-2 accent-accent-600" />
                    <span className="font-medium text-slate-900">{label}</span>
                    <span className="mt-1 block text-xs text-slate-500">{desc}</span>
                  </label>
                ))}
              </div>
            </fieldset>

            <div>
              <label htmlFor={`${id}-limit`} className="flex items-baseline justify-between text-sm font-medium text-slate-700">
                Case studies per competitor <span className="text-slate-900">{limit}</span>
              </label>
              <input id={`${id}-limit`} type="range" min={3} max={limits?.limit_max ?? 30} value={limit} onChange={(e) => setLimit(+e.target.value)} className="mt-2 w-full accent-accent-600" />
              <p className="mt-1 text-xs text-slate-500">More pages = clearer patterns, but longer runs and more of your free Gemini quota (about 1 AI call per page).</p>
            </div>

            {mode === "relevant" && (
              <div className="space-y-4 rounded-xl bg-slate-50 p-4">
                <div className="flex items-center justify-between gap-3">
                  <p className="text-sm font-medium text-slate-800">
                    <Tip word="Keywords">Pages that mention these in their title, address or tags score highest. Strong = your product and its features; broad = the plain job it does.</Tip>
                  </p>
                  <button type="button" className={`${secondary} h-8 px-3 text-xs`} disabled={!!busy} onClick={suggestKeywords}>
                    {busy === "keywords" ? <Spinner /> : null} Suggest
                  </button>
                </div>
                <div>
                  <label htmlFor={`${id}-strong`} className="text-xs font-medium text-slate-600">
                    Strong (comma-separated)
                  </label>
                  <input id={`${id}-strong`} className={`${input} mt-1`} value={strong} onChange={(e) => setStrong(e.target.value)} placeholder="help desk, ticketing, live chat" />
                </div>
                <div>
                  <label htmlFor={`${id}-broad`} className="text-xs font-medium text-slate-600">
                    Broad (1-2 plain words)
                  </label>
                  <input id={`${id}-broad`} className={`${input} mt-1`} value={broad} onChange={(e) => setBroad(e.target.value)} placeholder="support" />
                </div>
                <div>
                  <label htmlFor={`${id}-screen`} className="flex items-baseline justify-between text-xs font-medium text-slate-600">
                    Pages to look through per competitor <span className="text-slate-900">{screen}</span>
                  </label>
                  <input id={`${id}-screen`} type="range" min={20} max={limits?.screen_max ?? 150} step={10} value={screen} onChange={(e) => setScreen(+e.target.value)} className="mt-1 w-full accent-accent-600" />
                </div>
              </div>
            )}

            <label className="flex items-start gap-2 text-sm text-slate-700">
              <input type="checkbox" checked={excludeInferred} onChange={(e) => setExcludeInferred(e.target.checked)} className="mt-0.5 accent-accent-600" />
              <span>
                Leave out case studies whose industry is only <Tip word="inferred">The page never names an industry, so the AI picked one from what the company does.</Tip>
              </span>
            </label>

            <p className="text-xs text-slate-500">
              Takes about {Math.max(2, Math.round((validRows.length * limit * 7) / 60))}-{Math.max(4, Math.round((validRows.length * (limit * 9 + (mode === "relevant" ? screen * 2 : 0))) / 60))} minutes: we wait
              between page visits to be polite, and the AI reads each page. Keep this tab open.
            </p>

            <div className="flex justify-between gap-3 border-t border-slate-100 pt-5">
              <button type="button" className={secondary} onClick={() => setStep(1)}>
                Back
              </button>
              <button type="button" className={primary} disabled={!!busy || (mode === "relevant" && !splitList(strong).length)} onClick={start}>
                {busy === "start" && <Spinner />} Start analysis
              </button>
            </div>
          </div>
        )}

        {/* ---------------- Step 4 ---------------- */}
        {step === 3 && (
          <div className="space-y-6">
            <div className="flex flex-wrap items-baseline justify-between gap-2">
              <h2 className="text-lg font-semibold text-slate-900">{job?.company ? `Analysing ${job.company}'s competitors` : "Analysis"}</h2>
              {job && <span className="text-xs text-slate-500">{Math.floor(job.elapsed / 60)} min {job.elapsed % 60} s</span>}
            </div>

            {!job && !error && (
              <p className="flex items-center gap-2 text-sm text-slate-600">
                <Spinner /> Connecting…
              </p>
            )}

            {job && (
              <>
                {job.state === "queued" && (
                  <Alert tone="info">
                    Waiting for {job.queue_position} other {job.queue_position === 1 ? "analysis" : "analyses"} to finish. The free server runs one at a time.
                  </Alert>
                )}
                <div>
                  <div className="flex justify-between text-sm">
                    <span className="font-medium text-slate-800">{job.stage ? job.stage_names[job.stage] : "Starting"}</span>
                    <span className="text-slate-500">{job.percent}%</span>
                  </div>
                  <div className="mt-2 h-2 overflow-hidden rounded-full bg-slate-100" role="progressbar" aria-valuenow={job.percent} aria-valuemin={0} aria-valuemax={100} aria-label="Progress">
                    <div className="h-full rounded-full bg-accent-600 transition-all duration-700" style={{ width: `${job.percent}%` }} />
                  </div>
                  {job.progress?.text && job.state === "running" && <p className="mt-2 truncate text-xs text-slate-500">{job.progress.text}</p>}
                </div>

                <ol className="grid gap-2 sm:grid-cols-4">
                  {Object.entries(job.stage_names).map(([k, label]) => {
                    const s = job.stages[k];
                    return (
                      <li key={k} className={`rounded-lg border px-3 py-2 text-xs ${s === "done" ? "border-emerald-200 bg-emerald-50 text-emerald-800" : s === "running" ? "border-accent-200 bg-accent-50 text-accent-700" : "border-slate-200 text-slate-500"}`}>
                        <span className="flex items-center gap-1.5 font-medium">
                          {s === "done" ? "✓" : s === "running" ? <Spinner /> : "·"} {label}
                        </span>
                      </li>
                    );
                  })}
                </ol>

                {job.competitors.length > 0 && (
                  <div className="overflow-hidden rounded-xl border border-slate-200">
                    <table className="w-full text-left text-sm">
                      <thead className="bg-slate-50 text-xs text-slate-500">
                        <tr>
                          <th className="px-3 py-2 font-medium">Competitor</th>
                          <th className="px-3 py-2 font-medium">Status</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-slate-100">
                        {job.competitors.map((c) => (
                          <tr key={c.slug}>
                            <td className="px-3 py-2 align-top font-medium text-slate-800">{c.name}</td>
                            <td className={`px-3 py-2 text-slate-600 ${c.status === "blocked" ? "text-amber-800" : ""}`}>
                              <span className="font-medium">{c.status}</span>
                              {c.detail && <span className="block text-xs text-slate-500">{c.detail}</span>}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}

                {job.messages.filter((m) => m.kind === "warning").map((m, i) => (
                  <Alert key={i} tone="warn">
                    {m.message}
                  </Alert>
                ))}

                {job.state === "error" && job.error && <Alert>{job.error.message}</Alert>}
                {job.state === "cancelled" && <Alert tone="info">The analysis was cancelled.</Alert>}
                {saving && (
                  <p className="flex items-center gap-2 text-sm text-slate-600">
                    <Spinner /> Saving the results in this browser…
                  </p>
                )}
              </>
            )}

            <div className="flex justify-between gap-3 border-t border-slate-100 pt-5">
              {job && (job.state === "queued" || job.state === "running") ? (
                <button type="button" className={secondary} disabled={busy === "cancel"} onClick={cancel}>
                  Cancel
                </button>
              ) : (
                <button type="button" className={secondary} onClick={backToSettings}>
                  Back to settings
                </button>
              )}
              <p className="self-center text-xs text-slate-500">Keep this tab open. The results are saved in this browser.</p>
            </div>
          </div>
        )}
      </div>

      {/* Past analyses (this browser only) */}
      {step === 0 && past.length > 0 && (
        <section className="mt-10" aria-labelledby={`${id}-past`}>
          <h2 id={`${id}-past`} className="text-sm font-semibold text-slate-900">
            Your past analyses <span className="font-normal text-slate-500">(saved in this browser only)</span>
          </h2>
          <ul className="mt-3 divide-y divide-slate-100 rounded-xl border border-slate-200 bg-white">
            {past.map((r) => (
              <li key={r.id} className="flex items-center justify-between gap-3 px-4 py-3 text-sm">
                <Link href={`/results/${r.id}`} className="min-w-0 font-medium text-slate-800 hover:text-accent-700">
                  <span className="block truncate">
                    {r.company} vs {r.competitors.join(", ")}
                  </span>
                  <span className="text-xs font-normal text-slate-500">
                    {r.n} case studies · {new Date(r.saved_at).toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" })}
                  </span>
                </Link>
                <button
                  type="button"
                  className="shrink-0 rounded-md px-2 py-1 text-xs text-slate-500 hover:bg-slate-50 hover:text-red-700"
                  onClick={async () => {
                    if (!window.confirm(`Delete the ${r.company} analysis from this browser? This can't be undone.`)) return;
                    await deleteRun(r.id);
                    setPast(await listRuns());
                  }}
                  aria-label={`Delete the ${r.company} analysis`}
                >
                  Delete
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
