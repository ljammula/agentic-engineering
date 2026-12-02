"""The "diagrams valid" check: each pattern's `diagram` assigns an actor to exactly the stages its `flow` has, and an
optional `steps` list per stage gives the numbers (`n`) of the trace steps that belong to it."""
import json
from pathlib import Path

from diagram import ACTORS, stages

MAX_VERB = 80  # longer labels would not fit a node


def check_stage_entry(label, key, entry, trace_numbers):
    """Problems of one stage entry: `{"actor": ...}` plus optional `steps`, each a step number (`n`) in the pattern's trace."""
    if not isinstance(entry, dict) or "actor" not in entry or set(entry) - {"actor", "steps"}:
        return [f"{label}: stage {key} must be {{\"actor\": ..., \"steps\": [...]}} (steps optional) and nothing else"]
    problems = []
    if entry["actor"] not in ACTORS:
        problems.append(f"{label}: stage {key} actor {entry['actor']!r} is not one of {', '.join(ACTORS)}")
    steps = entry.get("steps")
    if steps is None:
        return problems
    if not isinstance(steps, list) or not steps or not all(type(n) is int for n in steps):
        return problems + [f"{label}: stage {key} steps must be a non-empty list of step numbers (integers)"]
    if trace_numbers is None:
        return problems + [f"{label}: stage {key} has steps but the pattern has no trace.json"]
    return problems + [f"{label}: stage {key} step {n} is not a step number in trace.json" for n in steps if n not in trace_numbers]


def check_step_owners(label, diagram):
    """A step number may belong to one stage only."""
    owners = {}
    for key in sorted(diagram):
        entry = diagram[key]
        for n in entry.get("steps", []) if isinstance(entry, dict) and isinstance(entry.get("steps"), list) else []:
            owners.setdefault(n, []).append(key)
    return [f"{label}: step {n} is in stages {', '.join(ks)}; it may be in one" for n, ks in owners.items() if len(set(ks)) > 1]


def check_pattern_diagram(pid, pattern, trace_numbers=None):
    """`trace_numbers`: the step numbers of the pattern's trace, or None when it has no trace."""
    label = f"diagram {pid}"
    flow, diagram = pattern.get("flow"), pattern.get("diagram")
    if not isinstance(flow, list) or not all(isinstance(line, str) for line in flow):
        return [f"{label}: flow must be a list of lines"]
    if not isinstance(diagram, dict):
        return [f"{label}: missing diagram"]
    parsed = stages(flow)
    numbers = [s["n"] for s in parsed]
    if not numbers:
        return [f"{label}: flow has no stages"]
    problems = [
        f"{label}: stage {s['n']} label is {len(s['verb'])} characters, over {MAX_VERB}"
        for s in parsed if len(s["verb"]) > MAX_VERB
    ]
    if numbers != list(range(1, len(numbers) + 1)):
        problems.append(f"{label}: stage numbers {numbers} are not 1..{len(numbers)} in order")
    want, have = {str(n) for n in numbers}, set(diagram)
    for key in sorted(want - have, key=int):
        problems.append(f"{label}: stage {key} has no actor")
    for key in sorted(have - want):
        problems.append(f"{label}: diagram key {key!r} is not a stage of the flow")
    for key in sorted(want & have, key=int):
        problems += check_stage_entry(label, key, diagram[key], trace_numbers)
    return problems + check_step_owners(label, diagram)


def trace_step_numbers(pattern_dir):
    """The set of step numbers (`n`) in patterns/<id>/trace.json, or None without a readable trace."""
    try:
        trace = json.loads((pattern_dir / "trace.json").read_text(encoding="utf-8"))
        return {s["n"] for s in trace["steps"]}
    except (OSError, ValueError, KeyError, TypeError):
        return None


def check_diagrams(root):
    problems = []
    for path in sorted((Path(root) / "patterns").glob("*/pattern.json")):
        try:
            pattern = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue  # check_patterns names an unreadable file
        if isinstance(pattern, dict):
            problems += check_pattern_diagram(path.parent.name, pattern, trace_step_numbers(path.parent))
    return problems
