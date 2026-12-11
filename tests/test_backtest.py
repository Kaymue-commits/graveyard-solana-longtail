import math
from longtail.backtest import PoolData, Strategy, simulate_path, run_strategy, summarize, reserve_estimate, entry_ok
from longtail.costs import buy_cost_frac, sell_cost_frac

H = 3600
T0 = 1_000_000


def snap(age_h, reserve, vol=1000.0, missing=False):
    return {"age_s": age_h * H, "missing": missing, "reserve_usd": reserve, "vol_h1": vol}


def candles(prices, start=T0 + 0, step=900):
    """prices: list of (o,h,l,c). One candle per 15 minutes."""
    return [(start + i * step, o, h, l, c, 1.0) for i, (o, h, l, c) in enumerate(prices)]


def flat(n, price=1.0):
    return [(price, price, price, price)] * n


def mk(prices, snaps=None, dex="pumpswap"):
    snaps = snaps or {"1h": snap(1, 50000), "6h": snap(6, 50000), "24h": snap(24, 50000)}
    return PoolData("p", T0, dex, snaps, candles(prices))


def test_take_profit_hit_fills_at_level():
    # entry at 1h (index 3 is last complete candle by T0+1h). Then price spikes +60% intrabar.
    prices = flat(4) + [(1.0, 1.6, 0.99, 1.5)] + flat(20, 1.5)
    p = mk(prices)
    pe, px, ts, why = simulate_path(p, 1, 6, tp=0.5, sl=None)
    assert why == "tp" and math.isclose(px, 1.5) and pe == 1.0


def test_stop_checked_before_tp_in_same_candle():
    prices = flat(4) + [(1.0, 2.0, 0.6, 1.0)] + flat(10)
    p = mk(prices)
    _, px, _, why = simulate_path(p, 1, 6, tp=0.5, sl=0.3)
    assert why == "sl" and math.isclose(px, 0.7)


def test_gap_down_fills_at_open_not_at_stop():
    prices = flat(4) + [(0.2, 0.25, 0.1, 0.1)] + flat(10, 0.1)
    p = mk(prices)
    _, px, _, why = simulate_path(p, 1, 6, tp=None, sl=0.3)
    assert why == "sl_gap" and math.isclose(px, 0.2)


def test_time_exit_uses_last_completed_candle():
    prices = flat(4) + [(1, 1, 1, 1.1)] * 30
    p = mk(prices)
    pe, px, tx, why = simulate_path(p, 1, 2, None, None)
    assert why == "time" and math.isclose(px, 1.1) and tx == T0 + 3 * H


def test_no_entry_without_trades_before_entry_time():
    p = PoolData("p", T0, "pumpswap", {"1h": snap(1, 50000)}, candles(flat(4), start=T0 + 2 * H))
    assert simulate_path(p, 1, 2, None, None) is None


def test_entry_filter_uses_point_in_time_reserve_and_missing():
    p = mk(flat(40))
    assert entry_ok(p, Strategy(entry_age_h=1, min_reserve=40000))[0]
    assert not entry_ok(p, Strategy(entry_age_h=1, min_reserve=60000))[0]
    p2 = mk(flat(40), snaps={"1h": snap(1, None, missing=True)})
    assert not entry_ok(p2, Strategy(entry_age_h=1))[0]


def test_ret_floor_filters_on_data_known_at_entry():
    prices = [(1, 1, 1, 1)] + [(1, 1.2, 1, 1.2)] * 40
    p = mk(prices)
    assert entry_ok(p, Strategy(entry_age_h=1, ret_floor=0.1))[0]
    assert not entry_ok(p, Strategy(entry_age_h=1, ret_floor=0.5))[0]


def test_reserve_estimate_is_min_of_neighbours():
    p = mk(flat(5), snaps={"1h": snap(1, 50000), "6h": snap(6, 2000)})
    assert reserve_estimate(p, T0 + 3 * H) == 2000          # next snapshot is lower
    assert reserve_estimate(p, T0 + 7 * H) == 2000


def test_costs_applied_on_both_legs():
    prices = flat(40)
    p = mk(prices, snaps={"1h": snap(1, 20000), "6h": snap(6, 20000), "24h": snap(24, 20000)})
    now = T0 + 100 * H
    tr = run_strategy([p], Strategy(entry_age_h=1, min_reserve=1000, hold_h=6, size_usd=1000), now)
    assert len(tr) == 1
    bc = buy_cost_frac(1000, 20000, 0.0025)
    val = 1000 * (1 - bc)
    sc = sell_cost_frac(val, 20000, 0.0025)
    assert math.isclose(tr[0]["ret"], val * (1 - sc) / 1000 - 1)
    assert tr[0]["ret"] < -0.1   # round trip on $20k TVL for $1k is expensive


def test_unfinished_horizon_is_excluded_by_time_not_outcome():
    p = mk(flat(40))
    assert run_strategy([p], Strategy(entry_age_h=1, hold_h=72), T0 + 10 * H) == []


def test_rug_counts_in_stats():
    prices = flat(4) + [(1.0, 1.0, 0.001, 0.001)] + flat(30, 0.001)
    p = mk(prices, snaps={"1h": snap(1, 50000), "6h": snap(6, 10.0), "24h": snap(24, 0.0)})
    tr = run_strategy([p], Strategy(entry_age_h=1, min_reserve=1000, hold_h=6, size_usd=100), T0 + 100 * H)
    st = summarize(tr, 100)
    assert st["n"] == 1 and st["rug"] == 1.0 and st["worst"] <= -0.99


def test_summarize_basic_stats():
    tr = [{"ret": r, "created": i, "reason": "time"} for i, r in enumerate([-1.0, 0.5, 0.5, 1.0])]
    st = summarize(tr, 100)
    assert st["n"] == 4 and math.isclose(st["mean"], 0.25) and st["win"] == 0.75
    assert st["rug"] == 0.25 and math.isclose(st["pnl_usd"], 100.0)
    assert st["max_dd_usd"] == 100.0


def test_safety_rules_use_point_in_time_info_and_treat_unknown_as_untradable():
    def info(mint="no", freeze="no", top10=20.0, age=H, found=1):
        return {"found": found, "age_s": age, "mint_authority": mint, "freeze_authority": freeze, "top10_pct": top10}
    p = mk(flat(40)); st = Strategy(entry_age_h=1, safety="renounced")
    assert not entry_ok(p, st)[0]                          # no info: cannot know, no trade
    p.info = info(); assert entry_ok(p, st)[0]
    p.info = info(mint="yes"); assert not entry_ok(p, st)[0]
    p.info = info(freeze="yes"); assert not entry_ok(p, st)[0]
    p.info = info(age=3 * H); assert not entry_ok(p, st)[0]   # captured after the entry time: look-ahead
    p.info = info(top10=45.0)
    assert entry_ok(p, st)[0] and not entry_ok(p, Strategy(entry_age_h=1, safety="renounced_top10"))[0]


def test_graduation_is_sold_in_the_new_pool_not_counted_as_a_rug():
    from longtail.backtest import trade_return
    # pump.fun curve pool: liquidity goes to ~0 at 3h because the token graduated to PumpSwap at 2h
    snaps = {"1h": snap(1, 20000), "3h": snap(3, 0.0), "6h": snap(6, 0.0)}
    p = mk(flat(4) + flat(40, 2.0), snaps=snaps, dex="pump-fun")
    p.succ = {"pool": "q", "ts": T0 + 2 * H + 60, "created": T0 + 2 * H, "price": 2.0, "reserve": 80000, "dex": "pumpswap"}
    path = simulate_path(p, 1, 6, tp=None, sl=None)
    assert path[3] == "migrated" and path[1] == 2.0
    r = trade_return(p, path, 100, 20000)
    assert r > 0.8                                   # doubled, minus costs in two pools
    p.succ = None                                    # without graduation handling: drained, ~-100%
    assert trade_return(p, simulate_path(p, 1, 6, None, None), 100, 20000) < -0.9


def test_graduation_only_applies_to_bonding_curve_pools():
    from longtail.backtest import migration_in
    p = mk(flat(40), dex="pumpswap")
    p.succ = {"pool": "q", "ts": T0 + 2 * H, "created": T0 + 2 * H, "price": 1.0, "reserve": 1, "dex": "meteora-damm-v2"}
    assert migration_in(p, T0 + H, T0 + 7 * H) is None


def test_classify_outcomes():
    from longtail.outcomes import classify
    s = {"created": 100, "ts": 110}
    assert classify(10000, 0, 200, s) == "migrated"
    assert classify(10000, 0, 50, s) == "drained"      # graduation after the snapshot does not count
    assert classify(10000, 0, 200, None) == "drained"
    assert classify(10000, 6000, 200, None) == "held"
