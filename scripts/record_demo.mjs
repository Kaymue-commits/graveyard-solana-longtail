// Records the demo video (<= 3 min, captions burned in, no audio):
//   node scripts/record_demo.mjs <baseUrl> <outDir> [poolAddress] [mint]
// Needs playwright in PW_DIR and Google Chrome. Then: ffmpeg -i <webm> -c:v libx264 -pix_fmt yuv420p docs/demo/graveyard-demo.mp4
import { createRequire } from "node:module";
const { chromium } = createRequire((process.env.PW_DIR || process.cwd()) + "/")("playwright");

const base = process.argv[2] || "http://127.0.0.1:8000/index.html";
const out = process.argv[3] || "docs/demo";
const pool = process.argv[4] || "";
const mint = process.argv[5] || "";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const browser = await chromium.launch({ channel: "chrome", headless: true, args: ["--no-sandbox"] });
const ctx = await browser.newContext({ viewport: { width: 1280, height: 720 }, recordVideo: { dir: out, size: { width: 1280, height: 720 } } });
const page = await ctx.newPage();
await page.goto(base, { waitUntil: "networkidle" });
await page.addStyleTag({ content: `header.top{position:static!important} #cap{position:fixed;left:0;right:0;bottom:0;z-index:99;background:rgba(5,10,15,.93);color:#fff;font:600 21px/1.35 system-ui;padding:14px 26px;border-top:2px solid #7ee0b5}` });
await page.evaluate(() => { const d = document.createElement("div"); d.id = "cap"; document.body.appendChild(d); });
const say = (t) => page.evaluate((t) => (document.getElementById("cap").textContent = t), t);
const go = async (sel, t, hold, block = "start") => { await page.evaluate(([s, b]) => document.querySelector(s).scrollIntoView({ behavior: "smooth", block: b }), [sel, block]); await say(t); await sleep(hold); };
const t0 = Date.now();

await say("Graveyard: a pre-trade risk tool for fresh Solana pools, built on CoinGecko onchain data.");
await sleep(6000);
await say("Most backtests of new tokens only replay pools that still exist. Graveyard records every launch, rugs included.");
await sleep(7000);
await go("#cohort", "Every new Solana pool is stored at launch, then liquidity is re-read at 1h to 7 days. Dead pools stay in.", 8000);
await say("Red: drained. Blue: graduated. A pump.fun curve that empties into PumpSwap is a success, not a rug.");
await sleep(8000);
await go("#chart-venue", "Where the rugs are: AMM pools opened by the deployer drain; bonding curves cannot be pulled.", 9000, "center");
await go("#risk", "A rug-risk score from facts known at entry, fitted on the first 60% of launches, judged on the last 40%.", 9000);
await go("#chart-buckets", "On unseen launches, the riskiest fifth drained about half the time within 6h; the safest three fifths almost never.", 9000, "center");
await go("#table-strat", "Costs on both legs. Nothing here makes money: the score tells you what to avoid, not what to buy.", 9000, "center");
await go("#chart-surv", "Same trades, survivors only versus everyone: that gap is survivorship bias, measured.", 8000, "center");
await page.selectOption("#study-pick", "1h_72h"); await sleep(1500);
await say("Held to 72h, a survivors-only backtest shows a gain where the full cohort loses.");
await sleep(7000);
await go("#lab", "Strategy lab on 15-minute candles: entry age, liquidity floor, stop, take-profit, hold and size.", 7000);
await page.selectOption("select[name=tp]", { index: 2 }); await sleep(1200);
await page.selectOption("select[name=sl]", { index: 1 }); await sleep(1200);
await say("Every result carries a 95% interval, a rug rate, and its survivors-only twin.");
await sleep(7000);
await go("#lies", "The leaderboard that lies: rank on early launches, test the winners on later ones.", 7000);
await go("#wallet", "Before you buy: paste any fresh pool. The score runs live in the browser on CoinGecko's API.", 5000);
if (pool) {
  await page.fill("#pooladdr", pool);
  await page.click("#pool-form button");
  await page.waitForFunction(() => !/Reading|Checking/.test(document.getElementById("pool-out").textContent), null, { timeout: 45000 }).catch(() => {});
  await say("Model probability, the out-of-sample drain rate of its risk fifth, and the round-trip cost right now.");
  await sleep(9000);
}
if (mint) {
  await page.fill("#mint", mint);
  await page.click("#token-form button");
  await say("Before you sell: what a $1,000 exit costs against the best pool. Read only, nothing is signed.");
  await page.waitForFunction(() => /Cost to exit/.test(document.getElementById("wallet-out").textContent), null, { timeout: 45000 }).catch(() => {});
  await sleep(7000);
}
await go("#method", "Method and limits are on the page; every number rebuilds from the committed dataset snapshot.", 7000);
await say("Graveyard. Long Tail hackathon, Trading track. CoinGecko API data on Solana. Paper only, no orders.");
await sleep(5000);
const v = page.video();
await ctx.close();
console.log("video:", await v.path(), "seconds:", Math.round((Date.now() - t0) / 1000));
await browser.close();
