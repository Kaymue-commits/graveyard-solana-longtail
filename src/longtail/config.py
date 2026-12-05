"""Runtime configuration. One switch decides which CoinGecko endpoint family is used."""
from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load_dotenv(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))


@dataclass(frozen=True)
class Config:
    api_key: str
    plan: str  # "pro" | "demo" | "public"
    base_url: str
    key_header: str | None
    db_path: str
    solana_rpc: str
    min_interval: float  # seconds between requests (client side rate limit)

    @property
    def source_label(self) -> str:
        return {
            "pro": "CoinGecko API (Analyst/pro, onchain)",
            "demo": "CoinGecko API (Demo, onchain)",
            "public": "GeckoTerminal public API (keyless, CoinGecko-owned)",
        }[self.plan]


def load_config(env: dict | None = None) -> Config:
    if env is None:
        _load_dotenv(ROOT / ".env")
        env = os.environ
    key = (env.get("COINGECKO_API_KEY") or "").strip()
    plan = (env.get("COINGECKO_PLAN") or "pro").strip().lower()
    if not key:
        plan = "public"
    if plan not in ("pro", "demo", "public"):
        raise ValueError(f"COINGECKO_PLAN must be pro, demo or public, got {plan!r}")
    if plan == "pro":
        base, header, interval = "https://pro-api.coingecko.com/api/v3/onchain", "x-cg-pro-api-key", 0.15
    elif plan == "demo":
        base, header, interval = "https://api.coingecko.com/api/v3/onchain", "x-cg-demo-api-key", 2.2
    else:
        base, header, interval = "https://api.geckoterminal.com/api/v2", None, 3.0
    db = env.get("LT_DB") or "data/longtail.db"
    if not os.path.isabs(db):
        db = str(ROOT / db)
    return Config(
        api_key=key,
        plan=plan,
        base_url=base,
        key_header=header,
        db_path=db,
        solana_rpc=env.get("SOLANA_RPC") or "https://api.mainnet-beta.solana.com",
        min_interval=interval,
    )
