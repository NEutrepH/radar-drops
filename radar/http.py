"""Téléchargements polis : un délai par site, des reprises en cas de 429, et on s'arrête net devant un contrôle anti-robot."""
from __future__ import annotations

import threading
import time
from collections import Counter, defaultdict
from dataclasses import dataclass
from urllib.parse import urlsplit

import requests

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
)

# Pages renvoyées par Cloudflare / Shopify quand ils veulent vérifier qu'on est humain.
# On ne cherche jamais à les passer : on note la boutique « bloquée » et on passe à la suite.
CHALLENGE_MARKERS = (
    "verifying your connection",
    "cf-chl",
    "challenge-platform",
    "just a moment...",
    "attention required",
    "captcha",
    "access denied",
)


@dataclass
class Resp:
    url: str
    status: int = 0
    text: str = ""
    final_url: str = ""
    blocked: bool = False
    error: str | None = None
    content_type: str = ""

    @property
    def ok(self) -> bool:
        return self.status == 200 and not self.blocked and self.error is None

    def json(self):
        import json

        return json.loads(self.text)

    @property
    def is_json(self) -> bool:
        return "json" in self.content_type


class Fetcher:
    def __init__(self, delay: float = 0.8, timeout: float = 20.0, max_retries: int = 3):
        self.delay = delay
        self.timeout = timeout
        self.max_retries = max_retries
        self._sessions: dict[str, requests.Session] = {}
        self._locks: dict[str, threading.Lock] = defaultdict(threading.Lock)
        self._last: dict[str, float] = defaultdict(float)
        self._guard = threading.Lock()
        self.stats: Counter = Counter()

    def _session(self, host: str) -> requests.Session:
        with self._guard:
            s = self._sessions.get(host)
            if s is None:
                s = requests.Session()
                s.headers.update(
                    {
                        "User-Agent": UA,
                        "Accept": "application/json,text/html;q=0.9,*/*;q=0.8",
                        "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
                    }
                )
                self._sessions[host] = s
            return s

    def get(self, url: str, headers: dict | None = None, delay: float | None = None) -> Resp:
        host = urlsplit(url).netloc
        wait_between = self.delay if delay is None else delay
        backoff = 5.0
        last = Resp(url=url, error="pas essayé")
        for attempt in range(self.max_retries + 1):
            with self._locks[host]:
                pause = self._last[host] + wait_between - time.monotonic()
                if pause > 0:
                    time.sleep(pause)
                try:
                    r = self._session(host).get(url, headers=headers, timeout=self.timeout)
                    self._last[host] = time.monotonic()
                except requests.RequestException as e:
                    self._last[host] = time.monotonic()
                    self.stats["erreur"] += 1
                    last = Resp(url=url, error=type(e).__name__)
                    if attempt < 1:
                        time.sleep(2)
                        continue
                    return last
            self.stats["requete"] += 1
            ctype = r.headers.get("content-type", "")
            text = r.text if r.content else ""
            low = text[:4000].lower() if "html" in ctype else ""
            blocked = r.status_code in (403, 503, 429) and any(m in low for m in CHALLENGE_MARKERS)
            resp = Resp(
                url=url,
                status=r.status_code,
                text=text,
                final_url=r.url,
                blocked=blocked,
                content_type=ctype,
            )
            if blocked:
                self.stats["bloque"] += 1
                return resp
            if r.status_code == 429 or r.status_code >= 500:
                self.stats[f"http{r.status_code}"] += 1
                last = resp
                if attempt < self.max_retries:
                    retry_after = r.headers.get("retry-after")
                    try:
                        sleep_for = min(float(retry_after), 60.0) if retry_after else backoff
                    except ValueError:
                        sleep_for = backoff
                    time.sleep(sleep_for)
                    backoff = min(backoff * 2.5, 60.0)
                    continue
            return resp
        return last
