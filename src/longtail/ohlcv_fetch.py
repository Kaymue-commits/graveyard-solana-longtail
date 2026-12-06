"""Fetch 15-minute candles (USD) for tracked pools once they are old enough to evaluate."""
from __future__ import annotations

import argparse
import time

from .client import ApiError, CoinGeckoClient
from .store import connect

TF = "m15"


def pending(con, min_age_s: int, now: int, limit: int):
    """Pools old enough to evaluate whose candles were never fetched, or were fetched
    before the pool reached min_age (e.g. an early validation run) and must be refreshed."""
    return con.execute(
        """SELECT id, address FROM pools p
           WHERE tracked=1 AND created_at + ? <= ?
             AND COALESCE((SELECT CAST(v AS INTEGER) FROM meta m WHERE m.k='candlefetch:'||p.id), 0)
                 < p.created_at + ?
           ORDER BY created_at LIMIT ?""", (min_age_s, now, min_age_s, limit)).fetchall()


def fetch_pool(client: CoinGeckoClient, con, pool_id: str, address: str) -> int:
    rows = client.ohlcv(address, "minute", 15, 1000)
    con.execute("INSERT OR REPLACE INTO meta VALUES (?,?)",
                (f"candlefetch:{pool_id}", str(int(time.time()))))
    if not rows:
        con.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (f"nocandle:{pool_id}", "1"))
    else:
        con.executemany("INSERT OR REPLACE INTO ohlcv VALUES (?,?,?,?,?,?,?,?)",
                        [(pool_id, TF, int(c[0]), c[1], c[2], c[3], c[4], c[5]) for c in rows])
        # sentinel so we do not refetch pools that have candles
    con.commit()
    return len(rows)


def run(min_age_h: float = 96, batch: int = 200, loop: bool = False, sleep_s: int = 600) -> None:
    client = CoinGeckoClient()
    con = connect(client.cfg.db_path)
    while True:
        now = int(time.time())
        todo = pending(con, int(min_age_h * 3600), now, batch)
        n = failed = 0
        for r in todo:
            try:
                n += fetch_pool(client, con, r["id"], r["address"])
            except ApiError as e:  # rate limited: leave it pending for the next pass
                failed += 1
                print(time.strftime("%F %T"), "skip", r["id"], e.status, flush=True)
                time.sleep(30)
        print(time.strftime("%F %T"), f"pools={len(todo)} failed={failed} candles={n} "
              f"calls={client.calls}", flush=True)
        if not loop:
            return
        if not todo or failed == len(todo):
            time.sleep(sleep_s)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-age-h", type=float, default=96)
    ap.add_argument("--batch", type=int, default=200)
    ap.add_argument("--loop", action="store_true")
    a = ap.parse_args()
    run(a.min_age_h, a.batch, a.loop)
