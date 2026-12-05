// Run with: node --test tests/
import test from "node:test";
import assert from "node:assert/strict";
import { sellCostFrac, buyCostFrac, exitVerdict, feeFor } from "../web/exitcost.js";

test("matches the closed form used in Python (costs.py)", () => {
  const sell = 1 - (1 - 0.003) * 10000 / 11000 + 0.05 / 1000;
  const buy = 1 - (1 - 0.003) / 1.1 + 0.05 / 1000;
  assert.ok(Math.abs(sellCostFrac(1000, 20000, 0.003) - sell) < 1e-12);
  assert.ok(Math.abs(buyCostFrac(1000, 20000, 0.003) - buy) < 1e-12);
});

test("dead pool costs everything; fees fall back", () => {
  assert.equal(sellCostFrac(100, 0, 0.003), 1);
  assert.equal(feeFor("pump-fun"), 0.01);
  assert.equal(feeFor("nope"), 0.003);
});

test("verdict levels", () => {
  assert.equal(exitVerdict(100, 1_000_000, 0.0025).level, "ok");
  assert.equal(exitVerdict(2000, 40_000, 0.0025).level, "warn");
  assert.equal(exitVerdict(5000, 4_000, 0.0025).level, "danger");
});
