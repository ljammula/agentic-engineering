import { test } from "node:test";
import assert from "node:assert/strict";
import { CLI_NOTE, ONE_RUN_NOTE, armRow, comparisonBlock, noiseNote, range, resultHeading } from "./compare.js";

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
  assert.deepEqual(armRow("With", result("openai").runs, "with", 20), ["With", "19/20", "1", "64", "2", "41724", "83448", "8437", "167.9"]);
});

test("heading names the label, model and date", () => {
  assert.equal(resultHeading(result("openai")), "claude-haiku: claude-cli:haiku, 2026-12-01");
});

test("block shows both arm descriptions then a table with both rows", () => {
  const block = comparisonBlock(h, comparison("openai"));
  assert.deepEqual(texts(block).slice(0, 4), ["Without: ", "One generation.", "With: ", "Reflection loop."]);
  const table = find(block, "table")[0];
  assert.deepEqual(find(table, "th").map(texts).flat().slice(0, 9), ["Arm", "Correct", "Errors", "Calls", "Retries", "Input tokens (full price)", "Cached input tokens", "Output tokens", "Seconds"]);
  const rows = find(find(table, "tbody")[0], "tr").map((tr) => texts(tr));
  assert.deepEqual(rows, [
    ["Without", "17/20", "1", "20", "2", "18249", "36498", "2766", "42.3"],
    ["With", "19/20", "1", "64", "2", "41724", "83448", "8437", "167.9"],
  ]);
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
  assert.deepEqual(armRow("With", runs, "with", 20), ["With", "15-17/20", "1", "60-64", "2", "100-120", "200-240", "10", "40.0-41.3"]);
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
