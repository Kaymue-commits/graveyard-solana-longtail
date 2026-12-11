import { checkWallet, checkToken, isAddress, phantomAddress, gt } from "./wallet.js";
import { liveFeatures, score, bucketFor } from "./risk.js";
import { buyCostFrac, sellCostFrac, feeFor } from "./exitcost.js";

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
  window.__R = R; renderHeader(R); renderCohort(R); renderRisk(R); renderLab(R); renderLies(R); renderMethod(R);
}

function renderHeader(R) {
  const c = R.cohort, ix = Object.fromEntries(R.cols.map((k, i) => [k, i]));
  const s24 = c.survival.find((s) => s.mark === "24h");
  const st = (R.signals || {})["1h_6h"] || {};
  const sv = st.survivorship && st.survivorship["100"];
  const top = st.buckets_oos && st.buckets_oos[st.buckets_oos.length - 1];
  const k = [
    [c.pools_seen.toLocaleString(), "pools recorded at launch, rugs included"],
    [s24 ? `${s24.drained_pct.toFixed(0)}%` : "n/a", `of $3k+ launches drained within 24h (another ${s24 ? s24.migrated_pct.toFixed(0) : "?"}% graduated, not rugged)`],
    [st.auc_oos != null ? st.auc_oos.toFixed(2) : "n/a", `out-of-sample AUC of the 1h rug-risk score (n=${st.n_oos ?? 0})`],
    [top ? `${top.drained_pct.toFixed(0)}%` : "n/a", "of the riskiest fifth drained within 6h, out of sample"],
    [sv && sv.gap != null ? pct(sv.gap, 0) : "n/a", "per trade: how much a survivors-only backtest flatters the same 1h-to-6h trades"],
  ];
  $("#kpis").innerHTML = k.map(([b, t]) => `<div class="kpi"><b>${b}</b><span>${t}</span></div>`).join("");
  $("#provenance").textContent = `Launches from ${day(c.first_created)} to ${day(c.last_created)} (UTC) · data source: ${R.source} · collector gaps (ticks that may have missed pools): ${R.collector_gaps ?? 0}${(R.outages || []).length ? ` · outages: ${R.outages.map((o) => esc(o.note)).join("; ")}` : ""} · built ${new Date(R.generated_at * 1000).toISOString().slice(0, 16).replace("T", " ")} UTC`;
}

const VENUE_SHORT = { "meteora-damm-v2": "DAMM v2", "meteora-dbc": "Meteora DBC", "raydium-launchlab": "LaunchLab", "raydium-clmm": "Ray CLMM", "pump-fun": "pump.fun", pumpswap: "PumpSwap" };
const shortVenue = (v) => { const g = v.endsWith(" (graduation pool)"), b = v.replace(" (graduation pool)", ""); return (VENUE_SHORT[b] || b) + (g ? " (grad)" : ""); };
function renderCohort(R) {
  const c = R.cohort;
  if (c.survival.length) {
    bars($("#chart-survival"), c.survival.map((s) => ({ label: s.mark, sub: `n=${s.n}`, values: [s.held_pct, s.drained_pct, s.migrated_pct ?? 0] })),
      { fmt: (v) => v.toFixed(0) + "%", colors: ["#7ee0b5", "#ff6b6b", "#6ea8fe"], min: 0, max: 100 });
    const s24 = c.survival.find((s) => s.mark === "24h");
    $("#chart-survival").insertAdjacentHTML("beforeend", `<div class="muted small">Green: liquidity still ≥50% of launch. Red: drained (&lt;10%, nowhere to go). Blue: graduated to a new pool. ${s24 && s24.naive_drained_pct != null ? `Counting graduations as rugs would report ${s24.naive_drained_pct.toFixed(1)}% drained at 24h instead of ${s24.drained_pct.toFixed(1)}%.` : ""}</div>`);

  } else $("#chart-survival").innerHTML = `<div class="empty">Waiting for pools to reach their first follow-up snapshot.</div>`;
  const e = c.launch_reserve_hist.edges, labs = e.map((x, i) => (i === e.length - 1 ? `${x >= 1000 ? x / 1000 + "k" : x}+` : `${x >= 1000 ? x / 1000 + "k" : x}–${e[i + 1] >= 1000 ? e[i + 1] / 1000 + "k" : e[i + 1]}`));
  bars($("#chart-hist"), c.launch_reserve_hist.counts.map((n, i) => ({ label: labs[i], values: [n] })),
    { fmt: (v) => v.toLocaleString(), colors: ["#6ea8fe"], min: 0 });
  const vs = c.venues || [];
  if (vs.length) {
    bars($("#chart-venue"), vs.map((x) => ({ label: shortVenue(x.venue), sub: `n=${x.n}`, values: [x.held_pct, x.drained_pct, x.migrated_pct] })),
      { w: 1000, h: 240, fmt: (v) => v.toFixed(0) + "%", colors: ["#7ee0b5", "#ff6b6b", "#6ea8fe"], min: 0, max: 100 });
  } else $("#chart-venue").innerHTML = `<div class="empty">Fills in as pools reach 6h.</div>`;
  const rf = (c.risk_factors || []).find((x) => x.label === "Mint authority renounced");
  const ra = (c.risk_factors || []).find((x) => x.label === "Mint authority still active");
  if (rf) $("#tokfacts").textContent = `Token-program facts at ~1h (mint / freeze authority): ${rf.n} tokens with a 24h observation had mint authority renounced and ${ra ? ra.n : 0} still active, so on this cohort the classic "renounced?" check separates nothing; launchpads renounce by default.`;
  $("#dexmix").innerHTML = c.dex_mix.map(([d, n]) => `<span class="chip">${esc(d)} · ${n.toLocaleString()}</span>`).join("");
}

const STUDY_NAMES = { "1h_6h": "Enter at 1h, hold to 6h", "1h_24h": "Enter at 1h, hold to 24h", "1h_72h": "Enter at 1h, hold to 72h", "6h_24h": "Enter at 6h, hold to 24h", "6h_72h": "Enter at 6h, hold to 72h" };
function renderRisk(R) {
  const S = R.signals || {};
  const keys = Object.keys(STUDY_NAMES).filter((k) => S[k] && S[k].n_oos);
  if (!keys.length) { $("#risk-kpis").innerHTML = `<div class="empty">Not enough labelled pools yet.</div>`; return; }
  $("#study-pick").innerHTML = keys.map((k) => `<option value="${k}">${STUDY_NAMES[k]} (n=${S[k].n.toLocaleString()})</option>`).join("");
  const draw = () => {
    const st = S[$("#study-pick").value];
    const b = st.buckets_oos, top = b[b.length - 1], low = b.slice(0, 3);
    const lowDr = low.reduce((a, x) => a + x.drained_pct * x.n, 0) / low.reduce((a, x) => a + x.n, 0);
    $("#risk-kpis").innerHTML = [
      [st.auc_oos.toFixed(3), `AUC out of sample (in sample ${st.auc_is.toFixed(3)})`],
      [`${(st.base_rate_oos * 100).toFixed(1)}%`, `base rate: drained by ${st.target}, out of sample`],
      [`${top.drained_pct.toFixed(0)}%`, `drained, riskiest fifth (n=${top.n})`],
      [`${lowDr.toFixed(1)}%`, "drained, safest three fifths"],
      [`${st.n_is.toLocaleString()} / ${st.n_oos.toLocaleString()}`, `pools fitted / judged (split ${day(st.split_ts)})`],
    ].map(([v, t]) => `<div class="kpi"><b>${v}</b><span>${t}</span></div>`).join("");
    bars($("#chart-buckets"), b.map((x) => ({ label: `fifth ${x.bucket}`, sub: `n=${x.n}`, values: [x.held_pct, x.drained_pct, x.migrated_pct] })),
      { fmt: (v) => v.toFixed(0) + "%", colors: ["#7ee0b5", "#ff6b6b", "#6ea8fe"], min: 0, max: 100 });
    $("#chart-buckets").insertAdjacentHTML("beforeend", `<div class="muted small">Fifth 1 = lowest score. Cut-offs fixed on the in-sample part. Green held, red drained, blue graduated.</div>`);
    bars($("#chart-bucket-ret"), b.map((x) => ({ label: `fifth ${x.bucket}`, values: [x.mean_ret_100] })), { fmt: (v) => pct(v, 0), colors: ["#6ea8fe"] });
    const rows = [["all", "Take every $3k+ pool"], ["skip_riskiest_20", "Skip the riskiest 20%"], ["lowest_risk_20", "Only the safest 20%"], ["riskiest_20", "Only the riskiest 20%"]];
    const cell = (x) => (x && x.n ? `<td class="${cls(x.mean)}">${pct(x.mean)}<br><span class="muted small">${pct(x.ci_lo, 0)} … ${pct(x.ci_hi, 0)} · n=${x.n}</span></td>` : "<td>n/a</td>");
    $("#table-strat").innerHTML = `<table><tr><th>Filter at entry</th><th>$100 in-sample</th><th>$100 out-of-sample</th><th>$1,000 out-of-sample</th></tr>${rows.map(([k, l]) => `<tr><td>${l}</td>${cell(st.strategies["100_is"][k])}${cell(st.strategies["100_oos"][k])}${cell(st.strategies["1000_oos"][k])}</tr>`).join("")}</table>
      <p class="muted small">Mean net return per trade with a 95% bootstrap interval. No filter here makes money after costs: the score tells you what to avoid, it is not a buy signal. At $1,000 the price impact on thin pools dominates, so "safest" (usually the thinnest, quietest pools) can lose more.</p>`;
    const sv = st.survivorship["100"], sv1k = st.survivorship["1000"];
    bars($("#chart-surv"), [{ label: "Everyone, $100", sub: `n=${sv.everyone.n}`, values: [sv.everyone.mean] }, { label: "Survivors only, $100", sub: `n=${sv.survivors_only.n}`, values: [sv.survivors_only.mean] },
      { label: "Everyone, $1k", values: [sv1k.everyone.mean] }, { label: "Survivors only, $1k", values: [sv1k.survivors_only.mean] }], { fmt: (v) => pct(v, 1), colors: ["#6ea8fe"] });
    $("#surv-note").textContent = `Same buy at ${st.entry}, same sell at ${st.target}, same costs. "Survivors only" keeps pools that still had $5,000+ liquidity at 72h (graduates judged by their new pool), which is what a screener of live pools shows you today. Only ${(sv.survivor_share * 100).toFixed(0)}% of pools with a 72h observation qualify. Gap: ${pct(sv.gap)} per trade at $100, ${pct(sv1k.gap)} at $1,000.`;
    const f = (v) => (v == null ? "n/a" : v.toFixed(1) + "%");
    $("#table-feats").innerHTML = `<table><tr><th>Fact at entry</th><th>Weight (std.)</th><th>IS low → high</th><th>OOS low → high</th></tr>${st.features.map((x) => {
      const w = st.weights.find((y) => y.key === x.key);
      return `<tr><td>${esc(x.label)}${x.key === "bonding_curve" || x.key === "graduated" ? " <span class='muted small'>(no → yes)</span>" : ""}</td><td>${w ? w.w_std.toFixed(2) : ""}</td><td>${f(x.is_low)} → ${f(x.is_high)}</td><td>${f(x.oos_low)} → ${f(x.oos_high)} <span class="muted small">n=${x.oos_n_low}/${x.oos_n_high}</span></td></tr>`;
    }).join("")}</table>`;
  };
  $("#study-pick").addEventListener("change", draw);
  draw();
}

// ---------- live pool check ----------
async function runPool(addr) {
  const o = $("#pool-out"), R = window.__R;
  if (!isAddress(addr)) return (o.textContent = "That does not look like a Solana pool address.");
  if (!R || !R.signals) return (o.textContent = "Results not loaded yet.");
  try {
    o.textContent = "Reading the pool from CoinGecko onchain API…";
    const j = await gt(`/networks/solana/pools/${addr}`);
    const d = j.data;
    if (!d || !d.attributes) throw new Error("pool not found");
    const a = d.attributes, rel = d.relationships || {};
    const dex = rel.dex?.data?.id, mint = (rel.base_token?.data?.id || "").replace("solana_", "");
    const created = Math.floor(Date.parse(a.pool_created_at) / 1000), ageH = (Date.now() / 1000 - created) / 3600;
    const tx = (a.transactions || {}).h1 || {};
    const pool = { dex, created, reserve: +a.reserve_in_usd || 0, fdv: +a.fdv_usd || 0, buys: tx.buys || 0, sells: tx.sells || 0, traders: tx.unique_traders || 0, vol_h1: +(a.volume_usd || {}).h1 || 0 };
    if (pool.reserve < 3000) {
      const f0 = feeFor(dex), rt0 = (s) => 1 - (1 - buyCostFrac(s, pool.reserve, f0)) * (1 - sellCostFrac(s, pool.reserve, f0));
      return (o.innerHTML = `<div class="callout bad">Liquidity is ${usd(pool.reserve)} (${esc(dex || "?")}, age ${ageH.toFixed(1)}h). That is below the $3,000 floor the score was fitted on${pool.reserve < 300 ? ", and it looks drained" : ""}. A round trip would cost ${pct0(rt0(100), 1)} at $100. Not scored.</div>`);
    }
    o.textContent = "Checking other pools of the same mint (graduation)…";
    const tp = mint ? await gt(`/networks/solana/tokens/${mint}/pools`) : { data: [] };
    const sib = (tp.data || []).filter((p) => p.attributes?.address !== addr).map((p) => ({ dex: p.relationships?.dex?.data?.id, created: Math.floor(Date.parse(p.attributes.pool_created_at) / 1000) }));
    const studyKey = ageH < 3.5 ? "1h_6h_live" : "6h_24h_live";
    const st = R.signals[studyKey];
    const x = liveFeatures(pool, sib), r = score(st.model, x), bk = bucketFor(st.buckets_oos, r);
    const fee = feeFor(dex), rt = (s) => 1 - (1 - buyCostFrac(s, pool.reserve, fee)) * (1 - sellCostFrac(s, pool.reserve, fee));
    o.innerHTML = `<div class="stats">
        <div class="stat"><b>${(r * 100).toFixed(1)}%</b><span>model probability the pool is drained by ${st.target} (${STUDY_NAMES[studyKey.replace("_live", "")]})</span></div>
        <div class="stat"><b class="${bk.drained_pct > 20 ? "neg" : "pos"}">fifth ${bk.bucket} of 5</b><span>out of sample, ${bk.drained_pct.toFixed(0)}% of pools in this fifth drained (n=${bk.n})</span></div>
        <div class="stat"><b>${usd(pool.reserve)}</b><span>liquidity · ${esc(dex || "?")} · age ${ageH.toFixed(1)}h${x.graduated ? " · graduated" : ""}</span></div>
        <div class="stat"><b class="neg">${pct0(rt(100), 1)} / ${pct0(rt(1000), 1)}</b><span>round-trip cost now for $100 / $1,000</span></div></div>
      <div class="riskbar"><i style="left:${Math.min(99, r * 100)}%"></i></div>
      ${ageH > 12 || ageH < 0.5 ? `<div class="callout">This pool is ${ageH.toFixed(1)}h old; the model was fitted at 1h and 6h of age, so read the score loosely.</div>` : ""}
      <p class="muted small">Live data: CoinGecko API / GeckoTerminal. Model: logistic, ${st.model.keys.length} live features, out-of-sample AUC ${st.auc_oos.toFixed(2)}. A score is a base rate from past launches, not a verdict on this token. Read only, nothing is signed.</p>`;
  } catch (e) { o.textContent = "Could not score: " + e.message; }
}
$("#pool-form").addEventListener("submit", (e) => { e.preventDefault(); runPool($("#pooladdr").value.trim()); });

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
      <li><b>Graduation is not a rug.</b> A bonding-curve pool (pump.fun, Meteora DBC, LaunchLab, bags, ...) ends at ~0 liquidity both when the token dies and when it graduates to an AMM pool. A curve pool counts as graduated when a later pool for the same mint opens on that launchpad's migration venue at least a minute later. In every replay a graduated position is sold in the new pool at its first observation, against that pool's liquidity and fee.</li>
      <li><b>Rug-risk score.</b> Plain L2 logistic regression on standardised facts from the entry snapshot, fitted on the first 60% of launches by time; AUC, fifths and returns are reported on the last 40%. Fifth cut-offs are fixed in sample.</li>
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
