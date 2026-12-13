# Method notes

## Cohort and tracking
* Every pool returned by `new_pools` is stored on first sight (`pools`, plus a `disc` snapshot).
* "Tracked" pools (launch liquidity >= $3,000, plus a deterministic 3% hash sample of the rest) get snapshots at 1, 3, 6, 12, 24, 48, 72, 168 h and a token-info record at ~1 h.
* The 3% sample of small pools exists so the untradable majority is represented; it is chosen by `sha256(pool id)`, never by outcome.

## Replay rules
* Entry at pool age A in {1, 6, 24} h using only the snapshot at A and candles completed by A.
* Filters: minimum liquidity, optional momentum floor (price at entry vs first candle), optional safety filter from the ~1 h token facts. Missing facts mean "could not have known", so the pool is not traded under that filter.
* Exits: take-profit and stop-loss on 15-minute candles, stop checked first, gap through the stop fills at the open, otherwise the last completed candle at the end of the holding window.
* A pool enters a test only after entry age + holding window has elapsed. This is a time rule, not an outcome rule.

## Costs
* Fee by venue, constant-product impact on TVL/2, $0.05 network fee, on both legs.
* Exit liquidity = min(snapshot just before exit, snapshot just after exit). A pool drained right after the exit still charges for it.

## Statistics
* Mean and median net return per trade, win rate, 5th percentile, share of trades losing >= 90%, total paper P&L and max drawdown in launch order for equal-sized trades.
* 95% interval of the mean by 300 bootstrap resamples (fixed seed).
* In-sample = first 60% of launches by creation time; out-of-sample = last 40%.
* Survivors-only = pools with >= $5,000 liquidity at 72 h, the hindsight filter a "pools that still exist" screener applies.

## Known weaknesses
See README, "Honest limits".

## Graduation vs rug (added 2026-12-12)
* Bonding-curve venues: pump-fun, meteora-dbc, raydium-launchlab, bags-fm, stonkfun, moonshot, boop-fun.
* A curve pool's graduation pool is the first later pool for the same base mint on that venue's migration target (pump-fun -> pumpswap, meteora-dbc/bags-fm -> meteora-damm-v2, raydium-launchlab -> raydium AMMs), opened at least 60 s after the curve. Pools opened in the same minute are parallel listings.
* Outcome at a mark: held (>= 50% of launch liquidity), drained (< 10% and no graduation before the snapshot), migrated (< 10% after a graduation), otherwise mid.
* In replays a graduated position is sold at the graduation pool's first observation (its discovery snapshot), against that pool's liquidity and fee. Stops/take-profits apply until the graduation.

## Rug-risk score and snapshot study (added 2026-12-12)
* Panel: tracked pools with an in-window snapshot at the entry age (1h or 6h) and >= $3,000 liquidity then.
* Features (all known at entry): bonding curve, graduation pool, log liquidity, log liquidity change since launch, log price change since launch, buy share (last hour), log unique traders (last hour), log(1 + volume/liquidity), log FDV/liquidity.
* Label: drained by the target mark (6h, 24h, 72h); pools without an in-window snapshot at the target are not labelled (coverage is time-based).
* Model: L2 logistic regression on standardised features, full-batch gradient descent, fitted on the first 60% of labelled launches by creation time. AUC, fifths and returns are reported on the last 40%. Fifth cut-offs for the filters (20% / 80% quantiles) come from the in-sample scores.
* Returns: buy at the entry snapshot price with buy cost on entry liquidity, sell at the target snapshot price with sell cost on that snapshot's liquidity (or in the graduation pool). Bootstrap 95% interval, 500 resamples, fixed seed.
* Survivorship: survivors = pools with >= $5,000 liquidity at an in-window 72h snapshot (graduated pools judged by their graduation pool's liquidity at discovery). Compared on exactly the same trades as the full cohort.
* The live checker uses a 7-feature variant (no launch-relative features, which a browser cannot see) fitted the same way; its out-of-sample AUC is shown next to every score.

## Impossible price prints (added 2026-12-13)
GeckoTerminal occasionally reports a pool price off by orders of magnitude while the pool's liquidity and FDV do not move
(e.g. 0.0000865 USD at every snapshot from 1h to 44h of age, then 4.15 USD at 120h with TVL still ~$157k). In a constant-product pool the price moves with the square of
the quote reserve, so a 100x move with < 3x liquidity change is not a trade. Rule (src/longtail/quality.py), per tracked pool:
two snapshots with price ratio > 100x and liquidity ratio < 3x; or two consecutive 15m closes > 100x apart while the snapshots
bracketing that moment differ < 3x in liquidity; or a 15m close > 100x *above* a post-launch snapshot price taken within 1h.
Flagged pools are excluded from the snapshot study and the candle grid; liquidity-based stats (survival, drained, graduated)
keep them. Only upward candle deviations are screened: a 100x drop is what a rug looks like, and dropping it would flatter results.
At the 2026-12-13 01:51 UTC freeze this excluded 615 of 18,747 tracked pools. Without the screen, the five largest such trades returned
+17,250% to +77,050% each and flipped the mean of the 3,681-trade 1h->72h survivorship study from about -23% to +43%.
