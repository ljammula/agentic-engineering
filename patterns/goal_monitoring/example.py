"""Goal setting and monitoring: an executed action gets a goal and a deadline; at the deadline code reads the order.

    0. validate               code checks every proposed action (known kind, order exists) before any runs;
                              an invalid one is recorded as rejected and never executed
    1. set goal and deadline  after code executes a proposed action, it records the goal that action has
                              (assign_courier: the order has a courier) and a deadline; an action with no
                              readable goal (cancel_order) is recorded as no_goal at once
    2. read order             at the deadline code reads the order from the store; the model is not asked
    3. record met | missed    code compares the read with the goal and records the outcome

`run` takes any `complete(system, prompt) -> str`, so it works with any model.
"""
import json
import os
import sys

DEADLINE_SECONDS = 600
SYSTEM = (
    "You turn a dispatcher's message into proposed actions. Each action is "
    '{"kind": <name>, "order_id": <string>}. Known kinds: assign_courier, cancel_order. '
    'Reply with a JSON array only, e.g. [{"kind": "assign_courier", "order_id": "A1"}].'
)
MESSAGE = "Orders 1001 and 1002 are paid and have no courier: assign one to each. Also cancel order 1003."
KINDS = ("assign_courier", "cancel_order")


class ProposalError(ValueError):
    """The model's reply is not a list of known actions."""


class Clock:
    """The example's clock: time moves only when `advance` is called."""

    def __init__(self, now=0):
        self.t = now

    def now(self):
        return self.t

    def advance(self, seconds):
        self.t += seconds


class OrderStore:
    """Orders in memory. A courier is assigned unless the dispatch for that order is down (a silent failure)."""

    def __init__(self, orders, dispatch_down=()):
        self.orders = {oid: {"status": "paid", "courier": None, **fields} for oid, fields in orders.items()}
        self.dispatch_down = set(dispatch_down)

    def assign_courier(self, order_id):
        if order_id not in self.dispatch_down:
            self.orders[order_id]["courier"] = "courier-" + order_id

    def cancel_order(self, order_id):
        self.orders[order_id]["status"] = "cancelled"

    def has_order(self, order_id):
        return order_id in self.orders

    def read_order(self, order_id):
        return dict(self.orders[order_id])


def parse_actions(reply):
    """Return a list of {"kind", "order_id"} dicts of text values, or raise ProposalError.

    Whether the kind is known and the order exists is decided later, per action, by `rejection`.
    """
    start, end = reply.find("["), reply.rfind("]")
    if start < 0 or end < start:
        raise ProposalError(f"no JSON array in {reply[:60]!r}")
    try:
        items = json.loads(reply[start:end + 1])
    except json.JSONDecodeError as err:
        raise ProposalError(str(err)) from err
    if not isinstance(items, list):
        raise ProposalError("not a list")
    for item in items:
        ok = isinstance(item, dict) and set(item) == {"kind", "order_id"} and isinstance(item["kind"], str)
        if not ok or not isinstance(item["order_id"], str) or not item["order_id"].strip():
            raise ProposalError(f"not an action: {item!r}")
    return items


def courier_assigned(order):
    return order["courier"] is not None


# The goal of each kind: a check on a later read of the order. A kind with no entry has no goal.
GOALS = {"assign_courier": courier_assigned}


def rejection(action, store):
    """Return the reason an action must not run, or None."""
    if action["kind"] not in KINDS:
        return "unknown kind"
    if not store.has_order(action["order_id"]):
        return "unknown order"
    return None


def execute_and_set_goals(actions, store, clock, outcomes):
    """Validate every action first, then execute the valid ones and set their goals. Return the pending goals.

    An invalid action is recorded as outcome "rejected" with its reason and never executed.
    """
    goals = []
    valid = []
    for action in actions:
        reason = rejection(action, store)
        if reason:
            outcomes.append({**action, "outcome": "rejected", "reason": reason})
        else:
            valid.append(action)
    for action in valid:
        getattr(store, action["kind"])(action["order_id"])
        if action["kind"] in GOALS:
            goals.append({**action, "due": clock.now() + DEADLINE_SECONDS})
        else:
            outcomes.append({**action, "outcome": "no_goal"})
    return goals


def sweep(goals, store, clock, outcomes):
    """Read the order of every goal that is due and record met or missed. Return the goals still pending."""
    pending = []
    for goal in goals:
        if goal["due"] > clock.now():
            pending.append(goal)
            continue
        met = GOALS[goal["kind"]](store.read_order(goal["order_id"]))
        outcomes.append({"kind": goal["kind"], "order_id": goal["order_id"], "outcome": "met" if met else "missed"})
    return pending


def run(complete, message, store, clock, outcomes):
    """Execute the proposed actions and set their goals. Return the pending goals; call `sweep` at the deadline."""
    return execute_and_set_goals(parse_actions(complete(SYSTEM, message)), store, clock, outcomes)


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
    clock, outcomes = Clock(), []
    store = OrderStore({"1001": {}, "1002": {}, "1003": {}}, dispatch_down={"1002"})
    goals = run(_model_complete(), MESSAGE, store, clock, outcomes)
    for goal in goals:
        print(f"goal set: {goal['kind']} {goal['order_id']} by +{goal['due'] // 60}m")
    clock.advance(DEADLINE_SECONDS)
    left = sweep(goals, store, clock, outcomes)
    for row in outcomes:
        print(f"outcome: {row['kind']} {row['order_id']} {row['outcome']}")
    assert not left
    assert len(outcomes) == len(goals) + sum(1 for o in outcomes if o["outcome"] in ("no_goal", "rejected"))
    assert all(o["outcome"] in ("met", "missed", "no_goal", "rejected") for o in outcomes)
