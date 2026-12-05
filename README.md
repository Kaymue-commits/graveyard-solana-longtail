# Graveyard: backtests for Solana long-tail pools that count the dead

> Long Tail hackathon (Superteam Earn x CoinGecko API), track **Trading & Financial Markets**.
> Built from 1 Dec 2026 by one person with AI coding tools. **Paper results only. Nothing here places an order.**

Most "strategy tests" for new Solana tokens replay pools that still exist today. The rugs and drained pools
are gone from the screener, so the result is survivorship bias with a chart on top.

Graveyard does the opposite:

1. A collector records **every** new Solana pool the moment it appears (via CoinGecko's onchain `new_pools`),
   then snapshots liquidity at 1, 3, 6, 12, 24, 48, 72 and 168 hours. Dead pools stay in the data.
2. A backtester replays entry/exit rules on that cohort with **pool fee + constant-product price impact + network fee
   on both legs**, and uses the *lower* of the surrounding liquidity snapshots at exit, so a drained pool is not free to leave.
3. The dashboard shows each result next to its **survivors-only twin**, with a bootstrap interval,
   rug rate, drawdown, and an **in-sample vs out-of-sample** split. A "leaderboard that lies" panel ranks the whole
   grid on the first 60% of launches and shows how the winners do on the last 40%.
4. A **wallet exit check** reads a Solana wallet's token balances (read only, no signing) and prices what it would
   cost to sell each position now.

Live dashboard: see the repository's GitHub Pages link (About box). Demo video: linked in the submission.

## Run it in two minutes

```bash
git clone https://github.com/Kaymue-commits/graveyard-solana-longtail && cd graveyard-solana-longtail
python -m venv .venv && . .venv/bin/activate && pip install -e ".[dev]"
pytest -q                      # 20+ tests, no network
python -m longtail serve 8000  # dashboard on http://127.0.0.1:8000 (uses the committed web/data/results.json)
```

Rebuild the numbers from the committed dataset snapshot (no API key needed):

```bash
python -m longtail report --db data/snapshot.db --out web/data/results.json
```

Collect fresh data yourself (keyless works, slower rate limit; a CoinGecko key makes it faster):

```bash
cp .env.example .env           # optional: set COINGECKO_API_KEY
python -m longtail collect     # long-running loop, polls every 4 minutes
python -m longtail candles     # 15-minute candles for pools old enough to evaluate
python -m longtail report
python -m longtail status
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

Data is attributed in the footer of the dashboard ("Powered by CoinGecko API", "On-chain data provided by GeckoTerminal").

## How Solana is used

* Every dataset row is **Solana onchain DEX data**: pumpswap, pump.fun, Raydium, Meteora, Orca pools.
* The wallet check connects to a **Solana wallet** (Phantom, connect only) or takes any address, reads SPL / Token-2022
  balances through Solana JSON-RPC, and turns them into an exit-liquidity report. No transaction is ever built or signed.
* Token safety features (mint authority, freeze authority) are Solana token-program facts.

## Honest limits

* Impact is modelled on TVL (`Q = TVL/2`). That is rough for concentrated-liquidity pools and bonding curves.
* 15-minute candles hide intrabar paths; inside a candle the stop is assumed to hit before the take-profit.
* Liquidity snapshots are sparse, so a drain between snapshots is only seen at the next one.
* The collector is keyless-rate-limited; the dataset window is stated on the dashboard.
* Backtests are not predictions and this is not financial advice.

## Layout

```
src/longtail/   client, collector, store (SQLite), costs, backtest, report
web/            static dashboard (no build step, no CDN): index.html, app.js, wallet.js, exitcost.js
tests/          pytest for engine and costs, node test for the JS cost-model parity
docs/           methodology notes, submission draft
```

## What was built when

Everything in this repository was written during the hackathon window (first commit 6 Dec 2026). No earlier project is reused.

## Security

No API keys are committed. `.env` is git-ignored. The dashboard makes read-only requests to public endpoints.
