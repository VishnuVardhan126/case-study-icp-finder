"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useId, useState } from "react";
import { API_URL } from "@/lib/api";
import { checkGeminiKey } from "@/lib/gemini";
import { KEY_STORAGE } from "@/lib/site";

export function KeyCard() {
  const router = useRouter();
  const id = useId();
  const [key, setKey] = useState("");
  const [show, setShow] = useState(false);
  const [state, setState] = useState<{ status: "idle" | "checking" | "error"; message?: string }>({ status: "idle" });

  async function start(e: React.FormEvent) {
    e.preventDefault();
    setState({ status: "checking" });
    if (API_URL) fetch(API_URL + "/api/health", { cache: "no-store" }).catch(() => {}); // wake the free server early
    const res = await checkGeminiKey(key);
    if (!res.ok) {
      setState({ status: "error", message: res.message });
      return;
    }
    sessionStorage.setItem(KEY_STORAGE, key.trim());
    router.push("/new");
  }

  const errorId = `${id}-error`;
  const checking = state.status === "checking";
  return (
    <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-[0_8px_30px_rgba(16,24,40,.06)] sm:p-7">
      <h2 className="text-lg font-semibold text-slate-900">Paste your free Gemini API key to start</h2>
      <p className="mt-1 text-sm text-slate-500">The AI that reads the case studies runs on your own free Google key.</p>

      <form onSubmit={start} noValidate>
        <label htmlFor={`${id}-key`} className="mt-5 block text-sm font-medium text-slate-700">
          Gemini API key
        </label>
        <div className="mt-1.5 flex gap-2">
          <div className="relative flex-1">
            <input
              id={`${id}-key`}
              type={show ? "text" : "password"}
              autoComplete="off"
              spellCheck={false}
              placeholder="Paste your key"
              value={key}
              onChange={(e) => {
                setKey(e.target.value);
                if (state.status === "error") setState({ status: "idle" });
              }}
              aria-invalid={state.status === "error"}
              aria-describedby={state.status === "error" ? errorId : `${id}-privacy`}
              className={`h-11 w-full rounded-lg border px-3.5 pr-10 text-sm outline-none placeholder:text-slate-400 focus:ring-4 ${
                state.status === "error"
                  ? "border-red-400 focus:border-red-500 focus:ring-red-500/15"
                  : "border-slate-300 focus:border-accent-500 focus:ring-accent-500/20"
              }`}
            />
            <button
              type="button"
              onClick={() => setShow((s) => !s)}
              aria-label={show ? "Hide key" : "Show key"}
              aria-pressed={show}
              className="absolute right-2.5 top-1/2 -translate-y-1/2 rounded text-slate-400 hover:text-slate-600"
            >
              <svg className="h-5 w-5" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" aria-hidden>
                <path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12Z" />
                <circle cx="12" cy="12" r="3" />
                {show && <path d="M3 3l18 18" />}
              </svg>
            </button>
          </div>
          <button
            type="submit"
            disabled={checking}
            className="flex h-11 min-w-[5.5rem] items-center justify-center gap-2 rounded-lg bg-accent-600 px-5 text-sm font-medium text-white shadow-sm hover:bg-accent-700 focus:outline-none focus:ring-4 focus:ring-accent-500/30 disabled:cursor-wait disabled:opacity-80"
          >
            {checking ? (
              <>
                <svg className="h-4 w-4 animate-spin" viewBox="0 0 24 24" fill="none" aria-hidden>
                  <circle cx="12" cy="12" r="9" stroke="currentColor" strokeOpacity=".3" strokeWidth="3" />
                  <path d="M21 12a9 9 0 0 0-9-9" stroke="currentColor" strokeWidth="3" strokeLinecap="round" />
                </svg>
                Checking
              </>
            ) : (
              "Start"
            )}
          </button>
        </div>
        <div aria-live="polite">
          {state.status === "error" && (
            <p id={errorId} className="mt-2 flex items-start gap-1.5 text-sm text-red-700">
              <svg className="mt-0.5 h-4 w-4 shrink-0" viewBox="0 0 20 20" fill="currentColor" aria-hidden>
                <path fillRule="evenodd" d="M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0Zm-8-5a1 1 0 0 1 1 1v4a1 1 0 1 1-2 0V6a1 1 0 0 1 1-1Zm0 10a1 1 0 1 0 0-2 1 1 0 0 0 0 2Z" />
              </svg>
              {state.message}
            </p>
          )}
          {checking && <p className="sr-only">Checking your key with Google…</p>}
        </div>
      </form>

      <p id={`${id}-privacy`} className="mt-2 flex items-start gap-1.5 text-xs leading-relaxed text-slate-500">
        <svg className="mt-px h-3.5 w-3.5 shrink-0" viewBox="0 0 20 20" fill="currentColor" aria-hidden>
          <path fillRule="evenodd" d="M10 2a4 4 0 0 0-4 4v2H5a1 1 0 0 0-1 1v8a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1V9a1 1 0 0 0-1-1h-1V6a4 4 0 0 0-4-4Zm2 6V6a2 2 0 1 0-4 0v2h4Z" />
        </svg>
        Kept only in this browser tab. Start makes one tiny test call to Google to check it. During an analysis our server uses it in memory, then forgets it: never saved or logged.
      </p>

      <details open className="group mt-5 rounded-xl bg-slate-50 px-4 py-3">
        <summary className="flex cursor-pointer list-none items-center justify-between text-sm font-medium text-slate-800">
          How to get a free key (30 seconds)
          <svg className="h-4 w-4 text-slate-400 transition group-open:rotate-180" viewBox="0 0 20 20" fill="currentColor" aria-hidden>
            <path fillRule="evenodd" d="M5.2 7.2a1 1 0 0 1 1.4 0L10 10.6l3.4-3.4a1 1 0 1 1 1.4 1.4l-4.1 4.1a1 1 0 0 1-1.4 0L5.2 8.6a1 1 0 0 1 0-1.4Z" />
          </svg>
        </summary>
        <ol className="mt-3 space-y-2 text-sm text-slate-600">
          {[
            <>
              Open{" "}
              <a href="https://aistudio.google.com/apikey" target="_blank" rel="noopener noreferrer" className="font-medium text-accent-600 hover:underline">
                aistudio.google.com/apikey
              </a>{" "}
              and sign in with Google.
            </>,
            <>
              Click <b className="font-medium text-slate-800">Create API key</b>. No credit card needed.
            </>,
            <>Copy the key and paste it above.</>,
          ].map((t, i) => (
            <li key={i} className="flex gap-3">
              <span className="grid h-5 w-5 shrink-0 place-items-center rounded-full bg-white text-xs font-semibold text-slate-700 ring-1 ring-slate-200">
                {i + 1}
              </span>
              <span>{t}</span>
            </li>
          ))}
        </ol>
      </details>

      <div className="my-5 flex items-center gap-3 text-xs text-slate-400">
        <span className="h-px flex-1 bg-slate-200" />
        or
        <span className="h-px flex-1 bg-slate-200" />
      </div>
      <Link
        href="/demo"
        className="flex h-11 items-center justify-center gap-2 rounded-lg border border-slate-300 bg-white text-sm font-medium text-slate-800 hover:bg-slate-50 focus:outline-none focus:ring-4 focus:ring-slate-200"
      >
        Explore the demo <span className="text-slate-500">(no key needed)</span>
        <svg className="h-4 w-4" viewBox="0 0 20 20" fill="currentColor" aria-hidden>
          <path fillRule="evenodd" d="M7.3 4.3a1 1 0 0 1 1.4 0l5 5a1 1 0 0 1 0 1.4l-5 5a1 1 0 0 1-1.4-1.4L11.6 10 7.3 5.7a1 1 0 0 1 0-1.4Z" />
        </svg>
      </Link>
    </div>
  );
}
