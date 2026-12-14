# Graveyard: backtests for Solana long-tail pools that count the dead

> Long Tail hackathon (Superteam Earn x CoinGecko API), track **Trading & Financial Markets**.
> Built from 6 Dec 2026 by one person with AI coding tools. **Paper results only. Nothing here places an order.**

Most "strategy tests" for new Solana tokens replay pools that still exist today. The rugs and drained pools
are gone from the screener, so the result is survivorship bias with a chart on top.

Graveyard is a pre-trade risk tool for people who trade fresh Solana pools:

1. A collector records **every** new Solana pool the moment it appears (CoinGecko onchain `new_pools`),
   then snapshots liquidity at 1, 3, 6, 12, 24, 48, 72 and 168 hours. Dead pools stay in the data.
2. **Graduation is not a rug.** A pump.fun / Meteora DBC / LaunchLab curve ends at ~0 liquidity both when the token
   dies and when it graduates to an AMM pool. Graveyard links each curve to its graduation pool (same mint, the
   launchpad's migration venue, opened at least a minute later) and sells graduated positions in the new pool.
3. A **rug-risk score at entry**: a plain logistic model on facts known at the entry snapshot, fitted on the first 60%
   of launches and judged only on the last 40%. The same score runs **live in the browser** on any pool address.
4. A backtester replays entry/exit rules (15-minute candles, stops, take-profits) with **pool fee + constant-product
   price impact + network fee on both legs**, using the *lower* of the surrounding liquidity snapshots at exit.
   Every result sits next to its **survivors-only twin**, a bootstrap interval, and an in-sample / out-of-sample split.
5. A **wallet exit check** reads a Solana wallet's token balances (read only, no signing) and prices what it would cost
   to sell each position now.

## Results on the real dataset

<!-- NUMBERS:START -->
Dataset frozen at **2026-12-14 01:52 UTC** (GeckoTerminal public API (keyless, CoinGecko-owned)). Launches recorded from 2026-12-05 23:38 UTC to 2026-12-14 01:50 UTC.

| What | Number |
|---|---|
| New Solana pools recorded at launch (all, rugs included) | **119,536** |
| Pools followed with liquidity snapshots (launch liquidity >= $3k, plus a 3% hash sample) | 20,573 |
| Pools replayed with 15-minute candles (strategy lab) | 6,329 |
| $3k+ launches drained within 24h (liquidity < 10% of launch, nowhere to go) | **44.4%** of 6,613 |
| ...that graduated instead (curve emptied into a new pool) | 4.3% |
| Drained share if graduations are miscounted as rugs | 48.7% |
| Rug-risk score at 1h, AUC on unseen later launches (drained by 6h) | **0.946** (in-sample 0.958; 2,334 fitted / 1,556 judged) |
| Drained by 6h, riskiest fifth vs safest three fifths (out of sample) | **47.1%** vs 0.5% (base rate 10.5%) |
| Buy every $3k+ pool at 1h, sell at 6h, $100, out of sample | -16.8% (95% CI -18.7% to -15.0%, n=1,556) |
| Same, skipping the riskiest 20% by the score | -9.4% (95% CI -10.8% to -7.8%, n=1,267) |
| Same, only the riskiest 20% | -49.5% (95% CI -56.9% to -41.8%, n=289) |
| Survivorship bias, 1h buy held to 72h, $100: everyone vs pools still listed at 72h | **-23.3%** vs **+0.2%** per trade (gap +23.5%, n=3,509) |
| Candle grid: average survivors-only minus full-cohort return | +16.8% over 3,564 settings |
| Leaderboard that lies: top-15 in-sample settings, in-sample vs out-of-sample mean | -1.8% vs -8.6% |
| Pools excluded for impossible price prints (price > 100x while liquidity < 3x, or a candle > 100x above a snapshot within 1h; GeckoTerminal data errors) | 740 |
| Collector gaps (ticks that may have missed pools) / outages | 81 / 1 (listed on the dashboard) |

No rule in this table makes money after costs. The score is a pre-trade *avoid* signal, not a buy signal.
<!-- NUMBERS:END -->

Every number above is produced by `python -m longtail report` from the committed dataset snapshot and written into
this README by `scripts/readme_numbers.py`. Nothing is typed by hand.

What a trader can do with it next week:

* **Before buying a fresh pool**: paste it into the live checker. A direct AMM listing (PumpSwap / DAMM v2 / Raydium
  opened by the deployer) with many traders and a big price run in its first hour sits in the riskiest fifth; half of
  those were drained within 6 hours on unseen data. Bonding curves cannot be pulled and almost never drain.
* **Before trusting a backtest**: compare it with its survivors-only twin. On the same 1h-to-72h trades, keeping only
  pools that a screener still lists at 72h turns a loss into a gain.
* **Before sizing**: at $1,000 per trade the price impact on a $3k-$20k pool costs more than any filter saves.

## Screenshots (real data)

![Headline numbers](docs/img/1-hero.png)
![Cohort: held, drained, graduated; outcome by venue](docs/img/2-cohort.png)
![Rug-risk score judged out of sample, survivorship bias measured](docs/img/3-risk-score.png)
![Strategy lab with costs, intervals and survivors-only twin](docs/img/4-strategy-lab.png)

Live dashboard: https://kaymue-commits.github.io/graveyard-solana-longtail/ (GitHub Pages, same `results.json`).

## Run it in two minutes

```bash
git clone https://github.com/Kaymue-commits/graveyard-solana-longtail && cd graveyard-solana-longtail
python -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
pytest -q                      # engine, costs, graduation logic, risk model, collector (no network)
node --test tests/exitcost.test.mjs tests/risk.test.mjs   # JS cost model and live scorer match Python
python -m longtail serve 8000  # dashboard on http://127.0.0.1:8000 (committed web/data/results.json)
```

Rebuild every committed number from the dataset snapshot (no API key, no network):

```bash
python -c "from longtail.export import unpack; unpack('data/snapshot.db.gz', 'data/snapshot.db')"
python -m longtail report --db data/snapshot.db --now $(cat data/FREEZE_NOW) --out web/data/results.json
python scripts/readme_numbers.py
```

Collect fresh data yourself (keyless works with a slower rate limit; a CoinGecko key makes it faster):

```bash
cp .env.example .env           # optional: set COINGECKO_API_KEY
python -m longtail collect     # long-running loop
python -m longtail candles --min-age-h 96 --loop   # 15-minute candles once pools are old enough
python -m longtail status
./scripts/refresh_results.sh   # freeze: export snapshot, rebuild results.json (+ screenshots if PW_DIR is set)
```

## How CoinGecko API is used

All market data comes from the CoinGecko onchain endpoints (the GeckoTerminal-powered `/onchain/...` family).
`COINGECKO_API_KEY` selects the endpoint family; with no key the same data is read from the keyless
GeckoTerminal public API. Only the base URL and the auth header change (`src/longtail/config.py`).

| Endpoint | Used for |
|---|---|
| `/onchain/networks/solana/new_pools` | the launch cohort: every new pool, with launch liquidity, DEX, tx counts |
| `/onchain/networks/solana/pools/multi/{addresses}` | liquidity / volume snapshots at fixed ages (drain detection, exit costs) |
| `/onchain/networks/solana/pools/{pool}/ohlcv/minute?aggregate=15` | USD price path for the replay |
| `/onchain/networks/solana/tokens/{mint}/info` | mint/freeze authority and holder concentration, captured ~1h after launch |
| `/onchain/networks/solana/tokens/multi/{mints}?include=top_pools` | wallet check: price and best pool per holding |
| `/onchain/networks/solana/pools/{pool}` | live rug-risk check: liquidity, FDV, last-hour buys/sells/unique traders/volume |
| `/onchain/networks/solana/tokens/{mint}/pools` | live rug-risk check: is this pool a curve graduation? |

Data is attributed in the footer of the dashboard ("Powered by CoinGecko API", "On-chain data provided by GeckoTerminal").

## How Solana is used

* Every dataset row is **Solana onchain DEX data**: pumpswap, pump.fun, Raydium, Meteora, Orca pools.
* The wallet check connects to a **Solana wallet** (Phantom, connect only) or takes any address, reads SPL / Token-2022
  balances through Solana JSON-RPC, and turns them into an exit-liquidity report. No transaction is ever built or signed.
* Graduation detection follows Solana launchpad mechanics: pump.fun curves migrate to PumpSwap, Meteora DBC to DAMM v2,
  Raydium LaunchLab to Raydium AMMs, always for the same SPL mint.
* Token safety features (mint authority, freeze authority) are Solana token-program facts.

## Honest limits

* Impact is modelled on TVL (`Q = TVL/2`). That is rough for concentrated-liquidity pools and bonding curves.
* 15-minute candles hide intrabar paths; inside a candle the stop is assumed to hit before the take-profit.
* Liquidity snapshots are sparse, so a drain between snapshots is only seen at the next one.
* The collector is keyless-rate-limited (shared IP, frequent HTTP 429). Ticks that may have missed pools are recorded
  as gaps, and one outage (2026-12-11 00:35 to 16:39 UTC, host replaced) is listed on the dashboard: pools created then are missing.
* Follow-up snapshots are taken only inside each mark's window (e.g. the 24h mark between 24h and 48h of age), freshest
  pools first. Coverage of the 24h/48h/72h marks is partial, and which pools get covered depends on time, never on outcome.
* "Drained" means liquidity below 10% of launch: the LP was pulled or the price collapsed. For a holder both are a ~total loss.
* Graduation links are a rule (same mint, migration venue, opened at least 60 s later), not an onchain proof of the migration instruction.
* The risk score is a base rate from past launches with the stated AUC, not a verdict on any token. The snapshot study
  buys at the entry snapshot price and sells at the exit snapshot price (no intrabar path; stops live in the candle lab).
* Only 4,866 pools have usable candles at this freeze (keyless candle fetching shares the rate limit), so the candle grid is thinner than the snapshot study; the
  snapshot study (thousands of pools) carries the main conclusions.
* GeckoTerminal sometimes prints impossible prices (e.g. 0.0000865 USD, then 4.15 USD at a later snapshot, with liquidity and FDV unchanged).
  Before this was screened, a few such pools turned single $100 trades into up to +77,050% and pushed every mean positive. Pools whose price
  moves > 100x while liquidity moves < 3x (or whose 15m close is > 100x above a snapshot taken within 1h) are now excluded from all
  price-based studies (615 pools at this freeze, src/longtail/quality.py). Drops are never screened out, because a 100x drop is what a rug looks like.
* Backtests are not predictions and this is not financial advice.

## Layout

```
src/longtail/   client, collector, store (SQLite), costs, backtest (candles), outcomes (graduation vs rug),
                signals (rug-risk score, snapshot study, survivorship), report, export
web/            static dashboard (no build step, no CDN): index.html, app.js, wallet.js, exitcost.js, risk.js
scripts/        refresh_results.sh (freeze + rebuild), readme_numbers.py, screenshots.mjs, publish_pages.sh, record_demo.mjs
data/           snapshot.db.gz (frozen dataset), FREEZE_NOW (evaluation time used for the committed results)
tests/          pytest (engine, costs, graduation, risk model, collector), node tests (JS cost model + live scorer parity)
docs/           methodology notes, submission draft
```

## What was built when

Everything in this repository was written during the hackathon window (first commit 6 Dec 2026). No earlier project is reused.

## What was added in the final week (12 Dec)

Graduation-aware outcomes and exits (`outcomes.py`), the rug-risk score with out-of-sample evaluation and the snapshot study (`signals.py`), the live pool checker (`web/risk.js`), outcome-by-venue, a reproducible freeze (`scripts/refresh_results.sh`, `data/snapshot.db.gz`, `data/FREEZE_NOW`) and generated README numbers.

## Security

No API keys are committed. `.env` is git-ignored. The dashboard makes read-only requests to public endpoints.
