(function () {
// The landing hero's autoplay state over a recorded run: which step shows, whether it is stepping on its own and why
// it paused. No DOM access, no timers, no mutation: every move returns a new state. Works as an ES module under
// node; build.py turns it into window.Hero. hero_view.js owns the timer and the DOM.

const INTERVAL_MS = 3000;

// Reasons that clear on their own: the figure scrolled away, the tab is hidden.
const TRANSIENT = ["offscreen", "hidden"];

// `count` steps. Reduced motion never autoplays and starts on the last step.
function create(count, options) {
  const reduced = !!(options && options.reducedMotion);
  return {
    count,
    reduced,            // reduced motion: nothing ever plays on its own
    index: reduced ? count - 1 : 0,
    stopped: reduced,   // a user action, or reduced motion, ended autoplay for good
    ended: false,       // autoplay ran to the last step
    reasons: { offscreen: false, hidden: false },
  };
}

function atEnd(state) { return state.index === state.count - 1; }

// The user's intent: autoplay was neither stopped nor finished. A transient pause does not change it.
function wantsPlay(state) { return !state.stopped && !state.ended; }

function isPlaying(state) {
  return !state.stopped && !state.ended && !TRANSIENT.some((r) => state.reasons[r]);
}

function moved(state, changes) { return { ...state, ...changes }; }

// One automatic step. Holds on the last step and marks the run ended.
function tick(state) {
  if (!isPlaying(state)) return state;
  const index = Math.min(state.count - 1, state.index + 1);
  return moved(state, { index, ended: index === state.count - 1 });
}

// Offscreen or hidden on/off; both lift by themselves, unlike a stop.
function setReason(state, reason, on) {
  if (!TRANSIENT.includes(reason)) return state;
  return moved(state, { reasons: { ...state.reasons, [reason]: !!on } });
}

// Focus or a pointer press entered the figure: autoplay ends for good.
function engage(state) { return moved(state, { stopped: true }); }

// A manual move; it also ends autoplay for good.
// Leaving the last step also clears `ended`, so the toggle no longer offers a Replay from the middle of the run.
function manual(state, index) {
  return moved(state, { stopped: true, index, ended: index === state.count - 1 ? state.ended : false });
}
function prev(state) { return manual(state, Math.max(0, state.index - 1)); }
function next(state) { return manual(state, Math.min(state.count - 1, state.index + 1)); }

// The toggle: Pause stops for good, Play resumes, Replay restarts from step 1. Under reduced motion it only goes back
// to step 1 and stays stopped.
function toggle(state) {
  if (state.reduced) return moved(state, { index: 0, stopped: true, ended: false });
  if (wantsPlay(state)) return moved(state, { stopped: true });
  if (state.ended || atEnd(state)) return moved(state, { index: 0, stopped: false, ended: false });
  return moved(state, { stopped: false });
}

// Named for what pressing it does; a transient pause (offscreen, hidden tab) keeps "Pause", as autoplay comes back.
function toggleLabel(state) {
  if (state.reduced) return "Start over";
  if (wantsPlay(state)) return "Pause";
  return state.ended || atEnd(state) ? "Replay" : "Play";
}

// How many progress ticks are done, counting the current step.
function ticksDone(state) { return state.index + 1; }

window.Hero = { INTERVAL_MS, create, atEnd, isPlaying, tick, setReason, engage, prev, next, toggle, toggleLabel, ticksDone };
})();
