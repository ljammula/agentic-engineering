// The landing hero's recorded run: plays the reflection trace's steps one at a time, lighting the matching stage of its
// diagram. Classic script. The state and its rules are in hero.js (window.Hero); step text and labels come from
// player.js (window.Player), the stage mark from diagram.js (window.Diagram). Every value goes in as a text node.
(function () {
  "use strict";
  var H = window.Hero;
  var P = window.Player;
  var D = window.Diagram;
  var SVG_NS = "http://www.w3.org/2000/svg";

  var root = document.getElementById("hero-run");
  var trace = window.AE_TRACES && root && window.AE_TRACES[root.getAttribute("data-pattern")];
  if (!root || !trace) return;  // no JS or no trace: the build-time frame stays as it is

  var stepStages = JSON.parse(root.getAttribute("data-step-stages") || "{}");
  var svg = root.querySelector(".dg-svg");
  var cardHost = root.querySelector(".hr-card-host");
  var count = root.querySelector(".pl-count");
  var ticks = root.querySelector(".hr-ticks");
  var live = root.querySelector(".hr-live");
  var toggleBtn = root.querySelector(".hr-toggle");
  var prevBtn = root.querySelector(".hr-prev");
  var nextBtn = root.querySelector(".hr-next");
  var controls = root.querySelector(".hr-controls");
  var reduced = !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);

  var state = H.create(trace.steps.length, { reducedMotion: reduced });
  var timer = null;

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function glyph(actor) {
    var icon = document.createElementNS(SVG_NS, "svg");
    icon.setAttribute("class", "dg-glyph");
    icon.setAttribute("viewBox", "0 0 26 18");
    icon.setAttribute("aria-hidden", "true");
    icon.setAttribute("focusable", "false");
    var use = document.createElementNS(SVG_NS, "use");
    use.setAttribute("href", "#glyph-" + actor);
    icon.appendChild(use);
    return icon;
  }

  function card(step, atEnd) {
    var box = el("div", "hr-card");
    var head = el("p", "pl-head");
    var badge = el("span", "pl-actor pl-actor-" + step.actor);
    badge.appendChild(glyph(step.actor));
    badge.appendChild(document.createTextNode(" " + P.actorLabel(step.actor)));
    head.appendChild(badge);
    head.appendChild(el("span", "pl-name", step.name));
    box.appendChild(head);
    [["Input", step.input, 2], ["Output", step.output, 3]].forEach(function (part) {
      if (!part[1]) return;
      var block = el("div", "hr-block");
      block.appendChild(el("p", "pl-label", part[0]));
      block.appendChild(el("p", "hr-text hr-clamp-" + part[2], part[1]));
      box.appendChild(block);
    });
    if (atEnd) box.appendChild(el("p", "pl-outcome", "Run outcome: " + trace.outcome));
    return box;
  }

  // Scroll the diagram sideways, never the page, so the lit stage is in view on a narrow screen.
  function revealStage() {
    var scroller = svg.closest(".dg-scroll");
    var node = svg.querySelector('[aria-current="step"]');
    if (!scroller || !node || scroller.scrollWidth <= scroller.clientWidth) return;
    var box = scroller.getBoundingClientRect();
    var at = node.getBoundingClientRect();
    scroller.scrollLeft = Math.max(0, scroller.scrollLeft + (at.left - box.left) - (box.width - at.width) / 2);
  }

  function render(announce) {
    var view = P.goto(P.create(trace.steps), state.index);
    var stage = P.stageOf(stepStages, view);
    D.highlight(svg, stage);
    if (stage !== null) revealStage();
    cardHost.textContent = "";
    cardHost.appendChild(card(P.current(view), P.atEnd(view)));
    count.textContent = P.label(view);
    Array.prototype.forEach.call(ticks.children, function (tick, i) {
      tick.className = (i < H.ticksDone(state) ? "done" : "") + (i === state.index ? " now" : "");
    });
    toggleBtn.textContent = H.toggleLabel(state);
    prevBtn.setAttribute("aria-disabled", state.index === 0 ? "true" : "false");
    nextBtn.setAttribute("aria-disabled", P.atEnd(view) ? "true" : "false");
    if (announce) live.textContent = P.announcement(view);
  }

  function schedule() {
    window.clearTimeout(timer);
    timer = null;
    if (!H.isPlaying(state)) return;
    timer = window.setTimeout(function () {
      state = H.tick(state);
      render(false);  // an automatic advance is never announced
      schedule();
    }, H.INTERVAL_MS);
  }

  function act(move) {
    var before = state.index;
    state = move(state);
    render(state.index !== before);
    schedule();
  }

  function keyboardFocus(node) {
    try { return node.matches(":focus-visible"); } catch (err) { return true; }
  }

  function setReason(reason, on) {
    var was = H.isPlaying(state);
    state = H.setReason(state, reason, on);
    if (was !== H.isPlaying(state)) {
      render(false);
      schedule();
    }
  }

  var srcLine = root.querySelector(".hr-source");
  if (srcLine) srcLine.textContent = P.sourceLine(trace);
  controls.hidden = false;

  toggleBtn.addEventListener("click", function () { act(H.toggle); });
  prevBtn.addEventListener("click", function () { act(H.prev); });
  nextBtn.addEventListener("click", function () { act(H.next); });
  // Autoplay ends when keyboard focus (:focus-visible, on any control including the toggle) or a pointer press enters
  // the figure. Mouse focus is ignored here because its pointerdown already did this, except on the toggle: there the
  // press is left to the click, which would otherwise find autoplay stopped and read the press as Play.
  root.addEventListener("focusin", function (e) {
    if (keyboardFocus(e.target)) act(H.engage);
  });
  root.addEventListener("pointerdown", function (e) {
    if (e.target !== toggleBtn) act(H.engage);
  });
  document.addEventListener("visibilitychange", function () { setReason("hidden", document.hidden); });
  if (window.IntersectionObserver) {
    new window.IntersectionObserver(function (entries) {
      setReason("offscreen", !entries[entries.length - 1].isIntersecting);
    }, { threshold: 0.25 }).observe(root);
  }
  setReason("hidden", document.hidden);
  render(false);
  schedule();
})();
