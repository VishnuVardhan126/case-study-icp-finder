"""Shared politeness timer: at most one request per site every REQUEST_DELAY_SECONDS,
whether the request goes through `requests` or the Playwright browser."""

import random
import time

import config

_last_hit: dict[str, float] = {}


def wait(host: str) -> None:
    delay = config.REQUEST_DELAY_SECONDS + random.uniform(0, 0.5)  # 1.5–2 s
    gap = time.monotonic() - _last_hit.get(host, 0.0)
    if gap < delay:
        time.sleep(delay - gap)


def done(host: str) -> None:
    _last_hit[host] = time.monotonic()
