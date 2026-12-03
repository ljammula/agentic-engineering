"""Planning: the plan names reads only, and the whole plan is validated before any read runs.

    1. write plan  the model returns a JSON array of read names; it never writes arguments
    2. validate    code checks the whole plan: non-empty, no duplicates, at most MAX_STEPS, every name in READS;
                   one bad name refuses the whole plan before any read has run
    3. run reads   code runs the reads in plan order with the order id it bound from the task, then one model
                   call writes the finding from the evidence

`run` takes any `complete(system, prompt) -> str`, so it works with any model.
"""
import json
import os
import sys

MAX_STEPS = 4
READ_NAMES = ("read_order", "read_timeline", "read_carrier_status")
PLAN_SYSTEM = (
    "You investigate a stuck order. Plan which reads to run, in order. You may name only these reads: "
    "read_order (the order record), read_timeline (the order's event history), read_carrier_status "
    "(the carrier's latest scan). Each read already knows the order id; you never write arguments. "
    'Reply with a JSON array of read names only, e.g. ["read_order", "read_timeline"].'
)
FINDING_SYSTEM = (
    "You write the finding for a stuck order: one or two sentences saying where it is stuck and why, "
    "using only the evidence given."
)
TASK = "Order 1042 was paid six days ago and has not shipped. Find out why."
ORDER_ID = "1042"


class PlanRefused(ValueError):
    """The plan is not one the code will run; no read has run."""


class OrderReads:
    """The read-only tools. The in-memory version answers from fixed data and counts its calls."""

    def __init__(self):
        self.calls = []

    def read_order(self, order_id):
        self.calls.append(("read_order", order_id))
        return f"order {order_id}: paid, 1 item, status 'processing', address verified"

    def read_timeline(self, order_id):
        self.calls.append(("read_timeline", order_id))
        return f"order {order_id}: paid day 0; picked day 1; label printed day 1; no carrier pickup since"

    def read_carrier_status(self, order_id):
        self.calls.append(("read_carrier_status", order_id))
        return f"order {order_id}: carrier has no scan for this parcel; pickup missed on day 2"


def parse_plan(reply):
    """Return the plan as a list of strings, or raise PlanRefused."""
    start, end = reply.find("["), reply.rfind("]")
    try:
        plan = json.loads(reply[start:end + 1])
    except json.JSONDecodeError as err:
        raise PlanRefused(f"plan is not a JSON array: {err}") from err
    if not all(isinstance(step, str) for step in plan):
        raise PlanRefused("plan items must be read names, nothing else")
    return plan


def validate_plan(plan, allowed=READ_NAMES, max_steps=MAX_STEPS):
    """Refuse the whole plan on the first problem. Called before any read runs."""
    if not plan:
        raise PlanRefused("plan is empty")
    if len(plan) > max_steps:
        raise PlanRefused(f"plan has {len(plan)} steps; the limit is {max_steps}")
    if len(set(plan)) != len(plan):
        raise PlanRefused("plan repeats a read")
    unknown = [name for name in plan if name not in allowed]
    if unknown:
        raise PlanRefused(f"plan names reads that are not allowed: {unknown}")


def run(complete, task, order_id, reads):
    """Return (plan, finding). The order id is bound here; the model only chooses which reads, in what order."""
    plan = parse_plan(complete(PLAN_SYSTEM, task))
    validate_plan(plan)
    evidence = [getattr(reads, name)(order_id) for name in plan]
    finding = complete(FINDING_SYSTEM, task + "\nEvidence:\n" + "\n".join(evidence)).strip()
    return plan, finding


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
    store = OrderReads()
    chosen, answer = run(_model_complete(), sys.argv[1] if len(sys.argv) > 1 else TASK, ORDER_ID, store)
    print("plan: " + ", ".join(chosen))
    print(f"ran {len(store.calls)} reads")
    print(f"finding: {answer}")
    assert len(store.calls) == len(chosen) and all(name in READ_NAMES for name, _ in store.calls)
    assert all(order_id == ORDER_ID for _, order_id in store.calls)
