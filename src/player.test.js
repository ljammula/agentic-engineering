import { test } from "node:test";
import assert from "node:assert/strict";
import {
  create, next, prev, first, last, goto, current, atStart, atEnd, label, stageLabel, announcement,
  keyAction, apply, stageOf, sourceLine, tokensLine, actorLabel, createLoader, runs,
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

test("stageLabel adds the lit stage to the step label, so a reader who cannot see the diagram still knows it", () => {
  assert.equal(stageLabel(create(steps), 2, "optimize"), "Step 1 of 3 · stage 2: optimize");
  assert.equal(stageLabel(create(steps), null, null), "Step 1 of 3");
  assert.equal(stageLabel(create(steps), 1, ""), "Step 1 of 3 · stage 1");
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

test("actorLabel is sentence case", () => {
  assert.equal(actorLabel("code"), "Code");
  assert.equal(actorLabel("model"), "Model");
});

// A fake injector that records each start and lets the test finish it.
function fakeInject() {
  const starts = [];
  const inject = (id, finished) => starts.push({ id, finished });
  return { starts, inject };
}

test("loader: two callers for one id share one load", () => {
  const registry = {};
  const { starts, inject } = fakeInject();
  const load = createLoader(registry, inject);
  const got = [];
  load("a", (e, t) => got.push([e, t]));
  load("a", (e, t) => got.push([e, t]));
  assert.equal(starts.length, 1);
  registry.a = { steps: [] };
  starts[0].finished(true);
  assert.deepEqual(got, [[null, registry.a], [null, registry.a]]);
});

test("loader: a loaded trace is served without a new load", () => {
  const registry = { a: { steps: [1] } };
  const { starts, inject } = fakeInject();
  let got;
  createLoader(registry, inject)("a", (e, t) => { got = [e, t]; });
  assert.equal(starts.length, 0);
  assert.deepEqual(got, [null, registry.a]);
});

test("loader: a failure reports an error to every waiter and the next call retries", () => {
  const registry = {};
  const { starts, inject } = fakeInject();
  const load = createLoader(registry, inject);
  const errors = [];
  load("a", (e) => errors.push(e));
  load("a", (e) => errors.push(e));
  starts[0].finished(false);
  assert.equal(errors.length, 2);
  assert.ok(errors.every((e) => e instanceof Error));
  load("a", () => {});
  assert.equal(starts.length, 2);
});

test("loader: a script that ran but registered nothing is a failure", () => {
  const registry = {};
  const { starts, inject } = fakeInject();
  let err;
  createLoader(registry, inject)("a", (e) => { err = e; });
  starts[0].finished(true);
  assert.ok(err instanceof Error);
});

test("loader: different ids load separately", () => {
  const { starts, inject } = fakeInject();
  const load = createLoader({}, inject);
  load("a", () => {});
  load("b", () => {});
  assert.deepEqual(starts.map((s) => s.id), ["a", "b"]);
});

test("runs: one run without alternates, carrying the unit's stages", () => {
  const trace = { model: "codex-cli:a", source: "live", outcome: "ok", steps };
  assert.deepEqual(runs(trace, { 0: 1 }), [
    { label: "primary", model: "codex-cli:a", source: "live", outcome: "ok", steps, step_stages: { 0: 1 } },
  ]);
});

test("runs: the primary comes first, each alternate keeps its own stages", () => {
  const alt = { label: "claude-haiku", model: "claude-cli:haiku", source: "live", outcome: "fine", steps: [steps[0]], step_stages: { 0: 2 } };
  const trace = { model: "codex-cli:a", source: "live", outcome: "ok", steps, alternates: [alt] };
  const got = runs(trace, { 0: 1 });
  assert.deepEqual(got.map((r) => r.label), ["primary", "claude-haiku"]);
  assert.deepEqual(got[0].step_stages, { 0: 1 });
  assert.deepEqual(got[1], { label: "claude-haiku", model: "claude-cli:haiku", source: "live", outcome: "fine", steps: [steps[0]], step_stages: { 0: 2 } });
});

test("loader: a registered trace the caller does not want is loaded again", () => {
  const registry = { a: { steps: [1] } };
  const { starts, inject } = fakeInject();
  let got;
  createLoader(registry, inject)("a", (e, t) => { got = [e, t]; }, (t) => Boolean(t.alternates));
  assert.equal(starts.length, 1);
  registry.a = { steps: [1], alternates: [] };
  starts[0].finished(true);
  assert.deepEqual(got, [null, registry.a]);
});
