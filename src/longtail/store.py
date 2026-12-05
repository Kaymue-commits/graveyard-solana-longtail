"""SQLite store: pool universe + point-in-time snapshots (what we knew, when)."""
from __future__ import annotations

import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS pools (
  id TEXT PRIMARY KEY,            -- e.g. solana_<pool address>
  address TEXT NOT NULL,
  base_token TEXT, quote_token TEXT, dex TEXT, name TEXT,
  created_at INTEGER NOT NULL,    -- pool creation, unix s
  first_seen INTEGER NOT NULL,    -- when our collector first saw it
  tracked INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS pools_created ON pools(created_at);
CREATE TABLE IF NOT EXISTS snaps (
  pool_id TEXT NOT NULL,
  mark TEXT NOT NULL,             -- disc, 1h, 3h, 6h, 12h, 24h, 48h, 72h, 168h
  ts INTEGER NOT NULL,            -- time of the snapshot
  age_s INTEGER NOT NULL,
  missing INTEGER NOT NULL DEFAULT 0,  -- pool no longer returned by the API
  reserve_usd REAL, price_usd REAL, fdv_usd REAL,
  vol_h1 REAL, vol_h24 REAL,
  buys_h1 INTEGER, sells_h1 INTEGER, traders_h1 INTEGER,
  locked_liq_pct REAL, fee_pct REAL,
  PRIMARY KEY (pool_id, mark)
);
CREATE TABLE IF NOT EXISTS ohlcv (
  pool_id TEXT NOT NULL, tf TEXT NOT NULL,   -- tf like 'm5', 'h1'
  ts INTEGER NOT NULL, o REAL, h REAL, l REAL, c REAL, v REAL,
  PRIMARY KEY (pool_id, tf, ts)
);
CREATE TABLE IF NOT EXISTS tokinfo (
  pool_id TEXT PRIMARY KEY, ts INTEGER NOT NULL, age_s INTEGER NOT NULL, found INTEGER NOT NULL,
  gt_score REAL, mint_authority TEXT, freeze_authority TEXT,
  holders_count INTEGER, top10_pct REAL, dev_holding_pct REAL,
  has_twitter INTEGER, n_websites INTEGER
);
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
"""


def connect(path: str) -> sqlite3.Connection:
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(path, timeout=60)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA journal_mode=WAL")
    con.executescript(SCHEMA)
    return con


def set_meta(con, k: str, v: str) -> None:
    con.execute("INSERT INTO meta(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, v))
    con.commit()


def get_meta(con, k: str, default: str | None = None) -> str | None:
    r = con.execute("SELECT v FROM meta WHERE k=?", (k,)).fetchone()
    return r[0] if r else default
