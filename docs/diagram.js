(function () {
// The "current stage" mark on a pattern's flow diagram. The SVG itself is drawn at build time (diagram.py);
// each stage node carries data-stage="<n>". Works as an ES module under node; build.py turns it into window.Diagram.

// Mark stage n as the current step and clear every other node; n null/undefined clears all.
function highlight(svgEl, n) {
  const want = n === null || n === undefined ? null : String(n);
  for (const node of svgEl.querySelectorAll("[data-stage]")) {
    if (node.getAttribute("data-stage") === want) node.setAttribute("aria-current", "step");
    else node.removeAttribute("aria-current");
  }
}

window.Diagram = { highlight };
})();
