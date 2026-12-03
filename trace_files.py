"""The step player's data: one `docs/traces/<id>.js` per pattern with a recorded run, and the map from each
trace step to the diagram stage it belongs to (declared as `steps` per stage in `pattern.json` `diagram`: the trace step numbers `n`)."""
import json
import re
from pathlib import Path

PLAYER_FIELDS = ("source", "model", "outcome", "steps")
STEP_FIELDS = ("n", "actor", "name", "system", "input", "output", "tokens", "note")


def load_trace(pattern_dir):
    """The parsed `trace.json` of a pattern folder, or None without one."""
    path = Path(pattern_dir) / "trace.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


LABEL_PATTERN = re.compile(r"^[a-z0-9-]+$")


def load_extra_traces(pattern_dir):
    """{label: parsed trace} of every `trace-<label>.json` in a pattern folder, in label order."""
    found = {}
    for path in sorted(Path(pattern_dir).glob("trace-*.json")):
        found[path.name[len("trace-"):-len(".json")]] = json.loads(path.read_text(encoding="utf-8"))
    return found


def player_trace(trace):
    """Only what the player shows: source, model, outcome and each step's own fields."""
    out = {key: trace[key] for key in PLAYER_FIELDS if key in trace and key != "steps"}
    out["steps"] = [{key: s[key] for key in STEP_FIELDS if key in s} for s in trace["steps"]]
    return out


def step_stages(diagram, trace):
    """{"<step index, 0-based>": <stage number>} for every trace step some stage lists."""
    stage_of = {}
    for key, entry in (diagram or {}).items():
        for n in entry.get("steps", []):
            stage_of[n] = int(key)
    return {str(i): stage_of[s["n"]] for i, s in enumerate(trace["steps"]) if s["n"] in stage_of}


def alternate_stages(diagram, primary, alternate):
    """Like `step_stages` for an extra run: a step lights the stage the primary run's steps of the same
    (actor, name) belong to; a name the primary maps to several stages, or not at all, lights none."""
    primary_stages = step_stages(diagram, primary)
    seen = {}
    for i, step in enumerate(primary["steps"]):
        if str(i) in primary_stages:
            seen.setdefault((step["actor"], step["name"]), set()).add(primary_stages[str(i)])
    stage_of = {key: next(iter(stages)) for key, stages in seen.items() if len(stages) == 1}
    return {str(i): stage_of[(s["actor"], s["name"])] for i, s in enumerate(alternate["steps"])
            if (s["actor"], s["name"]) in stage_of}


def escape_script(text):
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def trace_script(pattern_id, trace, alternates=None, diagram=None):
    """The classic script that registers a pattern's player data on window.AE_TRACES: the primary run, plus
    `alternates` ({label: trace} of extra runs, sorted by label) each with its own `step_stages` from `diagram`."""
    data = player_trace(trace)
    if alternates:
        data["alternates"] = [
            {"label": label, **player_trace(alt), "step_stages": alternate_stages(diagram, trace, alt)}
            for label, alt in sorted(alternates.items())]
    body = escape_script(json.dumps(data, ensure_ascii=False, separators=(",", ":")))
    return f"window.AE_TRACES=window.AE_TRACES||{{}};window.AE_TRACES[{json.dumps(pattern_id)}]={body};\n"
