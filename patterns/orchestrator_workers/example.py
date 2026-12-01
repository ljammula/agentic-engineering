"""Orchestrator-workers: one call splits the task, parallel calls do the parts, one call combines them.

    1. plan        the orchestrator returns JSON {"subtasks": [...]}
    2. validate    code accepts 1 to 4 non-empty strings, nothing else
    3. work        one worker call per subtask, run concurrently
    4. combine     a synthesizer call merges the worker outputs; code checks the answer names each item asked about

Unlike parallelization, the subtasks are not fixed in code: the model decides how many there are and what they are.
`run` takes any `complete(system, prompt) -> str`, so it works with any model.
"""
import json
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor

MAX_SUBTASKS = 4
PLAN_SYSTEM = (
    "Split the task into independent subtasks, one per item to be examined. Reply with JSON only, "
    'shaped exactly as {"subtasks": [<string>, ...]} with 1 to 4 entries.'
)
WORKER_SYSTEM = "Do the one subtask you are given. Answer in two or three sentences."
SYNTH_SYSTEM = (
    "Combine the findings into one answer of at most five lines of plain text. Name every item the task asks about."
)


class PlanError(ValueError):
    """The orchestrator's plan is not one the code will run."""


class AnswerError(ValueError):
    """The combined answer leaves out an item the task asked about."""


def first_json_object(text):
    """The first {...} block in a reply, parsed; tolerates code fences and a sentence around it."""
    start = text.find("{")
    if start < 0:
        raise PlanError("no JSON object in the plan")
    try:
        value, _ = json.JSONDecoder().raw_decode(text[start:])
    except json.JSONDecodeError as err:
        raise PlanError(f"not JSON: {err}") from err
    return value


def parse_plan(reply):
    """Return the list of subtasks, or raise PlanError."""
    plan = first_json_object(reply)
    subtasks = plan.get("subtasks") if isinstance(plan, dict) else None
    if not isinstance(subtasks, list) or not 1 <= len(subtasks) <= MAX_SUBTASKS:
        raise PlanError(f"subtasks must be a list of 1 to {MAX_SUBTASKS} entries")
    if not all(isinstance(s, str) and s.strip() for s in subtasks):
        raise PlanError("every subtask must be a non-empty string")
    return [s.strip() for s in subtasks]


def run(complete, task, must_name=()):
    """Plan, fan out, combine; return the final answer, which must mention each name in `must_name`."""
    subtasks = parse_plan(complete(PLAN_SYSTEM, task))
    with ThreadPoolExecutor(max_workers=len(subtasks)) as pool:
        findings = list(pool.map(lambda s: complete(WORKER_SYSTEM, s).strip(), subtasks))
    notes = "\n".join(f"{i}. {s}\n   {f}" for i, (s, f) in enumerate(zip(subtasks, findings), 1))
    answer = complete(SYNTH_SYSTEM, f"Task: {task}\n\nFindings:\n{notes}").strip()
    missing = [n for n in must_name if not re.search(re.escape(n), answer, re.IGNORECASE)]
    if missing:
        raise AnswerError(f"the answer does not name: {missing}")
    return answer


def _model_complete():
    """Adapt the repo's model layer (harness/model.py, or model.py beside this file) to complete()."""
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in (here, os.path.join(here, "harness"), os.path.join(here, "..", "..", "harness")):
        if os.path.isfile(os.path.join(candidate, "model.py")):
            sys.path.insert(0, candidate)
            break
    from model import Request, model_from_env

    model = model_from_env()
    return lambda system, prompt: model.complete(Request(system=system, prompt=prompt)).text


if __name__ == "__main__":
    ITEMS = ("PostgreSQL", "SQLite", "Redis")
    TASK = f"Compare {', '.join(ITEMS)} for storing the login sessions of a small web app. Say which fits best."
    print(run(_model_complete(), TASK, must_name=ITEMS))
