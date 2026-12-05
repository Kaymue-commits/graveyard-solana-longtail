import { checkWallet, checkToken, isAddress, phantomAddress } from "./wallet.js";

const $ = (s) => document.querySelector(s);
const pct = (x, d = 1) => (x == null ? "n/a" : `${x >= 0 ? "+" : ""}${(x * 100).toFixed(d)}%`);
const pct0 = (x, d = 1) => (x == null ? "n/a" : `${(x * 100).toFixed(d)}%`);
const usd = (x) => (x == null ? "n/a" : `${x < 0 ? "-" : ""}$${Math.abs(x).toLocaleString("en-US", { maximumFractionDigits: 0 })}`);
const cls = (x) => (x == null ? "" : x >= 0 ? "pos" : "neg");
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const day = (t) => new Date(t * 1000).toISOString().slice(0, 10);

// ---------- tiny SVG charts (no dependencies) ----------
function bars(el, items, { w = 520, h = 220, fmt = (v) => v.toFixed(1), colors, min, max } = {}) {
  const pad = { l: 34, r: 8, t: 16, b: 44 };
  const vals = items.flatMap((i) => i.values);
  const lo = min ?? Math.min(0, ...vals) * 1.25, hi = (max ?? Math.max(0, ...vals) * 1.15) || 1;
  const y = (v) => pad.t + (h - pad.t - pad.b) * (1 - (v - lo) / (hi - lo || 1));
  const gw = (w - pad.l - pad.r) / items.length;
  const k = items[0].values.length, bw = Math.min(34, (gw * 0.8) / k);
  let s = `<svg viewBox="0 0 ${w} ${h}" width="100%" role="img">`;
  s += `<line x1="${pad.l}" x2="${w - pad.r}" y1="${y(0)}" y2="${y(0)}" stroke="#2b3748"/>`;
  items.forEach((it, i) => {
    const cx = pad.l + gw * i + gw / 2;
    it.values.forEach((v, j) => {
      const x = cx - (k * bw) / 2 + j * bw;
      const top = Math.min(y(v), y(0)), ht = Math.max(1, Math.abs(y(v) - y(0)));
      s += `<rect x="${x}" y="${top}" width="${bw - 3}" height="${ht}" rx="3" fill="${(colors || ["#7ee0b5", "#ff6b6b", "#6ea8fe"])[j]}"/>`;
      s += `<text class="val" x="${x + (bw - 3) / 2}" y="${v >= 0 ? top - 4 : top + ht + 11}" text-anchor="middle">${fmt(v)}</text>`;
    });
    s += `<text x="${cx}" y="${h - 22}" text-anchor="middle">${esc(it.label)}</text>`;
    if (it.sub) s += `<text x="${cx}" y="${h - 9}" text-anchor="middle" style="font-size:10px">${esc(it.sub)}</text>`;
  });
  el.innerHTML = s + "</svg>";
}

// ---------- load ----------
async function main() {
  const url = new URLSearchParams(location.search).get("data") || "data/results.json";
  let R;
  try {
    const r = await fetch(url);
    if (!r.ok) throw new Error(r.status);
    R = await r.json();
  } catch (e) {
    $("#kpis").innerHTML = `<div class="card empty">No results file yet (${esc(e.message)}). Run <code>python -m longtail.report</code> and reload.</div>`;
    return;
  }
  renderHeader(R); renderCohort(R); renderLab(R); renderLies(R); renderMethod(R);
}

function renderHeader(R) {
  const c = R.cohort, ix = Object.fromEntries(R.cols.map((k, i) => [k, i]));
  const s24 = c.survival.find((s) => s.mark === "24h");
  const k = [
    [c.pools_seen.toLocaleString(), "pools recorded at launch"],
    [R.pools_with_candles.toLocaleString(), "pools replayed with candles"],
    [s24 ? `${s24.drained_pct.toFixed(0)}%` : "n/a", "of $3k+ launches drained within 24h"],
    [R.survivor_bias.avg_gap != null ? pct(R.survivor_bias.avg_gap, 0) : "n/a", "avg return gap, survivors-only vs everyone"],
    [R.grid.length.toLocaleString(), "strategy settings replayed"],
  ];
  $("#kpis").innerHTML = k.map(([b, t]) => `<div class="kpi"><b>${b}</b><span>${t}</span></div>`).join("");
  $("#provenance").textContent = `Launches from ${day(c.first_created)} to ${day(c.last_created)} (UTC) · data source: ${R.source} · collector gaps (ticks that may have missed pools): ${R.collector_gaps ?? 0} · built ${new Date(R.generated_at * 1000).toISOString().slice(0, 16).replace("T", " ")} UTC`;
}

function renderCohort(R) {
  const c = R.cohort;
  if (c.survival.length) {
    bars($("#chart-survival"), c.survival.map((s) => ({ label: s.mark, sub: `n=${s.n}`, values: [s.held_pct, s.drained_pct] })),
      { fmt: (v) => v.toFixed(0) + "%", colors: ["#7ee0b5", "#ff6b6b"], min: 0, max: 100 });
    $("#chart-survival").insertAdjacentHTML("beforeend", `<div class="muted small">Green: liquidity still ≥50% of launch. Red: drained (&lt;10%) or gone.</div>`);
  } else $("#chart-survival").innerHTML = `<div class="empty">Waiting for pools to reach their first follow-up snapshot.</div>`;
  const e = c.launch_reserve_hist.edges, labs = e.map((x, i) => (i === e.length - 1 ? `${x >= 1000 ? x / 1000 + "k" : x}+` : `${x >= 1000 ? x / 1000 + "k" : x}–${e[i + 1] >= 1000 ? e[i + 1] / 1000 + "k" : e[i + 1]}`));
  bars($("#chart-hist"), c.launch_reserve_hist.counts.map((n, i) => ({ label: labs[i], values: [n] })),
    { fmt: (v) => v.toLocaleString(), colors: ["#6ea8fe"], min: 0 });
  const rf = (c.risk_factors || []).filter((x) => x.n > 0);
  if (rf.length) {
    bars($("#chart-risk"), rf.map((x) => ({ label: x.label.replace("Top-10 holders own", "Top-10").replace(" authority", ""), sub: `n=${x.n}`, values: [x.drained_pct] })),
      { w: 900, h: 230, fmt: (v) => v.toFixed(0) + "%", colors: ["#ff6b6b"], min: 0, max: 100 });
  } else $("#chart-risk").innerHTML = `<div class="empty">Token facts are captured at ~1h of age; this fills in as pools age.</div>`;
  $("#dexmix").innerHTML = c.dex_mix.map(([d, n]) => `<span class="chip">${esc(d)} · ${n.toLocaleString()}</span>`).join("");
}

function renderLab(R) {
  const names = { entry_age_h: ["Enter at pool age", (v) => `${v}h after launch`], min_reserve: ["Minimum liquidity", (v) => `$${v.toLocaleString()}`],
    ret_floor: ["Momentum filter", (v) => (v == null ? "none" : `up ≥ ${v * 100}% since first trade`)], tp: ["Take profit", (v) => (v == null ? "none" : `+${v * 100}%`)],
    sl: ["Stop loss", (v) => (v == null ? "none" : `-${v * 100}%`)], hold_h: ["Max hold", (v) => `${v}h`], size_usd: ["Position size", (v) => `$${v.toLocaleString()}`],
    safety: ["Token safety filter", (v) => ({ none: "none", renounced: "mint + freeze authority renounced", renounced_top10: "renounced and top-10 holders ≤ 30%" }[v])] };
  const keys = Object.keys(names), ix = Object.fromEntries(R.cols.map((k, i) => [k, i]));
  const uniq = Object.fromEntries(keys.map((k) => [k, [...new Set(R.grid.map((r) => r[ix[k]]))].sort((a, b) => (a == null ? -1 : b == null ? 1 : typeof a === "string" ? 0 : a - b))]));
  const idx = new Map(R.grid.map((r) => [keys.map((k) => r[ix[k]]).join("|"), r]));
  const defaults = { entry_age_h: uniq.entry_age_h[0], min_reserve: uniq.min_reserve[0], ret_floor: null, tp: null, sl: null, hold_h: uniq.hold_h[Math.min(1, uniq.hold_h.length - 1)], size_usd: uniq.size_usd[Math.min(1, uniq.size_usd.length - 1)], safety: "none" };
  const form = $("#controls");
  form.innerHTML = keys.map((k) => `<label>${names[k][0]}<select name="${k}">${uniq[k].map((v, i) => `<option value="${i}" ${v === defaults[k] ? "selected" : ""}>${names[k][1](v)}</option>`).join("")}</select></label>`).join("") +
    `<div class="muted small">Costs: pool fee + constant-product impact + $0.05 network fee, on entry and exit.</div>`;
  const draw = () => {
    const sel = keys.map((k) => uniq[k][+form.elements[k].value]);
    const r = idx.get(sel.join("|"));
    const out = $("#result");
    if (!r) return (out.innerHTML = `<div class="empty">No pool passed these rules with a finished holding window yet. Loosen a filter or shorten the hold.</div>`);
    const g = (k) => r[ix[k]];
    const n = g("n"), mean = g("mean"), lo = g("ci_lo"), hi = g("ci_hi");
    const crosses = lo != null && lo < 0 && hi > 0;
    out.innerHTML = `
      <div class="muted small">Average net return per $${g("size_usd").toLocaleString()} trade, ${n.toLocaleString()} trades</div>
      <div class="big ${cls(mean)}">${pct(mean)}</div>
      <div class="muted small">95% bootstrap interval ${pct(lo)} to ${pct(hi)}</div>
      ${n < 30 ? `<div class="callout bad">Only ${n} trades. Too few to say anything, treat as noise.</div>` : crosses ? `<div class="callout">The interval spans zero: this setting is not distinguishable from break-even.</div>` : ""}
      <div class="stats">
        <div class="stat"><b>${pct(g("median"), 1)}</b><span>median trade</span></div>
        <div class="stat"><b>${pct0(g("win"), 0)}</b><span>win rate</span></div>
        <div class="stat"><b class="neg">${pct(g("p5"), 0)}</b><span>worst 5% of trades</span></div>
        <div class="stat"><b class="neg">${pct0(g("rug"), 1)}</b><span>lost ≥90% (rugged / drained)</span></div>
        <div class="stat"><b class="${cls(g("pnl_usd"))}">${usd(g("pnl_usd"))}</b><span>total paper P&amp;L</span></div>
        <div class="stat"><b class="neg">${usd(-g("max_dd_usd"))}</b><span>max drawdown (launch order)</span></div>
      </div>
      <h3>Same rules, different universe</h3><div id="chart-cmp"></div>
      <div class="callout ${g("mean_surv") != null && g("mean_surv") - mean > 0.1 ? "bad" : ""}">
        ${g("mean_surv") == null ? "No survivors matched these rules, so there is no survivors-only comparison." :
          `Survivors-only backtest (pools still holding $${"5,000"}+ liquidity at 72h): <b>${pct(g("mean_surv"))}</b> over ${g("n_surv")} trades. Full cohort: <b>${pct(mean)}</b>. Gap: <b>${pct(g("mean_surv") - mean)}</b>. That gap is survivorship bias.`}
      </div>`;
    const items = [{ label: "Full cohort", values: [mean] }, { label: "Survivors only", values: [g("mean_surv") ?? 0] }, { label: "In-sample", values: [g("mean_is") ?? 0], sub: `n=${g("n_is")}` }, { label: "Out-of-sample", values: [g("mean_oos") ?? 0], sub: `n=${g("n_oos")}` }];
    bars($("#chart-cmp"), items, { w: 560, h: 200, fmt: (v) => pct(v, 0), colors: ["#6ea8fe"] });
  };
  form.addEventListener("change", draw);
  draw();
}

function renderLies(R) {
  const b = R.best_in_sample, ix = Object.fromEntries(R.cols.map((k, i) => [k, i]));
  if (!b.top.length) {
    $("#chart-oos").innerHTML = $("#table-oos").innerHTML = `<div class="empty">Needs at least 30 trades in both halves of the timeline.</div>`;
    return;
  }
  bars($("#chart-oos"), [{ label: "Top 15 in-sample", values: [b.avg_is] }, { label: "Same 15, out-of-sample", values: [b.avg_oos] }, { label: `All ${b.tested.toLocaleString()} settings, OOS`, values: [b.all_avg_oos] }],
    { w: 520, fmt: (v) => pct(v, 1), colors: ["#6ea8fe"] });
  const lab = (r) => `${r[ix.entry_age_h]}h · liq≥$${r[ix.min_reserve] / 1000}k · ${r[ix.ret_floor] == null ? "no mom" : "mom≥" + r[ix.ret_floor] * 100 + "%"} · TP ${r[ix.tp] == null ? "–" : r[ix.tp] * 100 + "%"} · SL ${r[ix.sl] == null ? "–" : r[ix.sl] * 100 + "%"} · ${r[ix.hold_h]}h · $${r[ix.size_usd]}`;
  $("#table-oos").innerHTML = `<table><tr><th>Rule set</th><th>IS</th><th>OOS</th><th>n OOS</th></tr>${b.top.map((r) => `<tr><td>${lab(r)}</td><td class="${cls(r[ix.mean_is])}">${pct(r[ix.mean_is])}</td><td class="${cls(r[ix.mean_oos])}">${pct(r[ix.mean_oos])}</td><td>${r[ix.n_oos]}</td></tr>`).join("")}</table>`;
}

function renderMethod(R) {
  const a = R.assumptions;
  $("#method-body").innerHTML = `
    <ul>
      <li><b>Universe.</b> A collector polls the CoinGecko onchain <code>new_pools</code> endpoint for Solana every 4 minutes and stores every pool the moment it appears. Pools with ≥$3,000 launch liquidity (plus a fixed 3% hash-sample of smaller ones) are followed with liquidity snapshots at 1, 3, 6, 12, 24, 48, 72 and 168 hours.</li>
      <li><b>No look-ahead.</b> Entry rules only see the snapshot and candles available at that age. A pool joins a test once its whole holding window has passed, a rule based on time, never on outcome.</li>
      <li><b>Costs on both legs.</b> Pool fee by venue (${Object.entries(a.dex_fee).map(([k, v]) => `${k} ${(v * 100).toFixed(2)}%`).join(", ")}; others ${(a.default_fee * 100).toFixed(2)}%), ${esc(a.impact)}, network fee $${a.network_fee_usd}. Exit uses the <em>lower</em> of the liquidity snapshots before and after the exit.</li>
      <li><b>Stops.</b> Inside one 15-minute candle the stop is assumed to hit before the take-profit, and a gap through the stop fills at the open.</li>
      <li><b>Survivor view.</b> ${esc(R.survivor_rule)}. That is the hindsight filter a screener of "pools that still exist" applies.</li>
      <li><b>Out-of-sample.</b> First ${R.split.fraction_in_sample * 100}% of launches by time are in-sample, the rest out-of-sample.</li>
      <li><b>Limits.</b> TVL-based impact is rough for concentrated-liquidity pools and for bonding curves; 15-minute candles hide intrabar paths; snapshots are sparse; real fills on volatile launches can be worse. Paper results, not predictions, not advice.</li>
    </ul>`;
}

// ---------- wallet ----------
const out = () => $("#wallet-out");
async function runWallet(addr, mode = "wallet", size = 1000) {
  if (!isAddress(addr)) return (out().textContent = "That does not look like a Solana address.");
  const btns = document.querySelectorAll("#wallet button, #token-form button");
  btns.forEach((b) => (b.disabled = true));
  try {
    const say = (m) => (out().textContent = m);
    const { rows, tokens, truncated } = mode === "token" ? await checkToken(addr, size, say) : await checkWallet(addr, say);
    if (!rows.length) return (out().textContent = `No SPL tokens besides SOL and USDC/USDT found (${tokens} token accounts).`);
    const tot = rows.reduce((s, r) => s + r.usd, 0);
    const bad = rows.filter((r) => r.level === "danger" || r.level === "unknown").reduce((s, r) => s + r.usd, 0);
    out().innerHTML = `<div class="stats"><div class="stat"><b>${usd(tot)}</b><span>priced token value (excl. SOL, USDC, USDT)</span></div><div class="stat"><b class="${bad ? "neg" : "pos"}">${usd(bad)}</b><span>in positions that are hard to exit</span></div></div>
      <div class="tablewrap"><table><tr><th>Token</th><th>Value</th><th>Best pool liquidity</th><th>Position / half-pool</th><th>Cost to exit all</th><th></th></tr>
      ${rows.map((r) => `<tr><td>${esc(r.symbol)}</td><td>${usd(r.usd)}</td><td>${r.reserve ? usd(r.reserve) : "no pool"}</td><td>${isFinite(r.share) ? pct0(r.share, 1) : "n/a"}</td><td>${r.level === "unknown" ? "n/a" : pct0(r.cost, 1)}</td><td><span class="badge ${r.level === "unknown" ? "warn" : r.level}">${r.level === "ok" ? "can exit" : r.level === "warn" ? "costly" : r.level === "danger" ? "trapped risk" : "no price"}</span></td></tr>`).join("")}</table></div>
      ${truncated ? `<p class="muted small">This wallet holds ${tokens} token accounts; the 120 largest raw balances were checked.</p>` : ""}<p class="muted small">Read-only. Same cost model as the backtester. Pool data: CoinGecko API / GeckoTerminal. A "costly" or "trapped risk" flag is a liquidity estimate, not a verdict on the token.</p>`;
  } catch (e) {
    out().textContent = "Could not check: " + e.message;
  } finally {
    btns.forEach((b) => (b.disabled = false));
  }
}
$("#wallet-form").addEventListener("submit", (e) => { e.preventDefault(); runWallet($("#addr").value.trim()); });
$("#token-form").addEventListener("submit", (e) => { e.preventDefault(); runWallet($("#mint").value.trim(), "token", Math.max(1, +$("#size").value || 1000)); });
$("#phantom").addEventListener("click", async () => {
  try { const a = await phantomAddress(); $("#addr").value = a; runWallet(a); } catch (e) { out().textContent = e.message; }
});
main();
