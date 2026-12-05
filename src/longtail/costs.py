"""Execution cost model for a constant-product (x*y=k) pool.

Reserve numbers are the pool's total value locked in USD (CoinGecko `reserve_in_usd`), so each
side holds R/2. A trade of S USD against the quote side Q = R/2 gives:

  buy  : average price is (1 + S/Q) times the mid price           -> impact = S/Q
  sell : you receive S * Q/(Q+S) of mid value                     -> impact = S/(Q+S)

This is conservative for concentrated-liquidity pools (their in-range depth is deeper) and
optimistic for pools whose real depth is thinner than TVL suggests. The assumption is shown next to
every result in the dashboard.
"""
from __future__ import annotations

# Typical swap fee (fraction) by DEX id as used by CoinGecko/GeckoTerminal. Assumptions, editable.
DEX_FEE = {
    "pump-fun": 0.0100,
    "pumpswap": 0.0025,
    "raydium": 0.0025,
    "raydium-clmm": 0.0025,
    "raydium-launchlab": 0.0100,
    "meteora": 0.0025,
    "meteora-damm-v2": 0.0025,
    "meteora-dbc": 0.0100,
    "orca": 0.0030,
}
DEFAULT_FEE = 0.0030
NETWORK_FEE_USD = 0.05   # base + priority fee per swap, USD (assumption)


def fee_for(dex: str | None) -> float:
    return DEX_FEE.get(dex or "", DEFAULT_FEE)


def buy_cost_frac(size_usd: float, reserve_usd: float, fee: float) -> float:
    """Fraction of `size_usd` that is lost to impact + fee + network fee when buying."""
    if reserve_usd <= 0:
        return 1.0
    q = reserve_usd / 2.0
    impact = size_usd / q
    # tokens received per USD relative to mid: 1/(1+impact), then fee on the input
    got = (1 - fee) / (1 + impact)
    return min(1.0, 1 - got + NETWORK_FEE_USD / size_usd)


def sell_cost_frac(size_usd: float, reserve_usd: float, fee: float) -> float:
    """Fraction of the position's mid value lost when selling it (size_usd = mid value)."""
    if reserve_usd <= 0:
        return 1.0
    q = reserve_usd / 2.0
    got = (1 - fee) * q / (q + size_usd)
    return min(1.0, 1 - got + NETWORK_FEE_USD / max(size_usd, 1e-9))


def exit_slippage_curve(reserve_usd: float, fee: float, sizes=(100, 500, 1000, 5000)) -> list[dict]:
    """Round-trip-free view used by the wallet check: cost to exit a position of each size."""
    return [{"size_usd": s, "exit_cost_pct": round(100 * sell_cost_frac(s, reserve_usd, fee), 2)}
            for s in sizes]
