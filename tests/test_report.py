import random
from longtail.store import connect
from longtail.report import build, COLS, load_pools, is_survivor
from longtail.backtest import GRID

H = 3600


def seed_db(path, n=120, t0=1_000_000):
    con = connect(path)
    rng = random.Random(1)
    for i in range(n):
        pid, created = f"solana_p{i}", t0 + i * 600
        rug = rng.random() < 0.5
        con.execute("INSERT INTO pools VALUES (?,?,?,?,?,?,?,?,?)",
                    (pid, f"p{i}", f"t{i}", "sol", "pumpswap", f"T{i}", created, created, 1))
        res = 20000.0
        for mark, h in [("disc", 0), ("1h", 1), ("6h", 6), ("24h", 24), ("72h", 72)]:
            r = res if not rug or h < 6 else (0.0 if h >= 24 else 500.0)
            con.execute("INSERT INTO snaps VALUES (?,?,?,?,0,?,?,?,?,?,?,?,?,?,?)",
                        (pid, mark, created + h * H, h * H, r, 1.0, 1e5, 500.0, 2000.0, 10, 8, 9, None, None))
        con.execute("INSERT INTO tokinfo VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                    (pid, created + H, H, 1, 50.0, "yes" if rug else "no", "no", 100, 60.0 if rug else 20.0, 0.0, 1, 1))
        p = 1.0
        for k in range(0, 4 * 24 * 4):
            if rug and k == 30:
                p = 0.01
            o = p
            p = p * (1 + rng.uniform(-0.01, 0.012)) if not (rug and k >= 30) else p
            con.execute("INSERT INTO ohlcv VALUES (?,?,?,?,?,?,?,?)",
                        (pid, "m15", created + k * 900, o, max(o, p) * 1.003, min(o, p) * 0.997, p, 10.0))
    con.commit()
    return con


def test_build_end_to_end(tmp_path):
    db = str(tmp_path / "t.db")
    seed_db(db)
    small = {"entry_age_h": [1], "min_reserve": [3000], "ret_floor": [None], "tp": [None, 1.0],
             "sl": [None, 0.3], "hold_h": [24], "size_usd": [100], "safety": ["none", "renounced"]}
    res = build(db, now=1_000_000 + 200 * H, grid=small)
    assert res["cols"] == COLS and len(res["grid"]) == 8
    ix = {c: i for i, c in enumerate(COLS)}
    bh = [r for r in res["grid"] if r[ix["tp"]] is None and r[ix["sl"]] is None]
    buyhold = [r for r in bh if r[ix["safety"]] == "none"][0]
    safe = [r for r in bh if r[ix["safety"]] == "renounced"][0]
    # in this synthetic world every rug keeps mint authority, so the safety rule removes them
    assert safe[ix["mean"]] > buyhold[ix["mean"]] + 0.3 and safe[ix["n"]] < buyhold[ix["n"]]
    # half the pools rug, so unprotected buy&hold loses and the survivor-only view looks better
    assert buyhold[ix["mean"]] < -0.2
    assert buyhold[ix["mean_surv"]] > buyhold[ix["mean"]]
    assert res["survivor_bias"]["strategies_compared"] >= 0
    assert res["cohort"]["pools_tracked"] == 120 and res["cohort"]["survival"]
    rf = {x["label"]: x for x in res["cohort"]["risk_factors"]}
    assert rf["Mint authority still active"]["drained_pct"] > rf["Mint authority renounced"]["drained_pct"]


def test_survivor_rule(tmp_path):
    db = str(tmp_path / "t.db")
    con = seed_db(db, n=10)
    pools = load_pools(con)
    assert any(is_survivor(p) for p in pools) and not all(is_survivor(p) for p in pools)


def test_export_roundtrip_rebuilds_same_grid(tmp_path):
    from longtail.export import export, unpack
    db = str(tmp_path / "t.db"); seed_db(db, n=40)
    st = export(db, str(tmp_path / "snap.db"))
    assert st["pools"] == 40 and st["ohlcv"] > 1000 and st["gz_bytes"] > 0
    unpack(str(tmp_path / "snap.db.gz"), str(tmp_path / "snap_u.db"))
    small = {"entry_age_h": [1], "min_reserve": [3000], "ret_floor": [None], "tp": [None], "sl": [None],
             "hold_h": [24], "size_usd": [100], "safety": ["none"]}
    a = build(db, now=1_000_000 + 200 * H, grid=small)["grid"]
    b = build(str(tmp_path / "snap_u.db"), now=1_000_000 + 200 * H, grid=small)["grid"]
    assert a == b
