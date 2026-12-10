"""Cost and abuse guards for public demo testing.

All three are off or generous by default, so local use is unchanged:
  - Access code: set CALMOUT_ACCESS_CODE to require it on /api/* (except health).
  - Per-person rate limit on the AI endpoints (CALMOUT_AI_PER_MINUTE, default 6).
  - Daily AI cap (CALMOUT_DAILY_AI_LIMIT, default 300). Once reached, the app
    quietly uses its offline "local preview" until the next day (Singapore time).

Everything is in memory: it resets when the server restarts. That is enough for a
small demo on one Cloud Run instance; it is not a billing guarantee, so also set a
budget alert in Google Cloud.
"""

from __future__ import annotations

import hmac
import os
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

SGT = timezone(timedelta(hours=8))

# Endpoints that may call Gemini (and so cost money).
AI_PATHS = frozenset({"/api/roadmap", "/api/review/summarize", "/api/scout", "/api/onboarding"})
# Endpoints anyone may reach without the access code.
OPEN_API_PATHS = frozenset({"/api/health"})

# Photos: base64 is ~4/3 of the bytes, so 6M characters is ~4.5 MB. The app
# shrinks photos to about 0.3 MB before sending, so this only stops misuse.
MAX_IMAGE_BASE64_CHARS = 6_000_000
ALLOWED_IMAGE_MIME_TYPES = frozenset({"image/jpeg", "image/png", "image/webp"})


def _int_env(name: str, default: int) -> int:
    try:
        return max(0, int(os.getenv(name, str(default)).strip()))
    except ValueError:
        return default


def get_access_code() -> str:
    return os.getenv("CALMOUT_ACCESS_CODE", "").strip()


def access_code_required() -> bool:
    return bool(get_access_code())


def access_code_ok(given: str | None) -> bool:
    expected = get_access_code()
    if not expected:
        return True
    return hmac.compare_digest((given or "").strip().encode(), expected.encode())


def client_ip(headers: dict[str, str] | object, fallback: str | None) -> str:
    """First address in X-Forwarded-For (set by Cloud Run), else the socket address."""
    forwarded = headers.get("x-forwarded-for", "") if hasattr(headers, "get") else ""
    first = forwarded.split(",")[0].strip() if forwarded else ""
    return first or fallback or "unknown"


class RateLimiter:
    """Sliding one-minute window per key."""

    def __init__(self, per_minute: int, window_seconds: float = 60.0) -> None:
        self.per_minute = per_minute
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, now: float | None = None) -> bool:
        if self.per_minute <= 0:
            return True
        now = time.monotonic() if now is None else now
        with self._lock:
            hits = self._hits[key]
            while hits and now - hits[0] >= self.window:
                hits.popleft()
            if len(hits) >= self.per_minute:
                return False
            hits.append(now)
            if len(self._hits) > 10_000:  # keep memory bounded
                for k in [k for k, v in self._hits.items() if not v]:
                    del self._hits[k]
            return True


class DailyBudget:
    """Counts live AI calls per Singapore calendar day."""

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self._day = ""
        self._used = 0
        self._lock = threading.Lock()

    def _today(self) -> str:
        return datetime.now(SGT).strftime("%Y-%m-%d")

    def try_spend(self, day: str | None = None) -> bool:
        """Count one live AI call. False once today's limit is reached (0 = no limit)."""
        day = day or self._today()
        with self._lock:
            if day != self._day:
                self._day, self._used = day, 0
            if self.limit and self._used >= self.limit:
                return False
            self._used += 1
            return True

    @property
    def used_today(self) -> int:
        return self._used if self._day == self._today() else 0


AI_RATE_LIMITER = RateLimiter(_int_env("CALMOUT_AI_PER_MINUTE", 6))
DAILY_AI_BUDGET = DailyBudget(_int_env("CALMOUT_DAILY_AI_LIMIT", 300))
