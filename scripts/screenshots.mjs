// Real screenshots of the dashboard for the README: node scripts/screenshots.mjs <url> <outDir>
// Needs playwright in PW_DIR and Google Chrome.
import { createRequire } from "node:module";
const { chromium } = createRequire((process.env.PW_DIR || process.cwd()) + "/")("playwright");
const url = process.argv[2] || "http://127.0.0.1:8000/index.html", out = process.argv[3] || "docs/img";
const b = await chromium.launch({ channel: "chrome", headless: true, args: ["--no-sandbox"] });
const p = await b.newPage({ viewport: { width: 1280, height: 900 } });
await p.goto(url, { waitUntil: "networkidle" });
await p.addStyleTag({ content: "header.top{position:static!important}" });
await p.waitForTimeout(600);
for (const [sel, name] of [[".hero", "1-hero"], ["#cohort", "2-cohort"], ["#risk", "3-risk-score"], ["#lab", "4-strategy-lab"], ["#lies", "5-leaderboard"]]) {
  await (await p.$(sel)).screenshot({ path: `${out}/${name}.png` });
}
await b.close();
console.log("screenshots in", out);
