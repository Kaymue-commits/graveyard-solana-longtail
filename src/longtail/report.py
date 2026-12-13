"""Build web/data/results.json from the SQLite store: cohort stats + strategy grid."""
from __future__ import annotations

import argparse
import json
import statistics
import time
from collections import Counter
from pathlib import Path

from .backtest import GRID, PoolData, Strategy, iter_grid, run_strategy, summarize
from .collector import MARKS, mark_for_age, mark_windows
from .costs import DEX_FEE, DEFAULT_FEE, NETWORK_FEE_USD
from .outcomes import classify, successors
from .quality import RULE as QUALITY_RULE, bad_price_pools
from .store import connect, get_meta

SURVIVOR_MARK, SURVIVOR_MIN_RESERVE = "72h", 5000.0
SPLIT = 0.6   # first 60% of launches (by time) = in-sample, last 40% = out-of-sample


def load_pools(con, exclude: set[str] | None = None) -> list[PoolData]:
    exclude = bad_price_pools(con) if exclude is None else exclude
    snaps: dict = {}
    for r in con.execute("SELECT * FROM snaps"):
        snaps.setdefault(r["pool_id"], {})[r["mark"]] = dict(r)
    candles: dict = {}
    for r in con.execute("SELECT pool_id, ts,o,h,l,c,v FROM ohlcv WHERE tf='m15' ORDER BY pool_id, ts"):
        candles.setdefault(r["pool_id"], []).append((r["ts"], r["o"], r["h"], r["l"], r["c"], r["v"]))
    infos = {r["pool_id"]: dict(r) for r in con.execute("SELECT * FROM tokinfo")}
    succ = successors(con)
    out = []
    for r in con.execute("SELECT id, created_at, dex FROM pools WHERE tracked=1"):
        if r["id"] in candles and r["id"] not in exclude:
            out.append(PoolData(r["id"], r["created_at"], r["dex"], snaps.get(r["id"], {}), candles[r["id"]],
                                infos.get(r["id"]), succ.get(r["id"])))
    return sorted(out, key=lambda p: p.created)


def is_survivor(p: PoolData) -> bool:
    s = p.snaps.get(SURVIVOR_MARK)
    if s and mark_for_age(s["age_s"]) != SURVIVOR_MARK:
        return False     # captured outside the 72h window: not a 72h observation
    return bool(s and not s["missing"] and (s["reserve_usd"] or 0) >= SURVIVOR_MIN_RESERVE)


def cohort_stats(con) -> dict:
    n_all = con.execute("SELECT count(*) FROM pools").fetchone()[0]
    n_tr = con.execute("SELECT count(*) FROM pools WHERE tracked=1").fetchone()[0]
    dex = Counter(r[0] or "?" for r in con.execute("SELECT dex FROM pools"))
    first, last = con.execute("SELECT min(created_at), max(created_at) FROM pools").fetchone()
    disc = [r[0] for r in con.execute("SELECT reserve_usd FROM snaps WHERE mark='disc' AND reserve_usd IS NOT NULL")]
    edges = [0, 100, 1000, 3000, 10000, 30000, 100000, 1e12]
    hist = [sum(1 for x in disc if lo <= x < hi) for lo, hi in zip(edges, edges[1:])]
    survival = []
    succ = successors(con)
    win = {m: (a, b) for m, a, b in mark_windows()}
    for mark in MARKS:
        if mark == "disc":
            continue
        rows = con.execute(
            """SELECT s.missing, s.reserve_usd, d.reserve_usd, s.ts, s.pool_id FROM snaps s
               JOIN snaps d ON d.pool_id=s.pool_id AND d.mark='disc'
               JOIN pools p ON p.id=s.pool_id AND p.tracked=1
               WHERE s.mark=? AND s.age_s >= ? AND s.age_s < ? AND d.reserve_usd >= 3000""",
            (mark, win[mark][0], win[mark][1])).fetchall()
        if not rows:
            continue
        n = len(rows)
        cls = Counter(classify(r[2], None if r[0] else r[1], r[3], succ.get(r[4])) for r in rows)
        survival.append({"mark": mark, "n": n, "drained_pct": 100 * cls["drained"] / n,
                         "migrated_pct": 100 * cls["migrated"] / n, "held_pct": 100 * cls["held"] / n,
                         "naive_drained_pct": 100 * (cls["drained"] + cls["migrated"]) / n})
    risk = risk_factors(con)
    venues = venue_stats(con, succ, win)
    return {"risk_factors": risk, "venues": venues, "pools_seen": n_all, "pools_tracked": n_tr, "first_created": first, "last_created": last,
            "dex_mix": dex.most_common(8), "launch_reserve_hist": {"edges": edges[:-1], "counts": hist},
            "survival": survival}


def venue_stats(con, succ: dict, win: dict, mark: str = "6h", min_n: int = 40) -> list[dict]:
    """Outcome at `mark` for $3k+ launches by venue, with AMM pools split into graduation pools vs fresh listings."""
    grads = {v["pool"] for v in succ.values()}
    rows = con.execute(
        """SELECT p.id, p.dex, s.missing, s.reserve_usd, d.reserve_usd, s.ts FROM snaps s
           JOIN snaps d ON d.pool_id=s.pool_id AND d.mark='disc'
           JOIN pools p ON p.id=s.pool_id AND p.tracked=1
           WHERE s.mark=? AND s.age_s >= ? AND s.age_s < ? AND d.reserve_usd >= 3000""",
        (mark, win[mark][0], win[mark][1])).fetchall()
    groups: dict = {}
    for pid, dex, miss, res, r0, ts in rows:
        key = (dex or "?") + (" (graduation pool)" if pid in grads else "")
        groups.setdefault(key, Counter())[classify(r0, None if miss else res, ts, succ.get(pid))] += 1
    out = []
    for k, c in groups.items():
        n = sum(c.values())
        if n >= min_n:
            out.append({"venue": k, "n": n, "drained_pct": 100 * c["drained"] / n, "migrated_pct": 100 * c["migrated"] / n,
                        "held_pct": 100 * c["held"] / n})
    return sorted(out, key=lambda x: -x["drained_pct"])


def risk_factors(con) -> list[dict]:
    """Share of $3k+ launches drained by 24h, split by facts known at ~1h of age."""
    rows = con.execute(
        """SELECT i.mint_authority, i.freeze_authority, i.top10_pct, s.missing, s.reserve_usd, d.reserve_usd, s.ts, i.pool_id
           FROM tokinfo i JOIN snaps s ON s.pool_id=i.pool_id AND s.mark='24h'
           JOIN snaps d ON d.pool_id=i.pool_id AND d.mark='disc'
           WHERE i.found=1 AND d.reserve_usd >= 3000
             AND s.age_s >= 86400 AND s.age_s < 172800""").fetchall()
    succ = successors(con)

    def drained(r):
        return classify(r[5], None if r[3] else r[4], r[6], succ.get(r[7])) == "drained"
    groups = {
        "Mint authority still active": lambda r: r[0] == "yes",
        "Mint authority renounced": lambda r: r[0] == "no",
        "Freeze authority still active": lambda r: r[1] == "yes",
        "Freeze authority renounced": lambda r: r[1] == "no",
        "Top-10 holders own > 30%": lambda r: r[2] is not None and r[2] > 30,
        "Top-10 holders own <= 30%": lambda r: r[2] is not None and r[2] <= 30,
    }
    out = []
    for label, f in groups.items():
        sel = [r for r in rows if f(r)]
        out.append({"label": label, "n": len(sel),
                    "drained_pct": 100 * sum(1 for r in sel if drained(r)) / len(sel) if sel else None})
    return out


COLS = ["entry_age_h", "min_reserve", "ret_floor", "tp", "sl", "hold_h", "size_usd", "safety",
        "n", "mean", "median", "win", "p5", "rug", "ci_lo", "ci_hi", "pnl_usd", "max_dd_usd",
        "n_is", "mean_is", "n_oos", "mean_oos", "n_surv", "mean_surv"]


def _m(st, k):
    return st.get(k) if st.get("n") else None


def run_grid(pools: list[PoolData], now: int, grid: dict = GRID, min_n: int = 1) -> list[list]:
    cut = pools[int(len(pools) * SPLIT)].created if pools else 0
    surv = [p for p in pools if is_survivor(p)]
    is_p = [p for p in pools if p.created < cut]
    oos_p = [p for p in pools if p.created >= cut]
    sv_ids = {p.id for p in surv}
    cache: dict = {}
    rows = []
    for s in iter_grid(grid):
        full = run_strategy(pools, s, now, cache)
        if len(full) < min_n:
            continue
        st = summarize(full, s.size_usd)
        st_is = summarize([t for t in full if t["created"] < cut], s.size_usd, ci=False)
        st_oos = summarize([t for t in full if t["created"] >= cut], s.size_usd, ci=False)
        st_sv = summarize([t for t in full if t["id"] in sv_ids], s.size_usd, ci=False)
        rows.append([s.entry_age_h, s.min_reserve, s.ret_floor, s.tp, s.sl, s.hold_h, s.size_usd, s.safety,
                     st["n"], st["mean"], st["median"], st["win"], st["p5"], st["rug"],
                     st["ci_lo"], st["ci_hi"], st["pnl_usd"], st["max_dd_usd"],
                     st_is["n"], _m(st_is, "mean"), st_oos["n"], _m(st_oos, "mean"),
                     st_sv["n"], _m(st_sv, "mean")])
    return rows


def best_in_sample(rows: list[list], top: int = 15, min_n: int = 30) -> dict:
    ix = {c: i for i, c in enumerate(COLS)}
    cand = [r for r in rows if r[ix["n_is"]] >= min_n and r[ix["n_oos"]] >= min_n
            and r[ix["mean_is"]] is not None and r[ix["mean_oos"]] is not None]
    cand.sort(key=lambda r: r[ix["mean_is"]], reverse=True)
    t = cand[:top]
    if not t:
        return {"top": [], "avg_is": None, "avg_oos": None, "all_avg_oos": None, "tested": len(rows)}
    return {"top": t, "avg_is": statistics.mean(r[ix["mean_is"]] for r in t),
            "avg_oos": statistics.mean(r[ix["mean_oos"]] for r in t),
            "all_avg_oos": statistics.mean(r[ix["mean_oos"]] for r in cand),
            "tested": len(rows)}


def signal_studies(con, exclude: set[str] | None = None) -> dict:
    from .signals import LIVE_FEATURES, load_panel, study
    out = {}
    for entry, targets in (("1h", ("6h", "24h", "72h")), ("6h", ("24h", "72h"))):
        panel = load_panel(con, entry, exclude)
        for t in targets:
            out[f"{entry}_{t}"] = study(con, entry, t, panel=panel)
        out[f"{entry}_{targets[0]}_live"] = study(con, entry, targets[0], keys=LIVE_FEATURES, panel=panel)
    return out


def build(db_path: str, now: int | None = None, grid: dict = GRID) -> dict:
    con = connect(db_path)
    now = now or int(time.time())
    bad = bad_price_pools(con)
    pools = load_pools(con, bad)
    rows = run_grid(pools, now, grid)
    ix = {c: i for i, c in enumerate(COLS)}
    surv_gap = [(r[ix["mean_surv"]] - r[ix["mean"]]) for r in rows
                if r[ix["mean_surv"]] is not None and r[ix["n_surv"]] >= 20 and r[ix["n"]] >= 30]
    return {
        "generated_at": now, "source": get_meta(con, "source", "unknown"),
        "collector_gaps": con.execute("SELECT count(*) FROM meta WHERE k LIKE 'gap:%'").fetchone()[0],
        "pools_with_candles": len(pools),
        "data_quality": {"excluded_bad_price_pools": len(bad), "rule": QUALITY_RULE}, "survivors": sum(1 for p in pools if is_survivor(p)),
        "survivor_rule": f"reserve at {SURVIVOR_MARK} >= ${SURVIVOR_MIN_RESERVE:,.0f}",
        "split": {"fraction_in_sample": SPLIT},
        "assumptions": {"dex_fee": DEX_FEE, "default_fee": DEFAULT_FEE, "network_fee_usd": NETWORK_FEE_USD,
                        "impact": "constant product on TVL: buy S/Q, sell S/(Q+S), Q = TVL/2"},
        "outages": [{"from": int(r[0].split(":")[1]), "note": r[1]} for r in con.execute("SELECT k, v FROM meta WHERE k LIKE 'outage:%'")],
        "cohort": cohort_stats(con), "signals": signal_studies(con, bad), "cols": COLS, "grid": rows,
        "best_in_sample": best_in_sample(rows),
        "survivor_bias": {"avg_gap": statistics.mean(surv_gap) if surv_gap else None,
                          "median_gap": statistics.median(surv_gap) if surv_gap else None,
                          "strategies_compared": len(surv_gap)},
    }


if __name__ == "__main__":
    from .config import load_config
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="web/data/results.json")
    ap.add_argument("--db", default=None, help="SQLite file (default: LT_DB / data/longtail.db)")
    ap.add_argument("--now", type=int, default=None, help="evaluation time, unix s (default: now)")
    a = ap.parse_args()
    res = build(a.db or load_config().db_path, now=a.now)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(res, separators=(",", ":")))
    print("wrote", a.out, "grid rows", len(res["grid"]), "pools", res["pools_with_candles"])
