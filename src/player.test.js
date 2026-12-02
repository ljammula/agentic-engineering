import { test } from "node:test";
import assert from "node:assert/strict";
import {
  create, next, prev, first, last, goto, current, atStart, atEnd, label, announcement,
  keyAction, apply, stageOf, sourceLine, tokensLine,
} from "./player.js";

const steps = [
  { n: 1, actor: "model", name: "run" },
  { n: 2, actor: "model", name: "evaluate" },
  { n: 3, actor: "code", name: "extract_json" },
];

test("a new player starts on the first step", () => {
  const s = create(steps);
  assert.equal(s.index, 0);
  assert.ok(atStart(s));
  assert.equal(current(s).name, "run");
});

test("next and prev stop at both ends", () => {
  let s = create(steps);
  assert.equal(prev(s).index, 0);
  s = next(next(s));
  assert.equal(s.index, 2);
  assert.ok(atEnd(s));
  assert.equal(next(s).index, 2);
  assert.equal(prev(s).index, 1);
});

test("a move does not change the state it was given", () => {
  const s = create(steps);
  next(s);
  assert.equal(s.index, 0);
});

test("first, last and goto", () => {
  const s = last(create(steps));
  assert.equal(s.index, 2);
  assert.equal(first(s).index, 0);
  assert.equal(goto(s, 1).index, 1);
  assert.equal(goto(s, 99).index, 2);
  assert.equal(goto(s, -4).index, 0);
  assert.equal(goto(s, "x").index, 2);
});

test("label counts from one", () => {
  assert.equal(label(create(steps)), "Step 1 of 3");
  assert.equal(label(last(create(steps))), "Step 3 of 3");
});

test("announcement names the step's actor and name", () => {
  assert.equal(announcement(next(create(steps))), "Step 2 of 3: model, evaluate");
});

test("keys map to moves and other keys to none", () => {
  assert.equal(keyAction("ArrowRight"), "next");
  assert.equal(keyAction("ArrowLeft"), "prev");
  assert.equal(keyAction("Home"), "first");
  assert.equal(keyAction("End"), "last");
  assert.equal(keyAction("a"), null);
  assert.equal(keyAction("constructor"), null);
});

test("apply runs a named move and ignores an unknown one", () => {
  const s = create(steps);
  assert.equal(apply(s, "last").index, 2);
  assert.equal(apply(s, "toString"), s);
  assert.equal(apply(s, null), s);
});

test("stageOf reads the build's step map; unmapped is null", () => {
  const map = { "0": 2, "2": 1 };
  assert.equal(stageOf(map, create(steps)), 2);
  assert.equal(stageOf(map, next(create(steps))), null);
  assert.equal(stageOf(map, last(create(steps))), 1);
  assert.equal(stageOf(undefined, create(steps)), null);
});

test("sourceLine words live and scripted runs", () => {
  assert.equal(sourceLine({ source: "live", model: "claude-cli:haiku" }), "Recorded live on claude-cli:haiku");
  assert.match(sourceLine({ source: "scripted", model: "scripted" }), /^Scripted model/);
});

test("tokensLine gives output first and is null without tokens", () => {
  assert.equal(tokensLine(undefined), null);
  assert.match(tokensLine({ input: 940, output: 95 }), /^95 output tokens; 940 input tokens/);
});
