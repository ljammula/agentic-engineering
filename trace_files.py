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


LABEL_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]*$")  # starts with a letter or digit, so a flag is never a label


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
    """Like `step_stages` for an extra run, matched by occurrence: the k-th step of an (actor, name) lights the stage
    of the primary run's k-th step of that (actor, name), lit or not (a first draft and a redraft both named `run`).
    Past the primary's count it lights the stage all those primary steps share, else none."""
    primary_stages = step_stages(diagram, primary)
    by_key = {}
    for i, step in enumerate(primary["steps"]):
        by_key.setdefault((step["actor"], step["name"]), []).append(primary_stages.get(str(i)))
    out, count = {}, {}
    for i, step in enumerate(alternate["steps"]):
        key = (step["actor"], step["name"])
        k = count[key] = count.get(key, 0) + 1
        stages = by_key.get(key, [])
        stage = stages[k - 1] if k <= len(stages) else (stages[0] if stages and len(set(stages)) == 1 else None)
        if stage is not None:
            out[str(i)] = stage
    return out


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
