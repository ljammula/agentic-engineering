#!/usr/bin/env python3
"""Record one pattern example, step by step, into `patterns/<id>/trace.json`.

    python3 record.py <pattern id> [--scripted-tools]

The model comes from the caller's environment (AE_MODEL), as in `live.py`. `--scripted-tools` replaces it with a canned
tool-calling model, for a pattern that needs one. Each model call, each tool call and each public top-level function of
the example becomes a step."""
import contextlib
import hashlib
import inspect
import io
import json
import re
import runpy
import sys
import threading
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "harness"))
import model as model_layer  # noqa: E402  (the module the examples import, by that name)
from live import examples  # noqa: E402
from trace_files import LABEL_PATTERN  # noqa: E402
from verify import trace_text_problems  # noqa: E402

SCHEMA = 1
TEXT_LIMIT = 2000
OUTCOME_LIMIT = 200
SCRIPTED_TOOLS_FILE = "scripted_tools.json"
SCALARS = (str, int, float, bool, type(None))
CONTAINERS = (list, tuple, dict)
RENDER_DEPTH = 4
MONITOR_NAME = "record"


def truncate(text, limit=TEXT_LIMIT):
    """`text` cut to at most `limit` characters, suffix included, which says how many were dropped."""
    if len(text) <= limit:
        return text
    keep = limit - len(f"… [truncated {len(text)} chars]")
    return f"{text[:keep]}… [truncated {len(text) - keep} chars]"


def is_plain(value, depth=RENDER_DEPTH):
    """True for a scalar, or a list, tuple or dict of plain values, to a small depth; subclasses are not plain."""
    if type(value) in tuple(SCALARS):
        return True
    if depth == 0 or type(value) not in CONTAINERS:
        return False
    items = [*value.keys(), *value.values()] if type(value) is dict else value
    return all(is_plain(item, depth - 1) for item in items)


def render(value, depth=RENDER_DEPTH):
    """repr of a plain value; anything else as `<TypeName>` only, so no path or address can reach a trace."""
    if is_plain(value, depth):
        return repr(value)
    if depth == 0 or type(value) not in CONTAINERS:
        return f"<{type(value).__name__}>"
    if type(value) is dict:
        return "{" + ", ".join(f"{render(k, depth - 1)}: {render(v, depth - 1)}" for k, v in value.items()) + "}"
    inner = ", ".join(render(v, depth - 1) for v in value)
    return f"[{inner}]" if type(value) is list else f"({inner}{',' if len(value) == 1 else ''})"


class Steps:
    """The ordered steps of one recording; `n` counts from 1."""

    def __init__(self, trace_from=None):
        self.items = []
        self.trace_from = trace_from  # example.trace_from: code steps count from this function's start
        self.started = False
        self.model_label = None
        self.executing_tools = False  # between a model's tool calls and its next turn
        self._lock = threading.Lock()

    def add(self, actor, name, **fields):
        with self._lock:
            step = {"n": len(self.items) + 1, "actor": actor, "name": name}
            step.update({key: value for key, value in fields.items() if value is not None})
            self.items.append(step)
        return step

    def records_code(self):
        """Code steps count once the run is under way: after the first model step, so import-time and set-up calls
        are left out. (A call made while a tool runs is left out too; the monitor checks that when the call starts.)
        With `trace_from` they count from the moment that function starts instead."""
        if self.trace_from:
            return self.started
        return any(s["actor"] == "model" for s in self.items)

    def note_start(self, name):
        if name == self.trace_from:
            self.started = True

    def note_model(self, label):
        self.model_label = self.model_label or label


def calling_function(example_file):
    """Name of the example function that is making the call: the first public frame in the example file."""
    frame, fallback = sys._getframe(1), None
    while frame is not None:
        name = frame.f_code.co_name
        if frame.f_code.co_filename == example_file:
            if not name.startswith(("_", "<")):
                return name
            fallback = fallback or name.lstrip("_")
        frame = frame.f_back
    return fallback if fallback and not fallback.startswith("<") else "model"


class RecordingModel:
    """Wraps a Model: every complete() is a model step."""

    def __init__(self, inner, steps, example_file):
        self._inner, self._steps, self._file = inner, steps, example_file

    def complete(self, request):
        self._steps.executing_tools = False
        reply = self._inner.complete(request)
        self._steps.note_model(reply.model)
        self._steps.add(
            "model", calling_function(self._file), system=truncate(request.system), input=truncate(request.prompt),
            output=truncate(reply.text), tokens={"input": reply.input_tokens, "output": reply.output_tokens},
        )
        return reply


class RecordingToolModel(RecordingModel):
    """A RecordingModel for a tool-calling model: each tool call is a tool step, filled with its observation
    when the loop sends the result back."""

    def __init__(self, inner, steps, example_file):
        super().__init__(inner, steps, example_file)
        self._open = {}

    def complete_tools(self, messages, tools, timeout_s=180.0):
        self._observe(messages)
        self._steps.executing_tools = False
        turn = self._inner.complete_tools(messages, tools, timeout_s)
        self._steps.note_model(turn.model)
        self._steps.add(
            "model", calling_function(self._file), system=_system_text(messages), input=truncate(_text(messages[-1])),
            output=truncate(turn.text or "tool calls: " + ", ".join(c.name for c in turn.calls)),
            tokens={"input": turn.input_tokens, "output": turn.output_tokens},
        )
        for call in turn.calls:
            arguments = truncate(json.dumps(call.arguments, sort_keys=True))
            self._open[call.id] = self._steps.add("tool", call.name, input=arguments)
        self._steps.executing_tools = bool(self._open)
        return turn

    def _observe(self, messages):
        for message in messages:
            step = self._open.pop(message.get("tool_call_id"), None) if message.get("role") == "tool" else None
            if step is not None:
                step["output"] = truncate(_text(message))


def _text(message):
    return str(message.get("content") or "")


def _system_text(messages):
    first = messages[0] if messages else {}
    return truncate(_text(first)) if first.get("role") == "system" else None


def wrap(inner, steps, example_file):
    kind = RecordingToolModel if model_layer.supports_tools(inner) else RecordingModel
    return kind(inner, steps, example_file)


def is_public_function(code):
    """A public, top-level, plain function: not a method, closure, lambda, generator or class body."""
    plain = code.co_flags & inspect.CO_OPTIMIZED and not code.co_flags & (inspect.CO_GENERATOR | inspect.CO_COROUTINE)
    return bool(plain) and "." not in code.co_qualname and not code.co_name.startswith(("_", "<"))


def arguments_text(frame):
    """The call's plain-valued arguments as `name=repr`; callables and objects are left out."""
    code = frame.f_code
    names = code.co_varnames[: code.co_argcount + code.co_kwonlyargcount]
    shown = [f"{n}={frame.f_locals[n]!r}" for n in names if is_plain(frame.f_locals.get(n))]
    return ", ".join(shown) or None


class CodeMonitor:
    """A sys.monitoring tool (3.12; covers every thread): a code step when a public top-level function of the
    example returns, or a step noted "raised" when an exception leaves it. A call made while a tool runs
    belongs to the tool step and is not recorded."""

    def __init__(self, steps, example_file):
        self._steps, self._file = steps, example_file
        self._open = {}
        self._tool = None

    def _wanted(self, code):
        return code.co_filename == self._file and is_public_function(code)

    def __enter__(self):
        if not hasattr(sys, "monitoring"):
            raise SystemExit("record.py needs Python 3.12 (sys.monitoring)")
        monitoring = sys.monitoring
        free = [i for i in range(6) if monitoring.get_tool(i) is None]
        if not free:
            raise SystemExit("record.py: every sys.monitoring tool id is in use")
        self._tool = free[0]
        monitoring.use_tool_id(self._tool, MONITOR_NAME)
        events = monitoring.events
        for event, callback in ((events.PY_START, self._start), (events.PY_RETURN, self._return), (events.PY_UNWIND, self._unwind)):
            monitoring.register_callback(self._tool, event, callback)
        monitoring.set_events(self._tool, events.PY_START | events.PY_RETURN | events.PY_UNWIND)
        return self

    def __exit__(self, *exc):
        monitoring = sys.monitoring
        monitoring.set_events(self._tool, 0)
        for event in (monitoring.events.PY_START, monitoring.events.PY_RETURN, monitoring.events.PY_UNWIND):
            monitoring.register_callback(self._tool, event, None)
        monitoring.free_tool_id(self._tool)

    def _start(self, code, offset):
        if self._wanted(code):
            self._steps.note_start(code.co_name)
            frame = sys._getframe(1)
            self._open[frame] = (arguments_text(frame), self._steps.executing_tools)

    def _return(self, code, offset, value):
        if self._wanted(code):
            self._finish(sys._getframe(1), output=truncate(render(value)))

    def _unwind(self, code, offset, exception):
        if self._wanted(code):
            self._finish(sys._getframe(1), note="raised")

    def _finish(self, frame, **fields):
        arguments, during_tool = self._open.pop(frame, (None, False))
        if self._steps.records_code() and not during_tool:
            self._steps.add("code", frame.f_code.co_name, input=arguments and truncate(arguments), **fields)


def run_example(path, steps, inner):
    """Run the example file as __main__ on the wrapped model; return its stdout. The process state the run touches
    (model_from_env, argv, sys.modules, sys.path) is restored afterwards, even when the example raises."""
    wrapped = wrap(inner, steps, path)
    out = io.StringIO()
    original, argv = model_layer.model_from_env, sys.argv
    modules, search_path = dict(sys.modules), list(sys.path)
    model_layer.model_from_env = lambda environ=None: wrapped
    try:
        with contextlib.redirect_stdout(out), CodeMonitor(steps, path):
            sys.argv = [path]
            try:
                runpy.run_path(path, run_name="__main__")
            except SystemExit as stop:
                if stop.code not in (None, 0):
                    raise
    finally:
        model_layer.model_from_env = original
        sys.argv = argv
        restore_modules(modules)
        sys.path[:] = search_path
    return out.getvalue()


def restore_modules(before):
    """sys.modules as it was: modules the example imported are dropped, any it replaced are put back."""
    for name in set(sys.modules) - set(before):
        del sys.modules[name]
    sys.modules.update(before)


def outcome_line(stdout):
    return truncate(" / ".join(line.strip() for line in stdout.splitlines() if line.strip()), OUTCOME_LIMIT)


def compact_steps(items, skip=()):
    """The steps a reader can follow: code steps named in `skip` dropped, a run of consecutive code steps of the same
    function kept as its last one with `note: "called N times"`, and `n` renumbered from 1."""
    kept = []
    for step in items:
        if step["actor"] == "code" and step["name"] in skip:
            continue
        last = kept[-1] if kept else None
        if last and step["actor"] == "code" and last["actor"] == "code" and last["name"] == step["name"]:
            calls = last.pop("_calls", 1) + 1
            kept[-1] = dict(step, _calls=calls)
            continue
        kept.append(dict(step))
    for n, step in enumerate(kept, 1):
        calls = step.pop("_calls", 1)
        if calls > 1 and "note" not in step:
            step["note"] = f"called {calls} times"
        step["n"] = n
    return kept


def build_trace(path, steps, stdout, source, skip=()):
    return {
        "schema": SCHEMA, "source": source, "model": steps.model_label or "unknown",
        "example_sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
        "stdout": truncate(stdout), "outcome": outcome_line(stdout), "steps": compact_steps(steps.items, skip),
    }


def example_spec(example_file):
    """The `example` object of the pattern.json beside the example file."""
    pattern = json.loads((Path(example_file).parent / "pattern.json").read_text(encoding="utf-8"))
    return pattern["example"]


def trace_skip(example_file):
    """`example.trace_skip` of the pattern: helper functions whose calls the trace leaves out."""
    return tuple(example_spec(example_file).get("trace_skip", ()))


def trace_from(example_file):
    """`example.trace_from` of the pattern: the function whose start begins the code steps (default: none)."""
    return example_spec(example_file).get("trace_from")


def record(pid, root=ROOT, inner=None, source=None, label=None):
    """Run pattern `pid`'s example on `inner` (default: the AE_MODEL model) and write its trace.json; return the trace.
    With `label` the run goes to trace-<label>.json, an extra run beside the primary trace.json.
    `source` is "scripted" or "live"; by default scripted when the model is a ScriptedModel."""
    if label is not None and not LABEL_PATTERN.match(label):
        raise SystemExit(f"{pid}: --label must match [a-z0-9-]+: {label!r}")
    found = examples(root, pid)
    if not found:
        raise SystemExit(f"{pid}: no example to record")
    _, file, expect, _ = found[0]
    path = str(Path(file).resolve())
    inner = inner or model_layer.model_from_env()
    steps = Steps(trace_from(file))
    stdout = run_example(path, steps, inner)
    if stdout.startswith("SKIP:"):
        raise SystemExit(f"{pid}: the example skipped itself: {stdout.strip()}")
    if not re.search(expect, stdout, re.IGNORECASE):
        raise SystemExit(f"{pid}: stdout does not match example.expect {expect!r}: {stdout[:200]!r}")
    source = source or ("scripted" if isinstance(inner, model_layer.ScriptedModel) else "live")
    trace = build_trace(path, steps, stdout, source, trace_skip(file))
    problems = trace_text_problems(pid, trace)
    if problems:
        raise SystemExit(f"{pid}: trace not written: " + "; ".join(problems))
    (Path(file).parent / trace_file_name(label)).write_text(json.dumps(trace, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return trace


def trace_file_name(label=None):
    return "trace.json" if label is None else f"trace-{label}.json"


class ScriptedToolModel:
    """A tool-calling model that plays canned turns, in order: `[{"text": ..., "calls": [{"id", "name", "arguments"}]}]`,
    or `{"turns": [...], "replies": [...]}` when the example also makes plain calls (each reply answers one `complete`)."""

    def __init__(self, turns, replies=()):
        self._turns = list(turns)
        self._replies = list(replies)

    @classmethod
    def from_file(cls, path):
        path = Path(path)
        if not path.is_file():
            raise SystemExit(f"{path.parent.name}: no {path.name}; --scripted-tools needs it")
        script = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(script, dict):
            return cls(script.get("turns", []), script.get("replies", []))
        return cls(script)

    def complete(self, request):
        if not self._replies:
            raise model_layer.ModelError("the tool script has no plain reply left")
        return model_layer.Reply(text=self._replies.pop(0), model="scripted")

    def complete_tools(self, messages, tools, timeout_s=180.0):
        if not self._turns:
            raise model_layer.ModelError("the tool script has no turn left")
        spec = self._turns.pop(0)
        calls = [model_layer.ToolCall(c["id"], c["name"], c["arguments"]) for c in spec.get("calls", [])]
        text = spec.get("text", "")
        message = {"role": "assistant", "content": text or None}
        return model_layer.ToolTurn(text=text, calls=calls, message=message, model="scripted")


def scripted_tool_model(root, pid):
    """The canned tool-calling model for pattern `pid`, from patterns/<id>/scripted_tools.json."""
    return ScriptedToolModel.from_file(Path(root) / "patterns" / pid / SCRIPTED_TOOLS_FILE)


def parse_args(argv):
    """(pattern id, scripted-tools flag, label or None) from the command line; exits with usage on a bad one."""
    args, scripted, label = [], False, None
    it = iter(argv)
    for a in it:
        if a == "--scripted-tools":
            scripted = True
        elif a == "--label":
            label = next(it, "")
        else:
            args.append(a)
    if len(args) != 1 or not args[0] or (label is not None and not label):
        sys.exit("usage: record.py <pattern id> [--scripted-tools] [--label <label>]")
    return args[0], scripted, label


if __name__ == "__main__":
    pid, scripted, label = parse_args(sys.argv[1:])
    done = record(pid, inner=scripted_tool_model(ROOT, pid) if scripted else None,
                  source="scripted" if scripted else "live", label=label)
    print(f"wrote patterns/{pid}/{trace_file_name(label)}: {len(done['steps'])} steps, model {done['model']}")
