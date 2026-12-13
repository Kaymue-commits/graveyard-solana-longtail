"""Early-warning study on point-in-time snapshots (no candles needed, so the sample is large).

For every tracked pool with an in-window snapshot at the entry age (default 1h) and $3k+ liquidity
at that moment, we know only what the collector saw by then (discovery + entry snapshot). We then
look at what happened at each later mark: held / migrated (graduated) / drained, and the net return
of a buy at the entry snapshot held to that mark, with both-leg costs (pool fee + constant-product
impact on the snapshot liquidity + network fee). A pool that graduates is sold in its new pool at
the first observation of that pool.

A logistic rug-risk score is fitted on the first 60% of launches (by creation time) and judged only
on the last 40%. Pure Python, deterministic.
"""
from __future__ import annotations

import math
import random
import statistics
from collections import Counter

from .backtest import BONDING_CURVE_DEXES
from .collector import mark_for_age
from .costs import buy_cost_frac, fee_for, sell_cost_frac
from .outcomes import classify, successors

ENTRY_MIN_RESERVE = 3000.0
SURVIVOR_MARK, SURVIVOR_MIN_RESERVE = "72h", 5000.0
SPLIT = 0.6

FEATURES = [
    ("bonding_curve", "pool is a bonding curve (pump.fun, Meteora DBC, ...)"),
    ("graduated", "pool was opened by a curve graduation"),
    ("log_reserve", "log liquidity at entry"),
    ("reserve_chg", "liquidity change, launch to entry (log)"),
    ("price_chg", "price change, launch to entry (log)"),
    ("buy_share", "buys / (buys + sells), last hour"),
    ("log_traders", "log unique traders, last hour"),
    ("turnover", "volume last hour / liquidity (log)"),
    ("fdv_to_liq", "FDV / liquidity (log)"),
]
# Subset a browser can compute from one live pool lookup (+ the mint's pool list): used by the live checker.
LIVE_FEATURES = ["bonding_curve", "graduated", "log_reserve", "buy_share", "log_traders", "turnover", "fdv_to_liq"]


def _lg(x):
    return math.log(max(x, 1e-9))


def load_panel(con, entry: str = "1h", exclude: set[str] | None = None) -> list[dict]:
    if exclude is None:
        from .quality import bad_price_pools
        exclude = bad_price_pools(con)
    snaps: dict = {}
    for r in con.execute("""SELECT s.* FROM snaps s JOIN pools p ON p.id=s.pool_id WHERE p.tracked=1"""):
        if r["mark"] == "disc" or mark_for_age(r["age_s"]) == r["mark"]:
            snaps.setdefault(r["pool_id"], {})[r["mark"]] = dict(r)
    succ = successors(con)
    grads = {v["pool"]: v for v in succ.values()}
    out = []
    for r in con.execute("SELECT id, created_at, dex FROM pools WHERE tracked=1 ORDER BY created_at"):
        if r["id"] in exclude:
            continue
        s = snaps.get(r["id"], {})
        e, d = s.get(entry), s.get("disc")
        if not e or not d or e["missing"] or (e["reserve_usd"] or 0) < ENTRY_MIN_RESERVE or not e["price_usd"]:
            continue
        b, sl = e["buys_h1"] or 0, e["sells_h1"] or 0
        x = {
            "bonding_curve": 1.0 if r["dex"] in BONDING_CURVE_DEXES else 0.0,
            "graduated": 1.0 if r["id"] in grads else 0.0,
            "log_reserve": _lg(e["reserve_usd"]),
            "reserve_chg": _lg((e["reserve_usd"] or 0) / max(d["reserve_usd"] or 0, 1.0)) if d["reserve_usd"] else 0.0,
            "price_chg": _lg(e["price_usd"] / d["price_usd"]) if d["price_usd"] else 0.0,
            "buy_share": b / (b + sl) if b + sl else 0.5,
            "log_traders": math.log1p(e["traders_h1"] or 0),
            "turnover": math.log1p((e["vol_h1"] or 0) / e["reserve_usd"]),
            "fdv_to_liq": _lg((e["fdv_usd"] or 0) / e["reserve_usd"]) if e["fdv_usd"] else 0.0,
        }
        out.append({"id": r["id"], "created": r["created_at"], "dex": r["dex"], "x": x, "entry": e,
                    "launch_reserve": d["reserve_usd"] or 0.0, "snaps": s, "succ": succ.get(r["id"])})
    return out


def outcome(p: dict, mark: str) -> str | None:
    s = p["snaps"].get(mark)
    if not s:
        return None
    succ = p["succ"] if (p["dex"] in BONDING_CURVE_DEXES) else None
    ref = max(p["launch_reserve"], p["entry"]["reserve_usd"] or 0)
    return classify(ref, None if s["missing"] else s["reserve_usd"], s["ts"], succ)


def net_return(p: dict, mark: str, size: float) -> float | None:
    """Buy at the entry snapshot, sell at `mark` (or in the graduation pool if it graduated first)."""
    s = p["snaps"].get(mark)
    if not s:
        return None
    e = p["entry"]
    fee = fee_for(p["dex"])
    bc = buy_cost_frac(size, e["reserve_usd"], fee)
    m = p["succ"] if p["dex"] in BONDING_CURVE_DEXES else None
    if m and m.get("price") and e["ts"] < m["created"] <= s["ts"]:
        px, res, fx = m["price"], m.get("reserve") or 0.0, fee_for(m.get("dex"))
    else:
        px, res, fx = (s["price_usd"] or 0.0), (0.0 if s["missing"] else (s["reserve_usd"] or 0.0)), fee
    mid = size * (1 - bc) * (px / e["price_usd"])
    return mid * (1 - sell_cost_frac(max(mid, 1e-9), res, fx)) / size - 1.0


def is_survivor(p: dict) -> bool | None:
    s = p["snaps"].get(SURVIVOR_MARK)
    if not s:
        return None
    if p["succ"] and p["dex"] in BONDING_CURVE_DEXES and p["succ"]["created"] <= s["ts"]:
        r = p["succ"].get("reserve") or 0
        return r >= SURVIVOR_MIN_RESERVE   # graduated: judged by its new pool (as a screener would show it)
    return not s["missing"] and (s["reserve_usd"] or 0) >= SURVIVOR_MIN_RESERVE


# ---------------- statistics ----------------
def boot_ci(xs: list[float], seed: int = 7, reps: int = 500):
    if len(xs) < 10:
        return None, None
    rng = random.Random(seed)
    n = len(xs)
    ms = sorted(sum(rng.choice(xs) for _ in range(n)) / n for _ in range(reps))
    return ms[int(0.025 * reps)], ms[int(0.975 * reps) - 1]


def summ(xs: list[float]) -> dict:
    if not xs:
        return {"n": 0}
    lo, hi = boot_ci(xs)
    s = sorted(xs)
    return {"n": len(xs), "mean": statistics.mean(xs), "median": statistics.median(xs),
            "win": sum(1 for x in xs if x > 0) / len(xs), "p5": s[int(0.05 * len(s))],
            "loss90": sum(1 for x in xs if x <= -0.9) / len(xs), "ci_lo": lo, "ci_hi": hi}


def auc(scores: list[float], labels: list[int]) -> float | None:
    pos = sum(labels)
    neg = len(labels) - pos
    if not pos or not neg:
        return None
    order = sorted(range(len(scores)), key=lambda i: scores[i])
    ranks = [0.0] * len(scores)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and scores[order[j + 1]] == scores[order[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[order[k]] = (i + j) / 2 + 1
        i = j + 1
    rp = sum(r for r, l in zip(ranks, labels) if l)
    return (rp - pos * (pos + 1) / 2) / (pos * neg)


def fit_logistic(X: list[list[float]], y: list[int], l2: float = 1e-2, iters: int = 400, lr: float = 0.5):
    """Standardised L2 logistic regression by full-batch gradient descent. Returns (mu, sd, w, b)."""
    k = len(X[0])
    mu = [statistics.mean(r[j] for r in X) for j in range(k)]
    sd = [statistics.pstdev([r[j] for r in X]) or 1.0 for j in range(k)]
    Z = [[(r[j] - mu[j]) / sd[j] for j in range(k)] for r in X]
    w, b, n = [0.0] * k, 0.0, len(Z)
    for _ in range(iters):
        gw, gb = [0.0] * k, 0.0
        for z, t in zip(Z, y):
            u = b + sum(wj * zj for wj, zj in zip(w, z))
            p = 1 / (1 + math.exp(-max(-30, min(30, u))))
            d = p - t
            gb += d
            for j in range(k):
                gw[j] += d * z[j]
        b -= lr * gb / n
        w = [wj - lr * (g / n + l2 * wj) for wj, g in zip(w, gw)]
    return mu, sd, w, b


def score(model, x: list[float]) -> float:
    mu, sd, w, b = model
    u = b + sum(wj * (xj - m) / s for wj, xj, m, s in zip(w, x, mu, sd))
    return 1 / (1 + math.exp(-max(-30, min(30, u))))


def study(con, entry: str = "1h", target: str = "24h", sizes=(100, 1000), keys: list[str] | None = None,
          panel: list[dict] | None = None) -> dict:
    panel = panel if panel is not None else load_panel(con, entry)
    keys = keys or [k for k, _ in FEATURES]
    lab = [p for p in panel if outcome(p, target) is not None]
    if len(lab) < 50:
        return {"entry": entry, "target": target, "n": len(lab)}
    cut = lab[int(len(lab) * SPLIT)]["created"]
    tr = [p for p in lab if p["created"] < cut]
    te = [p for p in lab if p["created"] >= cut]
    y = lambda ps: [1 if outcome(p, target) == "drained" else 0 for p in ps]
    model = fit_logistic([[p["x"][k] for k in keys] for p in tr], y(tr))
    for p in lab:
        p["risk"] = score(model, [p["x"][k] for k in keys])
    thr = sorted(p["risk"] for p in tr)
    q = lambda f: thr[int(f * (len(thr) - 1))]
    t_lo, t_hi = q(0.2), q(0.8)                   # cut-offs fixed on the in-sample part only

    def deciles(ps):
        ps = sorted(ps, key=lambda p: p["risk"])
        out = []
        for i in range(5):
            g = ps[i * len(ps) // 5:(i + 1) * len(ps) // 5]
            if not g:
                continue
            c = Counter(outcome(p, target) for p in g)
            out.append({"bucket": i + 1, "n": len(g), "risk_mean": statistics.mean(p["risk"] for p in g),
                        "risk_min": g[0]["risk"], "risk_max": g[-1]["risk"],
                        "drained_pct": 100 * c["drained"] / len(g), "migrated_pct": 100 * c["migrated"] / len(g),
                        "held_pct": 100 * c["held"] / len(g),
                        "mean_ret_100": statistics.mean(net_return(p, target, 100) for p in g)})
        return out

    # single-feature view: drained share in the top vs bottom fifth of each feature (in- and out-of-sample)
    feats = []
    for k, label in [f for f in FEATURES if f[0] in keys]:
        row = {"key": k, "label": label}
        for name, ps in (("is", tr), ("oos", te)):
            if k in ("bonding_curve", "graduated"):
                hi = [p for p in ps if p["x"][k] == 1]
                lo = [p for p in ps if p["x"][k] == 0]
            else:
                ss = sorted(ps, key=lambda p: p["x"][k])
                lo, hi = ss[:len(ss) // 5], ss[-(len(ss) // 5):]
            dr = lambda g: 100 * sum(1 for p in g if outcome(p, target) == "drained") / len(g) if g else None
            row[f"{name}_low"], row[f"{name}_high"] = dr(lo), dr(hi)
            row[f"{name}_n_low"], row[f"{name}_n_high"] = len(lo), len(hi)
        feats.append(row)

    strategies = {}
    for size in sizes:
        for name, ps in (("is", tr), ("oos", te)):
            allr = [net_return(p, target, size) for p in ps]
            safe = [net_return(p, target, size) for p in ps if p["risk"] <= t_lo]
            avoid = [net_return(p, target, size) for p in ps if p["risk"] < t_hi]
            risky = [net_return(p, target, size) for p in ps if p["risk"] >= t_hi]
            strategies[f"{size}_{name}"] = {"all": summ(allr), "lowest_risk_20": summ(safe),
                                            "skip_riskiest_20": summ(avoid), "riskiest_20": summ(risky)}

    # survivorship: same buy-and-hold, everyone vs pools a screener would still list at 72h
    surv = {}
    for size in sizes:
        known = [p for p in lab if is_survivor(p) is not None]
        everyone = [net_return(p, target, size) for p in known]
        survivors = [net_return(p, target, size) for p in known if is_survivor(p)]
        surv[str(size)] = {"everyone": summ(everyone), "survivors_only": summ(survivors),
                           "gap": (statistics.mean(survivors) - statistics.mean(everyone)) if survivors and everyone else None,
                           "survivor_share": len(survivors) / len(known) if known else None}
    oc = Counter(outcome(p, target) for p in lab)
    mu, sd, w, b = model
    return {
        "entry": entry, "target": target, "n": len(lab), "n_is": len(tr), "n_oos": len(te),
        "split_ts": cut, "outcomes": dict(oc),
        "auc_is": auc([p["risk"] for p in tr], y(tr)), "auc_oos": auc([p["risk"] for p in te], y(te)),
        "base_rate_is": sum(y(tr)) / len(tr), "base_rate_oos": sum(y(te)) / len(te),
        "weights": [{"key": k, "label": dict(FEATURES)[k], "w_std": wj} for k, wj in zip(keys, w)],
        "model": {"keys": keys, "mu": mu, "sd": sd, "w": w, "b": b},
        "threshold_low": t_lo, "threshold_high": t_hi,
        "buckets_oos": deciles(te), "buckets_is": deciles(tr), "features": feats,
        "strategies": strategies, "survivorship": surv,
        "bonding_curve_share": statistics.mean(p["x"]["bonding_curve"] for p in lab),
    }
