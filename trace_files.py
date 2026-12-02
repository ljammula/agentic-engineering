"""The step player's data: one `docs/traces/<id>.js` per pattern with a recorded run, and the map from each
trace step to the diagram stage it belongs to (declared as `steps` per stage in `pattern.json` `diagram`: the trace step numbers `n`)."""
import json
from pathlib import Path

PLAYER_FIELDS = ("source", "model", "outcome", "steps")
STEP_FIELDS = ("n", "actor", "name", "system", "input", "output", "tokens", "note")


def load_trace(pattern_dir):
    """The parsed `trace.json` of a pattern folder, or None without one."""
    path = Path(pattern_dir) / "trace.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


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


def escape_script(text):
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def trace_script(pattern_id, trace):
    """The classic script that registers a pattern's player data on window.AE_TRACES."""
    body = escape_script(json.dumps(player_trace(trace), ensure_ascii=False, separators=(",", ":")))
    return f"window.AE_TRACES=window.AE_TRACES||{{}};window.AE_TRACES[{json.dumps(pattern_id)}]={body};\n"
