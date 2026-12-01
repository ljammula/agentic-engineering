import test from "node:test";
import assert from "node:assert/strict";
import {
  mulberry32, shuffle, buildDeck, filterDeck, prepareQuestion, buildSession, grade, score,
} from "./quiz.js";

const opt = (text, correct) => ({ text, correct, why: "because " + text });
const bundle = {
  paths: [
    { id: "a", units: ["u1"] },
    { id: "b", units: ["u2"] },
    { id: "choosing", units: [], scenarios: [{ id: "s1", text: "pick", options: [opt("x", true), opt("y", false)] }] },
  ],
  units: [
    { id: "u1", path: "a", checks: [
      { question: "q1", options: [opt("r", true), opt("w", false), opt("z", false)] },
      { question: "q2", options: [opt("r", true), opt("w", false)] },
    ] },
    { id: "u2", path: "b", checks: [{ question: "q3", options: [opt("r", true), opt("w", false)] }] },
  ],
};

test("prng is deterministic per seed", () => {
  const a = mulberry32(42), b = mulberry32(42);
  assert.deepEqual([a(), a(), a()], [b(), b(), b()]);
  assert.notEqual(mulberry32(1)(), mulberry32(2)());
});

test("shuffle is deterministic, a permutation, and leaves the input alone", () => {
  const input = [1, 2, 3, 4, 5, 6, 7, 8];
  const one = shuffle(input, 7);
  assert.deepEqual(one, shuffle(input, 7));
  assert.deepEqual(one.slice().sort(), input);
  assert.deepEqual(input, [1, 2, 3, 4, 5, 6, 7, 8]);
  assert.notDeepEqual(shuffle(input, 1), shuffle(input, 2));
});

test("deck holds every check and every scenario", () => {
  const deck = buildDeck(bundle);
  assert.equal(deck.length, 4);
  assert.deepEqual(deck.map((q) => q.id), ["u1:0", "u1:1", "u2:0", "scenario:s1"]);
  assert.equal(deck[3].unit, null);
  assert.equal(deck[3].path, "choosing");
});

test("filter by path", () => {
  const deck = buildDeck(bundle);
  assert.equal(filterDeck(deck, "all").length, 4);
  assert.deepEqual(filterDeck(deck, "a").map((q) => q.id), ["u1:0", "u1:1"]);
  assert.deepEqual(filterDeck(deck, "choosing").map((q) => q.id), ["scenario:s1"]);
  assert.equal(filterDeck(deck, "nope").length, 0);
});

test("session keeps every question and shuffles options without losing any", () => {
  const s = buildSession(bundle, "all", 5);
  assert.deepEqual(s.map((q) => q.id).sort(), ["scenario:s1", "u1:0", "u1:1", "u2:0"]);
  assert.deepEqual(s, buildSession(bundle, "all", 5));
  const q = prepareQuestion(buildDeck(bundle)[0], 3);
  assert.equal(q.options.length, 3);
  assert.equal(q.options.filter((o) => o.correct).length, 1);
});

test("grading finds the correct option wherever it sits", () => {
  const q = { options: [opt("a", false), opt("b", true), opt("c", false)] };
  assert.deepEqual(grade(q, 1), { correct: true, correctIndex: 1 });
  assert.deepEqual(grade(q, 0), { correct: false, correctIndex: 1 });
});

test("score counts, rounds and lists missed ids", () => {
  const r = score([{ id: "a", correct: true }, { id: "b", correct: false }, { id: "c", correct: true }]);
  assert.deepEqual(r, { correct: 2, total: 3, percent: 67, missed: ["b"] });
  assert.deepEqual(score([]), { correct: 0, total: 0, percent: 0, missed: [] });
});

const conceptBundle = {
  ...bundle,
  concepts: [{ id: "c1", title: "Brief well", checks: [
    { question: "cq1", options: [opt("r", true), opt("w", false)] },
    { question: "cq2", options: [opt("r", true), opt("w", false)] },
  ] }],
};

test("concept checks join the deck after units and scenarios, with unchanged ids before them", () => {
  const deck = buildDeck(conceptBundle);
  assert.deepEqual(deck.map((q) => q.id), ["u1:0", "u1:1", "u2:0", "scenario:s1", "cfg:c1:0", "cfg:c1:1"]);
  assert.deepEqual(deck.slice(0, 4).map((q) => q.id), buildDeck(bundle).map((q) => q.id));
  const card = deck[4];
  assert.equal(card.kind, "practice");
  assert.equal(card.unit, null);
  assert.equal(card.concept, "c1");
  assert.equal(card.path, "building");
  assert.equal(card.question, "cq1");
});

test("filter by the building path returns only concept checks", () => {
  const deck = buildDeck(conceptBundle);
  assert.deepEqual(filterDeck(deck, "building").map((q) => q.id), ["cfg:c1:0", "cfg:c1:1"]);
  assert.equal(filterDeck(deck, "all").length, 6);
});

test("an empty or absent concepts list leaves the deck as it was", () => {
  assert.equal(buildDeck(bundle).length, 4);
  assert.deepEqual(buildDeck({ ...bundle, concepts: [] }), buildDeck(bundle));
  assert.equal(filterDeck(buildDeck(bundle), "building").length, 0);
});
