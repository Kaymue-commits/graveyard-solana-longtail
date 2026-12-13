"""Write the results block of README.md from web/data/results.json (no hand-typed numbers).
Usage: python scripts/readme_numbers.py [results.json] [README.md]"""
import json
import sys
import time
from pathlib import Path

res = Path(sys.argv[1] if len(sys.argv) > 1 else "web/data/results.json")
readme = Path(sys.argv[2] if len(sys.argv) > 2 else "README.md")
R = json.loads(res.read_text())
c, S = R["cohort"], R["signals"]
pc = lambda x, d=1: "n/a" if x is None else f"{x * 100:+.{d}f}%"
pp = lambda x, d=1: "n/a" if x is None else f"{x:.{d}f}%"
day = lambda t: time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(t))
surv = {s["mark"]: s for s in c["survival"]}
a, b = S["1h_6h"], S["1h_72h"]
top = a["buckets_oos"][-1]
low3 = a["buckets_oos"][:3]
low_dr = sum(x["drained_pct"] * x["n"] for x in low3) / sum(x["n"] for x in low3)
st = a["strategies"]
def cell(x):
    return f'{pc(x["mean"])} (95% CI {pc(x["ci_lo"])} to {pc(x["ci_hi"])}, n={x["n"]:,})'
lines = [
    f'Dataset frozen at **{day(R["generated_at"])}** ({R["source"]}). Launches recorded from {day(c["first_created"])} to {day(c["last_created"])}.',
    "",
    "| What | Number |",
    "|---|---|",
    f'| New Solana pools recorded at launch (all, rugs included) | **{c["pools_seen"]:,}** |',
    f'| Pools followed with liquidity snapshots (launch liquidity >= $3k, plus a 3% hash sample) | {c["pools_tracked"]:,} |',
    f'| Pools replayed with 15-minute candles (strategy lab) | {R["pools_with_candles"]:,} |',
    f'| $3k+ launches drained within 24h (liquidity < 10% of launch, nowhere to go) | **{pp(surv["24h"]["drained_pct"])}** of {surv["24h"]["n"]:,} |',
    f'| ...that graduated instead (curve emptied into a new pool) | {pp(surv["24h"]["migrated_pct"])} |',
    f'| Drained share if graduations are miscounted as rugs | {pp(surv["24h"]["naive_drained_pct"])} |',
    f'| Rug-risk score at 1h, AUC on unseen later launches (drained by 6h) | **{a["auc_oos"]:.3f}** (in-sample {a["auc_is"]:.3f}; {a["n_is"]:,} fitted / {a["n_oos"]:,} judged) |',
    f'| Drained by 6h, riskiest fifth vs safest three fifths (out of sample) | **{pp(top["drained_pct"])}** vs {pp(low_dr)} (base rate {pp(a["base_rate_oos"] * 100)}) |',
    f'| Buy every $3k+ pool at 1h, sell at 6h, $100, out of sample | {cell(st["100_oos"]["all"])} |',
    f'| Same, skipping the riskiest 20% by the score | {cell(st["100_oos"]["skip_riskiest_20"])} |',
    f'| Same, only the riskiest 20% | {cell(st["100_oos"]["riskiest_20"])} |',
    f'| Survivorship bias, 1h buy held to 72h, $100: everyone vs pools still listed at 72h | **{pc(b["survivorship"]["100"]["everyone"]["mean"])}** vs **{pc(b["survivorship"]["100"]["survivors_only"]["mean"])}** per trade (gap {pc(b["survivorship"]["100"]["gap"])}, n={b["survivorship"]["100"]["everyone"]["n"]:,}) |',
    f'| Candle grid: average survivors-only minus full-cohort return | {pc(R["survivor_bias"]["avg_gap"])} over {R["survivor_bias"]["strategies_compared"]:,} settings |',
    f'| Leaderboard that lies: top-15 in-sample settings, in-sample vs out-of-sample mean | {pc(R["best_in_sample"]["avg_is"])} vs {pc(R["best_in_sample"]["avg_oos"])} |',
    f'| Pools excluded for impossible price prints (price > 100x while liquidity < 3x, or a candle > 100x above a snapshot within 1h; GeckoTerminal data errors) | {R.get("data_quality", {}).get("excluded_bad_price_pools", "n/a"):,} |',
    f'| Collector gaps (ticks that may have missed pools) / outages | {R["collector_gaps"]} / {len(R.get("outages") or [])} (listed on the dashboard) |',
    "",
    "No rule in this table makes money after costs. The score is a pre-trade *avoid* signal, not a buy signal.",
]
block = "\n".join(lines)
t = readme.read_text()
s, e = "<!-- NUMBERS:START -->", "<!-- NUMBERS:END -->"
i, j = t.index(s) + len(s), t.index(e)
readme.write_text(t[:i] + "\n" + block + "\n" + t[j:])
print(block)
