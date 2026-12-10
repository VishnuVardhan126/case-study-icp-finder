// Talks to the Python backend (api/main.py). The Gemini key goes only in the X-Gemini-Key
// header over HTTPS: never in a URL, never in a request body.
import { KEY_STORAGE } from "./site";

// Set NEXT_PUBLIC_API_URL on Vercel to the Render address. Without it: the local backend in
// development, and "not available yet" in production (never a localhost call from the live site).
export const API_URL = (
  process.env.NEXT_PUBLIC_API_URL || (process.env.NODE_ENV === "development" ? "http://localhost:8000" : "")
).replace(/\/$/, "");

export type ApiError = { kind: string; message: string; status?: number };

export const WAKING =
  "Starting the server. The free server sleeps when nobody uses it, so this takes up to a minute the first time.";

export function getKey(): string {
  if (typeof window === "undefined") return "";
  return sessionStorage.getItem(KEY_STORAGE) ?? "";
}

export class ApiFailure extends Error {
  constructor(public info: ApiError) {
    super(info.message);
  }
}

async function parse(res: Response): Promise<unknown> {
  const text = await res.text();
  try {
    return text ? JSON.parse(text) : {};
  } catch {
    return { kind: "error", message: "The server sent an unexpected answer. Please try again." };
  }
}

/** fetch + plain-English errors. withKey adds the Gemini key header. */
export async function api<T>(path: string, init: RequestInit & { withKey?: boolean } = {}): Promise<T> {
  const headers: Record<string, string> = { ...(init.headers as Record<string, string>) };
  if (init.body) headers["Content-Type"] = "application/json";
  if (init.withKey) headers["X-Gemini-Key"] = getKey();
  let res: Response;
  try {
    res = await fetch(API_URL + path, { ...init, headers, cache: "no-store" });
  } catch {
    throw new ApiFailure({ kind: "network", message: "Couldn't reach the server. It may be starting up: try again in a minute." });
  }
  const body = (await parse(res)) as T & Partial<ApiError>;
  if (!res.ok) {
    const detail = body as Partial<ApiError> & { detail?: unknown };
    const message =
      typeof detail.message === "string"
        ? detail.message
        : res.status === 422
          ? "Some of the details aren't valid. Check the fields and try again."
          : "Something went wrong on the server. Please try again.";
    throw new ApiFailure({ kind: detail.kind ?? "error", message, status: res.status });
  }
  return body;
}

export type Health = {
  ok: boolean;
  running: number;
  waiting: number;
  limits: { limit_default: number; limit_max: number; screen_default: number; screen_max: number; competitors_max: number };
};

/** Wake the free server. Resolves when it answers (tries for ~90 s). */
export async function wakeServer(onSlow?: () => void, tries = 30): Promise<Health> {
  const slow = setTimeout(() => onSlow?.(), 2500);
  try {
    for (let i = 0; ; i++) {
      try {
        const ctrl = new AbortController();
        const t = setTimeout(() => ctrl.abort(), 8000);
        const res = await fetch(API_URL + "/api/health", { signal: ctrl.signal, cache: "no-store" });
        clearTimeout(t);
        if (res.ok) return (await res.json()) as Health;
      } catch {
        /* still waking */
      }
      if (i >= tries) throw new ApiFailure({ kind: "network", message: "The server didn't wake up. Please try again in a minute." });
      await new Promise((r) => setTimeout(r, 3000));
    }
  } finally {
    clearTimeout(slow);
  }
}

export type Suggested = { name: string; website: string; reason: string; reachable: boolean | null };

export type JobStatus = {
  id: string;
  state: "queued" | "running" | "done" | "error" | "cancelled";
  stage: string | null;
  stages: Record<string, "waiting" | "running" | "done">;
  stage_names: Record<string, string>;
  percent: number;
  progress: { stage: string; i: number; total: number; text: string } | null;
  competitors: { slug: string; name: string; status: string; detail: string; found?: number }[];
  messages: { kind: "info" | "warning"; message: string }[];
  error: ApiError | null;
  queue_position: number;
  company: string;
  elapsed: number;
};

export type JobRequest = {
  company: string;
  website: string;
  about: string;
  competitors: { name: string; website: string }[];
  limit: number;
  mode: "relevant" | "newest";
  screen: number;
  keywords: string[];
  broad: string[];
  exclude_inferred: boolean;
};
