# Submission draft: Long Tail, Trading & Financial Markets (NOT SUBMITTED, Jin reviews first)

Listing: https://superteam.fun/earn/listing/long-tail-trading-and-financial-markets-with-coingecko-data
Closes: 2026-12-15 23:59 UTC (= 2026-12-16 07:59 Beijing).
Form fields (from the listing's own question list):

1. **Public GitHub repository**
   https://github.com/Kaymue-commits/graveyard-solana-longtail

2. **Demo video, up to 3 minutes (YouTube, Loom or X), viewable by anyone with the link**
   [TO FILL: upload `docs/demo/graveyard-demo.mp4` (when produced) to YouTube as Unlisted or to X, paste link]

3. **Project name and one-line pitch**
   Graveyard: survivorship-bias-free backtests and a wallet exit check for Solana long-tail pools, built on CoinGecko's onchain data.

4. **What role does Coingecko API play in your project?**
   CoinGecko's onchain API is the whole data layer. A collector reads `new_pools` for Solana every four minutes and keeps every new pool, including the ones that rug, so the test universe is never filtered by how a token ended up. `pools/multi` gives liquidity snapshots at 1h to 168h, which drive drain detection and exit-cost estimates; `pools/{pool}/ohlcv/minute` (15m) gives the price path; `tokens/{mint}/info` gives mint/freeze authority and holder concentration at ~1h; `tokens/multi?include=top_pools` prices a wallet's holdings. Everything shown on the dashboard is attributed to CoinGecko API / GeckoTerminal. [TO UPDATE once the Analyst key arrives: state that the final dataset and the committed results were produced with the Analyst key, and which Analyst-only endpoints were added.]

5. **How does your project use Solana?**
   All data is Solana onchain DEX data (pump.fun, pumpswap, Raydium, Meteora, Orca pools). The wallet exit check reads any Solana address (or a connected Phantom wallet, connect only) through Solana JSON-RPC, lists SPL and Token-2022 balances, and prices what each position would cost to sell using the best pool's liquidity. Token safety facts (mint and freeze authority) come from the Solana token program. No transaction is ever built or signed, and nothing is traded.

6. **Team members' X handles**
   [TO FILL BY JIN: his X handle for this entry, or "solo"]

7. **Any feedback on building with Coingecko API? (optional)**
   - The keyless CoinGecko endpoints return 401 for onchain OHLCV, pools and tokens, while the GeckoTerminal public API serves the same data; a short table of which endpoints work with no key, a Demo key and a paid key would save time.
   - `pools/multi` capped at 30 addresses made snapshotting thousands of pools a lot of calls; a larger batch (or a `since` filter on `new_pools`) would help cohort studies.
   - A historical `new_pools` (pools created between two timestamps, including dead ones) would make survivorship-free research possible without running a collector for days.

## Checklist before Jin submits
- [ ] README numbers regenerated from the final dataset; screenshots are real.
- [ ] Live dashboard URL (GitHub Pages) opens and shows the same results as the README.
- [ ] Demo video uploaded, link opens in a private window.
- [ ] `git grep -i "api[_-]key"` shows only placeholders; no `.env` committed.
- [ ] Analyst key arrived and was used for the final run (otherwise say so honestly in field 4).
