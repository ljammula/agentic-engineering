// DOM rendering and events. Pure logic lives in quiz.js (window.Quiz).
(function () {
  "use strict";
  var Q = window.Quiz;
  var data = JSON.parse(document.getElementById("data").textContent);
  var unitsById = {};
  data.units.forEach(function (u) { unitsById[u.id] = u; });
  var pathTitle = {};
  data.paths.forEach(function (p) { pathTitle[p.id] = p.title; });
  var pageSeed = (Date.now() % 2147483647) + 1;

  var STATE_LABEL = { concept: "concept", implemented: "built", measured: "measured" };
  var VERDICT_LABEL = { win: "win", tie: "tie", loss: "no gain" };

  function h(tag, attrs) {
    var el = document.createElement(tag);
    Object.keys(attrs || {}).forEach(function (k) {
      if (k === "text") el.textContent = attrs[k];
      else if (k === "class") el.className = attrs[k];
      else el.setAttribute(k, attrs[k]);
    });
    for (var i = 2; i < arguments.length; i++) {
      var c = arguments[i];
      if (c == null) continue;
      (Array.isArray(c) ? c : [c]).forEach(function (x) {
        el.appendChild(typeof x === "string" ? document.createTextNode(x) : x);
      });
    }
    return el;
  }

  function unitLink(id) {
    var u = unitsById[id];
    return h("a", { href: "#u-" + id, text: u ? u.title : id });
  }

  // ---- question widget -------------------------------------------------
  // renderQuestion(question, onAnswer): options lock after one pick and every option shows its why.
  function renderQuestion(q, onAnswer) {
    var locked = false;
    var status = h("p", { class: "q-status", role: "status" });
    var group = h("div", { class: "options", role: "group", "aria-label": q.question });
    var buttons = q.options.map(function (o, i) {
      var mark = h("span", { class: "mark", "aria-hidden": "true" });
      var why = h("p", { class: "why", hidden: "" });
      var btn = h("button", { type: "button", class: "opt" }, mark, h("span", { class: "opt-text", text: o.text }));
      var wrap = h("div", { class: "opt-wrap" }, btn, why);
      btn._mark = mark; btn._why = why; btn._wrap = wrap;
      return btn;
    });
    buttons.forEach(function (btn, i) {
      btn.addEventListener("click", function () { choose(i); });
      btn.addEventListener("keydown", function (e) {
        var step = { ArrowDown: 1, ArrowRight: 1, ArrowUp: -1, ArrowLeft: -1 }[e.key];
        if (!step) return;
        e.preventDefault();
        buttons[(i + step + buttons.length) % buttons.length].focus();
      });
      group.appendChild(btn._wrap);
    });

    function choose(i) {
      if (locked) return;
      locked = true;
      var g = Q.grade(q, i);
      buttons.forEach(function (btn, j) {
        var o = q.options[j];
        btn.setAttribute("aria-disabled", "true");
        btn.classList.add(o.correct ? "is-right" : "is-wrong");
        if (j === i) btn.classList.add("is-picked");
        btn._mark.textContent = o.correct ? "✓" : "✗";
        btn._why.textContent = o.why;
        btn._why.hidden = false;
      });
      status.textContent = g.correct ? "Correct." : "Not quite. The right answer is marked below.";
      status.className = "q-status " + (g.correct ? "ok" : "bad");
      if (onAnswer) onAnswer(g.correct);
    }

    return h("div", { class: "question" }, h("p", { class: "q-text", text: q.question }), group, status);
  }

  // ---- unit detail -------------------------------------------------------
  function section(title, body) {
    return h("section", { class: "block" }, h("h4", { text: title }), body);
  }
  function para(text) { return h("p", { text: text }); }

  function fmtMoney(x) { return "$" + x.toFixed(4); }
  function fmtSecs(ms) { return (ms / 1000).toFixed(1) + " s"; }

  function resultTable(r) {
    var better = r.better === "lower" ? "lower is better" : "higher is better";
    var rows = [
      ["Result", r.with + " of " + r.n, r.without + " of " + r.n],
      ["Cost per run", fmtMoney(r.cost_with), fmtMoney(r.cost_without)],
      ["p95 latency", fmtSecs(r.p95_with_ms), fmtSecs(r.p95_without_ms)],
    ];
    var table = h("table", { class: "result" },
      h("thead", {}, h("tr", {}, h("th", { scope: "col", text: "Measure" }), h("th", { scope: "col", text: "With the pattern" }), h("th", { scope: "col", text: "Without" }))),
      h("tbody", {}, rows.map(function (row) {
        return h("tr", {}, h("th", { scope: "row", text: row[0] }), h("td", { text: row[1] }), h("td", { text: row[2] }));
      })));
    var verdict = h("p", { class: "verdict-line" },
      h("span", { class: "badge verdict-" + r.verdict, text: VERDICT_LABEL[r.verdict] }),
      " Decided by " + r.decided_by + ". " + r.metric + ", n = " + r.n + "; " + better + ".");
    var box = h("div", {}, table, verdict);
    if (r.ceiling) {
      box.appendChild(h("p", { class: "note", text: "Both arms passed every run; the probes could not show a gain." }));
    }
    return box;
  }

  function sourcesText(u) {
    var out = [];
    if (u.sources.gulli != null) out.push("Gulli, Agentic Design Patterns, ch. " + u.sources.gulli);
    if (u.sources.anthropic) out.push("Anthropic, Building effective agents: " + u.sources.anthropic);
    return out;
  }

  function pitchBlock(pitch) {
    var rubric = h("ul", { class: "rubric", hidden: "" }, pitch.rubric.map(function (line) { return h("li", { text: line }); }));
    var btn = h("button", { type: "button", class: "btn", "aria-expanded": "false" }, "Show the rubric");
    btn.addEventListener("click", function () {
      var open = rubric.hidden;
      rubric.hidden = !open;
      btn.setAttribute("aria-expanded", String(open));
      btn.textContent = open ? "Hide the rubric" : "Show the rubric";
    });
    return h("div", {}, para(pitch.prompt), btn, rubric);
  }

  function renderUnit(u) {
    var root = document.getElementById("u-" + u.id);
    var badges = h("p", { class: "badges" }, h("span", { class: "badge state-" + u.state, text: STATE_LABEL[u.state] }));
    if (u.result) badges.appendChild(h("span", { class: "badge verdict-" + u.result.verdict, text: VERDICT_LABEL[u.result.verdict] }));
    root.appendChild(h("h3", { class: "unit-title", text: u.title }));
    root.appendChild(badges);
    if (u.aliases.length) root.appendChild(h("p", { class: "aliases", text: "Also called: " + u.aliases.join(", ") }));
    root.appendChild(section("The problem", para(u.problem)));
    root.appendChild(section("How it flows", h("pre", { class: "flow", tabindex: "0" }, u.flow.join("\n"))));
    root.appendChild(section("What it costs", para(u.cost)));
    root.appendChild(section("Not for", para(u.not_for)));
    if (u.out_of_scope) root.appendChild(section("Why it is not built here", para(u.out_of_scope)));
    if (u.scenario) root.appendChild(section("Example (" + u.scenario.example + ")", para(u.scenario.text)));

    if (u.requires.length) {
      var req = h("ul", { class: "linklist" }, u.requires.map(function (id) { return h("li", {}, unitLink(id)); }));
      root.appendChild(section("Read first", req));
    }
    if (u.confused_with.length) {
      var conf = h("ul", { class: "linklist" }, u.confused_with.map(function (c) {
        return h("li", {}, unitLink(c.id), " " + c.difference);
      }));
      root.appendChild(section("Easily confused with", conf));
    }
    if (u.result) root.appendChild(section("Measured result", resultTable(u.result)));
    if (u.state !== "concept" && u.code_label) {
      root.appendChild(section("Where it lives in the source repo", h("p", {}, h("code", { text: u.code_label }))));
    }
    var src = sourcesText(u);
    if (src.length) root.appendChild(section("Sources", h("ul", {}, src.map(function (s) { return h("li", { text: s }); }))));

    if (u.checks.length) {
      var quiz = h("div", { class: "inline-quiz" });
      u.checks.forEach(function (c, i) {
        quiz.appendChild(renderQuestion(Q.prepareQuestion(c, pageSeed + i + u.id.length), null));
      });
      root.appendChild(section("Check yourself", quiz));
    }
    if (u.pitch) root.appendChild(section("Explain it in 60 seconds", pitchBlock(u.pitch)));
    root.dataset.rendered = "1";
  }

  // ---- routing: #u-<id> opens a unit ---------------------------------------
  var reader = document.getElementById("reader");
  var empty = document.getElementById("reader-empty");

  function showFromHash() {
    var id = location.hash.indexOf("#u-") === 0 ? location.hash.slice(3) : null;
    var unit = id && unitsById[id];
    document.querySelectorAll(".unit").forEach(function (el) { el.hidden = true; });
    document.querySelectorAll(".card[aria-current]").forEach(function (el) { el.removeAttribute("aria-current"); });
    reader.classList.toggle("open", !!unit);
    document.body.classList.toggle("sheet-open", !!unit);
    empty.hidden = !!unit;
    if (!unit) return;
    var el = document.getElementById("u-" + id);
    if (!el.dataset.rendered) renderUnit(unit);
    el.hidden = false;
    reader.scrollTop = 0;
    window.setTimeout(function () { reader.scrollTop = 0; }, 0);
    var card = document.querySelector('.card[href="#u-' + id + '"]');
    if (card) card.setAttribute("aria-current", "true");
    if (window.matchMedia("(min-width: 960px)").matches) return;
    window.scrollTo(0, 0);
  }
  window.addEventListener("hashchange", showFromHash);
  // The browser's own fragment scroll can land after we reveal the unit; start the reader at its top.
  window.addEventListener("load", function () { reader.scrollTop = 0; });

  // ---- choosing -----------------------------------------------------------------
  function renderChoosing() {
    var host = document.getElementById("choosing-list");
    var deck = Q.filterDeck(Q.buildDeck(data), "choosing");
    deck.forEach(function (q, i) {
      var card = h("article", { class: "scenario" }, renderQuestion(Q.prepareQuestion(q, pageSeed + 100 + i), null));
      host.appendChild(card);
    });
  }

  // ---- quiz me ---------------------------------------------------------------------
  var quizHost = document.getElementById("quiz-app");
  var filter = document.getElementById("path-filter");

  function startQuiz() {
    var session = Q.buildSession(data, filter.value, (Date.now() % 2147483647) + 1);
    var state = { session: session, index: 0, results: [] };
    if (!session.length) {
      quizHost.replaceChildren(h("p", { text: "No questions in this path." }));
      return;
    }
    renderStep(state);
  }

  function renderStep(state) {
    var q = state.session[state.index];
    var correctSoFar = state.results.filter(function (r) { return r.correct; }).length;
    var head = h("p", { class: "quiz-progress", text: "Question " + (state.index + 1) + " of " + state.session.length + ". Score " + correctSoFar + " of " + state.results.length + "." });
    var next = h("button", { type: "button", class: "btn primary", hidden: "" }, state.index + 1 === state.session.length ? "See results" : "Next question");
    var widget = renderQuestion(q, function (ok) {
      state.results.push({ id: q.id, correct: ok });
      next.hidden = false;
      next.focus();
    });
    next.addEventListener("click", function () {
      state.index += 1;
      if (state.index >= state.session.length) renderSummary(state);
      else renderStep(state);
    });
    var meta = q.unit ? h("p", { class: "q-from" }, "From ", unitLink(q.unit)) : h("p", { class: "q-from", text: "Choosing a pattern" });
    quizHost.replaceChildren(head, meta, widget, next);
  }

  function renderSummary(state) {
    var s = Q.score(state.results);
    var out = [h("p", { class: "score", text: s.correct + " of " + s.total + " correct (" + s.percent + "%)" })];
    if (s.missed.length) {
      var byId = {};
      state.session.forEach(function (q) { byId[q.id] = q; });
      out.push(h("h3", { text: "Missed" }));
      out.push(h("ul", { class: "missed" }, s.missed.map(function (id) {
        var q = byId[id];
        var link = q.unit ? h("a", { href: "#u-" + q.unit, text: "Open " + unitsById[q.unit].title }) : h("a", { href: "#choosing", text: "Open the choosing scenarios" });
        return h("li", {}, h("span", { text: q.question }), " ", link);
      })));
    } else {
      out.push(para("No misses."));
    }
    var again = h("button", { type: "button", class: "btn primary", text: "Quiz again" });
    again.addEventListener("click", startQuiz);
    out.push(again);
    quizHost.replaceChildren.apply(quizHost, out);
  }

  document.getElementById("quiz-start").addEventListener("click", startQuiz);
  renderChoosing();
  showFromHash();
})();
