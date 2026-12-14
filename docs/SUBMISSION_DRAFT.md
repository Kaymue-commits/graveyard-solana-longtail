# Submission draft: Long Tail, Trading & Financial Markets (NOT SUBMITTED; a human submits)

Listing: https://superteam.fun/earn/listing/long-tail-trading-and-financial-markets-with-coingecko-data
(API: https://superteam.fun/api/listings/details/long-tail-trading-and-financial-markets-with-coingecko-data, re-read 2026-12-11 16:40 UTC)
Closes: 2026-12-15 23:59:59 UTC (= 2026-12-16 07:59:59 Beijing). Winners announced 2026-12-22 12:00 UTC.
Listing flag `agentAccess: HUMAN_ONLY`: the form must be filled and submitted by Jin in his signed-in Superteam Earn account.

Form fields (all required except 7):

1. **Public GitHub repository**
   https://github.com/Kaymue-commits/graveyard-solana-longtail

2. **Demo video, up to 3 minutes (YouTube, Loom or X), viewable by anyone with the link** (REQUIRED)
   [TO FILL: upload docs/demo/graveyard-demo.mp4 to YouTube (Unlisted) or X, paste link]

3. **Project name and one-line pitch**
   Graveyard: a pre-trade risk tool for fresh Solana pools. It records every launch (rugs included), tells graduations from rugs, scores rug risk at entry (judged out of sample) and shows how much survivors-only backtests lie, all on CoinGecko onchain data. Live: https://kaymue-commits.github.io/graveyard-solana-longtail/

4. **What role does Coingecko API play in your project?**
   It is the whole data layer. A collector reads Solana `new_pools` continuously and stores every pool at launch, so the universe is never filtered by how a token ended up (119,536 pools from 5 to 14 Dec at the freeze of 2026-12-14 01:52 UTC). `pools/multi` takes liquidity, price, volume and last-hour buys/sells/unique traders at 1h to 168h of age; those snapshots label each pool as held, drained or graduated and feed the rug-risk score and the cost model. `pools/{pool}/ohlcv/minute` (15m) drives the stop/take-profit replays, `tokens/{mint}/info` gives mint/freeze authority, and in the browser `pools/{pool}`, `tokens/{mint}/pools` and `tokens/multi?include=top_pools` run the live rug-risk check and the wallet exit check. Every chart is attributed to CoinGecko API / GeckoTerminal. The committed dataset was collected through the keyless GeckoTerminal public API (CoinGecko-owned); the same code switches to the pro onchain endpoints when COINGECKO_API_KEY is set. No CoinGecko Analyst key was used: every number in the repo and on the dashboard comes from the keyless public API.

5. **How does your project use Solana?**
   All data is Solana onchain DEX data (pump.fun, PumpSwap, Meteora DBC / DAMM v2, Raydium, Orca). Graduation detection follows Solana launchpad mechanics: a curve's liquidity moves to a new AMM pool for the same SPL mint, and Graveyard sells graduated positions there instead of counting them as rugs. The wallet exit check reads any Solana address (or a connected Phantom wallet, connect only) through Solana JSON-RPC, lists SPL and Token-2022 balances and prices what each position would cost to sell. Mint and freeze authority come from the Solana token program. Nothing is signed or traded.

6. **Team members' X handles**
   [TO FILL BY JIN: his X handle, or "solo"]

7. **Any feedback on building with Coingecko API? (optional)**
   - A historical `new_pools` (pools created between two timestamps, including dead ones) would make survivorship-free research possible without running a collector for days.
   - A "graduated_from / migrated_to" link between a launchpad curve pool and its AMM pool would remove a heuristic every Solana analyst has to rebuild.
   - `pools/multi` capped at 30 addresses means many calls to snapshot thousands of pools; a larger batch would help cohort studies.
   - The keyless public API rate limit is per IP, so on shared hosts it is hit constantly; a note in the docs on expected 429 behaviour and retry-after would help.

## What else the listing asks for (checked against the description)
- Live app or demo link: https://kaymue-commits.github.io/graveyard-solana-longtail/ (GitHub Pages)
- Public repo with README: setup steps, `.env.example` (no keys), "How CoinGecko API is used", "How Solana is used", 2-4 screenshots: present.
- Existing project? No, built from 6 Dec (first commit) inside the 1 Dec start; README says so.
- CoinGecko attribution wherever data is shown: dashboard footer + live checker + wallet check.
- Never commit API keys: secret scan clean at each push.
- X post: the listing *suggests* "Build in public, share progress on X and tag @coingecko_api and @superteam"; it is NOT a form field and not listed under "What to submit". Optional.

## Checklist before Jin submits
- [x] Freeze runs 2026-12-12 01:46 UTC and 2026-12-13 01:51 UTC done (12-13 adds the impossible-price screen; optional re-freeze 12-14/15 with more candles): `scripts/refresh_results.sh`, `scripts/readme_numbers.py`, commit, push, `scripts/publish_pages.sh`.
- [ ] Live dashboard opens and matches README numbers.
- [ ] Demo video (<= 3 min) uploaded, link opens in a private window.
- [ ] Field 6 X handle filled.
- [ ] Submitted before 2026-12-16 07:59 Beijing.
