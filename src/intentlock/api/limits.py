from __future__ import annotations

import os
import threading
import time
from collections import defaultdict, deque
from datetime import UTC, date, datetime

from fastapi import Request

RATE_LIMIT_WINDOW_SECONDS = 600


class RateLimitExceededError(Exception):
    """Raised when a client IP exceeds the allowed run rate."""


def _read_positive_int_env(name: str, default: int) -> int:
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        return max(0, int(raw))
    except ValueError:
        return default


def get_max_runs_per_ip() -> int:
    return _read_positive_int_env("MAX_RUNS_PER_IP", 10)


def get_max_input_chars() -> int:
    return _read_positive_int_env("MAX_INPUT_CHARS", 2000)


def get_daily_llm_call_cap() -> int:
    return _read_positive_int_env("DAILY_LLM_CALL_CAP", 500)


def extract_client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        first_ip = forwarded.split(",")[0].strip()
        if first_ip:
            return first_ip
    if request.client and request.client.host:
        return request.client.host
    return "127.0.0.1"


class UsageLimiter:
    """Thread-safe per-IP rate limiter and daily global LLM call counter."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._ip_runs: dict[str, deque[float]] = defaultdict(deque)
        self._daily_date: date = datetime.now(UTC).date()
        self._daily_calls: int = 0

    def check_and_record_ip(self, ip: str, now: float | None = None) -> bool:
        ts = time.monotonic() if now is None else now
        cutoff = ts - RATE_LIMIT_WINDOW_SECONDS
        max_runs = get_max_runs_per_ip()
        with self._lock:
            timestamps = self._ip_runs[ip]
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()
            if len(timestamps) >= max_runs:
                return False
            timestamps.append(ts)
            return True

    def enforce_ip_limit(self, request: Request) -> None:
        ip = extract_client_ip(request)
        if not self.check_and_record_ip(ip):
            limit = get_max_runs_per_ip()
            raise RateLimitExceededError(
                f"Rate limit exceeded: at most {limit} runs per 10 minutes are allowed."
            )

    def try_consume_daily_call(self, count: int = 1, today: date | None = None) -> bool:
        current_date = datetime.now(UTC).date() if today is None else today
        cap = get_daily_llm_call_cap()
        with self._lock:
            if current_date != self._daily_date:
                self._daily_date = current_date
                self._daily_calls = 0
            if cap <= 0 or self._daily_calls + count > cap:
                return False
            self._daily_calls += count
            return True

    def reset(self) -> None:
        with self._lock:
            self._ip_runs.clear()
            self._daily_date = datetime.now(UTC).date()
            self._daily_calls = 0


limiter = UsageLimiter()
