(function () {
// The "With and without" section of a unit: what each arm did, then one table per measured model.
// No DOM access: the caller passes its element factory `h(tag, attrs, ...children)`, so node can test it.
// Every value goes in as a text node. Works as an ES module under node; build.py turns it into window.Compare.

const CLI_NOTE = "Calls through a CLI carry its own system prompt, so input tokens include that overhead.";
const ONE_RUN_NOTE = "One run of each arm; a difference of one or two cases is within run-to-run noise.";
const COLUMNS = ["Arm", "Correct", "Errors", "Calls", "Retries", "Input tokens (full price)", "Cached input tokens", "Output tokens", "Seconds"];

// One value when every run agrees, else "lowest-highest". Seconds are formatted to one decimal before comparing.
function range(values, decimals) {
  const show = (v) => (decimals === undefined ? String(v) : Number(v).toFixed(decimals));
  const low = show(Math.min(...values));
  const high = show(Math.max(...values));
  return low === high ? low : low + "-" + high;
}

function noiseNote(runCount) {
  return runCount <= 1 ? ONE_RUN_NOTE : runCount + " runs of each arm; a range shows the lowest and highest run.";
}

function armRow(name, runs, arm, cases) {
  const over = (key, decimals) => range(runs.map((run) => run.arms[arm][key]), decimals);
  return [
    name, over("correct") + "/" + cases, over("errors"), over("calls"), over("retries"),
    over("input_tokens"), over("cached_input_tokens"), over("output_tokens"), over("seconds", 1),
  ];
}

function resultHeading(result) {
  return result.label + ": " + result.model + ", " + result.date;
}

function resultTable(h, result) {
  const head = h("thead", {}, h("tr", {}, COLUMNS.map((c) => h("th", { scope: "col", text: c }))));
  const rows = [armRow("Without", result.runs, "without", result.cases), armRow("With", result.runs, "with", result.cases)];
  const body = h("tbody", {}, rows.map((row) =>
    h("tr", {}, row.map((cell, i) => (i === 0 ? h("th", { scope: "row", text: cell }) : h("td", { text: cell }))))));
  return h("table", { class: "result compare-table" }, head, body);
}

function resultBlock(h, result) {
  const parts = [h("h5", { text: resultHeading(result) }), resultTable(h, result), h("p", { class: "muted compare-note", text: noiseNote(result.runs.length) })];
  if (result.adapter.endsWith("-cli")) parts.push(h("p", { class: "muted compare-note", text: CLI_NOTE }));
  return h("div", { class: "compare-result" }, parts);
}

function comparisonBlock(h, comparison) {
  return h("div", { class: "compare" },
    h("p", {}, h("b", { text: "Without: " }), comparison.without),
    h("p", {}, h("b", { text: "With: " }), comparison.with),
    comparison.results.map((r) => resultBlock(h, r)));
}

window.Compare = { CLI_NOTE, ONE_RUN_NOTE, COLUMNS, range, noiseNote, armRow, resultHeading, comparisonBlock };
})();
