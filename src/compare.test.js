import { test } from "node:test";
import assert from "node:assert/strict";
import { CLI_NOTE, ONE_RUN_NOTE, armRow, comparisonBlock, formatUsd, noiseNote, priceNote, range, resultHeading } from "./compare.js";

// A minimal element factory: nodes are plain objects; strings stay strings (text nodes).
function h(tag, attrs, ...children) {
  return { tag, attrs: attrs || {}, children: children.flat().filter((c) => c != null) };
}
const texts = (node) =>
  typeof node === "string" ? [node] : [node.attrs.text, ...node.children.flatMap(texts)].filter((t) => t !== undefined);
const find = (node, tag) =>
  typeof node === "string" ? [] : [...(node.tag === tag ? [node] : []), ...node.children.flatMap((c) => find(c, tag))];

const arm = (correct, calls, input, output, seconds) => ({ correct, errors: 1, calls, retries: 2, input_tokens: input, cached_input_tokens: input * 2, output_tokens: output, seconds });
const result = (adapter) => ({
  label: "claude-haiku", adapter, model: "claude-cli:haiku", date: "2026-12-01", cases: 20,
  runs: [{ arms: { without: arm(17, 20, 18249, 2766, 42.3), with: arm(19, 64, 41724, 8437, 167.94) } }],
});
const comparison = (adapter) => ({ without: "One generation.", with: "Reflection loop.", results: [result(adapter)] });

test("armRow formats one arm as table cells", () => {
  assert.deepEqual(armRow("With", result("openai").runs, "with", 20), ["With", "19/20", "1", "64", "2", "41724", "83448", "8437", "167.9", "-", "-"]);
});

test("heading names the label, model and date", () => {
  assert.equal(resultHeading(result("openai")), "claude-haiku: claude-cli:haiku, 2026-12-01");
});

test("block shows both arm descriptions then a table with both rows", () => {
  const block = comparisonBlock(h, comparison("openai"));
  assert.deepEqual(texts(block).slice(0, 4), ["Without: ", "One generation.", "With: ", "Reflection loop."]);
  const table = find(block, "table")[0];
  assert.deepEqual(find(find(table, "thead")[0], "th").map(texts).flat(), ["Measure", "Without", "With"]);
  const rows = find(find(table, "tbody")[0], "tr").map((tr) => texts(tr));
  assert.deepEqual(rows, [
    ["Correct", "17/20", "19/20"],
    ["Errors", "1", "1"],
    ["Calls", "20", "64"],
    ["Retries", "2", "2"],
    ["Input tokens (full price)", "18249", "41724"],
    ["Cached input tokens", "36498", "83448"],
    ["Output tokens", "2766", "8437"],
    ["Seconds", "42.3", "167.9"],
    ["Cost (USD)", "-", "-"],
    ["Cost per correct (USD)", "-", "-"],
  ]);
  assert.ok(find(find(table, "tbody")[0], "th").every((th) => th.attrs.scope === "row"));
});

test("the CLI note shows for a -cli adapter and not otherwise", () => {
  assert.ok(texts(comparisonBlock(h, comparison("claude-cli"))).includes(CLI_NOTE));
  assert.ok(texts(comparisonBlock(h, comparison("codex-cli"))).includes(CLI_NOTE));
  assert.ok(!texts(comparisonBlock(h, comparison("openai"))).includes(CLI_NOTE));
});

test("one table per result", () => {
  const two = comparison("openai");
  two.results.push({ ...result("openai"), label: "other" });
  assert.equal(find(comparisonBlock(h, two), "table").length, 2);
});

test("values are text, never markup", () => {
  const c = comparison("openai");
  c.without = "<img src=x onerror=alert(1)>";
  const block = comparisonBlock(h, c);
  assert.ok(texts(block).includes("<img src=x onerror=alert(1)>"));
  assert.equal(find(block, "img").length, 0);
});

test("range is one value when equal, else lowest-highest", () => {
  assert.equal(range([20, 20, 20]), "20");
  assert.equal(range([17, 15, 16]), "15-17");
  assert.equal(range([4.04, 4.01], 1), "4.0");
  assert.equal(range([42.3, 41, 167.94], 1), "41.0-167.9");
});

test("armRow shows a range over the runs in every numeric cell", () => {
  const runs = [
    { arms: { with: arm(15, 60, 100, 10, 40) } },
    { arms: { with: arm(17, 60, 120, 10, 41.26) } },
    { arms: { with: arm(16, 64, 110, 10, 40.04) } },
  ];
  assert.deepEqual(armRow("With", runs, "with", 20), ["With", "15-17/20", "1", "60-64", "2", "100-120", "200-240", "10", "40.0-41.3", "-", "-"]);
});

test("the note counts the runs", () => {
  assert.equal(ONE_RUN_NOTE, "One run of each arm; a difference of one or two cases is within run-to-run noise.");
  assert.equal(noiseNote(1), ONE_RUN_NOTE);
  assert.equal(noiseNote(3), "3 runs of each arm; a range shows the lowest and highest run.");
  const three = comparison("openai");
  three.results[0].runs = [three.results[0].runs[0], three.results[0].runs[0], three.results[0].runs[0]];
  assert.ok(texts(comparisonBlock(h, three)).includes(noiseNote(3)));
  assert.ok(texts(comparisonBlock(h, comparison("openai"))).includes(ONE_RUN_NOTE));
});

const price = { model: "claude-haiku-5-5", input: 0.1, cached_input: 0.01, output: 0.5, source: "https://example.com/p", checked: "2026-12-03" };

test("formatUsd keeps two significant figures without an exponent", () => {
  const cases = [[0.0057, "0.0057"], [0.00016, "0.00016"], [1.2, "1.2"], [12, "12"], [0, "0"], [0.0057432, "0.0057"],
    [1234, "1200"], [9.96, "10"], [0.125, "0.13"], [1.0, "1"], [0.1, "0.1"], [0.000000123, "0.00000012"]];
  for (const [value, text] of cases) assert.equal(formatUsd(value), text, String(value));
});

test("armRow shows cost and cost per correct ranges over the runs", () => {
  // run 1: 0.17 USD, 4 correct -> 0.0425; run 2: 0.30 USD, 5 correct -> 0.06; run 3: 0 correct -> skipped
  const withCost = (cost, correct) => ({ ...arm(correct, 1, 1, 1, 1), cost_usd: cost });
  const runs = [{ arms: { with: withCost(0.17, 4) } }, { arms: { with: withCost(0.3, 5) } }, { arms: { with: withCost(0.5, 0) } }];
  assert.deepEqual(armRow("With", runs, "with", 20).slice(9), ["0.17-0.5", "0.043-0.06"]);
  assert.deepEqual(armRow("With", [runs[0]], "with", 20).slice(9), ["0.17", "0.043"]);
});

test("a priced result shows cost cells and the price note; an unpriced one shows neither", () => {
  const priced = comparison("claude-cli");
  priced.results[0].price = price;
  priced.results[0].runs[0].arms.without.cost_usd = 0.0057;
  priced.results[0].runs[0].arms.with.cost_usd = 0.012;
  const block = comparisonBlock(h, priced);
  const rows = find(find(find(block, "table")[0], "tbody")[0], "tr").map((tr) => texts(tr));
  assert.deepEqual(rows.slice(8), [["Cost (USD)", "0.0057", "0.012"], ["Cost per correct (USD)", "0.00034", "0.00063"]]);
  assert.ok(texts(block).includes(priceNote(price)));
  assert.ok(!texts(comparisonBlock(h, comparison("claude-cli"))).includes(priceNote(price)));
});

test("priceNote states the model, date, prices and source", () => {
  assert.equal(priceNote(price),
    "Cost at API list prices for claude-haiku-5-5, checked 2026-12-03: per million tokens $0.1 input, $0.01 cached input, $0.5 output (https://example.com/p). " +
    "These runs went through a CLI on a subscription, which bills no per-token price; cache writes are priced as plain input.");
});
