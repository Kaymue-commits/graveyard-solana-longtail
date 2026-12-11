import math

from longtail.signals import auc, fit_logistic, net_return, outcome, score, is_survivor


def test_auc_perfect_random_and_ties():
    assert auc([0.1, 0.2, 0.8, 0.9], [0, 0, 1, 1]) == 1.0
    assert auc([0.9, 0.8, 0.2, 0.1], [0, 0, 1, 1]) == 0.0
    assert auc([0.5, 0.5, 0.5, 0.5], [0, 1, 0, 1]) == 0.5
    assert auc([1, 2], [1, 1]) is None


def test_logistic_learns_a_separable_feature():
    X = [[i / 10] for i in range(20)]
    y = [0] * 10 + [1] * 10
    m = fit_logistic(X, y)
    assert score(m, [0.0]) < 0.2 < 0.8 < score(m, [1.9])


def _pool(dex="pump-fun", succ=None, exit_res=0.0, exit_px=1.0):
    e = {"ts": 3600, "age_s": 3600, "reserve_usd": 20000.0, "price_usd": 1.0, "missing": 0}
    x = {"ts": 6 * 3600, "age_s": 6 * 3600, "reserve_usd": exit_res, "price_usd": exit_px, "missing": 0}
    return {"dex": dex, "entry": e, "launch_reserve": 10000.0, "snaps": {"1h": e, "6h": x}, "succ": succ}


def test_graduated_curve_pool_is_sold_in_new_pool():
    s = {"pool": "q", "ts": 2 * 3600, "created": 2 * 3600, "price": 3.0, "reserve": 100000.0, "dex": "pumpswap"}
    p = _pool(succ=s)
    assert outcome(p, "6h") == "migrated"
    assert net_return(p, "6h", 100) > 1.5            # tripled, minus costs
    assert net_return(_pool(), "6h", 100) < -0.99    # same pool without graduation: a real drain


def test_graduation_ignored_for_amm_pools():
    s = {"pool": "q", "ts": 2 * 3600, "created": 2 * 3600, "price": 3.0, "reserve": 100000.0, "dex": "meteora-damm-v2"}
    p = _pool(dex="pumpswap", succ=s)
    assert outcome(p, "6h") == "drained"


def test_survivor_needs_72h_observation():
    assert is_survivor(_pool()) is None
