// Phone layout check: opens docs/index.html from file:// in headless Chrome at 390x844 with mobile emulation and fails
// (exit 1) on a script or console error, a page wider than the screen, a pinned top bar, a hidden section link, a ledger
// name over its bars, a Measured table missing or wider than the screen, a lesson that does not open, or a lesson with no
// table (every pattern with a comparison or a measured result), a table wider than the sheet, or a flow or prompt block
// running off the edge (every lesson), or a step player line that does not name the lit stage as the diagram does
// (every lesson with a recorded run). Needs Chrome (CHROME overrides the path); not part of `make verify`.
import { spawn } from "node:child_process";
import { mkdtempSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const CHROME = process.env.CHROME || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const PAGE = pathToFileURL(resolve(process.argv[2] || "docs/index.html")).href;
const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms));
const TIMEOUT_MS = 120000;

async function pageSocket(port) {
  for (let i = 0; i < 150; i++) {
    try {
      const target = (await (await fetch(`http://127.0.0.1:${port}/json`)).json()).find((t) => t.type === "page");
      if (target) return target.webSocketDebuggerUrl;
    } catch {
      // Chrome is still starting
    }
    await sleep(100);
  }
  throw new Error("Chrome did not open a page");
}

function connect(url, errors) {
  const ws = new WebSocket(url);
  const pending = new Map();
  let id = 0;
  ws.addEventListener("message", (event) => {
    const m = JSON.parse(event.data);
    if (pending.has(m.id)) { pending.get(m.id)(m); pending.delete(m.id); }
    if (m.method === "Runtime.exceptionThrown") errors.push("script error: " + m.params.exceptionDetails.text);
    if (m.method === "Runtime.consoleAPICalled" && m.params.type === "error") errors.push("console error: " + JSON.stringify(m.params.args));
  });
  const send = (method, params = {}) => new Promise((ok) => { const n = ++id; pending.set(n, ok); ws.send(JSON.stringify({ id: n, method, params })); });
  ws.addEventListener("close", () => errors.push("Chrome closed the connection"));
  const evaluate = async (expression) => (await send("Runtime.evaluate", { expression, returnByValue: true, awaitPromise: true })).result.result.value;
  return new Promise((ok) => ws.addEventListener("open", () => ok({ ws, send, evaluate })));
}

// Runs in the page: what the home page breaks at phone width.
const HOME = `(() => {
  const problems = [];
  const width = document.documentElement.clientWidth;
  if (document.documentElement.scrollWidth > width) problems.push("page is " + document.documentElement.scrollWidth + " px wide on a " + width + " px screen");
  const bar = document.querySelector(".topbar");
  if (getComputedStyle(bar).position !== "static") problems.push("top bar is " + getComputedStyle(bar).position + ", it pins on a phone");
  const right = bar.getBoundingClientRect().right;
  bar.querySelectorAll("nav a").forEach((a) => { if (a.getBoundingClientRect().right > right + 1) problems.push("section link hidden: " + a.textContent); });
  document.querySelectorAll(".ledger a").forEach((row) => {
    // A long word spills out of its grid cell without growing the cell, so check the overflow as well as the boxes.
    const el = row.querySelector(".l-name");
    const name = el.getBoundingClientRect(), bars = row.querySelector(".l-bars").getBoundingClientRect();
    const overlap = name.right > bars.left + 1 && name.bottom > bars.top + 1 && bars.bottom > name.top + 1;
    if (overlap || el.scrollWidth > el.clientWidth + 1) problems.push("ledger name overlaps its bars: " + el.textContent);
  });
  const measured = document.querySelector(".measured-table");
  if (!measured) problems.push("no Measured table on the page");
  else if (measured.scrollWidth > measured.parentElement.clientWidth) problems.push("Measured table is " + measured.scrollWidth + " px wide");
  return problems;
})()`;

// Runs in the page: every pattern id, and whether its lesson shows a table.
const LESSONS = `JSON.parse(document.getElementById("data").textContent).units
  .map((u) => ({ id: u.id, table: !!(u.comparison || (u.evidence && u.evidence.result)), trace: !!u.has_trace, staged: Object.keys(u.step_stages || {}).length > 0 }))`;

// Runs in the page: steps the open lesson's player to the end; each step line must name the lit stage as the diagram's
// <title> does ("2 validate each argument (model)" -> "stage 2: validate each argument").
const PLAYER = `(async (staged) => {
  const unit = document.querySelector("#reader .unit:not([hidden])");
  const start = [...unit.querySelectorAll("button")].find((b) => b.textContent.startsWith("Step through the run"));
  if (!start) return [location.hash + ": no Step through button"];
  start.click();
  for (let i = 0; i < 50 && !unit.querySelector(".pl-count"); i++) await new Promise((ok) => setTimeout(ok, 100));
  const count = unit.querySelector(".pl-count");
  if (!count) return [location.hash + ": the step player did not open"];
  const next = [...unit.querySelectorAll(".pl-controls button")].find((b) => b.textContent === "Next");
  const problems = [];
  let litSteps = 0, done = false;
  for (let i = 0; i < 200; i++) {
    const lit = unit.querySelector(".dg-node[aria-current=step] title");
    if (lit) {
      litSteps++;
      const want = "stage " + lit.textContent.replace(/^(\\d+) (.*) \\([^)]*\\)$/, "$1: $2");
      if (!count.textContent.endsWith(want)) problems.push(location.hash + ": step line '" + count.textContent + "' does not end with '" + want + "'");
    }
    if (next.getAttribute("aria-disabled") === "true") { done = true; break; }
    next.click();
  }
  if (!done) problems.push(location.hash + ": the run did not end within 200 steps");
  if (staged && litSteps === 0) problems.push(location.hash + ": the diagram maps steps to stages, yet no step lit one");
  return problems;
})(STAGED)`;

// Runs in the page (with TABLE_EXPECTED set): the open lesson's missing or too-wide tables and cut-off blocks.
const LESSON = `((tableExpected) => {
  const reader = document.getElementById("reader");
  const tables = [...reader.querySelectorAll(".unit:not([hidden]) table")];
  if (tableExpected && tables.length === 0) return [location.hash + ": no table in the open lesson"];
  const wide = tables.filter((t) => t.scrollWidth > reader.clientWidth)
    .map((t) => location.hash + ": table " + t.className + " is " + t.scrollWidth + " px in a " + reader.clientWidth + " px sheet");
  const cut = [...reader.querySelectorAll(".unit:not([hidden]) pre.flow")].filter((p) => p.scrollWidth > p.clientWidth + 1)
    .map((p) => location.hash + ": a flow or prompt block runs off the edge (" + p.scrollWidth + " px in " + p.clientWidth + ")");
  return wide.concat(cut);
})(TABLE_EXPECTED)`;

// Polls `expression` in the page until it is true; false after 10 s.
async function until(evaluate, expression) {
  for (let i = 0; i < 100; i++) {
    if (await evaluate(expression)) return true;
    await sleep(100);
  }
  return false;
}

async function check(evaluate, send) {
  await send("Emulation.setDeviceMetricsOverride", { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
  await send("Page.navigate", { url: PAGE });
  if (!(await until(evaluate, `document.readyState === "complete" && !!document.querySelector(".card")`))) {
    return { problems: ["the page did not load and render its pattern cards in 10 s"], lessons: 0 };
  }
  const problems = await evaluate(HOME);
  const lessons = await evaluate(LESSONS);
  for (const { id, table, trace, staged } of lessons) {
    await evaluate(`location.hash = "#u-${id}"`);
    if (!(await until(evaluate, `document.getElementById("reader").classList.contains("open") && !document.getElementById("u-${id}").hidden`))) {
      problems.push("#u-" + id + ": the lesson sheet did not open");
      continue;
    }
    problems.push(...(await evaluate(LESSON.replace("TABLE_EXPECTED", String(table)))));
    if (trace) problems.push(...(await evaluate(PLAYER.replace("STAGED", String(staged)))));
  }
  return { problems, lessons: lessons.length, tables: lessons.filter((l) => l.table).length };
}

const port = 9300 + Math.floor(Math.random() * 600);
const profile = mkdtempSync(join(tmpdir(), "phone-check-"));
const chrome = spawn(CHROME, ["--headless=new", `--remote-debugging-port=${port}`, `--user-data-dir=${profile}`, "--no-first-run", "about:blank"], { stdio: "ignore" });
let code = 1;
const watchdog = setTimeout(() => {
  console.log(`FAIL no result in ${TIMEOUT_MS / 1000} s`);
  chrome.kill("SIGKILL");
  process.exit(1);
}, TIMEOUT_MS);
try {
  const errors = [];
  const { ws, send, evaluate } = await connect(await pageSocket(port), errors);
  await send("Runtime.enable");
  await send("Page.enable");
  const { problems, lessons, tables } = await check(evaluate, send);
  const all = [...errors, ...problems];
  all.forEach((p) => console.log("FAIL " + p));
  if (all.length === 0) console.log(`PASS phone layout at 390x844: home and ${lessons} lessons (${tables} with tables)`);
  code = all.length === 0 ? 0 : 1;
  ws.close();
} catch (err) {
  console.log("FAIL " + err.message);
} finally {
  clearTimeout(watchdog);
  chrome.kill();
  await sleep(300);
  try {
    rmSync(profile, { recursive: true, force: true });
  } catch {
    // a Chrome helper still holds the profile; the OS temp cleanup removes it
  }
}
process.exit(code);
