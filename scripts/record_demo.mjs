// Records the demo video: node scripts/record_demo.mjs <baseUrl> <outDir> [mint]
// Needs: npm i playwright in a folder given by PW_DIR and Google Chrome. Captions are burned into the page, no audio.
import { createRequire } from "node:module";
const { chromium } = createRequire((process.env.PW_DIR || process.cwd()) + "/")("playwright");

const base = process.argv[2] || "http://127.0.0.1:8000/index.html";
const out = process.argv[3] || "docs/demo";
const mint = process.argv[4] || "";
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

const browser = await chromium.launch({ channel: "chrome", headless: true, args: ["--no-sandbox"] });
const ctx = await browser.newContext({ viewport: { width: 1280, height: 720 }, recordVideo: { dir: out, size: { width: 1280, height: 720 } } });
const page = await ctx.newPage();
await page.goto(base, { waitUntil: "networkidle" });
await page.evaluate(() => document.body.classList.add("rec"));
await page.addStyleTag({ content: `#cap{position:fixed;left:0;right:0;bottom:0;z-index:99;background:rgba(5,10,15,.92);color:#fff;font:600 22px/1.35 system-ui;padding:16px 28px;border-top:2px solid #7ee0b5}` });
await page.evaluate(() => { const d = document.createElement("div"); d.id = "cap"; document.body.appendChild(d); });
const say = (t) => page.evaluate((t) => (document.getElementById("cap").textContent = t), t);
const go = async (sel, t, hold) => { await page.evaluate((s) => document.querySelector(s).scrollIntoView({ behavior: "smooth", block: "start" }), sel); await say(t); await sleep(hold); };

await say("Graveyard: backtests for new Solana tokens that count the dead. Data: CoinGecko API.");
await sleep(7000);
await say("Most strategy tests only replay pools that still exist. That is survivorship bias.");
await sleep(6000);
await go("#cohort", "We record every new pool at launch, then snapshot liquidity up to 7 days later. Rugs stay in the data.", 11000);
await page.evaluate(() => window.scrollBy({ top: 330, behavior: "smooth" }));
await say("How many launches lose most of their liquidity, and what was knowable at one hour of age.");
await sleep(10000);
await go("#lab", "Strategy lab: pick entry age, liquidity floor, safety filter, stop, take-profit, hold and size.", 9000);
const setSel = async (name, idx) => { await page.selectOption(`select[name=${name}]`, { index: idx }); await sleep(1700); };
await say("Costs are charged on both legs: pool fee, price impact from pool depth, network fee.");
await sleep(7000);
await setSel("tp", 2); await setSel("sl", 1);
await say("Add a stop and a take-profit. Every number has a 95% interval and a rug rate next to it.");
await sleep(8000);
await setSel("safety", 1);
await say("Filter to tokens with mint and freeze authority renounced. Does it help? The data decides.");
await sleep(9000);
await page.evaluate(() => document.getElementById("chart-cmp").scrollIntoView({ behavior: "smooth", block: "center" }));
await say("Same rules on survivors only versus everyone: that gap is survivorship bias, shown on every result.");
await sleep(10000);
await go("#lies", "The leaderboard that lies: rank on early launches, test on later ones. Winners usually fade.", 12000);
await go("#wallet", "Wallet exit check: paste any Solana address or connect Phantom, read only. No signing, no trades.", 8000);
if (mint) {
  await page.fill("#mint", mint);
  await page.click("#token-form button");
  await say("Pricing a $1,000 exit from the best pool's liquidity, live from CoinGecko's onchain API.");
  await page.waitForFunction(() => /Cost to exit/.test(document.getElementById("wallet-out").textContent), null, { timeout: 60000 }).catch(() => {});
  await sleep(8000);
}
await go("#method", "Method and limits are on the page. Paper only: no orders are ever placed. Code on GitHub.", 9000);
await say("Graveyard. Built for the Long Tail hackathon with CoinGecko API data on Solana.");
await sleep(5000);
const v = page.video();
await ctx.close();
console.log("video:", await v.path());
await browser.close();
