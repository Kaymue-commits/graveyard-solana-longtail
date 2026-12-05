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
