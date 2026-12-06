"""Thin, polite HTTP client for the CoinGecko onchain (GeckoTerminal) API."""
from __future__ import annotations

import time
from typing import Any

import requests

from .config import Config, load_config

NETWORK = "solana"


class ApiError(RuntimeError):
    def __init__(self, status: int, url: str, body: str = ""):
        super().__init__(f"HTTP {status} for {url}: {body[:200]}")
        self.status = status


class CoinGeckoClient:
    def __init__(self, cfg: Config | None = None, session: requests.Session | None = None):
        self.cfg = cfg or load_config()
        self.s = session or requests.Session()
        self.s.headers["accept"] = "application/json"
        self.s.headers["user-agent"] = "graveyard-longtail/0.1 (hackathon research)"
        if self.cfg.key_header:
            self.s.headers[self.cfg.key_header] = self.cfg.api_key
        self._last = 0.0
        self.calls = 0

    def get(self, path: str, params: dict | None = None, retries: int = 4) -> Any:
        url = self.cfg.base_url + path
        for attempt in range(retries):
            wait = self.cfg.min_interval - (time.monotonic() - self._last)
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()
            self.calls += 1
            try:
                r = self.s.get(url, params=params, timeout=30)
            except requests.RequestException:
                time.sleep(2 ** attempt)
                continue
            if r.status_code == 200:
                return r.json()
            if r.status_code == 429 or r.status_code >= 500:
                ra = r.headers.get("retry-after")
                time.sleep(float(ra) if ra and ra.isdigit() else min(120, 20 * 2 ** attempt))
                continue
            if r.status_code == 404:
                return None
            raise ApiError(r.status_code, url, r.text)
        raise ApiError(429, url, "retries exhausted")

    # --- endpoints used by the project -------------------------------------------------
    def new_pools(self, page: int = 1) -> list[dict]:
        d = self.get(f"/networks/{NETWORK}/new_pools", {"page": page})
        return (d or {}).get("data", [])

    def pools_multi(self, addresses: list[str]) -> list[dict]:
        assert 0 < len(addresses) <= 30
        d = self.get(f"/networks/{NETWORK}/pools/multi/{','.join(addresses)}")
        return (d or {}).get("data", [])

    def pool(self, address: str) -> dict | None:
        d = self.get(f"/networks/{NETWORK}/pools/{address}")
        return (d or {}).get("data")

    def ohlcv(self, pool: str, timeframe: str = "hour", aggregate: int = 1,
              limit: int = 1000, before: int | None = None) -> list[list[float]]:
        """Returns candles oldest-first: [ts, o, h, l, c, volume_usd]."""
        params: dict = {"aggregate": aggregate, "limit": limit, "currency": "usd"}
        if before:
            params["before_timestamp"] = before
        d = self.get(f"/networks/{NETWORK}/pools/{pool}/ohlcv/{timeframe}", params)
        lst = (((d or {}).get("data") or {}).get("attributes") or {}).get("ohlcv_list") or []
        return sorted(lst, key=lambda c: c[0])

    def tokens_multi(self, addresses: list[str]) -> list[dict]:
        assert 0 < len(addresses) <= 30
        d = self.get(f"/networks/{NETWORK}/tokens/multi/{','.join(addresses)}")
        return (d or {}).get("data", [])

    def token_pools(self, token: str, page: int = 1) -> list[dict]:
        d = self.get(f"/networks/{NETWORK}/tokens/{token}/pools", {"page": page})
        return (d or {}).get("data", [])

    def token_info(self, token: str) -> dict | None:
        d = self.get(f"/networks/{NETWORK}/tokens/{token}/info")
        return ((d or {}).get("data") or {}).get("attributes")
