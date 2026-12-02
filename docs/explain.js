(function () {
// The first and last sections of a unit: the timed walkthrough and the prompt to learn more with an LLM.
// No DOM access: the caller passes its element factory `h(tag, attrs, ...children)`, so node can test it.
// Every value goes in as a text node. Works as an ES module under node; build.py turns it into window.Explain.

function walkthroughTitle(explain) {
  return "Explain it in 10 minutes (about " + explain.minutes + " min)";
}

function walkthroughBlock(h, explain) {
  return h("ol", { class: "walkthrough" }, explain.steps.map((step) =>
    h("li", {}, step.title + " ", h("span", { class: "muted", text: "(" + step.minutes + " min)" }))));
}

// `copyButton(codeEl, text)` is the page's copy helper.
function learnPromptBlock(h, text, copyButton) {
  const codeEl = h("code", { text });
  return h("div", { class: "learn-prompt" },
    h("p", { class: "muted", text: "Paste this into an LLM chat to be taught the pattern step by step." }),
    h("pre", { class: "flow", tabindex: "0" }, codeEl),
    h("p", { class: "example-actions" }, copyButton(codeEl, text)));
}

window.Explain = { walkthroughTitle, walkthroughBlock, learnPromptBlock };
})();
