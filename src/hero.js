// The landing hero's autoplay state over a recorded run: which step shows, whether it is stepping on its own and why
// it paused. No DOM access, no timers, no mutation: every move returns a new state. Works as an ES module under
// node; build.py turns it into window.Hero. hero_view.js owns the timer and the DOM.

export const INTERVAL_MS = 2200;

// Reasons that clear on their own: the figure scrolled away, the tab is hidden.
const TRANSIENT = ["offscreen", "hidden"];

// `count` steps. Reduced motion never autoplays and starts on the last step.
export function create(count, options) {
  const reduced = !!(options && options.reducedMotion);
  return {
    count,
    index: reduced ? count - 1 : 0,
    stopped: reduced,   // a user action, or reduced motion, ended autoplay for good
    ended: false,       // autoplay ran to the last step
    reasons: { offscreen: false, hidden: false },
  };
}

export function atEnd(state) { return state.index === state.count - 1; }

export function isPlaying(state) {
  return !state.stopped && !state.ended && !TRANSIENT.some((r) => state.reasons[r]);
}

function moved(state, changes) { return { ...state, ...changes }; }

// One automatic step. Holds on the last step and marks the run ended.
export function tick(state) {
  if (!isPlaying(state)) return state;
  const index = Math.min(state.count - 1, state.index + 1);
  return moved(state, { index, ended: index === state.count - 1 });
}

// Offscreen or hidden on/off; both lift by themselves, unlike a stop.
export function setReason(state, reason, on) {
  if (!TRANSIENT.includes(reason)) return state;
  return moved(state, { reasons: { ...state.reasons, [reason]: !!on } });
}

// Focus or a pointer press entered the figure: autoplay ends for good.
export function engage(state) { return moved(state, { stopped: true }); }

// A manual move; it also ends autoplay for good.
export function prev(state) { return moved(state, { stopped: true, index: Math.max(0, state.index - 1) }); }
export function next(state) { return moved(state, { stopped: true, index: Math.min(state.count - 1, state.index + 1) }); }

// The toggle: Pause stops for good, Play resumes, Replay restarts from step 1 (also from the reduced-motion start).
export function toggle(state) {
  if (isPlaying(state)) return moved(state, { stopped: true });
  if (state.ended || atEnd(state)) return moved(state, { index: 0, stopped: false, ended: false });
  return moved(state, { stopped: false });
}

export function toggleLabel(state) {
  if (isPlaying(state)) return "Pause";
  return state.ended || atEnd(state) ? "Replay" : "Play";
}

// aria-pressed of the toggle: true while the run is stepping on its own.
export function pressed(state) { return isPlaying(state); }

// How many progress ticks are done, counting the current step.
export function ticksDone(state) { return state.index + 1; }
