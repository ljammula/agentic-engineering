import { test } from "node:test";
import assert from "node:assert/strict";
import {
  INTERVAL_MS, create, atEnd, isPlaying, tick, setReason, engage, prev, next, toggle, toggleLabel, pressed, ticksDone,
} from "./hero.js";

// The recorded reflection run has 11 steps.
const STEPS = 11;

function runToEnd(state) {
  let s = state;
  for (let i = 0; i < STEPS + 3; i++) s = tick(s);
  return s;
}

test("the interval is 3000 ms", () => {
  assert.equal(INTERVAL_MS, 3000);
});

test("a new run starts on step 1 and is playing", () => {
  const s = create(STEPS);
  assert.equal(s.index, 0);
  assert.ok(isPlaying(s));
  assert.equal(toggleLabel(s), "Pause");
  assert.equal(pressed(s), true);
});

test("ticks advance one step each and the run holds on the last step, then reads Replay", () => {
  let s = create(STEPS);
  s = tick(s);
  assert.equal(s.index, 1);
  s = runToEnd(s);
  assert.equal(s.index, 10);
  assert.ok(atEnd(s));
  assert.ok(!isPlaying(s));
  assert.equal(toggleLabel(s), "Replay");
  assert.equal(tick(s).index, 10);
  assert.equal(ticksDone(s), 11);
});

test("replay restarts from step 1 and plays again", () => {
  const s = toggle(runToEnd(create(STEPS)));
  assert.equal(s.index, 0);
  assert.ok(isPlaying(s));
  assert.equal(tick(s).index, 1);
});

test("offscreen and a hidden tab pause, and lift on their own", () => {
  let s = create(STEPS);
  s = setReason(s, "offscreen", true);
  assert.ok(!isPlaying(s));
  assert.equal(tick(s).index, 0);
  s = setReason(s, "hidden", true);
  s = setReason(s, "offscreen", false);
  assert.ok(!isPlaying(s));
  s = setReason(s, "hidden", false);
  assert.ok(isPlaying(s));
  assert.equal(toggleLabel(setReason(create(STEPS), "hidden", true)), "Play");
});

test("an unknown reason changes nothing", () => {
  const s = create(STEPS);
  assert.equal(setReason(s, "focus", true), s);
});

test("focus or a press entering the figure ends autoplay for good", () => {
  let s = engage(tick(create(STEPS)));
  assert.equal(s.index, 1);
  assert.ok(!isPlaying(s));
  s = setReason(setReason(s, "offscreen", true), "offscreen", false);
  assert.ok(!isPlaying(s), "scrolling back does not resume");
  assert.equal(tick(s).index, 1);
});

test("a manual prev or next stops autoplay for good and clamps", () => {
  let s = next(create(STEPS));
  assert.equal(s.index, 1);
  assert.ok(!isPlaying(s));
  assert.equal(tick(s).index, 1);
  assert.equal(prev(prev(prev(s))).index, 0);
  assert.equal(next(runToEnd(create(STEPS))).index, 10);
  let e = create(STEPS);
  for (let i = 0; i < 20; i++) e = next(e);
  assert.equal(e.index, 10);
});

test("pause stops for good; play resumes from the same step", () => {
  let s = tick(tick(create(STEPS)));
  s = toggle(s);
  assert.ok(!isPlaying(s));
  assert.equal(s.index, 2);
  assert.equal(toggleLabel(s), "Play");
  assert.equal(pressed(s), false);
  s = toggle(s);
  assert.ok(isPlaying(s));
  assert.equal(s.index, 2);
});

test("reduced motion starts on the last step and never plays", () => {
  const s = create(STEPS, { reducedMotion: true });
  assert.equal(s.index, 10);
  assert.ok(!isPlaying(s));
  assert.equal(tick(s).index, 10);
  assert.equal(prev(s).index, 9);
  assert.equal(toggleLabel(s), "Replay");
});

test("states are never mutated", () => {
  const s = create(STEPS);
  const frozen = JSON.stringify(s);
  tick(s); next(s); prev(s); engage(s); toggle(s); setReason(s, "hidden", true);
  assert.equal(JSON.stringify(s), frozen);
});
