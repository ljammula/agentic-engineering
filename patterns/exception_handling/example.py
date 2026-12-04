"""Exception handling and recovery: every fault is classified in code and the task always ends released.

    1. classify  a failed step is a timeout (the read tool), bad JSON (the model's reply is not the
                 finding it was asked for) or a model error (the call raised); code decides which
    2. escalate  code records the fault on the escalation list for a person and releases the claim;
                 there is no retry loop, and the model is never asked what to do about a fault

`run_task` claims a task, reads the order, asks the model for a finding and ends either done or escalated;
in both cases the claim is released. `run` takes any `complete(system, prompt) -> str`, so it works with any model.
"""
import json
import os
import sys

FAULTS = ("timeout", "bad JSON", "model error")
SYSTEM = (
    "You write the finding for a stuck order from its record. Reply with JSON only: "
    '{"cause": <one sentence>, "next_step": <one sentence>}.'
)
ORDERS = {
    "T1": {"order_id": "1042", "status": "paid", "courier": None, "days_since_payment": 6},
    "T2": {"order_id": "1043", "status": "paid", "courier": None, "days_since_payment": 4},
}
SLOW_READS = frozenset({"T2"})  # the order service does not answer for these tasks


class ReplyError(ValueError):
    """The model's reply is not a finding."""


class ModelError(RuntimeError):
    """The model call raised."""


class Board:
    """Which tasks are claimed, and what was escalated for a person. In memory for the example."""

    def __init__(self):
        self.claimed = set()
        self.escalations = []
        self.findings = {}

    def claim(self, task_id):
        self.claimed.add(task_id)

    def release(self, task_id):
        self.claimed.discard(task_id)

    def escalate(self, task_id, fault, detail):
        self.escalations.append({"task": task_id, "fault": fault, "detail": detail})


def read_order(task_id):
    """The read tool. Raises TimeoutError when the order service does not answer."""
    if task_id in SLOW_READS:
        raise TimeoutError("order service did not answer in 5s")
    return ORDERS[task_id]


def parse_finding(reply):
    """Return {"cause", "next_step"} from the top-level JSON object in the model's reply, or raise ReplyError.

    An array reply is bad JSON, even when it holds a valid finding."""
    start, end = reply.find("{"), reply.rfind("}")
    if start < 0 or end < start:
        raise ReplyError(f"no JSON object in {reply[:60]!r}")
    if "[" in reply[:start]:  # a top-level array (even one holding the object) is not the finding
        raise ReplyError(f"not a top-level object: {reply[:60]!r}")
    try:
        finding = json.loads(reply[start:end + 1])
    except json.JSONDecodeError as err:
        raise ReplyError(str(err)) from err
    if not isinstance(finding, dict) or set(finding) != {"cause", "next_step"}:
        raise ReplyError(f"not a finding: {finding!r}")
    if not all(isinstance(v, str) and v.strip() for v in finding.values()):
        raise ReplyError(f"empty field in {finding!r}")
    return finding


def classify(error):
    """Name the fault: timeout, bad JSON or model error. Anything else is 'unclassified' and still escalates."""
    if isinstance(error, TimeoutError):
        return "timeout"
    if isinstance(error, ReplyError):
        return "bad JSON"
    if isinstance(error, ModelError):
        return "model error"
    return "unclassified"


def _ask(complete, record):
    try:
        return complete(SYSTEM, json.dumps(record))
    except Exception as err:
        raise ModelError(str(err)) from err


def run_task(complete, read, board, task_id):
    """Claim the task, read, ask, record. Return "done" or "escalated <fault>"; the claim is always released."""
    board.claim(task_id)
    try:
        board.findings[task_id] = parse_finding(_ask(complete, read(task_id)))
        return "done"
    except Exception as err:
        fault = classify(err)
        board.escalate(task_id, fault, str(err))
        return f"escalated {fault}"
    finally:
        board.release(task_id)


def run(complete, read, board, task_ids):
    """Run each task in turn; return {task id: outcome}. One fault never stops the next task."""
    return {task_id: run_task(complete, read, board, task_id) for task_id in task_ids}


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
    board = Board()
    outcomes = run(_model_complete(), read_order, board, ["T1", "T2"])
    for task_id, outcome in outcomes.items():
        print(f"task {task_id}: {outcome}")
    print("claimed after: " + (", ".join(sorted(board.claimed)) or "none"))
    assert not board.claimed
    assert {e["task"] for e in board.escalations} == {t for t, o in outcomes.items() if o.startswith("escalated")}
