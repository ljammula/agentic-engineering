import { test } from "node:test";
import assert from "node:assert/strict";
import { highlight } from "./diagram.js";

// A minimal element: attributes in a map, a fixed list of stage children.
function el(attrs) {
  const a = { ...attrs };
  return {
    getAttribute: (k) => (k in a ? a[k] : null),
    setAttribute: (k, v) => { a[k] = String(v); },
    removeAttribute: (k) => { delete a[k]; },
  };
}
const svg = (...stages) => {
  const nodes = stages.map((n) => el({ "data-stage": String(n) }));
  return { nodes, querySelectorAll: (sel) => (sel === "[data-stage]" ? nodes : []) };
};
const current = (s) => s.nodes.map((n) => n.getAttribute("aria-current"));

test("highlight marks only the named stage", () => {
  const s = svg(1, 2, 3);
  highlight(s, 2);
  assert.deepEqual(current(s), [null, "step", null]);
});

test("highlight moves the mark and clears the old one", () => {
  const s = svg(1, 2, 3);
  highlight(s, 1);
  highlight(s, 3);
  assert.deepEqual(current(s), [null, null, "step"]);
});

test("highlight with no stage clears every mark", () => {
  const s = svg(1, 2);
  highlight(s, 1);
  highlight(s, null);
  assert.deepEqual(current(s), [null, null]);
});

test("highlight of an unknown stage marks nothing", () => {
  const s = svg(1, 2);
  highlight(s, 9);
  assert.deepEqual(current(s), [null, null]);
});
