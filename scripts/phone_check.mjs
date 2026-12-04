// Phone layout check: opens docs/index.html from file:// in headless Chrome at 390x844 with mobile emulation and fails
// (exit 1) on a script or console error, a control border under 3:1 (light and dark), a page wider than the screen, a
// pinned top bar, a hidden section link, a ledger name over its bars, a Measured table missing or wider than the
// screen, a lesson that does not open, or a lesson with no table (every pattern with a comparison or a measured
// result), a table wider than the sheet, or a flow or prompt block running off the edge (every lesson), or a step
// player line that does not name the lit stage as the diagram does (every lesson with a recorded run). It then opens
// every docs/p/<id>.html that is a lesson page (data-page="pattern") and fails on a script or console error, a
// visible reading copy or a hidden lesson, a lesson without "Check yourself" or the step player's button, a step line
// that does not name the lit stage, an element past the right edge outside a scroll container, or, with scripts
// disabled, a reading copy that is hidden or lacks the problem text. Needs Chrome (CHROME overrides the path); not
// part of `make verify`.
import { spawn } from "node:child_process";
import { mkdtempSync, readdirSync, readFileSync, rmSync } from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { pathToFileURL } from "node:url";

const CHROME = process.env.CHROME || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const PAGE = pathToFileURL(resolve(process.argv[2] || "docs/index.html")).href;
const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms));
const TIMEOUT_MS = 120000;
const DOCS = dirname(resolve(process.argv[2] || "docs/index.html"));
// The built p/<id>.html pages that are the full lesson.
const lessonPages = () => readdirSync(join(DOCS, "p")).filter((f) => f.endsWith(".html"))
  .filter((f) => readFileSync(join(DOCS, "p", f), "utf8").includes('data-page="pattern"')).map((f) => f.slice(0, -5)).sort();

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

// Runs in the page: a control whose border is under 3:1 against what it sits on (WCAG 1.4.11): the search box and
// a quiz option, against their own fill and the page.
const CONTRAST = `(() => {
  const rgb = (c) => (c.match(/[\\d.]+/g) || []).slice(0, 3).map(Number);
  const lum = (c) => { const v = rgb(c).map((x) => { x /= 255; return x <= 0.03928 ? x / 12.92 : ((x + 0.055) / 1.055) ** 2.4; }); return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]; };
  const ratio = (a, b) => { const [hi, lo] = [lum(a), lum(b)].sort((x, y) => y - x); return (hi + 0.05) / (lo + 0.05); };
  const page = getComputedStyle(document.body).backgroundColor;
  const scheme = matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light";
  const problems = [];
  const opt = document.createElement("button"); opt.className = "opt"; document.body.appendChild(opt);
  for (const [name, el] of [["search box", document.getElementById("pattern-search")], ["quiz option", opt]]) {
    const cs = getComputedStyle(el);
    for (const [what, bg] of [["its fill", cs.backgroundColor], ["the page", page]]) {
      const r = ratio(cs.borderTopColor, bg);
      if (r < 3) problems.push(scheme + ": " + name + " border is " + r.toFixed(2) + ":1 against " + what);
    }
  }
  opt.remove();
  return problems;
})()`;

// Runs in the page: every pattern id, and whether its lesson shows a table.
const LESSONS = `JSON.parse(document.getElementById("data").textContent).units
  .map((u) => ({ id: u.id, table: !!(u.comparison || (u.evidence && u.evidence.result)), trace: !!u.has_trace, staged: Object.keys(u.step_stages || {}).length > 0 }))`;

// Runs in the page: steps the open lesson's player to the end; each step line must name the lit stage as the diagram's
// <title> does ("2 validate each argument (model)" -> "stage 2: validate each argument").
const PLAYER = `(async (staged) => {
  const unit = document.querySelector("#reader .unit:not([hidden]), .lesson-page:not([hidden])");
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
  // Folded reference sections are opened so what they hold is measured too.
  reader.querySelectorAll(".unit:not([hidden]) details.fold").forEach((d) => { d.open = true; });
  const tables = [...reader.querySelectorAll(".unit:not([hidden]) table")];
  if (tableExpected && tables.length === 0) return [location.hash + ": no table in the open lesson"];
  const wide = tables.filter((t) => t.scrollWidth > reader.clientWidth)
    .map((t) => location.hash + ": table " + t.className + " is " + t.scrollWidth + " px in a " + reader.clientWidth + " px sheet");
  // The two measurements sit together: agent-approval-gate's (named by its example), then this site's own cases.
  const heads = [...reader.querySelectorAll(".unit:not([hidden]) h4")].map((x) => x.textContent);
  const gate = heads.findIndex((t) => t.startsWith("Measured in agent-approval-gate"));
  const own = heads.indexOf("With and without on this site's cases");
  const order = [];
  if (gate >= 0 && !/'s \\w+ example$/.test(heads[gate])) order.push(location.hash + ": '" + heads[gate] + "' does not name its example");
  if (gate >= 0 && own >= 0 && own !== gate + 1) order.push(location.hash + ": this site's with/without does not follow agent-approval-gate's result");
  // Lesson order: problem, flow, check yourself, the measurements, then when to use it; reference sections folded below.
  const at = (t) => heads.indexOf(t);
  const want = ["The problem", "How it flows", "Check yourself", heads[gate], "Not for", "What it costs"].filter((t) => t && at(t) >= 0);
  if (want.some((t, i) => i > 0 && at(t) < at(want[i - 1]))) order.push(location.hash + ": sections out of lesson order: " + want.join(" < "));
  const folds = [...reader.querySelectorAll(".unit:not([hidden]) details.fold")];
  const lastHead = [...reader.querySelectorAll(".unit:not([hidden]) h4")].pop();
  if (folds.some((d) => lastHead && (lastHead.compareDocumentPosition(d) & Node.DOCUMENT_POSITION_PRECEDING))) order.push(location.hash + ": a folded reference section comes before a lesson section");
  const cut = [...reader.querySelectorAll(".unit:not([hidden]) pre.flow")].filter((p) => p.scrollWidth > p.clientWidth + 1)
    .map((p) => location.hash + ": a flow or prompt block runs off the edge (" + p.scrollWidth + " px in " + p.clientWidth + ")");
  return wide.concat(cut, order);
})(TABLE_EXPECTED)`;

// Runs in the page: what a lesson page (p/<id>.html) breaks at phone width, before the player runs.
const PATTERN_PAGE = `(() => {
  const problems = [];
  const copy = document.getElementById("reading-copy");
  const lesson = document.querySelector(".lesson-page");
  if (!copy || !lesson) return [location.pathname + ": no reading copy or lesson article"];
  if (!copy.hidden) problems.push("the reading copy is still visible");
  if (lesson.hidden) problems.push("the lesson is hidden");
  const back = [...document.querySelectorAll('a[href="../index.html#map"]')].find((a) => a.getClientRects().length > 0);
  if (!back) problems.push("no visible All patterns link back to the hub");
  if (!/Check yourself/.test([...lesson.querySelectorAll("h4")].map((x) => x.textContent).join("|"))) problems.push("no Check yourself heading");
  if (![...lesson.querySelectorAll("button")].some((b) => b.textContent.startsWith("Step through the run"))) problems.push("no Step through the run button");
  const width = document.documentElement.clientWidth;
  const scrolls = (el) => { for (let n = el.parentElement; n; n = n.parentElement) { const o = getComputedStyle(n).overflowX; if ((o === "auto" || o === "scroll") && n.scrollWidth > n.clientWidth) return true; } return false; };
  const past = [...lesson.querySelectorAll("*")].filter((el) => el.getBoundingClientRect().width > 0 && el.getBoundingClientRect().right > width + 1 && !scrolls(el) && !el.closest("svg") && getComputedStyle(el).overflowX === "visible");
  past.slice(0, 5).forEach((el) => problems.push("runs past the right edge: <" + el.tagName.toLowerCase() + "> " + (el.className || el.textContent.slice(0, 30))));
  if (document.documentElement.scrollWidth > width) problems.push("page is " + document.documentElement.scrollWidth + " px wide on a " + width + " px screen");
  return problems;
})()`;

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
  problems.push(...(await evaluate(CONTRAST)));
  await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: "dark" }] });
  problems.push(...(await evaluate(CONTRAST)));
  await send("Emulation.setEmulatedMedia", { features: [{ name: "prefers-color-scheme", value: "light" }] });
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
  const pages = lessonPages();
  if (pages.length === 0) problems.push("no lesson page under p/");
  for (const id of pages) problems.push(...(await checkPatternPage(evaluate, send, id)));
  return { problems, lessons: lessons.length, tables: lessons.filter((l) => l.table).length, pages: pages.length };
}

async function checkPatternPage(evaluate, send, id) {
  const url = pathToFileURL(join(DOCS, "p", id + ".html")).href;
  const at = "p/" + id + ".html: ";
  await send("Emulation.setScriptExecutionDisabled", { value: false });
  await send("Page.navigate", { url });
  if (!(await until(evaluate, `document.readyState === "complete" && !!document.querySelector(".lesson-page:not([hidden])")`))) {
    return [at + "the lesson did not render in 10 s"];
  }
  const problems = (await evaluate(PATTERN_PAGE)).map((p) => at + p);
  const unit = JSON.parse(await evaluate(`JSON.stringify(JSON.parse(document.getElementById("data").textContent).units[0])`));
  if (unit.has_trace) problems.push(...(await evaluate(PLAYER.replace("STAGED", String(Object.keys(unit.step_stages || {}).length > 0)))).map((p) => at + p));
  await send("Emulation.setScriptExecutionDisabled", { value: true });
  await send("Page.navigate", { url });
  const copy = `(() => { const c = document.getElementById("reading-copy"); return !!c && c.getBoundingClientRect().height > 0 && c.textContent.includes(${JSON.stringify(unit.problem)}); })()`;
  if (!(await until(evaluate, copy))) problems.push(at + "without scripts the reading copy is not visible with the problem text");
  await send("Emulation.setScriptExecutionDisabled", { value: false });
  return problems;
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
  const { problems, lessons, tables, pages } = await check(evaluate, send);
  const all = [...errors, ...problems];
  all.forEach((p) => console.log("FAIL " + p));
  if (all.length === 0) console.log(`PASS phone layout at 390x844: home, ${lessons} lessons (${tables} with tables) and ${pages} lesson page(s) under p/`);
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
