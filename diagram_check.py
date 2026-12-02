"""The "diagrams valid" check: each pattern's `diagram` assigns an actor to exactly the stages its `flow` has."""
import json
from pathlib import Path

from diagram import ACTORS, stages

MAX_VERB = 80  # longer labels would not fit a node


def check_pattern_diagram(pid, pattern):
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
        entry = diagram[key]
        actor = entry.get("actor") if isinstance(entry, dict) else None
        if not isinstance(entry, dict) or set(entry) != {"actor"}:
            problems.append(f"{label}: stage {key} must be {{\"actor\": ...}} and nothing else")
        elif actor not in ACTORS:
            problems.append(f"{label}: stage {key} actor {actor!r} is not one of {', '.join(ACTORS)}")
    return problems


def check_diagrams(root):
    problems = []
    for path in sorted((Path(root) / "patterns").glob("*/pattern.json")):
        try:
            pattern = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue  # check_patterns names an unreadable file
        if isinstance(pattern, dict):
            problems += check_pattern_diagram(path.parent.name, pattern)
    return problems
