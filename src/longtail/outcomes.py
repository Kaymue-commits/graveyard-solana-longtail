"""Graduations vs rugs.

A bonding-curve pool (pump.fun, Meteora DBC, LaunchLab, ...) ends with ~0 liquidity whether the token
died or *graduated*: on graduation the launchpad moves the liquidity into a new AMM pool for the same
mint. Counting graduations as rugs would make the best tokens look like the worst ones, so every
outcome here is classified as held / migrated / drained.

Graduation target = the first later pool for the same base mint on the launchpad's migration venue,
created at least a minute after the curve pool (pools opened in the same minute are parallel
listings, not migrations). Only data the collector saw at the time is used: the target's discovery
snapshot (price, liquidity, first_seen).
"""
from __future__ import annotations

from collections import defaultdict

GRAD_TARGETS = {
    "pump-fun": {"pumpswap"},
    "meteora-dbc": {"meteora-damm-v2", "meteora", "meteora-damm"},
    "bags-fm": {"meteora-damm-v2", "meteora"},
    "raydium-launchlab": {"raydium", "raydium-cpmm", "raydium-clmm"},
    "stonkfun": {"pumpswap", "meteora-damm-v2", "raydium"},
    "moonshot": {"raydium", "meteora", "meteora-damm-v2"},
    "boop-fun": {"raydium", "meteora-damm-v2"},
}
MIN_LAG_S = 60


def successors(con) -> dict[str, dict]:
    """pool_id -> graduation target {pool, ts, created, price, reserve, dex} for curve pools that have one."""
    by_tok: dict = defaultdict(list)
    for r in con.execute(
            """SELECT p.id, p.base_token, p.dex, p.created_at, p.first_seen, d.price_usd, d.reserve_usd
               FROM pools p LEFT JOIN snaps d ON d.pool_id=p.id AND d.mark='disc'"""):
        if r[1]:
            by_tok[r[1]].append(r)
    out = {}
    for rows in by_tok.values():
        if len(rows) < 2:
            continue
        rows.sort(key=lambda r: r[3])
        for i, src in enumerate(rows):
            targets = GRAD_TARGETS.get(src[2])
            if not targets:
                continue
            for t in rows[i + 1:]:
                if t[3] >= src[3] + MIN_LAG_S and t[2] in targets:
                    out[src[0]] = {"pool": t[0], "ts": t[4], "created": t[3], "price": t[5], "reserve": t[6], "dex": t[2]}
                    break
    return out


def classify(launch_reserve: float, snap_reserve: float | None, snap_ts: int, succ: dict | None) -> str:
    """held (>=50% of launch liquidity), migrated (curve emptied after a graduation), drained (<10%), or mid."""
    r = snap_reserve or 0.0
    if r >= 0.5 * launch_reserve:
        return "held"
    if r < 0.1 * launch_reserve:
        if succ and succ["created"] <= snap_ts:
            return "migrated"
        return "drained"
    return "mid"
