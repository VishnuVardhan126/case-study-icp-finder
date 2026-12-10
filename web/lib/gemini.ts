import { SITE } from "./site";

export type KeyCheck =
  | { ok: true }
  | { ok: false; kind: "empty" | "format" | "invalid" | "denied" | "quota" | "model" | "busy" | "network"; message: string };

const MESSAGES = {
  empty: "Paste your Gemini API key first.",
  format: "That doesn't look like a Gemini key. Copy the whole key from Google AI Studio, with no spaces.",
  invalid: "Google didn't accept this key. Check it was copied whole.",
  denied: "This key can't use Gemini. Create one at aistudio.google.com/apikey and try again.",
  quota: "Your free Gemini quota is used up for now. Try again tomorrow, or use another key.",
  model: `This key can't use the model ${SITE.geminiModel}. Try a key made in Google AI Studio.`,
  busy: "Gemini is busy right now, so the key couldn't be checked. Try again in a minute.",
  network: "Couldn't reach Google to check the key. Check your internet connection and try again.",
} as const;

const fail = (kind: keyof typeof MESSAGES): KeyCheck => ({ ok: false, kind, message: MESSAGES[kind] });

/** Quick local check before any request. */
export function keyShapeError(raw: string): KeyCheck | null {
  const key = raw.trim();
  if (!key) return fail("empty");
  // Both formats: the older "AIza..." and the newer "AQ.Ab8..." keys. Google decides if it's valid.
  if (!/^[0-9A-Za-z_.-]{20,200}$/.test(key)) return fail("format");
  return null;
}

/**
 * One tiny test call (a 1-word answer) so a wrong key fails here, on the welcome page,
 * not minutes into an analysis. The key goes in a header straight to Google over HTTPS:
 * never in a URL, never to our server for this check.
 */
export async function checkGeminiKey(raw: string, fetcher: typeof fetch = fetch): Promise<KeyCheck> {
  const shape = keyShapeError(raw);
  if (shape) return shape;
  const url = `https://generativelanguage.googleapis.com/v1beta/models/${SITE.geminiModel}:generateContent`;
  let res: Response;
  try {
    res = await fetcher(url, {
      method: "POST",
      headers: { "Content-Type": "application/json", "x-goog-api-key": raw.trim() },
      body: JSON.stringify({
        contents: [{ parts: [{ text: "Reply with the single word OK." }] }],
        generationConfig: { maxOutputTokens: 8, temperature: 0 },
      }),
    });
  } catch {
    return fail("network");
  }
  if (res.ok) return { ok: true };
  let reason = "";
  try {
    const body = await res.json();
    reason = JSON.stringify(body?.error ?? "");
  } catch {
    /* no JSON body */
  }
  if (res.status === 400 && /API_KEY_INVALID|API key not valid/i.test(reason)) return fail("invalid");
  if (res.status === 400) return fail("invalid");
  if (res.status === 401 || res.status === 403) return fail("denied");
  if (res.status === 404) return fail("model");
  if (res.status === 429) return fail("quota");
  return fail("busy");
}
