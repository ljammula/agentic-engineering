import { test } from "node:test";
import assert from "node:assert/strict";
import { learnPromptBlock, walkthroughBlock, walkthroughTitle } from "./explain.js";

function h(tag, attrs, ...children) {
  return { tag, attrs: attrs || {}, children: children.flat().filter((c) => c != null) };
}
const texts = (node) =>
  typeof node === "string" ? [node] : [node.attrs.text, ...node.children.flatMap(texts)].filter((t) => t !== undefined);

const explain = { minutes: 7.5, steps: [{ title: "Follow the flow", minutes: 0.5 }, { title: "Check yourself", minutes: 1.5 }] };

test("title shows the total minutes", () => {
  assert.equal(walkthroughTitle(explain), "Explain it in 10 minutes (about 7.5 min)");
});

test("walkthrough lists each step in order with its minutes", () => {
  const list = walkthroughBlock(h, explain);
  assert.equal(list.tag, "ol");
  assert.deepEqual(list.children.map((li) => texts(li).join("")), ["Follow the flow (0.5 min)", "Check yourself (1.5 min)"]);
});

test("prompt goes in as text with the page's copy button", () => {
  const prompt = "Teach me <b>this</b>";
  let copied;
  const block = learnPromptBlock(h, prompt, (el, text) => { copied = [el.attrs.text, text]; return h("button", {}, "Copy"); });
  assert.deepEqual(copied, [prompt, prompt]);
  assert.ok(texts(block).includes(prompt));
});
