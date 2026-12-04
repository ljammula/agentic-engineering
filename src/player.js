// The step player's logic over a recorded run: which step is current, how it is labelled, what a key does.
// No DOM access, no mutation: every move returns a new state. Works as an ES module under node;
// build.py turns it into window.Player.

export function create(steps) {
  return { steps, index: 0 };
}

function at(state, index) {
  const last = state.steps.length - 1;
  return { steps: state.steps, index: Math.max(0, Math.min(last, index)) };
}

export function next(state) { return at(state, state.index + 1); }
export function prev(state) { return at(state, state.index - 1); }
export function first(state) { return at(state, 0); }
export function last(state) { return at(state, state.steps.length - 1); }
export function goto(state, i) { return at(state, Number.isInteger(i) ? i : state.index); }

export function current(state) { return state.steps[state.index]; }
export function atStart(state) { return state.index === 0; }
export function atEnd(state) { return state.index === state.steps.length - 1; }

export function label(state) {
  return "Step " + (state.index + 1) + " of " + state.steps.length;
}

// The step label with the diagram stage the step lights ("Step 4 of 11 · stage 2: optimize"): on a phone the diagram
// is off screen while the step is read. No stage (null) gives the plain label; an empty verb gives the number alone.
export function stageLabel(state, stage, verb) {
  if (stage === null || stage === undefined) return label(state);
  return label(state) + " · stage " + stage + (verb ? ": " + verb : "");
}

// The text a screen reader hears after a move.
export function announcement(state) {
  const step = current(state);
  return label(state) + ": " + step.actor + ", " + step.name;
}

const KEY_ACTIONS = { ArrowRight: "next", ArrowLeft: "prev", Home: "first", End: "last" };

// The move a key stands for, or null for any other key.
export function keyAction(key) {
  return Object.prototype.hasOwnProperty.call(KEY_ACTIONS, key) ? KEY_ACTIONS[key] : null;
}

const MOVES = { next, prev, first, last };

export function apply(state, action) {
  return Object.prototype.hasOwnProperty.call(MOVES, action) ? MOVES[action](state) : state;
}

// The diagram stage the current step belongs to, from build's {"<step index>": stage} map; null when unmapped.
export function stageOf(stepStages, state) {
  const n = stepStages ? stepStages[String(state.index)] : undefined;
  return n === undefined ? null : n;
}

// "Recorded live on claude-cli:haiku" / "Scripted model: canned answers, no live call".
export function sourceLine(trace) {
  if (trace.source === "live") return "Recorded live on " + trace.model;
  if (trace.source === "scripted") return "Scripted model: canned answers, no live call";
  return "Recorded run (" + trace.source + ", " + trace.model + ")";
}

export function tokensLine(tokens) {
  if (!tokens) return null;
  return tokens.output + " output tokens; " + tokens.input +
    " input tokens (a CLI run counts the CLI's own prompt too)";
}

// "model" -> "Model": the actor badge text.
export function actorLabel(actor) {
  return actor.charAt(0).toUpperCase() + actor.slice(1);
}

// The runs to offer for a unit, primary first: [{label, model, source, outcome, steps, step_stages}].
// The primary's step_stages is the unit's own; each alternate (traces/<id>.js "alternates") brings its own.
export function runs(trace, unitStages) {
  const pick = (label, t, stages) => ({
    label, model: t.model, source: t.source, outcome: t.outcome, steps: t.steps, step_stages: stages,
  });
  const out = [pick("primary", trace, unitStages)];
  (trace.alternates || []).forEach((alt) => out.push(pick(alt.label, alt, alt.step_stages)));
  return out;
}

// A trace loader with one in-flight load per id. `registry` is where a loaded trace appears (window.AE_TRACES);
// `inject(id, finished)` starts the load and calls `finished(true|false)` exactly once, after cleaning up after itself.
// A call may pass `wanted(trace)`: a registered trace it rejects (the hero's inline copy lacks the extra runs) is loaded again.
// `done(error, trace)` of every caller waiting on the same id is called once.
export function createLoader(registry, inject) {
  const pending = {};
  return function load(id, done, wanted) {
    if (registry[id] && (!wanted || wanted(registry[id]))) { done(null, registry[id]); return; }
    if (pending[id]) { pending[id].push(done); return; }
    pending[id] = [done];
    inject(id, function (ok) {
      const waiting = pending[id];
      delete pending[id];
      const trace = ok ? registry[id] : undefined;
      const error = trace ? null : new Error("could not load " + id);
      waiting.forEach(function (cb) { cb(error, trace); });
    });
  };
}
