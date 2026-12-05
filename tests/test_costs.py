import math
from longtail.costs import buy_cost_frac, sell_cost_frac, exit_slippage_curve, fee_for


def test_buy_impact_matches_closed_form():
    # R=20000 -> Q=10000. Buying 1000 USD: impact 10%, fee 0.3%
    c = buy_cost_frac(1000, 20000, 0.003)
    expected = 1 - (1 - 0.003) / 1.1 + 0.05 / 1000
    assert math.isclose(c, expected, rel_tol=1e-12)


def test_sell_cost_closed_form():
    c = sell_cost_frac(1000, 20000, 0.003)
    expected = 1 - (1 - 0.003) * 10000 / 11000 + 0.05 / 1000
    assert math.isclose(c, expected, rel_tol=1e-12)


def test_costs_grow_with_size_and_shrink_with_depth():
    assert sell_cost_frac(2000, 50000, .003) > sell_cost_frac(500, 50000, .003)
    assert sell_cost_frac(500, 10000, .003) > sell_cost_frac(500, 100000, .003)


def test_dead_pool_costs_everything():
    assert buy_cost_frac(100, 0, .003) == 1.0
    assert sell_cost_frac(100, 0, .003) == 1.0


def test_curve_and_fee_lookup():
    cv = exit_slippage_curve(10000, 0.0025)
    assert [x["size_usd"] for x in cv] == [100, 500, 1000, 5000]
    assert cv[0]["exit_cost_pct"] < cv[-1]["exit_cost_pct"] < 100
    assert fee_for("pump-fun") == 0.01 and fee_for("unknown") == 0.003 and fee_for(None) == 0.003
