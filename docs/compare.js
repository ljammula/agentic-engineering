(function () {
// The "With and without" section of a unit: what each arm did, then one table per measured model.
// No DOM access: the caller passes its element factory `h(tag, attrs, ...children)`, so node can test it.
// Every value goes in as a text node. Works as an ES module under node; build.py turns it into window.Compare.

const CLI_NOTE = "Calls through a CLI carry its own system prompt, so input tokens include that overhead.";
const ONE_RUN_NOTE = "One run of each arm; a difference of one or two cases is within run-to-run noise.";
const COLUMNS = ["Arm", "Correct", "Errors", "Calls", "Retries", "Input tokens (full price)", "Cached input tokens", "Output tokens", "Seconds", "Cost (USD)", "USD per 1,000 correct"];

// Two significant figures, no exponent, trailing zeros dropped (0.0057, 0.00016, 1.2, 12); the same text as cost.format_usd.
function formatUsd(value) {
  if (value === 0) return "0";
  const exponent = Number(value.toExponential(1).split("e")[1]);
  const text = Number(value.toExponential(1)).toFixed(Math.max(0, 1 - exponent));
  return text.includes(".") ? text.replace(/0+$/, "").replace(/\.$/, "") : text;
}

// One value when every run agrees, else "lowest-highest". `decimals` is a digit count (seconds) or a formatter function; values are formatted before comparing.
function range(values, decimals) {
  const show = (v) => (typeof decimals === "function" ? decimals(v) : decimals === undefined ? String(v) : Number(v).toFixed(decimals));
  const low = show(Math.min(...values));
  const high = show(Math.max(...values));
  return low === high ? low : low + "-" + high;
}

function noiseNote(runCount) {
  return runCount <= 1 ? ONE_RUN_NOTE : runCount + " runs of each arm; a range shows the lowest and highest run.";
}

// Cost cells show "-" when no run has a price (or, for cost per correct, a correct answer).
function usdRange(values) {
  const known = values.filter((v) => v !== null && v !== undefined);
  return known.length === 0 ? "-" : range(known, formatUsd);
}

function armRow(name, runs, arm, cases) {
  const over = (key, decimals) => range(runs.map((run) => run.arms[arm][key]), decimals);
  const costs = runs.map((run) => run.arms[arm].cost_usd);
  const perCorrect = runs.map((run) => {
    const { cost_usd: cost, correct } = run.arms[arm];
    return cost === null || cost === undefined || !correct ? null : 1000 * cost / correct;  // USD per 1,000 correct
  });
  return [
    name, over("correct") + "/" + cases, over("errors"), over("calls"), over("retries"),
    over("input_tokens"), over("cached_input_tokens"), over("output_tokens"), over("seconds", 1),
    usdRange(costs), usdRange(perCorrect),
  ];
}

function priceNote(price) {
  return "Cost at API list prices for " + price.model + ", checked " + price.checked + ": per million tokens $" + price.input +
    " input, $" + price.cached_input + " cached input, $" + price.output + " output (" + price.source + "). " +
    "These runs went through a CLI on a subscription, which bills no per-token price; cache writes are priced as plain input.";
}

function resultHeading(result) {
  return result.label + ": " + result.model + ", " + result.date;
}

// One row per measure and one column per arm, so the arms sit side by side and the table fits a phone.
function resultTable(h, result) {
  const without = armRow("Without", result.runs, "without", result.cases);
  const withPattern = armRow("With", result.runs, "with", result.cases);
  const head = h("thead", {}, h("tr", {}, ["Measure", without[0], withPattern[0]].map((c) => h("th", { scope: "col", text: c }))));
  const body = h("tbody", {}, COLUMNS.slice(1).map((measure, i) =>
    h("tr", {}, h("th", { scope: "row", text: measure }), h("td", { text: without[i + 1] }), h("td", { text: withPattern[i + 1] }))));
  return h("table", { class: "result compare-table" }, head, body);
}

function resultBlock(h, result) {
  const parts = [h("h5", { text: resultHeading(result) }), resultTable(h, result), h("p", { class: "muted compare-note", text: noiseNote(result.runs.length) })];
  if (result.adapter.endsWith("-cli")) parts.push(h("p", { class: "muted compare-note", text: CLI_NOTE }));
  if (result.price) parts.push(h("p", { class: "muted compare-note", text: priceNote(result.price) }));
  return h("div", { class: "compare-result" }, parts);
}

function comparisonBlock(h, comparison) {
  return h("div", { class: "compare" },
    h("p", {}, h("b", { text: "Without: " }), comparison.without),
    h("p", {}, h("b", { text: "With: " }), comparison.with),
    comparison.results.map((r) => resultBlock(h, r)));
}

window.Compare = { CLI_NOTE, ONE_RUN_NOTE, COLUMNS, formatUsd, range, noiseNote, armRow, priceNote, resultHeading, comparisonBlock };
})();
