from longtail.quality import candles_inconsistent, candles_off_snapshots, snaps_inconsistent


def test_price_jump_with_flat_liquidity_is_flagged():
    # real case: 0.0000865 -> 4.15 USD while TVL stayed ~$155k
    assert snaps_inconsistent([(8.6e-5, 158629.0), (8.6e-5, 155317.0), (4.15, 157235.0)])


def test_price_jump_with_liquidity_move_is_kept():
    assert not snaps_inconsistent([(1e-6, 1000.0), (2e-4, 50000.0)])   # 200x price, 50x TVL
    assert not snaps_inconsistent([(1.0, 1000.0), (50.0, 1100.0)])      # 50x price: below threshold


def test_candle_jump_bracketed_by_flat_liquidity_is_flagged():
    snaps = [(0, 13149.0), (3600, 13755.0), (7200, 13639.0)]
    assert candles_inconsistent([(900, 8.5e-6), (1800, 15.07)], snaps)
    assert not candles_inconsistent([(900, 8.5e-6), (1800, 9.0e-6)], snaps)


def test_candle_jump_outside_snapshot_bracket_is_kept():
    assert not candles_inconsistent([(9000, 1e-6), (9900, 1.0)], [(0, 1000.0), (3600, 1000.0)])


def test_candle_far_from_nearby_snapshot_is_flagged():
    # real case: 72h snapshot 0.000278 USD, candle 33 min later closes at 0.433 USD
    snaps = [(0, 0.000277), (3000, 0.000278)]
    assert candles_off_snapshots([(4980, 0.433)], snaps)
    assert not candles_off_snapshots([(4980, 0.0003)], snaps)
    assert not candles_off_snapshots([(3000 + 7200, 0.433)], snaps)   # too far in time to judge


def test_candle_far_below_snapshot_is_a_rug_and_kept():
    assert not candles_off_snapshots([(4980, 1e-8)], [(3000, 6e-6)])
