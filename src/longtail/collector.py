"""Collector: records every newly created Solana pool (the *whole* cohort, rugs included)
and re-snapshots tracked pools at fixed ages, so liquidity is always point-in-time."""
from __future__ import annotations

import argparse
import calendar
import hashlib
import time

from .client import CoinGeckoClient
from .store import connect, set_meta

MARKS = {"disc": 0, "1h": 3600, "3h": 10800, "6h": 21600, "12h": 43200,
         "24h": 86400, "48h": 172800, "72h": 259200, "168h": 604800}
TRACK_MIN_RESERVE = 3000.0   # tracked if launch liquidity >= this ...
TRACK_SAMPLE = 0.03          # ... or in a deterministic 3% random sample of the rest


def parse_ts(s: str | None) -> int | None:
    if not s:
        return None
    return calendar.timegm(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S"))


def _f(x):
    try:
        return float(x) if x is not None else None
    except (TypeError, ValueError):
        return None


def token_addr(rel: dict, key: str) -> str | None:
    i = (((rel or {}).get(key) or {}).get("data") or {}).get("id")
    return i.split("_", 1)[1] if i else None


def in_sample(pool_id: str) -> bool:
    h = int(hashlib.sha256(pool_id.encode()).hexdigest()[:8], 16)
    return (h % 10000) / 10000 < TRACK_SAMPLE


def should_track(pool_id: str, reserve: float | None) -> bool:
    return (reserve or 0) >= TRACK_MIN_RESERVE or in_sample(pool_id)


def snap_row(pool_id: str, mark: str, now: int, created: int, attrs: dict | None) -> tuple:
    age = now - created
    if attrs is None:
        return (pool_id, mark, now, age, 1, None, None, None, None, None, None, None, None, None, None)
    tx1 = (attrs.get("transactions") or {}).get("h1") or {}
    vol = attrs.get("volume_usd") or {}
    return (pool_id, mark, now, age, 0, _f(attrs.get("reserve_in_usd")),
            _f(attrs.get("base_token_price_usd")), _f(attrs.get("fdv_usd")),
            _f(vol.get("h1")), _f(vol.get("h24")), tx1.get("buys"), tx1.get("sells"),
            tx1.get("unique_traders"), _f(attrs.get("locked_liquidity_percentage")),
            _f(attrs.get("pool_fee_percentage")))


INSERT_SNAP = "INSERT OR IGNORE INTO snaps VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)"


def discover(client: CoinGeckoClient, con, max_pages: int = 10, now: int | None = None) -> int:
    now = now or int(time.time())
    new = 0
    reached_known = False
    for page in range(1, max_pages + 1):
        items = client.new_pools(page)
        if not items:
            reached_known = True   # nothing older to read
            break
        known = 0
        for it in items:
            pid, a = it["id"], it["attributes"]
            if con.execute("SELECT 1 FROM pools WHERE id=?", (pid,)).fetchone():
                known += 1
                continue
            created = parse_ts(a.get("pool_created_at")) or now
            rel = it.get("relationships") or {}
            dex = (((rel.get("dex") or {}).get("data")) or {}).get("id")
            reserve = _f(a.get("reserve_in_usd"))
            con.execute("INSERT INTO pools VALUES (?,?,?,?,?,?,?,?,?)",
                        (pid, a["address"], token_addr(rel, "base_token"), token_addr(rel, "quote_token"),
                         dex, a.get("name"), created, now, 1 if should_track(pid, reserve) else 0))
            con.execute(INSERT_SNAP, snap_row(pid, "disc", now, created, a))
            new += 1
        con.commit()
        if known == len(items):
            reached_known = True
            break
    if not reached_known and con.execute("SELECT count(*) FROM pools").fetchone()[0] > new:
        # every page was unseen: pools created between ticks may have been missed. Record it, report it.
        con.execute("INSERT OR REPLACE INTO meta VALUES (?,?)", (f"gap:{now}", str(new)))
        con.commit()
    return new


def revisit(client: CoinGeckoClient, con, now: int | None = None, max_calls: int = 15) -> int:
    now = now or int(time.time())
    done = 0
    for mark, secs in MARKS.items():
        if mark == "disc":
            continue
        rows = con.execute(
            """SELECT p.id, p.address, p.created_at FROM pools p
               WHERE p.tracked=1 AND p.created_at + ? <= ?
                 AND NOT EXISTS (SELECT 1 FROM snaps s WHERE s.pool_id=p.id AND s.mark=?)
               ORDER BY p.created_at LIMIT ?""", (secs, now, mark, max_calls * 30)).fetchall()
        for i in range(0, len(rows), 30):
            if max_calls <= 0:
                return done
            chunk = rows[i:i + 30]
            got = {x["id"]: x["attributes"] for x in client.pools_multi([r["address"] for r in chunk])}
            max_calls -= 1
            now2 = int(time.time())
            for r in chunk:
                con.execute(INSERT_SNAP, snap_row(r["id"], mark, now2, r["created_at"], got.get(r["id"])))
                done += 1
            con.commit()
    return done


INFO_MARK_S = 3600


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def info_row(pool_id: str, now: int, created: int, a: dict | None) -> tuple:
    age = now - created
    if not a:
        return (pool_id, now, age, 0, None, None, None, None, None, None, None, None)
    h = a.get("holders") or {}
    dist = h.get("distribution_percentage") or {}
    return (pool_id, now, age, 1, _num(a.get("gt_score")), a.get("mint_authority"), a.get("freeze_authority"),
            h.get("count"), _num(dist.get("top_10")), _num(a.get("developer_holding_percentage")),
            1 if a.get("twitter_handle") else 0, len(a.get("websites") or []))


def token_infos(client: CoinGeckoClient, con, now: int | None = None, max_calls: int = 40) -> int:
    """Point-in-time token safety facts (mint/freeze authority, holder concentration), taken at ~1h of age."""
    now = now or int(time.time())
    rows = con.execute(
        """SELECT p.id, p.base_token, p.created_at FROM pools p
           WHERE p.tracked=1 AND p.created_at + ? <= ?
             AND NOT EXISTS (SELECT 1 FROM tokinfo t WHERE t.pool_id=p.id)
           ORDER BY p.created_at LIMIT ?""", (INFO_MARK_S, now, max_calls)).fetchall()
    for r in rows:
        a = client.token_info(r["base_token"]) if r["base_token"] else None
        con.execute("INSERT OR IGNORE INTO tokinfo VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    info_row(r["id"], int(time.time()), r["created_at"], a))
        con.commit()
    return len(rows)


def run_loop(interval: int = 240) -> None:
    client = CoinGeckoClient()
    con = connect(client.cfg.db_path)
    set_meta(con, "source", client.cfg.source_label)
    while True:
        t0 = time.time()
        try:
            n = discover(client, con)
            r = revisit(client, con)
            ti = token_infos(client, con)
            tot = con.execute("SELECT count(*), sum(tracked) FROM pools").fetchone()
            print(time.strftime("%F %T"), f"new={n} revisits={r} infos={ti} pools={tot[0]} tracked={tot[1]} calls={client.calls}", flush=True)
            set_meta(con, "last_tick", str(int(time.time())))
        except Exception as e:  # keep the loop alive; log and retry next tick
            print(time.strftime("%F %T"), "ERROR", repr(e), flush=True)
        time.sleep(max(5, interval - (time.time() - t0)))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--interval", type=int, default=240)
    ap.add_argument("--once", action="store_true")
    a = ap.parse_args()
    if a.once:
        c = CoinGeckoClient(); k = connect(c.cfg.db_path)
        print("new", discover(c, k), "revisits", revisit(c, k), "infos", token_infos(c, k))
    else:
        run_loop(a.interval)
