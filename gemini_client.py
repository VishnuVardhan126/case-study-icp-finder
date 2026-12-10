"""One small wrapper around the Gemini API (google-genai SDK).

Every AI call in the project goes through `generate_json`, so rate limiting,
retries and JSON parsing live in one place.
"""

import random
import time
from contextlib import contextmanager
from contextvars import ContextVar

from google import genai
from google.genai import errors, types
from pydantic import BaseModel

import config

_clients: dict[str, genai.Client] = {}   # in memory only, one per key
_last_call = 0.0
# A key pasted in the app's sidebar. Set only inside `with use_key(...)`, so it
# belongs to that one browser session (Streamlit runs each session in its own
# thread). Never written to disk, the environment or a log.
_session_key: ContextVar[str | None] = ContextVar("gemini_session_key", default=None)

# HTTP codes worth retrying: rate limit (429) and temporary server trouble.
RETRYABLE = {429, 500, 502, 503, 504}


@contextmanager
def use_key(key: str | None):
    """Use this key for every Gemini call inside the block (falls back to .env when empty)."""
    token = _session_key.set((key or "").strip() or None)
    try:
        yield
    finally:
        _session_key.reset(token)


def has_key() -> bool:
    return bool(_session_key.get() or config.GEMINI_API_KEY)


def get_client() -> genai.Client:
    key = _session_key.get() or config.require_api_key()
    if key not in _clients:
        _clients[key] = genai.Client(api_key=key)
    return _clients[key]


def _wait_for_rate_limit() -> None:
    """Keep a minimum gap between calls so the free tier doesn't block us."""
    global _last_call
    gap = time.monotonic() - _last_call
    if gap < config.GEMINI_MIN_SECONDS_BETWEEN_CALLS:
        time.sleep(config.GEMINI_MIN_SECONDS_BETWEEN_CALLS - gap)
    _last_call = time.monotonic()


def generate_json(prompt: str, schema: type[BaseModel], temperature: float = 0.2) -> BaseModel:
    """Ask Gemini for JSON that matches `schema` and return it as a Pydantic object.

    Retries with exponential backoff (2s, 4s, 8s, ... plus jitter) on rate
    limits and server errors.
    """
    client = get_client()
    gen_config = types.GenerateContentConfig(
        response_mime_type="application/json",
        response_schema=schema,
        temperature=temperature,
    )

    for attempt in range(config.GEMINI_MAX_RETRIES + 1):
        _wait_for_rate_limit()
        try:
            response = client.models.generate_content(
                model=config.GEMINI_MODEL, contents=prompt, config=gen_config
            )
            if response.parsed is not None:
                return response.parsed
            # Fallback: the SDK couldn't parse it, so validate the raw text ourselves.
            return schema.model_validate_json(response.text or "")
        except errors.APIError as e:
            if e.code == 404:
                raise RuntimeError(
                    f"Model '{config.GEMINI_MODEL}' is not available ({e.message}). Run "
                    "`python gemini_client.py` to list the models your key can use, "
                    "then set GEMINI_MODEL in .env."
                ) from e
            if e.code not in RETRYABLE or attempt == config.GEMINI_MAX_RETRIES:
                raise
            wait = 2 ** (attempt + 1) + random.uniform(0, 1)
            print(f"  Gemini busy (HTTP {e.code}), retrying in {wait:.0f}s...")
            time.sleep(wait)
    raise RuntimeError("unreachable")


if __name__ == "__main__":
    # Quick check: is the key valid, and which models can it use?
    names = [m.name for m in get_client().models.list()
             if "generateContent" in (m.supported_actions or [])]
    print(f"Key works. Current model: {config.GEMINI_MODEL}\n"
          "Models that can generate text:")
    for n in sorted(names):
        print(" ", n.removeprefix("models/"))
