// DOM rendering and events. Pure logic lives in quiz.js (window.Quiz), review.js (window.Review), compare.js (window.Compare), explain.js (window.Explain) and player.js (window.Player, used by player_view.js).
(function () {
  "use strict";
  var Q = window.Quiz;
  var R = window.Review;
  var C = window.Compare;
  var E = window.Explain;
  var PV = window.PlayerView;
  var S = window.Search;
  var data = JSON.parse(document.getElementById("data").textContent);
  var unitsById = {};
  data.units.forEach(function (u) { unitsById[u.id] = u; });
  var conceptsById = {};
  (data.concepts || []).forEach(function (c) { conceptsById[c.id] = c; });
  var notesById = {};
  (data.notes || []).forEach(function (n) { notesById[n.id] = n; });
  var pathTitle = {};
  data.paths.forEach(function (p) { pathTitle[p.id] = p.title; });
  // A pattern page (p/<id>.html) holds one lesson and no reader, map, search, review or quiz.
  var onPatternPage = document.body.dataset.page === "pattern";
  var pageSeed = (Date.now() % 2147483647) + 1;

  var STATE_LABEL = { concept: "concept", implemented: "built", measured: "measured" };
  var VERDICT_LABEL = { win: "more passes", tie: "same passes", loss: "same passes, costs more" };  // as build.py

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

  // Where a pattern's lesson lives: a sheet on the index, its own page next to this one on a pattern page.
  function unitHref(id) { return onPatternPage ? id + ".html" : "#u-" + id; }

  function unitLink(id) {
    var u = unitsById[id];
    return h("a", { href: unitHref(id), text: u ? u.title : id });
  }

  // Where a deck card comes from: a pattern, a practice, or the choosing scenarios.
  function cardOrigin(q) {
    if (q.unit) return { href: unitHref(q.unit), title: unitsById[q.unit].title };
    if (q.kind === "practice") return { href: "#c-" + q.concept, title: conceptsById[q.concept].title };
    if (q.kind === "note") return { href: "#n-" + q.note, title: notesById[q.note].title };
    return { href: "#choosing", title: null };
  }
  function cardFrom(q) {
    var o = cardOrigin(q);
    if (!o.title) return h("p", { class: "q-from", text: "Choosing a pattern" });
    return h("p", { class: "q-from" }, "From ", h("a", { href: o.href, text: o.title }));
  }
  function missedLink(q) {
    var o = cardOrigin(q);
    return h("a", { href: o.href, text: o.title ? "Open " + o.title : "Open the choosing scenarios" });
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
      status.textContent = g.correct ? "Correct." : "Not quite. The right answer has the ✓.";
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

  // Names the test a verdict came from: "Measured in agent-approval-gate's support example".
  function resultHeading(ev) {
    var example = ev.scenario && ev.scenario.example;
    return "Measured in agent-approval-gate" + (example ? "'s " + example + " example" : "");
  }

  function resultTable(r) {
    var better = r.better === "lower" ? "lower is better" : "higher is better";
    var rows = [
      ["Result", r.without + " of " + r.n, r.with + " of " + r.n],
      ["Cost per run", fmtMoney(r.cost_without), fmtMoney(r.cost_with)],
      ["p95 latency", fmtSecs(r.p95_without_ms), fmtSecs(r.p95_with_ms)],
    ];
    var table = h("table", { class: "result" },
      h("thead", {}, h("tr", {}, h("th", { scope: "col", text: "Measure" }), h("th", { scope: "col", text: "Without" }), h("th", { scope: "col", text: "With the pattern" }))),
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

  var HARNESS_HREF = "https://github.com/ljammula/agentic-engineering/blob/main/harness/model.py";

  function selectText(node) {
    var range = document.createRange();
    range.selectNodeContents(node);
    var sel = window.getSelection();
    sel.removeAllRanges();
    sel.addRange(range);
  }

  function copyButton(codeEl, text) {
    var btn = h("button", { type: "button", class: "btn" }, "Copy");
    btn.addEventListener("click", function () {
      var done = function () {
        btn.textContent = "Copied";
        window.setTimeout(function () { btn.textContent = "Copy"; }, 1500);
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(text).then(done, function () { selectText(codeEl); });
      } else {
        selectText(codeEl);
      }
    });
    return btn;
  }

  function exampleBlock(ex) {
    var codeEl = h("code", { text: ex.code });
    return h("div", { class: "example" },
      h("p", {}, "Run it: ", h("code", { text: ex.run })),
      h("pre", { class: "flow", tabindex: "0" }, codeEl),
      h("p", { class: "example-actions" }, copyButton(codeEl, ex.code), " ",
        h("a", { href: ex.href, rel: "noopener" }, "View " + ex.file + " on GitHub")),
      h("p", { class: "muted" }, "The example takes a complete(system, prompt) function, so any model works; ",
        h("a", { href: HARNESS_HREF, rel: "noopener" }, "harness/model.py"), " shows one way to supply it."));
  }

  function referencesList(refs) {
    return h("ul", { class: "linklist" }, refs.map(function (r) {
      return h("li", {}, h("a", { href: r.url, rel: "noopener" }, r.title), " ",
        h("span", { class: "muted", text: r.kind + ", " + r.year }));
    }));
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

  // ---- run traces: what a run did without and with the pattern ------------------
  function traceStep(step) {
    var li = h("li", { class: "trace-step" },
      h("span", { class: "actor actor-" + step.actor, text: step.actor }), " ",
      h("code", { class: "step-name", text: step.name }));
    if (step.input) li.appendChild(h("p", { class: "io" }, h("span", { class: "io-label", text: "in " }), step.input));
    if (step.output) li.appendChild(h("p", { class: "io" }, h("span", { class: "io-label", text: "out " }), step.output));
    if (step.note) li.appendChild(h("p", { class: "muted step-note", text: step.note }));
    return li;
  }

  function traceColumn(title, trace) {
    var label = data.trace_sources[trace.source] || trace.source;
    return h("div", { class: "trace " + trace.source + (trace.source === "illustrative" ? " illustrative" : "") },
      h("h5", { text: title }),
      h("p", { class: "chip source-chip", text: label }),
      h("ol", { class: "trace-steps" }, trace.steps.map(traceStep)),
      h("p", { class: "outcome" }, h("b", { text: "Outcome: " }), trace.outcome));
  }

  function tracesBlock(traces) {
    return h("div", { class: "trace-cols" },
      traceColumn("Without the pattern", traces.without),
      traceColumn("With the pattern", traces.with));
  }

  function renderUnit(u) {
    var root = document.getElementById("u-" + u.id);
    var ev = u.evidence || {};
    var state = ev.state || "concept";
    var badges = h("p", { class: "badges" }, h("span", { class: "badge state-" + state, text: STATE_LABEL[state] }));
    if (ev.result) badges.appendChild(h("span", { class: "badge verdict-" + ev.result.verdict, text: VERDICT_LABEL[ev.result.verdict] }));
    root.appendChild(h("h3", { class: "unit-title", text: u.title }));
    if (u.summary) root.appendChild(h("p", { class: "unit-summary", text: u.summary }));
    root.appendChild(badges);
    if (u.aliases.length) root.appendChild(h("p", { class: "aliases", text: "Also called: " + u.aliases.join(", ") }));
    root.appendChild(h("p", { class: "share-link muted" }, h("a", { href: onPatternPage ? u.id + ".html" : "p/" + u.id + ".html", text: "Share link" })));
    if (u.explain) root.appendChild(section(E.walkthroughTitle(u.explain), E.walkthroughBlock(h, u.explain)));
    // Lesson order: the problem, how it flows, check yourself, what it measured, when to use it, explain it;
    // reference material after that, folded (explain.py's walkthrough lists the steps in this order).
    root.appendChild(section("The problem", para(u.problem)));
    var flowPre = h("pre", { class: "flow", tabindex: "0" }, u.flow.join("\n"));
    // The diagram is drawn at build time inside the shell; it leads the section, the text flow stays below it.
    root.appendChild(section("How it flows", h("div", {}, root.querySelector(".dg-wrap"), u.has_trace ? PV.block(h, u) : null, flowPre)));
    if (u.checks.length) root.appendChild(section("Check yourself", inlineQuiz(u)));
    // The two measurements side by side: agent-approval-gate's test, then this site's own cases.
    if (ev.result) root.appendChild(section(resultHeading(ev), resultTable(ev.result)));
    if (u.comparison && u.comparison.results.length) root.appendChild(section("With and without on this site's cases", C.comparisonBlock(h, u.comparison)));
    if (u.use_when) root.appendChild(section("Use it when", para(u.use_when)));
    root.appendChild(section("Not for", para(u.not_for)));
    root.appendChild(section("What it costs", para(u.cost)));
    if (ev.out_of_scope) root.appendChild(section("Why it is not built here", para(ev.out_of_scope)));
    if (u.requires.length) root.appendChild(section("Read first", unitList(u.requires)));
    if (u.pitch) root.appendChild(section("Explain it in 60 seconds", pitchBlock(u.pitch)));
    renderReference(root, u, ev, state);
    root.dataset.rendered = "1";
  }

  function inlineQuiz(u) {
    var quiz = h("div", { class: "inline-quiz" });
    u.checks.forEach(function (c, i) {
      quiz.appendChild(renderQuestion(Q.prepareQuestion(c, pageSeed + i + u.id.length), null));
    });
    return quiz;
  }

  function unitList(ids) {
    return h("ul", { class: "linklist" }, ids.map(function (id) { return h("li", {}, unitLink(id)); }));
  }

  // A reference section folded behind its title; opened with a tap.
  function folded(title, body) {
    return h("details", { class: "block fold" }, h("summary", { text: title }), body);
  }

  // The reference material under a lesson, each part folded.
  function renderReference(root, u, ev, state) {
    if (ev.scenario) root.appendChild(folded("Example (" + ev.scenario.example + ")", para(ev.scenario.text)));
    if (ev.traces) root.appendChild(folded("Runs and traces: what a run did, without and with the pattern", tracesBlock(ev.traces)));
    if (state !== "concept" && ev.code_label) {
      var codeHref = data.repo + "/blob/" + data.commit + "/" + ev.code_label;
      root.appendChild(folded("Where it lives in the source repo", h("p", {}, h("a", { href: codeHref, rel: "noopener" }, h("code", { text: ev.code_label })))));
    }
    if (u.example) root.appendChild(folded("Copy the example", exampleBlock(u.example)));
    if (u.confused_with.length) {
      root.appendChild(folded("Easily confused with", h("ul", { class: "linklist" }, u.confused_with.map(function (c) {
        return h("li", {}, unitLink(c.id), " " + c.difference);
      }))));
    }
    if (u.references && u.references.length) root.appendChild(folded("References", referencesList(u.references)));
    if (u.learn_prompt) root.appendChild(folded("Learn more with an LLM", E.learnPromptBlock(h, u.learn_prompt, copyButton)));
  }

  // ---- routing: #u-<id> opens a unit ---------------------------------------
  var reader = document.getElementById("reader");
  var empty = document.getElementById("reader-empty");

  function showFromHash() {
    if (!reader || !empty) return;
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
  if (reader) window.addEventListener("hashchange", showFromHash);

  // ---- pattern search: hides non-matching cards; ranking picks the Enter target ----
  (function () {
    var input = document.getElementById("pattern-search");
    var status = document.getElementById("search-status");
    if (!input || !status) return;
    var ranked = [];
    function applySearch() {
      ranked = S.rank(input.value, data.units);
      var shown = {};
      ranked.forEach(function (id) { shown[id] = true; });
      document.querySelectorAll(".card").forEach(function (card) {
        card.parentNode.hidden = !shown[card.getAttribute("href").slice(3)];
      });
      document.querySelectorAll(".path").forEach(function (path) {
        path.hidden = !path.querySelector(".cards li:not([hidden])");
      });
      var top = unitsById[ranked[0]];
      status.textContent = input.value.trim() ? S.statusText(ranked.length, data.units.length, top ? top.title : "") : "";
    }
    function typingTarget(el) {
      return !!el && (/^(INPUT|TEXTAREA|SELECT)$/.test(el.tagName) || el.isContentEditable);
    }
    input.addEventListener("input", applySearch);
    input.addEventListener("keydown", function (e) {
      if (e.key === "Escape") {
        input.value = "";
        applySearch();
      } else if (e.key === "Enter" && input.value.trim() && ranked.length) {
        e.preventDefault();
        location.hash = "#u-" + ranked[0];
      }
    });
    document.addEventListener("keydown", function (e) {
      if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey || typingTarget(document.activeElement)) return;
      e.preventDefault();
      input.focus();
    });
  })();
  // The browser's own fragment scroll can land after we reveal the unit; start the reader at its top.
  if (reader) window.addEventListener("load", function () { reader.scrollTop = 0; });

  // ---- choosing -----------------------------------------------------------------
  function renderChoosing() {
    var host = document.getElementById("choosing-list");
    if (!host) return;
    var deck = Q.filterDeck(Q.buildDeck(data), "choosing");
    deck.forEach(function (q, i) {
      var card = h("article", { class: "scenario" }, renderQuestion(Q.prepareQuestion(q, pageSeed + 100 + i), null));
      host.appendChild(card);
    });
  }

  // ---- building with agents: inline questions under each concept ------------------
  function renderConceptChecks() {
    document.querySelectorAll(".concept-checks").forEach(function (host) {
      var concept = conceptsById[host.dataset.concept];
      if (!concept) return;
      concept.checks.forEach(function (c, i) {
        host.appendChild(renderQuestion(Q.prepareQuestion(c, pageSeed + 200 + i + concept.id.length), null));
      });
    });
  }

  // ---- review (Leitner boxes) ----------------------------------------------------
  var STORE_KEY = "ae-review-v1";
  var reviewHost = document.getElementById("review-app");
  var reviewStatsHost = document.getElementById("review-stats");
  var reviewMsg = document.getElementById("review-msg");
  var reviewNotice = document.getElementById("review-notice");
  var reviewDeck = Q.buildDeck(data);
  var reviewState = R.emptyState();
  var canSave = true;

  // localStorage wrapper. A bad stored value is kept under <key>-corrupt, never erased.
  var store = {
    load: function () {
      var raw = null;
      try { raw = window.localStorage.getItem(STORE_KEY); } catch (e) { return { state: R.emptyState(), persistent: false }; }
      if (raw === null) return { state: R.emptyState(), persistent: true };
      try { return { state: R.parseState(raw), persistent: true }; } catch (e) {
        try { window.localStorage.setItem(STORE_KEY + "-corrupt", raw); } catch (e2) { /* nothing more to do */ }
        return { state: R.emptyState(), persistent: false };
      }
    },
    save: function (state) {
      try { window.localStorage.setItem(STORE_KEY, R.serializeState(state)); return true; } catch (e) { return false; }
    },
  };

  function today() { return R.epochDay(Date.now(), new Date().getTimezoneOffset()); }
  function fmtDay(day, withWeekday) {
    var opts = { timeZone: "UTC", month: "short", day: "numeric", year: "numeric" };
    if (withWeekday) opts.weekday = "long";
    return new Date(day * 86400000).toLocaleDateString("en-US", opts);
  }
  function isoDay(day) { return new Date(day * 86400000).toISOString().slice(0, 10); }
  function plural(n, word) { return n + " " + word + (n === 1 ? "" : "s"); }

  function commit(state) {
    reviewState = state;
    if (canSave && !store.save(state)) canSave = false;
    reviewNotice.hidden = canSave;
    reviewNotice.textContent = canSave ? "" : "Progress can't be saved in this browser; export it before leaving.";
  }

  function renderReviewStats() {
    var st = R.stats(reviewState, reviewDeck, today());
    var seen = reviewDeck.length - st.unseen;
    var items = [
      [st.due, "due now"],
      [st.newToday, "new today"],
      [st.mastered + " of " + reviewDeck.length, "mastered (box 5)"],
    ];
    var tiles = h("ul", { class: "stats review-tiles" }, items.map(function (it) {
      return h("li", {}, h("b", { text: String(it[0]) }), " " + it[1]);
    }));
    var boxes = h("ol", { class: "boxes", "aria-label": "Cards per box" }, st.boxes.map(function (n, i) {
      var pct = seen ? Math.round((100 * n) / seen) : 0;
      return h("li", {},
        h("span", { class: "box-name", text: "Box " + (i + 1) + " (" + plural(R.INTERVALS[i], "day") + ")" }),
        h("span", { class: "box-bar", "aria-hidden": "true" }, h("i", { style: "width:" + pct + "%" })),
        h("span", { class: "box-n", text: plural(n, "card") }));
    }));
    var line = st.due === 0 && st.newToday === 0
      ? "Nothing due. Next review: " + (st.nextDue === null ? "none scheduled" : fmtDay(st.nextDue, true)) + "."
      : st.unseen + " of " + reviewDeck.length + " cards not seen yet.";
    reviewStatsHost.replaceChildren(tiles, boxes, h("p", { class: "review-next", text: line }));
  }

  function setReviewMsg(text) { reviewMsg.textContent = text || ""; }

  function startReview() {
    var day = today();
    var seed = (Date.now() % 2147483647) + 1;
    var queue = R.dueQueue(reviewState, reviewDeck, day);
    setReviewMsg("");
    if (!queue.length) {
      reviewHost.replaceChildren(h("p", { text: "Nothing to review right now." }));
      return;
    }
    var session = queue.map(function (q, i) {
      return { key: R.cardKey(q), q: Q.prepareQuestion(q, seed + i + 1) };
    });
    reviewStep({ session: session, index: 0, results: [], day: day });
  }

  function reviewStep(run) {
    var item = run.session[run.index];
    var q = item.q;
    var head = h("p", { class: "quiz-progress", text: "Card " + (run.index + 1) + " of " + run.session.length + "." });
    var meta = cardFrom(q);
    var after = h("p", { class: "review-after", role: "status" });
    var last = run.index + 1 === run.session.length;
    var next = h("button", { type: "button", class: "btn primary", hidden: "" }, last ? "See results" : "Next card");
    var widget = renderQuestion(q, function (ok) {
      var was = reviewState.cards[item.key];
      commit(R.review(reviewState, item.key, ok, run.day));
      var card = reviewState.cards[item.key];
      run.results.push({ id: q.id, correct: ok });
      after.textContent = (ok ? (!was || card.box > was.box ? "Moved up to box " : "Stays in box ") : was ? "Back to box " : "In box ") + card.box + ". Next due " +
        (card.due - run.day === 1 ? "tomorrow" : "in " + plural(card.due - run.day, "day")) + " (" + fmtDay(card.due, true) + ").";
      renderReviewStats();
      next.hidden = false;
      next.focus();
    });
    next.addEventListener("click", function () {
      run.index += 1;
      if (run.index >= run.session.length) reviewSummary(run);
      else reviewStep(run);
    });
    reviewHost.replaceChildren(head, meta, widget, after, next);
  }

  function reviewSummary(run) {
    var s = Q.score(run.results);
    var out = [h("p", { class: "score", text: s.correct + " of " + s.total + " right" })];
    if (s.missed.length) {
      var byId = {};
      run.session.forEach(function (it) { byId[it.q.id] = it.q; });
      out.push(h("h3", { text: "Missed" }));
      out.push(h("ul", { class: "missed" }, s.missed.map(function (id) {
        var q = byId[id];
        var link = missedLink(q);
        return h("li", {}, h("span", { text: q.question }), " ", link);
      })));
    } else {
      out.push(para("No misses."));
    }
    reviewHost.replaceChildren.apply(reviewHost, out);
    renderReviewStats();
  }

  function exportProgress() {
    var blob = new Blob([R.serializeState(reviewState) + "\n"], { type: "application/json" });
    var url = URL.createObjectURL(blob);
    var a = h("a", { href: url, download: "agentic-engineering-progress-" + isoDay(today()) + ".json" });
    document.body.appendChild(a);
    a.click();
    a.remove();
    window.setTimeout(function () { URL.revokeObjectURL(url); }, 1000);
    setReviewMsg("Progress exported.");
  }

  function importProgress(file) {
    var reader = new FileReader();
    reader.onload = function () {
      var parsed;
      try { parsed = R.parseState(String(reader.result)); } catch (e) {
        setReviewMsg(e.message + ". Your current progress is unchanged.");
        return;
      }
      var n = Object.keys(parsed.cards).length;
      if (!window.confirm("Replace your current progress with this file (" + plural(n, "card") + ")?")) return;
      commit(parsed);
      reviewHost.replaceChildren();
      renderReviewStats();
      setReviewMsg("Progress imported.");
    };
    reader.onerror = function () { setReviewMsg("Could not read that file. Your current progress is unchanged."); };
    reader.readAsText(file);
  }

  function initReview() {
    if (!reviewHost || !reviewStatsHost || !reviewNotice || !document.getElementById("review-start")) return;
    var loaded = store.load();
    reviewState = loaded.state;
    canSave = loaded.persistent;
    if (!canSave) {
      reviewNotice.hidden = false;
      reviewNotice.textContent = "Progress can't be saved in this browser; export it before leaving.";
    }
    renderReviewStats();
    document.getElementById("review-start").addEventListener("click", startReview);
    document.getElementById("review-export").addEventListener("click", exportProgress);
    var picker = document.getElementById("review-import");
    picker.addEventListener("change", function () {
      if (picker.files && picker.files[0]) importProgress(picker.files[0]);
      picker.value = "";
    });
    document.getElementById("review-reset").addEventListener("click", function () {
      if (!window.confirm("Reset all review progress? This cannot be undone.")) return;
      commit(R.emptyState());
      reviewHost.replaceChildren();
      renderReviewStats();
      setReviewMsg("Progress reset.");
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
    var meta = cardFrom(q);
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
        var link = missedLink(q);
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

  var quizStart = document.getElementById("quiz-start");
  if (quizStart && quizHost && filter) quizStart.addEventListener("click", startQuiz);
  renderChoosing();
  renderConceptChecks();
  initReview();
  showFromHash();
  if (onPatternPage) {
    // The one lesson of this page replaces the reading copy; without this script the copy stays.
    var lesson = document.querySelector(".lesson-page");
    if (lesson && unitsById[lesson.dataset.unit]) {
      renderUnit(unitsById[lesson.dataset.unit]);
      lesson.hidden = false;
      document.getElementById("reading-copy").hidden = true;
    }
  }
})();
