// Same constant-product cost model as src/longtail/costs.py (parity is tested in tests/exitcost.test.mjs).
export const DEX_FEE = {
  "pump-fun": 0.01, pumpswap: 0.0025, raydium: 0.0025, "raydium-clmm": 0.0025,
  "raydium-launchlab": 0.01, meteora: 0.0025, "meteora-damm-v2": 0.0025, "meteora-dbc": 0.01, orca: 0.003,
};
export const DEFAULT_FEE = 0.003;
export const NETWORK_FEE_USD = 0.05;

export const feeFor = (dex) => DEX_FEE[dex] ?? DEFAULT_FEE;

export function sellCostFrac(sizeUsd, reserveUsd, fee) {
  if (reserveUsd <= 0) return 1;
  const q = reserveUsd / 2;
  const got = ((1 - fee) * q) / (q + sizeUsd);
  return Math.min(1, 1 - got + NETWORK_FEE_USD / Math.max(sizeUsd, 1e-9));
}

export function buyCostFrac(sizeUsd, reserveUsd, fee) {
  if (reserveUsd <= 0) return 1;
  const q = reserveUsd / 2;
  const got = (1 - fee) / (1 + sizeUsd / q);
  return Math.min(1, 1 - got + NETWORK_FEE_USD / sizeUsd);
}

// Risk label for a holding: what it would cost to sell the whole position right now.
export function exitVerdict(positionUsd, reserveUsd, fee) {
  const cost = sellCostFrac(positionUsd, reserveUsd, fee);
  const share = reserveUsd > 0 ? positionUsd / (reserveUsd / 2) : Infinity;
  let level = "ok";
  if (cost > 0.25 || reserveUsd < 5000) level = "danger";
  else if (cost > 0.05 || reserveUsd < 25000) level = "warn";
  return { cost, share, level };
}
