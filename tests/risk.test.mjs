import test from "node:test";
import assert from "node:assert/strict";
import { liveFeatures, score, isGraduated, bucketFor } from "../web/risk.js";

test("features mirror signals.py", () => {
  const x = liveFeatures({ dex: "pumpswap", created: 1000, reserve: 20000, fdv: 40000, buys: 30, sells: 10, traders: 25, vol_h1: 20000 },
    [{ dex: "pump-fun", created: 100 }]);
  assert.equal(x.bonding_curve, 0);
  assert.equal(x.graduated, 1);
  assert.ok(Math.abs(x.buy_share - 0.75) < 1e-12);
  assert.ok(Math.abs(x.turnover - Math.log(2)) < 1e-12);
  assert.ok(Math.abs(x.fdv_to_liq - Math.log(2)) < 1e-12);
});

test("parallel listing in the same minute is not a graduation", () => {
  assert.equal(isGraduated({ dex: "pumpswap", created: 130 }, [{ dex: "pump-fun", created: 100 }]), false);
});

test("logistic score matches the python formula", () => {
  const m = { keys: ["a", "b"], mu: [1, 0], sd: [2, 1], w: [0.5, -1], b: 0.1 };
  const u = 0.1 + 0.5 * (3 - 1) / 2 - 1 * (0.5 - 0) / 1;
  assert.ok(Math.abs(score(m, { a: 3, b: 0.5 }) - 1 / (1 + Math.exp(-u))) < 1e-12);
  assert.equal(bucketFor([{ risk_max: 0.1, bucket: 1 }, { risk_max: 0.9, bucket: 2 }], 0.95).bucket, 2);
});
