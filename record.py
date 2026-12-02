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
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "harness"))
import model as model_layer  # noqa: E402  (the module the examples import, by that name)
from live import examples  # noqa: E402

SCHEMA = 1
TEXT_LIMIT = 2000
OUTCOME_LIMIT = 200
SCRIPTED_TOOLS_FILE = "scripted_tools.json"
PLAIN_ARGUMENTS = (str, int, float, bool, type(None), list, tuple, dict)


def truncate(text, limit=TEXT_LIMIT):
    """`text` cut to `limit` characters, with a visible suffix saying how many were dropped."""
    if len(text) <= limit:
        return text
    return f"{text[:limit]}… [truncated {len(text) - limit} chars]"


class Steps:
    """The ordered steps of one recording; `n` counts from 1."""

    def __init__(self):
        self.items = []
        self.model_label = None
        self.executing_tools = False  # between a model's tool calls and its next turn

    def add(self, actor, name, **fields):
        step = {"n": len(self.items) + 1, "actor": actor, "name": name}
        step.update({key: value for key, value in fields.items() if value is not None})
        self.items.append(step)
        return step

    def records_code(self):
        """Code steps count once the run is under way (after the first model step, so import-time and set-up calls
        are left out) and outside a tool's execution (the tool step already holds its observation)."""
        return any(s["actor"] == "model" for s in self.items) and not self.executing_tools

    def note_model(self, label):
        self.model_label = self.model_label or label


def calling_function(example_file):
    """Name of the example function that is making the call: the first public frame in the example file."""
    frame = sys._getframe(1)
    while frame is not None:
        name = frame.f_code.co_name
        if frame.f_code.co_filename == example_file and not name.startswith(("_", "<")):
            return name
        frame = frame.f_back
    return "model"


class RecordingModel:
    """Wraps a Model: every complete() is a model step."""

    def __init__(self, inner, steps, example_file):
        self._inner, self._steps, self._file = inner, steps, example_file

    def complete(self, request):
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
    shown = [f"{n}={frame.f_locals[n]!r}" for n in names if isinstance(frame.f_locals.get(n), PLAIN_ARGUMENTS)]
    return ", ".join(shown) or None


class CodeProfiler:
    """A sys.setprofile hook: a code step when a public top-level function of the example returns."""

    def __init__(self, steps, example_file):
        self._steps, self._file = steps, example_file
        self._arguments = {}

    def __call__(self, frame, event, arg):
        code = frame.f_code
        if event not in ("call", "return") or code.co_filename != self._file or not is_public_function(code):
            return
        if event == "call":
            self._arguments[id(frame)] = arguments_text(frame)
        else:
            self._returned(frame, arg)

    def _returned(self, frame, value):
        arguments = self._arguments.pop(id(frame), None)
        name = frame.f_code.co_name
        if self._steps.records_code():
            self._steps.add("code", name, input=arguments and truncate(arguments), output=truncate(repr(value)))


def run_example(path, steps, inner):
    """Run the example file as __main__ on the wrapped model; return its stdout."""
    wrapped = wrap(inner, steps, path)
    out = io.StringIO()
    original, argv = model_layer.model_from_env, sys.argv
    model_layer.model_from_env = lambda environ=None: wrapped
    profiler = CodeProfiler(steps, path)
    try:
        with contextlib.redirect_stdout(out):
            sys.setprofile(profiler)
            sys.argv = [path]
            try:
                runpy.run_path(path, run_name="__main__")
            except SystemExit as stop:
                if stop.code not in (None, 0):
                    raise
            finally:
                sys.setprofile(None)
                sys.argv = argv
    finally:
        model_layer.model_from_env = original
    return out.getvalue()


def outcome_line(stdout):
    return truncate(" / ".join(line.strip() for line in stdout.splitlines() if line.strip()), OUTCOME_LIMIT)


def build_trace(path, steps, stdout, source):
    return {
        "schema": SCHEMA, "source": source, "model": steps.model_label or "unknown",
        "example_sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(),
        "stdout": truncate(stdout), "outcome": outcome_line(stdout), "steps": steps.items,
    }


def record(pid, root=ROOT, inner=None, source=None):
    """Run pattern `pid`'s example on `inner` (default: the AE_MODEL model) and write its trace.json; return the trace.
    `source` is "scripted" or "live"; by default scripted when the model is a ScriptedModel."""
    found = examples(root, pid)
    if not found:
        raise SystemExit(f"{pid}: no example to record")
    _, file, expect, _ = found[0]
    path = str(Path(file).resolve())
    inner = inner or model_layer.model_from_env()
    steps = Steps()
    stdout = run_example(path, steps, inner)
    if stdout.startswith("SKIP:"):
        raise SystemExit(f"{pid}: the example skipped itself: {stdout.strip()}")
    if not re.search(expect, stdout, re.IGNORECASE):
        raise SystemExit(f"{pid}: stdout does not match example.expect {expect!r}: {stdout[:200]!r}")
    source = source or ("scripted" if isinstance(inner, model_layer.ScriptedModel) else "live")
    trace = build_trace(path, steps, stdout, source)
    (Path(file).parent / "trace.json").write_text(json.dumps(trace, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return trace


class ScriptedToolModel:
    """A tool-calling model that plays canned turns, in order: `[{"text": ..., "calls": [{"id", "name", "arguments"}]}]`."""

    def __init__(self, turns):
        self._turns = list(turns)

    @classmethod
    def from_file(cls, path):
        path = Path(path)
        if not path.is_file():
            raise SystemExit(f"{path.parent.name}: no {path.name}; --scripted-tools needs it")
        return cls(json.loads(path.read_text(encoding="utf-8")))

    def complete(self, request):
        raise model_layer.ModelError("the scripted tool model answers only complete_tools")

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


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if a != "--scripted-tools"]
    if len(args) != 1 or not args[0]:
        sys.exit("usage: record.py <pattern id> [--scripted-tools]")
    scripted = "--scripted-tools" in sys.argv[1:]
    done = record(args[0], inner=scripted_tool_model(ROOT, args[0]) if scripted else None, source="scripted" if scripted else "live")
    print(f"wrote patterns/{args[0]}/trace.json: {len(done['steps'])} steps, model {done['model']}")
