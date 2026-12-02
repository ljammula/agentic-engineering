"""Write one JSONL span per step in a two-call, observable model run."""
import json
import os
import re
import sys
import tempfile
import time
import uuid


class TraceError(ValueError):
    """A model reply did not contain the required fact."""


def run(complete, note, trace_path=None, clock=None, trace_id=None):
    clock = clock or (lambda: time.time() * 1000)
    trace_id = trace_id or uuid.uuid4().hex
    trace_path = trace_path or os.path.join(tempfile.gettempdir(), "agent-trace.jsonl")
    spans = []

    def traced(name, prompt, call):
        span = {"trace_id": trace_id, "span_id": str(len(spans) + 1), "parent_id": None if not spans else spans[0]["span_id"],
                "name": name, "start_ms": clock(), "prompt_length": len(prompt), "reply_length": 0, "error": None}
        try:
            reply = call(prompt)
            span["reply_length"] = len(reply)
            return reply
        except Exception as err:
            span["error"] = type(err).__name__ + ": " + str(err)
            raise
        finally:
            span["end_ms"] = clock()
            spans.append(span)
            with open(trace_path, "a", encoding="utf-8") as stream:
                stream.write(json.dumps(span, sort_keys=True) + "\n")

    raw = traced("extract", note, lambda prompt: complete(
        'Extract the launch date. Return JSON only: {"date":"..."}', prompt))
    match = re.search(r"\{.*\}", raw, re.S)
    if not match:
        raise TraceError("extract reply must be JSON")
    try:
        fields = json.loads(match.group(0))
    except json.JSONDecodeError as err:
        raise TraceError("extract reply must be JSON") from err
    if not isinstance(fields, dict) or set(fields) != {"date"} or not isinstance(fields["date"], str) or not fields["date"].strip():
        raise TraceError("extract reply must contain a non-empty date")
    date = fields["date"].strip()
    summary = traced("summarise", date, lambda prompt: complete(
        "Reply with exactly one sentence, 'The launch date is <date>.', where <date> is the text you are given, "
        "copied unchanged. Do not use any other date.", prompt)).strip()
    if summary != "The launch date is " + date + ".":
        raise TraceError("summary did not preserve the extracted date")
    return spans, summary


def _model_complete():
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in (here, os.path.join(here, "harness"), os.path.join(here, "..", "..", "harness")):
        if os.path.isfile(os.path.join(candidate, "model.py")):
            sys.path.insert(0, candidate)
            break
    from model import Request, model_from_env
    model = model_from_env()
    return lambda system, prompt: model.complete(Request(system=system, prompt=prompt)).text


if __name__ == "__main__":
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(tempfile.gettempdir(), "agent-trace.jsonl")
    if os.path.exists(path):
        os.remove(path)
    spans, answer = run(_model_complete(), "The launch date is 14 May.", path)
    print(spans[0]["name"])
    print("  " + spans[1]["name"])
    print("answer=" + answer)
