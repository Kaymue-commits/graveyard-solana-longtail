# NEXT_STEPS (progress survives interruption). Updated 2026-12-06 10:05 Beijing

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
