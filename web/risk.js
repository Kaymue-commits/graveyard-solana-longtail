// Live rug-risk score for a fresh Solana pool. Mirrors src/longtail/signals.py (LIVE_FEATURES) and
// src/longtail/outcomes.py (GRAD_TARGETS); the model weights come from results.json, fitted on the
// first 60% of recorded launches and judged on the last 40%.
export const BONDING_CURVE_DEXES = new Set(["pump-fun", "meteora-dbc", "raydium-launchlab", "bags-fm", "stonkfun", "moonshot", "boop-fun"]);
export const GRAD_TARGETS = {
  "pump-fun": ["pumpswap"], "meteora-dbc": ["meteora-damm-v2", "meteora", "meteora-damm"], "bags-fm": ["meteora-damm-v2", "meteora"],
  "raydium-launchlab": ["raydium", "raydium-cpmm", "raydium-clmm"], stonkfun: ["pumpswap", "meteora-damm-v2", "raydium"],
  moonshot: ["raydium", "meteora", "meteora-damm-v2"], "boop-fun": ["raydium", "meteora-damm-v2"],
};
const lg = (x) => Math.log(Math.max(x, 1e-9));

// pool: {dex, created, reserve, fdv, buys, sells, traders, vol_h1}; siblings: [{dex, created}] other pools of the same mint
export function isGraduated(pool, siblings) {
  return siblings.some((s) => (GRAD_TARGETS[s.dex] || []).includes(pool.dex) && s.created + 60 <= pool.created);
}

export function liveFeatures(pool, siblings = []) {
  const bs = pool.buys + pool.sells;
  return {
    bonding_curve: BONDING_CURVE_DEXES.has(pool.dex) ? 1 : 0,
    graduated: isGraduated(pool, siblings) ? 1 : 0,
    log_reserve: lg(pool.reserve),
    buy_share: bs ? pool.buys / bs : 0.5,
    log_traders: Math.log1p(pool.traders || 0),
    turnover: Math.log1p((pool.vol_h1 || 0) / pool.reserve),
    fdv_to_liq: pool.fdv ? lg(pool.fdv / pool.reserve) : 0,
  };
}

export function score(model, x) {
  let u = model.b;
  model.keys.forEach((k, j) => { u += model.w[j] * (x[k] - model.mu[j]) / model.sd[j]; });
  return 1 / (1 + Math.exp(-Math.max(-30, Math.min(30, u))));
}

export function bucketFor(buckets, r) {
  for (const b of buckets) if (r <= b.risk_max) return b;
  return buckets[buckets.length - 1];
}
