# NEXT_STEPS (progress survives interruption). Updated 2026-12-13 10:15 Beijing (UTC+8)

## State
- Repo: https://github.com/Kaymue-commits/graveyard-solana-longtail (public, main). Local: /workspace/quant-bounty/projects/longtail
- Venv: /workspace/quant-bounty/venv-lt  (run: `PYTHONPATH=src ../../venv-lt/bin/python -m pytest -q`; 34 py tests + `node --test tests/exitcost.test.mjs`)
- Collector runs in tmux session `ltcollect` (log: logs/collector.log, DB: data/longtail.db, git-ignored). Started 2026-12-06 07:43. If it is dead (box replaced): restart with
  `tmux new-session -d -s ltcollect "cd /workspace/quant-bounty/projects/longtail && PYTHONPATH=src ../../venv-lt/bin/python -u -m longtail.collector --interval 60 >> logs/collector.log 2>&1"`
  Public GeckoTerminal API returns 429 often (shared IP); gaps are recorded in meta `gap:*`. A CoinGecko Analyst key (env COINGECKO_API_KEY in .env, never commit) removes this.
- gh push: remote uses `git config credential.helper '!gh auth git-credential'` (token has no `workflow` scope, so NO .github/workflows; Pages via scripts/publish_pages.sh -> gh-pages branch).
- Git identity set locally to Kaymue <222456753+Kaymue-commits@users.noreply.github.com>.

- Candle fetcher runs in tmux session `ltcandles` (log: logs/candles.log), started 2026-12-06 09:59, `--min-age-h 96 --loop`: idle until the first pools reach 96h (~12-10 07:40), then fetches each matured pool once. If dead, restart with
  `tmux new-session -d -s ltcandles "cd /workspace/quant-bounty/projects/longtail && PYTHONPATH=src ../../venv-lt/bin/python -u -m longtail candles --min-age-h 96 --batch 50 --loop >> logs/candles.log 2>&1"`

## Real-data validation (2026-12-06 ~10:00, public API, no key)
- DB at check: 3413 pools seen (pump-fun 2855), 520 tracked, 245 1h snapshots, 116 token infos, 1 collector gap (112 pools, 1796520595). Collector hit a burst of 429s 09:38-09:53 but kept growing.
- `candles --min-age-h 2 --batch 25`: 25 pools, 86 m15 candles, 83 calls (retries). Small grid (entry 1h, hold 1h, $100) ran end-to-end; numbers are NOT results (n=25, 1h hold only, written to /tmp/lt-validate.json, not web/data).
- Bugs fixed: (a) one 429 aborted the whole candle run -> now skip pool, sleep 30s, retry next pass; (b) pools fetched early (validation) were never refetched -> meta `candlefetch:<pool>` timestamp; a pool is pending until fetched after created_at+min_age. Tests: tests/test_ohlcv_fetch.py (36 py tests pass).
- To check at final: token info top10_pct averages ~90% (pump.fun bonding curve / pool account likely counted as a holder), so `renounced_top10` and the "Top-10 > 30%" risk factor may be near-empty or meaningless. Consider excluding the pool/curve account or relabeling before publishing. risk_factors needs 24h snaps (n=0 until then, expected).

## Routine checks
- 2026-12-07 09:52 Beijing: ltcollect + ltcandles alive; pools 27491 (from 3413 on 12-06 10:00), tracked 5010, snapshots 41458, token infos 1307; no COINGECKO_API_KEY yet; intermittent 429s still, collector recovers. Candles idle until ~12-10 07:40 (expected).
- 2026-12-08 09:48 Beijing: ltcollect + ltcandles alive; pools 48267, tracked 8674, snapshots 76835, token infos 2194, ohlcv rows 86 (validation only); no COINGECKO_API_KEY; intermittent 429s, collector recovers. Candles idle until ~12-10 07:40 (expected).

- 2026-12-09 10:06 Beijing: ltcollect + ltcandles alive; pools 63616 (from 48267 on 12-08 09:48), tracked 11372, snaps 106192, token infos 2986, ohlcv rows 86 (validation only, 25 pools); no COINGECKO_API_KEY (.env absent). Gap records (meta `gap:*`): 44 total, 8 since the 12-08 check (12-08 10:01, 12:46, 22:44, 22:58; 12-09 03:56, 05:17, 07:56, 08:10). Candles idle; first tracked pool reaches 96h at 12-10 07:38.
  - BUG FOUND + FIXED: `revisit` served marks oldest-first with 3 calls/tick, so long marks starved. Before the fix: 24h-mark snaps 390, all taken at pool age 68.8-71.1h (none inside 24-48h); 48h 0; 72h 0. Entry filter (`entry_ok`) and cohort survival read snapshots by mark label, so those late 24h snaps would have been look-ahead.
  - Fix (collector): each mark only accepts pools inside its window [mark, next mark) (168h window = 168-240h); within a mark, freshest pools first (closest to the mark age); call budget shared by weighted round robin `SERVE_ORDER` (72h x2, 24h x2, 48h x2, 12h, 6h, 3h, 1h, 168h), cursor in meta `revisit_cursor`; the stored label is the window the observation actually falls in. Collector restarted 09:58 and 10:01 (plus 10:06 for the token-info change).
  - Fix (analysis): `entry_ok`, cohort survival and risk factors (24h) ignore snapshots taken outside the mark's window; `is_survivor` requires the 72h snap inside 72-168h.
  - After fix (snaps written 10:01-10:06): 1h age 1.04-1.09h, 3h 3.01-3.07h, 24h 24.01-24.27h (n=60), 48h 48.02-48.09h (n=30), 72h 72.01-72.09h (n=30). Totals now: 24h 479 (89 in window), 48h 61, 72h 90.
  - Cost: pools that leave a mark's window without a snapshot stay missing for that mark (honest missing, not a late value). Throughput is limited by public-API 429s (~19-28 successful pools/multi calls per hour over the last 24h), so 24h/48h coverage will be partial.
  - Token info had the same oldest-first problem: 2988 records, only 115 captured at <=1.5h of age (usable for the 1h-entry safety check), backlog 8194. Fix: `token_infos` now takes freshest pools first and skips pools older than 24.5h (= latest entry age 24h + INFO_LAG_S 30 min). Restarted 10:06. New records 10:06-10:10: 6, all at age 1.07-1.11h.
  - At 10:10: pools 63726, tracked 11387, snaps 106479, token infos 2994. Snaps in their own window: 24h 119 of 509, 48h 121 of 121, 72h 120 of 120.
  - Tests: 39 py pass + node exitcost tests pass.

- 2026-12-12 00:39 Beijing: host had been replaced; ltcollect + ltcandles were dead since 12-11 08:35 (last log lines). Restarted both (same commands). Outage recorded in meta `outage:1796949311` and shown on the dashboard / README. Pools created 12-11 08:35 to 12-12 00:39 are missing.
  - ohlcv_fetch: tradable pools (in-window 1h/6h/24h snapshot >= $3k) are fetched first (order only). At 00:41 only 157 of 2,195 tradable pools aged >=96h had candles.
  - NEW: outcomes.py (graduation vs rug; curve pools sold in graduation pool), signals.py (rug-risk score, snapshot study, survivorship on same trades), live pool checker (web/risk.js), outcome-by-venue chart, export includes all pools + disc snaps and nothing after the cutoff, scripts/refresh_results.sh (freeze -> snapshot.db.gz, results.json, screenshots), scripts/readme_numbers.py (README numbers generated), publish_pages.sh no longer force-pushes.
  - Freeze 1797008069 (2026-12-11 16:54 UTC): 80,455 pools, 14,346 tracked, 475 with candles; results.json rebuilt from the exported snapshot is byte-identical (checked).
  - FINAL REFRESH (12-14/15 Beijing): `PW_DIR=/workspace/quant-bounty/pw-tools ./scripts/refresh_results.sh && ../../venv-lt/bin/python scripts/readme_numbers.py`, review numbers + screenshots, commit, push, `scripts/publish_pages.sh`. Then record demo.

- 2026-12-12 09:50 Beijing (routine): ltcollect + ltcandles alive (collector 09:45: pools 87,734; candles fetching, intermittent 429). No COINGECKO_API_KEY.
  - Freeze 1797040018 (2026-12-12 01:46 UTC) via refresh_results.sh: 87,807 pools, 15,384 tracked, 156,296 snaps, 4,123 token infos, 27,885 ohlcv rows, 1,739 pools with candles (from 475). snapshot.db.gz 27.3 MB. README numbers regenerated (readme_numbers.py); 5 screenshots retaken; README candle caveat + SUBMISSION_DRAFT field 4 updated (no Analyst key used, stated). 48 py + 3 node tests pass. Committed, pushed, publish_pages.sh run.
  - Notable shift vs 12-11 freeze: candle-grid survivors-minus-cohort gap +15.0% -> +0.4% (2,052 settings); snapshot survivorship gap 35.0 -> 29.2 pts (n 887 -> 1,736). Main conclusions unchanged.
  - Still open: demo video (record_demo.mjs) + upload by Jin; X handle (field 6) from Jin; optional re-freeze 12-14/15 when more candles have arrived. Do NOT submit.

- 2026-12-13 09:51 Beijing (routine): ltcollect + ltcandles alive (collector 09:50: pools 108,826, tracked 18,742; intermittent 429). No COINGECKO_API_KEY.
  - Freeze 1797126689 (2026-12-13 01:51 UTC): 108,858 pools, 18,747 tracked, 196,508 snaps, 5,025 token infos, 65,389 ohlcv rows, 5,198 pools with candles. snapshot.db.gz 35.3 MB.
  - BUG FOUND + FIXED: GeckoTerminal impossible price prints (e.g. QBTC pool GoE7...: 0.0000865 USD at 1h-44h, 4.15 USD at 72h, TVL ~$157k and FDV unchanged). Before the fix this freeze showed 1h->72h everyone mean +43.0% (survivors +177.8%) and top candle settings +2,700% mean with median -1.4%; top 5 trades +17,250% to +77,050%.
    Fix: src/longtail/quality.py (price >100x while liquidity <3x between snapshots or consecutive candles; or 15m close >100x ABOVE a post-launch snapshot within 1h; drops never screened = rugs kept). Excluded from snapshot study + candle grid only: 615 of 18,747 tracked pools; candle pools 5,198 -> 4,866. results.json field data_quality; README row + honest-limits note; METHOD.md section. 54 py + 6 node tests pass.
  - Final numbers (README, generated): AUC oos 0.953; drained by 6h riskiest fifth 46.9% vs 0.4%; buy all 1h->6h oos -16.6% (n=1,532); skip riskiest 20% -9.1%; survivorship 1h->72h -23.5% vs +0.2% (gap +23.7%, n=3,498); candle survivors gap +15.4% over 2,916 settings; leaderboard IS -1.6% vs OOS -7.6%.
  - Screenshots retaken, SUBMISSION_DRAFT field 4 numbers updated (no Analyst key, stated). Committed, pushed, publish_pages.sh.
  - Still open: demo video (record_demo.mjs) + upload by Jin; X handle (field 6) from Jin; optional re-freeze 12-14/15 (refresh_results.sh now applies the screen automatically via report). Do NOT submit.

- 2026-12-14 09:52 Beijing (routine): ltcollect + ltcandles alive (pools 119,5xx, 429s intermittent). No COINGECKO_API_KEY. FINAL re-freeze 1797213160 (2026-12-14 01:52 UTC): 119,536 pools, 20,573 tracked, 215,233 snaps, 5,362 token infos, 80,005 ohlcv rows, 6,329 pools with candles (740 excluded by price screen); snapshot.db.gz 39.2 MB. README numbers regenerated, 5 screenshots retaken, SUBMISSION_DRAFT field 4 numbers updated (no Analyst key stated). Key: AUC oos 0.946; riskiest fifth drained by 6h 47.1% vs 0.5%; buy-all 1h->6h oos -16.8% (n=1,556); survivorship -23.3% vs +0.2% (n=3,509). 54 py tests pass, secret scan clean. Committed, pushed, published.
  - Still open: demo video (record_demo.mjs) + upload by Jin; X handle (field 6) from Jin. Do NOT submit. Deadline 12-16 07:59 Beijing.

## Done
Collector (new_pools + pools/multi snapshots 1h..168h + token info at 1h), SQLite store, cost model (py+js parity), cohort backtester (point-in-time, both-leg costs, stops, OOS split, survivors-only twin), report builder, static dashboard (cohort, strategy lab, leaderboard-that-lies, wallet/token exit check), export snapshot, demo recorder script, README, docs/METHOD.md, docs/SUBMISSION_DRAFT.md.

## To do (in order)
1. DONE 12-06: real-data validation (see above).
2. When the Analyst key arrives: put in .env (COINGECKO_PLAN=pro), run `python -m longtail status`, check ohlcv/pools_multi/token_info responses against public ones, restart collector with key (faster, fewer gaps), mention in README/submission field 4 honestly.
3. 12-09 onward: 72h snapshots mature. 12-12/13: check `ltcandles` caught up (status: pools with candles vs tracked older than 96h; run `candles --min-age-h 96` once more), `python -m longtail report`, inspect results for sanity (n per cell, CI), regenerate README numbers + 2-4 real screenshots (headless chrome), export `data/snapshot.db.gz` (`python -m longtail.export data/longtail.db`), commit.
4. `scripts/publish_pages.sh` (gh-pages) and enable Pages (gh api -X POST repos/Kaymue-commits/graveyard-solana-longtail/pages -f 'source[branch]=gh-pages' -f 'source[path]=/'). Free.
5. Record demo: `PW_DIR=/workspace/quant-bounty/pw-tools node scripts/record_demo.mjs http://127.0.0.1:8000/index.html docs/demo <real mint>` then ffmpeg webm->mp4. Never record from dev/synthetic data. Jin uploads to YouTube/X (no audio; captions burned in).
6. Fill docs/SUBMISSION_DRAFT.md placeholders (video link, X handle, key note). Do NOT submit; Jin reviews. Deadline 2026-12-15 23:59 UTC = 12-16 07:59 Beijing; target ready 12-14.
7. Secret scan before every push: `git ls-files | xargs grep -nEi "gho_|ghp_|api[_-]?key *= *[A-Za-z0-9]{8,}"`.

## Notes
- Dev/synthetic data lives only in /tmp/lt-dev (tests seed). Never publish it as results.
- Listing source of truth: https://earn.superteam.fun/api/listings/details/long-tail-trading-and-financial-markets-with-coingecko-data (fetched 2026-12-06).
