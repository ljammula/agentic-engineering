"""Prioritization: code orders the queue and claims the next task; an aging rule stops starvation.

    1. label   the model labels each task's priority (1 urgent, 2 normal, 3 low); code validates every
               label, and a missing or invalid one becomes 3 and is recorded; a reply that is not a JSON
               object labels every task 3 and records every task as rejected (fail closed, no exception)
    2. order   code orders by (priority, arrival) and claims the first task
    3. age     a task passed over N-1 times is overdue and is claimed next, so the task ranked last
               is claimed within N claims however many urgent tasks keep arriving

`run` takes any `complete(system, prompt) -> str`, so it works with any model.
"""
import json
import os
import sys

LOWEST = 3
MAX_CLAIMS = 3  # N: the task ranked last of those waiting from the start is claimed within this many claims
SYSTEM = (
    "You label the priority of support tasks: 1 = urgent, 2 = normal, 3 = low. Reply with a JSON object "
    'only, mapping each task id to its priority number, e.g. {"t1": 2}.'
)
TASKS = {
    "t1": "Customer says the payment page is down for everyone",
    "t2": "Update the footer year on the help site",
    "t3": "Refund for a duplicate charge, customer waiting",
    "t4": "Archive last year's closed tickets",
}


def _label_object(reply):
    """The JSON object in the reply, or {} when there is none (not JSON, or not an object)."""
    start, end = reply.find("{"), reply.rfind("}")
    if start < 0 or end < start:
        return {}
    try:
        raw = json.loads(reply[start:end + 1])
    except json.JSONDecodeError:
        return {}
    return raw if isinstance(raw, dict) else {}


def parse_labels(reply, ids):
    """Return ({id: priority}, [ids whose label was missing or invalid]); an invalid label becomes LOWEST.

    A reply that is not a JSON object has no labels at all: every id becomes LOWEST and is rejected."""
    raw = _label_object(reply if isinstance(reply, str) else "")
    labels, rejected = {}, []
    for task_id in ids:
        value = raw.get(task_id)
        if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= LOWEST:
            labels[task_id] = LOWEST
            rejected.append(task_id)
        else:
            labels[task_id] = value
    return labels, rejected


class PriorityQueue:
    """Claims by (priority, arrival); a task passed over max_claims - 1 times is claimed next."""

    def __init__(self, max_claims=MAX_CLAIMS):
        self.max_claims = max_claims
        self.waiting = []  # entries: {"id", "priority", "arrival", "passed"}
        self._arrivals = 0

    def add(self, task_id, priority):
        self.waiting.append({"id": task_id, "priority": priority, "arrival": self._arrivals, "passed": 0})
        self._arrivals += 1

    def rank(self):
        """The waiting task ids, first to claim first, by priority alone."""
        return [t["id"] for t in sorted(self.waiting, key=lambda t: (t["priority"], t["arrival"]))]

    def claim(self):
        """Return (task_id, "priority" | "aged"), or None when nothing waits."""
        if not self.waiting:
            return None
        overdue = [t for t in self.waiting if t["passed"] >= self.max_claims - 1]
        if overdue:
            # Most passed over first; among equals the lowest priority, so the task ranked last is not left behind.
            chosen = max(overdue, key=lambda t: (t["passed"], t["priority"], t["arrival"]))
            reason = "aged"
        else:
            chosen = min(self.waiting, key=lambda t: (t["priority"], t["arrival"]))
            reason = "priority"
        self.waiting.remove(chosen)
        for task in self.waiting:
            task["passed"] += 1
        return chosen["id"], reason


def run(complete, tasks, claims, urgent_per_claim=1, max_claims=MAX_CLAIMS):
    """Label `tasks` (id -> text), then make `claims` claims while `urgent_per_claim` urgent tasks arrive after each.

    Returns {"labels", "rejected", "claimed": [(id, reason)], "last_ranked", "last_ranked_claim"}.
    """
    prompt = "\n".join(f"{task_id}: {text}" for task_id, text in tasks.items())
    labels, rejected = parse_labels(complete(SYSTEM, prompt), list(tasks))
    queue = PriorityQueue(max_claims)
    for task_id in tasks:
        queue.add(task_id, labels[task_id])
    last_ranked = queue.rank()[-1]
    claimed = []
    for n in range(1, claims + 1):
        got = queue.claim()
        if got is None:
            break
        claimed.append(got)
        for k in range(urgent_per_claim):
            queue.add(f"urgent-{n}.{k + 1}", 1)
    ids = [task_id for task_id, _ in claimed]
    return {
        "labels": labels,
        "rejected": rejected,
        "claimed": claimed,
        "last_ranked": last_ranked,
        "last_ranked_claim": ids.index(last_ranked) + 1 if last_ranked in ids else None,
    }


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
    result = run(_model_complete(), TASKS, claims=6)
    for task_id, label in result["labels"].items():
        print(f"label {task_id}: {label}" + (" (invalid, set to 3)" if task_id in result["rejected"] else ""))
    for n, (task_id, reason) in enumerate(result["claimed"], 1):
        print(f"claim {n}: {task_id} ({reason})")
    print(f"lowest priority {result['last_ranked']} claimed at claim {result['last_ranked_claim']} of {MAX_CLAIMS}")
    assert result["last_ranked_claim"] is not None and result["last_ranked_claim"] <= MAX_CLAIMS
