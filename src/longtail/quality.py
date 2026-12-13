"""Data-quality screen: impossible price prints.

GeckoTerminal occasionally reports a pool price that is off by orders of magnitude (e.g. 4.15 USD for a
token that traded at 0.0000865 USD an hour earlier) while the pool's liquidity (TVL) and FDV are unchanged.
In a constant-product pool the token price moves with the square of the quote reserve, so a 100x price
move with less than a 3x change in TVL cannot be a real trade. Such prints turned a handful of pools into
"+77,000%" trades and dominated every mean, so these pools are excluded from all price-based studies
(snapshot study and candle grid). Liquidity-based statistics (cohort survival, drained/graduated) keep them.

Rule (per tracked pool), PRICE_X = 100, RESERVE_X = 3:
  * snapshots: two non-missing snapshots whose prices differ by > PRICE_X while their TVLs differ by < RESERVE_X;
  * candles: two consecutive 15m closes differing by > PRICE_X while the TVL bracketing that moment
    (last snapshot before and first snapshot after) differs by < RESERVE_X;
  * candle vs snapshot: a 15m close more than PRICE_X *above* the price of a post-launch snapshot (not the
    discovery one) taken within NEAR_S (1h) of that candle. Only upward: a 100x drop is what a rug looks like,
    and dropping real rugs would flatter every result.
"""
from __future__ import annotations

import bisect

PRICE_X = 100.0
RESERVE_X = 3.0
NEAR_S = 3600
RULE = (f"pool excluded from price-based studies if its price moves > {PRICE_X:.0f}x while its liquidity "
        f"moves < {RESERVE_X:.0f}x (between two snapshots, or between two consecutive 15m candles), or if a "
        f"15m close is > {PRICE_X:.0f}x above a post-launch snapshot price taken within 1h")


def _ratio(a: float, b: float) -> float:
    return max(a / b, b / a)


def snaps_inconsistent(snaps: list[tuple[float, float]]) -> bool:
    """snaps: (price_usd, reserve_usd) of non-missing snapshots with both > 0."""
    for i in range(len(snaps)):
        for j in range(i + 1, len(snaps)):
            (p1, r1), (p2, r2) = snaps[i], snaps[j]
            if _ratio(p1, p2) > PRICE_X and _ratio(r1, r2) < RESERVE_X:
                return True
    return False


def candles_off_snapshots(candles: list[tuple[int, float]], snaps_px: list[tuple[int, float]]) -> bool:
    """candles: (ts, close); snaps_px: (ts, price_usd) sorted, non-missing, price > 0, no discovery snapshot."""
    ts = [t for t, _ in snaps_px]
    for t, c in candles:
        if c <= 0:
            continue
        i = bisect.bisect_left(ts, t)
        for j in (i - 1, i):
            if 0 <= j < len(ts) and abs(ts[j] - t) <= NEAR_S and c > PRICE_X * snaps_px[j][1]:
                return True
    return False


def candles_inconsistent(candles: list[tuple[int, float]], snaps_ts: list[tuple[int, float]]) -> bool:
    """candles: (ts, close) sorted; snaps_ts: (ts, reserve_usd) sorted, non-missing, reserve > 0."""
    ts = [t for t, _ in snaps_ts]
    for (t0, c0), (t1, c1) in zip(candles, candles[1:]):
        if c0 <= 0 or c1 <= 0 or _ratio(c0, c1) <= PRICE_X:
            continue
        i = bisect.bisect_right(ts, t1) - 1
        if i < 0 or i + 1 >= len(ts):
            continue   # not bracketed by snapshots: cannot judge, keep
        if _ratio(snaps_ts[i][1], snaps_ts[i + 1][1]) < RESERVE_X:
            return True
    return False


def bad_price_pools(con) -> set[str]:
    snaps: dict = {}
    post: dict = {}
    for pid, mark, ts, p, r in con.execute(
            """SELECT s.pool_id, s.mark, s.ts, s.price_usd, s.reserve_usd FROM snaps s JOIN pools q ON q.id = s.pool_id
               WHERE q.tracked = 1 AND s.missing = 0 AND s.price_usd > 0 AND s.reserve_usd > 0 ORDER BY s.pool_id, s.ts"""):
        snaps.setdefault(pid, []).append((ts, p, r))
        if mark != "disc":
            post.setdefault(pid, []).append((ts, p))
    bad = {pid for pid, v in snaps.items() if snaps_inconsistent([(p, r) for _, p, r in v])}
    cur, buf = None, []

    def check(pid, buf):
        if pid and pid not in bad and pid in snaps and (
                candles_inconsistent(buf, [(t, r) for t, _, r in snaps[pid]])
                or candles_off_snapshots(buf, post.get(pid, []))):
            bad.add(pid)
    for pid, ts, c in con.execute("SELECT pool_id, ts, c FROM ohlcv WHERE tf = 'm15' ORDER BY pool_id, ts"):
        if pid != cur:
            check(cur, buf)
            cur, buf = pid, []
        buf.append((ts, c))
    check(cur, buf)
    return bad
