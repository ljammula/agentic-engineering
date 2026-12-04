// The "Step through a recorded run" block of a unit: loads the pattern's trace on first use, shows one step at a
// time and lights the matching stage of the unit's flow diagram. Classic script (window.PlayerView); the logic is in
// player.js (window.Player) and the diagram mark in diagram.js (window.Diagram). Every value goes in as a text node.
(function () {
  "use strict";
  var P = window.Player;
  var D = window.Diagram;
  var SVG_NS = "http://www.w3.org/2000/svg";

  // Load traces/<id>.js (a script, so it works from file://); the script registers the trace on window.AE_TRACES.
  // The script element is removed again whether it loaded or failed.
  function injectScript(id, finished) {
    var script = document.createElement("script");
    function end(ok) {
      script.onload = script.onerror = null;
      if (script.parentNode) script.parentNode.removeChild(script);
      finished(ok);
    }
    script.src = (document.body.dataset.base || "") + "traces/" + id + ".js";
    script.onload = function () { end(true); };
    script.onerror = function () { end(false); };
    document.head.appendChild(script);
  }
  window.AE_TRACES = window.AE_TRACES || {};
  var loadTrace = P.createLoader(window.AE_TRACES, injectScript);

  function glyph(actor) {
    var svg = document.createElementNS(SVG_NS, "svg");
    svg.setAttribute("class", "dg-glyph");
    svg.setAttribute("viewBox", "0 0 26 18");
    svg.setAttribute("aria-hidden", "true");
    svg.setAttribute("focusable", "false");
    var use = document.createElementNS(SVG_NS, "use");
    use.setAttribute("href", "#glyph-" + actor);
    svg.appendChild(use);
    return svg;
  }

  function textBlock(h, title, text) {
    return h("div", { class: "pl-block" },
      h("p", { class: "pl-label", text: title }),
      h("pre", { class: "pl-text", tabindex: "0", text: text }));
  }

  function stepCard(h, trace, state) {
    var step = P.current(state);
    var card = h("div", { class: "pl-card" },
      h("p", { class: "pl-head" },
        h("span", { class: "pl-actor pl-actor-" + step.actor }, glyph(step.actor), " " + P.actorLabel(step.actor)),
        h("span", { class: "pl-name", text: step.name })));
    if (step.system) card.appendChild(textBlock(h, "System", step.system));
    if (step.input) card.appendChild(textBlock(h, "Input", step.input));
    if (step.output) card.appendChild(textBlock(h, "Output", step.output));
    var tokens = trace.source === "scripted" ? null : P.tokensLine(step.tokens);
    if (tokens) card.appendChild(h("p", { class: "pl-line muted", text: "Tokens: " + tokens }));
    if (step.note) card.appendChild(h("p", { class: "pl-line", text: "Note: " + step.note }));
    if (P.atEnd(state)) card.appendChild(h("p", { class: "pl-outcome", text: "Run outcome: " + trace.outcome }));
    return card;
  }

  // Scroll the diagram sideways, never the page, so the lit stage is in view.
  function revealStage(svg) {
    var scroller = svg.closest(".dg-scroll");
    var node = svg.querySelector('[aria-current="step"]');
    if (!scroller || !node || scroller.scrollWidth <= scroller.clientWidth) return;
    var box = scroller.getBoundingClientRect();
    var at = node.getBoundingClientRect();
    scroller.scrollLeft = Math.max(0, scroller.scrollLeft + (at.left - box.left) - (box.width - at.width) / 2);
  }

  // Lights the stage on the diagram and returns its verb ("" when there is no diagram or no such stage).
  function markDiagram(root, stage) {
    var svg = root.closest(".unit") && root.closest(".unit").querySelector(".dg-svg");
    if (!svg) return "";
    D.highlight(svg, stage);
    if (stage === null) return "";
    revealStage(svg);
    // A long verb is drawn as one <tspan> per line with nothing between them; join the lines with a space.
    var lines = svg.querySelectorAll('[data-stage="' + stage + '"] .dg-verb tspan');
    return Array.prototype.map.call(lines, function (t) { return t.textContent; }).join(" ");
  }

  function setDisabled(btn, off) {
    // aria-disabled, not disabled: a disabled button would drop the focus the keyboard user is on.
    btn.setAttribute("aria-disabled", off ? "true" : "false");
  }

  // "Recorded on" toggle buttons, one per run; `choose(i)` switches. Returns the group element and a repaint hook.
  function runSwitcher(h, offered, choose) {
    var buttons = offered.map(function (run, i) {
      var btn = h("button", { type: "button", class: "btn pl-run", "aria-pressed": i === 0 ? "true" : "false", text: run.model });
      btn.addEventListener("click", function () { choose(i); });
      return btn;
    });
    var group = h("p", { class: "pl-runs", role: "group", "aria-label": "Recorded on" },
      h("span", { class: "pl-label", text: "Recorded on" }));
    buttons.forEach(function (btn) { group.appendChild(document.createTextNode(" ")); group.appendChild(btn); });
    group.mark = function (chosen) {
      buttons.forEach(function (btn, i) { btn.setAttribute("aria-pressed", i === chosen ? "true" : "false"); });
    };
    return group;
  }

  function playerBody(h, u, trace) {
    var offered = P.runs(trace, u.step_stages);
    var run = offered[0];
    var state = P.create(run.steps);
    var prevBtn = h("button", { type: "button", class: "btn", text: "Prev" });
    var nextBtn = h("button", { type: "button", class: "btn primary", text: "Next" });
    var count = h("span", { class: "pl-count" });
    var source = h("p", { class: "muted pl-source", text: P.sourceLine(run) });
    var cardHost = h("div", { class: "pl-card-host" });
    var live = h("p", { class: "visually-hidden", "aria-live": "polite" });
    var switcher = offered.length > 1 ? runSwitcher(h, offered, choose) : null;
    var root = h("div", { class: "pl-body", role: "group", "aria-label": "Step player" }, source);
    if (switcher) root.appendChild(switcher);
    root.appendChild(h("p", { class: "pl-controls" }, prevBtn, " ", nextBtn, " ", count));
    root.appendChild(cardHost);
    root.appendChild(live);

    function show(announce) {
      var stage = P.stageOf(run.step_stages, state);
      var verb = markDiagram(root, stage);
      count.textContent = P.stageLabel(state, stage, verb);
      setDisabled(prevBtn, P.atStart(state));
      setDisabled(nextBtn, P.atEnd(state));
      cardHost.textContent = "";
      cardHost.appendChild(stepCard(h, run, state));
      if (announce) live.textContent = P.announcement(state);
    }
    function choose(i) {
      run = offered[i];
      state = P.create(run.steps);
      source.textContent = P.sourceLine(run);
      switcher.mark(i);
      show(false);
      live.textContent = "Showing the run recorded on " + run.model + ". " + P.announcement(state);
    }
    function move(action) {
      var before = state.index;
      state = P.apply(state, action);
      show(state.index !== before);  // no announcement when Next/Prev hit an end and nothing changed
    }
    prevBtn.addEventListener("click", function () { move("prev"); });
    nextBtn.addEventListener("click", function () { move("next"); });
    root.addEventListener("keydown", function (e) {
      // Only the player's own buttons (or the group itself) steer it; a scrollable text block keeps its arrow keys.
      if (e.target !== root && e.target.tagName !== "BUTTON") return;
      var action = P.keyAction(e.key);
      if (!action || e.altKey || e.ctrlKey || e.metaKey) return;
      e.preventDefault();
      move(action);
    });
    root.show = show;
    return root;
  }

  // `h` is the page's element factory. The unit `u` carries `has_trace`, `trace_steps` and `step_stages`.
  function block(h, u) {
    var host = h("div", { class: "player" });
    var start = h("button", { type: "button", class: "btn", text: "Step through the run (" + u.trace_steps + " steps" + (u.trace_runs > 1 ? ", " + u.trace_runs + " recorded runs" : "") + ")" });
    var problem = h("p", { class: "muted", role: "status" });
    start.addEventListener("click", function () {
      if (start.getAttribute("aria-disabled") === "true") return;  // a load is already under way
      start.setAttribute("aria-disabled", "true");
      problem.textContent = "";
      var wantsRuns = function (t) { return u.trace_runs > 1 ? Boolean(t.alternates) : true; };
      loadTrace(u.id, function (err, trace) {
        if (err) {
          start.setAttribute("aria-disabled", "false");
          problem.textContent = "Could not load the recorded run.";
          return;
        }
        var body = playerBody(h, u, trace);
        host.textContent = "";
        host.appendChild(h("h5", { class: "pl-title", text: "Step through a recorded run" }));
        host.appendChild(body);
        body.show(false);
        body.querySelector(".btn.primary").focus();
      }, wantsRuns);
    });
    host.appendChild(h("h5", { class: "pl-title", text: "Step through a recorded run" }));
    host.appendChild(h("p", { class: "muted", text: "Walk the example's recorded run one step at a time; the stage it belongs to lights up above." }));
    host.appendChild(h("p", {}, start, " ", problem));
    return host;
  }

  window.PlayerView = { block: block };
})();
