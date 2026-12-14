"""Protection for a public deployment: request size, per-client rate limits and an LLM spend cap.

Everything is in-process (one container behind a reverse proxy). Counters live in memory; the spend
state is also written to a small JSON file, so a restart does not reset the budget.
"""

import json
import os
import threading
import time
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

MAX_BODY = 16 * 1024
LIMITED_PATHS = ("/ask", "/classify")

# Estimated price of mistral-small in EUR per million tokens. Deliberately an estimate on the safe
# side; override with KOMPASS_EUR_PER_MTOK_IN / _OUT when the price list changes.
EUR_PER_MTOK = {
    "in": float(os.environ.get("KOMPASS_EUR_PER_MTOK_IN", "0.1")),
    "out": float(os.environ.get("KOMPASS_EUR_PER_MTOK_OUT", "0.3")),
}

MESSAGES = {
    "too_large": {"de": "Die Anfrage ist zu groß.", "en": "The request is too large."},
    "minute": {"de": "Zu viele Anfragen. Bitte warten Sie eine Minute.",
               "en": "Too many requests. Please wait a minute."},
    "day": {"de": "Tageslimit an Anfragen erreicht. Bitte versuchen Sie es morgen wieder.",
            "en": "Daily limit of requests reached. Please try again tomorrow."},
    "capacity": {"de": "Die Kapazität für heute ist erschöpft. Bitte versuchen Sie es später "
                       "wieder.",
                 "en": "Today's capacity is used up. Please try again later."},
}


def message(key: str, accept_language: str | None) -> str:
    lang = "en" if (accept_language or "").lower().startswith("en") else "de"
    return MESSAGES[key][lang]


def cost_eur(usage: dict) -> float:
    return (int(usage.get("prompt_tokens", 0)) * EUR_PER_MTOK["in"]
            + int(usage.get("completion_tokens", 0)) * EUR_PER_MTOK["out"]) / 1_000_000


def client_ip(request, trust_proxy: int) -> str:
    """The client address. X-Forwarded-For is only believed behind our own proxies: with
    `trust_proxy` = n trusted hops, the n-th entry from the right is the address the outermost
    trusted proxy saw (Caddy: 1). Entries further left are client-controlled. 0 = no proxy."""
    if trust_proxy:
        xff = request.headers.get("x-forwarded-for")
        if xff:
            parts = [p.strip() for p in xff.split(",") if p.strip()]
            if parts:
                return parts[max(0, len(parts) - int(trust_proxy))]
    return request.client.host if request.client else "unknown"


def rate_key(ip: str) -> str:
    """Rate-limit key: IPv4 per address, IPv6 per /64 block (one user typically controls a
    whole /64, so per-address limits could be bypassed by rotating addresses)."""
    import ipaddress

    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if addr.version == 6:
        return str(ipaddress.ip_network(f"{addr}/64", strict=False))
    return ip


class RateLimiter:
    """Sliding one-minute window plus a per-UTC-day count, per client key."""

    def __init__(self, per_minute: int = 10, per_day: int = 100, clock=time.time):
        self.per_minute, self.per_day, self.clock = per_minute, per_day, clock
        self._minute: dict[str, deque] = {}
        self._day: dict[str, tuple[str, int]] = {}
        self._today = ""
        self._lock = threading.Lock()

    def hit(self, key: str) -> str | None:
        """Record a request; return "minute" or "day" if it exceeds a limit (not recorded)."""
        now = self.clock()
        today = datetime.fromtimestamp(now, UTC).strftime("%Y-%m-%d")
        with self._lock:
            window = self._minute.setdefault(key, deque())
            while window and window[0] <= now - 60:
                window.popleft()
            day, count = self._day.get(key, (today, 0))
            if day != today:
                count = 0
            if count >= self.per_day:
                return "day"
            if len(window) >= self.per_minute:
                return "minute"
            window.append(now)
            self._day[key] = (today, count + 1)
            if self._today != today:  # new UTC day: forget all earlier addresses
                self._today = today
                for k in [k for k, (d, _) in self._day.items() if d != today]:
                    del self._day[k]
                    self._minute.pop(k, None)
            if len(self._minute) > 10_000:  # forget idle clients
                for k in [k for k, w in self._minute.items() if not w]:
                    del self._minute[k]
        return None


class SpendTracker:
    """Estimated LLM spend per UTC day and month, persisted as JSON."""

    def __init__(self, daily_eur: float, monthly_eur: float, path: Path, clock=time.time):
        self.daily_eur, self.monthly_eur = daily_eur, monthly_eur
        self.path, self.clock = Path(path), clock
        self._lock = threading.Lock()
        try:
            self.state = json.loads(self.path.read_text())
        except (OSError, ValueError):
            self.state = {"day": "", "day_eur": 0.0, "month": "", "month_eur": 0.0}

    def _roll(self) -> None:
        now = datetime.fromtimestamp(self.clock(), UTC)
        day, month = now.strftime("%Y-%m-%d"), now.strftime("%Y-%m")
        if self.state["month"] != month:
            self.state.update(month=month, month_eur=0.0)
        if self.state["day"] != day:
            self.state.update(day=day, day_eur=0.0)

    def allowed(self) -> bool:
        with self._lock:
            self._roll()
            return (self.state["day_eur"] < self.daily_eur
                    and self.state["month_eur"] < self.monthly_eur)

    def add(self, eur: float) -> None:
        with self._lock:
            self._roll()
            self.state["day_eur"] += eur
            self.state["month_eur"] += eur
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.state))
            tmp.replace(self.path)


class MeteredLLM:
    """Wraps an LLM and books the estimated cost of every call."""

    def __init__(self, llm, spend: SpendTracker):
        self.llm, self.spend = llm, spend

    def complete_json(self, system: str, user: str):
        data, usage = self.llm.complete_json(system, user)
        self.spend.add(cost_eur(usage))
        return data, usage


@dataclass
class Limits:
    rate: RateLimiter
    spend: SpendTracker
    trust_proxy: int = 0

    @classmethod
    def from_env(cls) -> "Limits":
        env = os.environ.get
        return cls(
            rate=RateLimiter(int(env("KOMPASS_PER_MINUTE", "10")),
                             int(env("KOMPASS_PER_DAY", "100"))),
            spend=SpendTracker(float(env("KOMPASS_DAILY_EUR", "2")),
                               float(env("KOMPASS_MONTHLY_EUR", "20")),
                               Path(env("KOMPASS_SPEND_FILE", "var/spend.json"))),
            trust_proxy=int(env("KOMPASS_TRUST_PROXY") or 0),
        )
