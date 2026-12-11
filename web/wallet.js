// Read-only wallet exit check. Only public data: a Solana RPC for balances and the
// CoinGecko onchain API (GeckoTerminal public endpoints in the static demo) for pools.
import { exitVerdict, feeFor } from "./exitcost.js";

const RPC = "https://api.mainnet-beta.solana.com";
const GT = "https://api.geckoterminal.com/api/v2";
const SPL = ["TokenkegQfeZyiNwAJbNbGKPFXCWuBvf9Ss623VQ5DA", "TokenzQdBNbLqP5VEhdkAS6EPFLC1PHnBqCXEpPxuEb"];
const BASE58 = /^[1-9A-HJ-NP-Za-km-z]{32,44}$/;
const STABLE_OR_MAJOR = new Set([
  "So11111111111111111111111111111111111111112",
  "EPjFWdd5AufqSSqeM2qN1xzybapC8G4wEGGkZwyTDt1v",
  "Es9vMFrzaCERmJfrF4H2FYD4KCoNkY11McCe8BenwNYB",
]);

export const MAX_TOKENS = 120;   // keep within the public rate limit; the biggest raw balances are checked first

export const isAddress = (s) => BASE58.test((s || "").trim());

async function rpc(method, params) {
  const r = await fetch(RPC, { method: "POST", headers: { "content-type": "application/json" },
    body: JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }) });
  if (!r.ok) throw new Error(`Solana RPC HTTP ${r.status}`);
  const j = await r.json();
  if (j.error) throw new Error(j.error.message);
  return j.result;
}

export async function tokenBalances(owner) {
  const out = new Map();
  for (const programId of SPL) {
    const res = await rpc("getTokenAccountsByOwner", [owner, { programId }, { encoding: "jsonParsed" }]);
    for (const a of res.value) {
      const i = a.account.data.parsed.info;
      const ui = i.tokenAmount.uiAmount || 0;
      if (ui > 0) out.set(i.mint, (out.get(i.mint) || 0) + ui);
    }
  }
  return out;
}

export async function gt(path) {
  for (let k = 0; k < 4; k++) {
    const r = await fetch(GT + path, { headers: { accept: "application/json" } });
    if (r.status === 429) { await new Promise((s) => setTimeout(s, 2500 * (k + 1))); continue; }
    if (r.status === 404) return { data: [], included: [] };
    if (!r.ok) throw new Error(`CoinGecko onchain API HTTP ${r.status}`);
    return r.json();
  }
  throw new Error("Rate limited by the public API, try again in a minute.");
}

async function priceHoldings(bal, onProgress, fixedUsd = null) {
  const mints = [...bal.keys()].filter((m) => !STABLE_OR_MAJOR.has(m));
  const rows = [];
  for (let i = 0; i < mints.length; i += 30) {
    onProgress(`Pricing tokens and pools ${Math.min(i + 30, mints.length)}/${mints.length}…`);
    const chunk = mints.slice(i, i + 30);
    const j = await gt(`/networks/solana/tokens/multi/${chunk.join(",")}?include=top_pools`);
    const pools = new Map((j.included || []).filter((x) => x.type === "pool").map((p) => [p.id, p]));
    for (const t of j.data || []) {
      const a = t.attributes;
      const price = parseFloat(a.price_usd);
      const usd = fixedUsd ?? (price > 0 ? price * bal.get(a.address) : 0);
      const top = (t.relationships?.top_pools?.data || []).map((x) => pools.get(x.id)).filter(Boolean)[0];
      const reserve = top ? parseFloat(top.attributes.reserve_in_usd) : 0;
      const dex = top?.relationships?.dex?.data?.id;
      const v = exitVerdict(usd, reserve, feeFor(dex));
      rows.push({ mint: a.address, symbol: a.symbol, usd, reserve, dex, ...v, createdAt: top?.attributes?.pool_created_at });
    }
    const seen = new Set((j.data || []).map((t) => t.attributes.address));
    for (const m of chunk) if (!seen.has(m)) rows.push({ mint: m, symbol: m.slice(0, 4) + "…", usd: 0, reserve: 0, cost: 1, share: Infinity, level: "unknown" });
  }
  rows.sort((a, b) => b.usd - a.usd);
  return rows;
}

export async function checkWallet(owner, onProgress = () => {}) {
  onProgress("Reading token balances from Solana…");
  const all = await tokenBalances(owner.trim());
  const top = new Map([...all.entries()].sort((a, b) => b[1] - a[1]).slice(0, MAX_TOKENS));
  return { rows: await priceHoldings(top, onProgress), tokens: all.size, truncated: all.size > top.size };
}

// "If I held $X of this token, what would it cost to get out?"
export async function checkToken(mint, sizeUsd, onProgress = () => {}) {
  const rows = await priceHoldings(new Map([[mint.trim(), 1]]), onProgress, sizeUsd);
  return { rows, tokens: 1 };
}

export async function phantomAddress() {
  const p = window.phantom?.solana || window.solana;
  if (!p?.isPhantom) throw new Error("Phantom not found. Paste your address instead.");
  const r = await p.connect();   // connect only: no signing, no transactions
  return r.publicKey.toString();
}
