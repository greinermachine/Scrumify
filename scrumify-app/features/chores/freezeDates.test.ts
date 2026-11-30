// Run with: npm test
import { test } from "node:test";
import assert from "node:assert/strict";
import { addDays, dayAfter, isFreezeActive, recentlyEnded } from "./freezeDates.ts";

const freeze = { start_date: "2026-11-16", end_date: "2026-11-22" };

test("a freeze is active from its first day through its last day", () => {
  assert.equal(isFreezeActive(freeze, "2026-11-15"), false);
  assert.equal(isFreezeActive(freeze, "2026-11-16"), true);
  assert.equal(isFreezeActive(freeze, "2026-11-22"), true);
  assert.equal(isFreezeActive(freeze, "2026-11-23"), false);
});

test("no freeze, or no date yet, is never active", () => {
  assert.equal(isFreezeActive(null, "2026-11-16"), false);
  assert.equal(isFreezeActive(freeze, ""), false);
});

test("adding days rolls over months and years", () => {
  assert.equal(dayAfter("2026-11-30"), "2026-12-01");
  assert.equal(dayAfter("2026-12-31"), "2027-01-01");
  assert.equal(addDays("2026-03-01", -1), "2026-02-28");
});

test("the ended notice shows for a week after the freeze finishes", () => {
  assert.equal(recentlyEnded(freeze, "2026-11-22"), false); // still frozen
  assert.equal(recentlyEnded(freeze, "2026-11-23"), true);
  assert.equal(recentlyEnded(freeze, "2026-11-29"), true);
  assert.equal(recentlyEnded(freeze, "2026-11-30"), false);
});

test("no ended notice without a freeze", () => {
  assert.equal(recentlyEnded(null, "2026-11-23"), false);
});
