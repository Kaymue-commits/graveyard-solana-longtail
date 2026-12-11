"""Cohort backtester for newly launched Solana pools.

Rules of the game (they are what makes the numbers honest):
  * Universe  = every pool the collector saw at launch, never filtered by how it ended up.
  * Signals   = only data that existed at the entry time (point-in-time snapshot + candles to date).
  * Costs     = pool fee + constant-product price impact + network fee on BOTH legs, using the
                smaller of the surrounding liquidity snapshots at exit (so a drained pool is not free).
  * Stops     = checked before take-profits inside a candle; gaps fill at the open, not at the stop.
  * Horizon   = a pool only enters the test once its whole holding window has elapsed (time-based,
                never outcome-based, so slow losers are not dropped).
"""
from __future__ import annotations

import bisect
import random
import statistics
from dataclasses import dataclass, field
from itertools import product

from .collector import mark_for_age
from .costs import buy_cost_frac, fee_for, sell_cost_frac

CANDLE_S = 900
HOUR = 3600


@dataclass
class PoolData:
    id: str
    created: int
    dex: str | None
    snaps: dict            # mark -> dict(age_s, missing, reserve_usd, vol_h1, ...)
    candles: list          # [(ts, o, h, l, c, v)] oldest first
    info: dict | None = None   # point-in-time token facts (authorities, holder concentration)
    succ: dict | None = None   # graduation target: first later pool for the same mint (ts, created, price, reserve, dex)
    _ts: list = field(default_factory=list, repr=False)

    def __post_init__(self):
        self._ts = [c[0] for c in self.candles]


MARK_BY_HOURS = {1: "1h", 3: "3h", 6: "6h", 12: "12h", 24: "24h", 48: "48h", 72: "72h", 168: "168h"}


def last_close_at(p: PoolData, t: int):
    """Close of the last candle that has fully completed by time t, or None."""
    i = bisect.bisect_right(p._ts, t - CANDLE_S) - 1
    return (p.candles[i][4], i) if i >= 0 else (None, -1)


def first_close(p: PoolData):
    return p.candles[0][4] if p.candles else None


def reserve_estimate(p: PoolData, t: int) -> float:
    """Conservative liquidity at time t: min of the snapshot just before and just after."""
    age = t - p.created
    before = after = None
    for mark, s in sorted(p.snaps.items(), key=lambda kv: kv[1]["age_s"]):
        r = 0.0 if s["missing"] else (s["reserve_usd"] or 0.0)
        if s["age_s"] <= age:
            before = r
        elif after is None:
            after = r
    cands = [x for x in (before, after) if x is not None]
    return min(cands) if cands else 0.0


# Bonding-curve launchpads: when the curve completes, liquidity moves to a new pool for the same
# mint (pump.fun -> PumpSwap, Meteora DBC -> DAMM v2, LaunchLab -> Raydium). The old pool then shows
# ~0 liquidity. That is a graduation, not a rug: holders keep a tradable token in the new pool.
BONDING_CURVE_DEXES = {"pump-fun", "meteora-dbc", "raydium-launchlab", "bags-fm", "stonkfun", "moonshot", "boop-fun"}


def migration_in(p: PoolData, t0: int, t1: int) -> dict | None:
    """The graduation target if this bonding-curve pool migrated inside (t0, t1], else None."""
    m = p.succ
    if not m or p.dex not in BONDING_CURVE_DEXES or not m.get("price"):
        return None
    return m if t0 < m["created"] <= t1 else None


def simulate_path(p: PoolData, entry_age_h: int, hold_h: int, tp: float | None, sl: float | None):
    """Gross path result for one pool: (entry_price, exit_price, exit_ts, reason) or None.
    If the pool graduates during the hold, the position is sold at the first observation of the
    new pool ("migrated"); stops and take-profits apply until then."""
    t_e = p.created + entry_age_h * HOUR
    t_x = t_e + hold_h * HOUR
    pe, i0 = last_close_at(p, t_e)
    if pe is None or pe <= 0:
        return None
    mig = migration_in(p, t_e, t_x)
    tp_lvl = pe * (1 + tp) if tp is not None else None
    sl_lvl = pe * (1 - sl) if sl is not None else None
    for c in p.candles[i0 + 1:]:
        ts, o, h, l, cl, _ = c
        if mig and ts + CANDLE_S > mig["created"]:
            break
        if ts + CANDLE_S > t_x:
            break
        if sl_lvl is not None and o <= sl_lvl:
            return pe, o, ts, "sl_gap"
        if sl_lvl is not None and l <= sl_lvl:
            return pe, sl_lvl, ts, "sl"
        if tp_lvl is not None and o >= tp_lvl:
            return pe, o, ts, "tp"
        if tp_lvl is not None and h >= tp_lvl:
            return pe, tp_lvl, ts, "tp"
    if mig:
        return pe, mig["price"], max(mig["ts"], mig["created"]), "migrated"
    px, _ = last_close_at(p, t_x)
    return pe, (px if px is not None else pe), t_x, "time"


def trade_return(p: PoolData, path, size_usd: float, entry_reserve: float) -> float:
    """Net return on `size_usd` after costs on both legs."""
    pe, px, tx, reason = path
    fee = fee_for(p.dex)
    bc = buy_cost_frac(size_usd, entry_reserve, fee)
    value_mid = size_usd * (1 - bc) * (px / pe)
    if reason == "migrated":   # sold in the new pool, against its liquidity and fee
        sc = sell_cost_frac(max(value_mid, 1e-9), p.succ.get("reserve") or 0.0, fee_for(p.succ.get("dex")))
    else:
        sc = sell_cost_frac(max(value_mid, 1e-9), reserve_estimate(p, tx), fee)
    return value_mid * (1 - sc) / size_usd - 1.0


@dataclass(frozen=True)
class Strategy:
    entry_age_h: int = 1
    min_reserve: float = 3000
    min_vol_h1: float = 0.0
    ret_floor: float | None = None   # price(entry)/price(first candle) - 1 >= this
    tp: float | None = None
    sl: float | None = None
    hold_h: int = 24
    size_usd: float = 100
    safety: str = "none"             # none | renounced | renounced_top10


INFO_LAG_S = 1800      # token info is captured ~1h after launch; allow 30 min slack at the 1h entry
TOP10_MAX = 30.0


def safety_ok(p: PoolData, s: Strategy) -> bool:
    if s.safety == "none":
        return True
    i = p.info
    if not i or not i.get("found") or i["age_s"] > s.entry_age_h * HOUR + INFO_LAG_S:
        return False     # unknown means we could not have known: not tradable under this rule
    if i.get("mint_authority") != "no" or i.get("freeze_authority") != "no":
        return False
    if s.safety == "renounced_top10":
        t = i.get("top10_pct")
        return t is not None and t <= TOP10_MAX
    return True


def entry_ok(p: PoolData, s: Strategy):
    """Point-in-time entry test. Returns (ok, reserve_at_entry)."""
    mark = MARK_BY_HOURS.get(s.entry_age_h, "")
    snap = p.snaps.get(mark)
    if not snap or snap["missing"]:
        return False, 0.0
    if mark_for_age(snap["age_s"]) != mark:
        return False, 0.0   # snapshot taken outside this mark's window (late capture): not point-in-time
    res = snap["reserve_usd"] or 0.0
    if res < s.min_reserve or (snap["vol_h1"] or 0.0) < s.min_vol_h1:
        return False, res
    if not safety_ok(p, s):
        return False, res
    if s.ret_floor is not None:
        t_e = p.created + s.entry_age_h * HOUR
        pe, _ = last_close_at(p, t_e)
        p0 = first_close(p)
        if pe is None or not p0 or (pe / p0 - 1) < s.ret_floor:
            return False, res
    return True, res


def run_strategy(pools: list[PoolData], s: Strategy, now: int, cache: dict | None = None) -> list[dict]:
    out = []
    cache = {} if cache is None else cache
    for p in pools:
        if p.created + (s.entry_age_h + s.hold_h) * HOUR > now:
            continue  # horizon not yet elapsed: excluded by time, not by outcome
        ok, res = entry_ok(p, s)
        if not ok:
            continue
        key = (p.id, s.entry_age_h, s.hold_h, s.tp, s.sl)
        if key not in cache:
            cache[key] = simulate_path(p, s.entry_age_h, s.hold_h, s.tp, s.sl)
        path = cache[key]
        if path is None:
            continue
        out.append({"id": p.id, "created": p.created, "reason": path[3],
                    "ret": trade_return(p, path, s.size_usd, res)})
    return out


def summarize(trades: list[dict], size_usd: float, seed: int = 7, ci: bool = True) -> dict:
    n = len(trades)
    if n == 0:
        return {"n": 0}
    r = sorted(t["ret"] for t in trades)
    mean = sum(r) / n
    q = lambda f: r[min(n - 1, int(f * n))]
    rng = random.Random(seed)
    boots = sorted(sum(rng.choice(r) for _ in range(n)) / n for _ in range(300)) if (ci and n >= 10) else []
    # equity curve in launch order, equal size, for max drawdown
    eq, peak, mdd = 0.0, 0.0, 0.0
    for t in sorted(trades, key=lambda t: t["created"]):
        eq += t["ret"] * size_usd
        peak = max(peak, eq)
        mdd = max(mdd, peak - eq)
    return {
        "n": n, "mean": mean, "median": statistics.median(r), "win": sum(1 for x in r if x > 0) / n,
        "p5": q(0.05), "p95": q(0.95), "worst": r[0], "best": r[-1],
        "rug": sum(1 for x in r if x <= -0.9) / n,
        "ci_lo": boots[int(0.025 * len(boots))] if boots else None,
        "ci_hi": boots[int(0.975 * len(boots)) - 1] if boots else None,
        "pnl_usd": sum(r) * size_usd, "max_dd_usd": mdd,
        "stop_share": sum(1 for t in trades if t["reason"].startswith("sl")) / n,
        "tp_share": sum(1 for t in trades if t["reason"] == "tp") / n,
        "mig_share": sum(1 for t in trades if t["reason"] == "migrated") / n,
    }


GRID = {
    "entry_age_h": [1, 6, 24],
    "min_reserve": [3000, 10000, 25000],
    "ret_floor": [None, 0.0, 0.5],
    "tp": [None, 0.5, 1.0, 3.0],
    "sl": [None, 0.3, 0.6],
    "hold_h": [6, 24, 72],
    "size_usd": [100, 1000, 5000],
    "safety": ["none", "renounced", "renounced_top10"],
}


def iter_grid(grid: dict = GRID):
    keys = list(grid)
    for vals in product(*(grid[k] for k in keys)):
        yield Strategy(**dict(zip(keys, vals)))
