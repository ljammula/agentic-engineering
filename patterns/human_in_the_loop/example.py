"""Human in the loop: the model proposes, a person approves, code re-checks, then the executor runs.

    1. propose           the model turns a customer message into {"order_id", "amount", "reason"}; malformed
                         output is refused before a person sees it
    2. person approves   an Approver decides; a rejection ends the run with nothing executed
    3. re-check          after approval, code checks the order exists, the amount is positive and within what
                         was paid, and the order is not already refunded; a failure refuses despite the approval

The executor records the refund and returns a receipt. `run` takes any `complete(system, prompt) -> str`.
"""
import json
import math
import os
import sys

SYSTEM = (
    "You propose a refund for a customer message. Reply with JSON only, shaped exactly as "
    '{"order_id": <string>, "amount": <number>, "reason": <one sentence>}.'
)
MESSAGE = "Order 1042 arrived with a cracked screen. Please refund the 19.99 I paid for the screen protector."


class Refused(ValueError):
    """The refund did not run; the message says which step refused it."""


class OrderStore:
    """The orders the executor works on. The in-memory version is enough for the example."""

    def __init__(self, orders):
        self.orders = {order_id: {"paid": paid, "refunded": False} for order_id, paid in orders.items()}

    def get(self, order_id):
        return self.orders.get(order_id)

    def refund(self, order_id, amount):
        self.orders[order_id]["refunded"] = True
        return f"executed refund {order_id} {amount:.2f}"


class ScriptedApprover:
    """Approves or rejects without asking anyone; for the demo and the tests."""

    def __init__(self, decision):
        self.decision = decision
        self.seen = []

    def approve(self, proposal):
        self.seen.append(proposal)
        print(f"person: {'approved' if self.decision else 'rejected'} (scripted)")
        return self.decision


class StdinApprover:
    """Shows the proposal and reads y/n from standard input."""

    def approve(self, proposal):
        print(f"proposal: refund {proposal['amount']:.2f} on order {proposal['order_id']}: {proposal['reason']}")
        return input("approve? [y/N] ").strip().lower() == "y"


def parse_proposal(reply):
    """Return a typed proposal from the model's reply, or raise Refused before anyone is asked."""
    start, end = reply.find("{"), reply.rfind("}")
    try:
        data = json.loads(reply[start:end + 1])
    except json.JSONDecodeError as err:
        raise Refused(f"proposal is not JSON: {err}") from err
    order_id, amount, reason = data.get("order_id"), data.get("amount"), data.get("reason")
    if not isinstance(order_id, str) or not order_id.strip():
        raise Refused("proposal has no order_id")
    if isinstance(amount, bool) or not isinstance(amount, (int, float)) or not math.isfinite(amount):
        raise Refused("proposal amount is not a finite number")
    return {"order_id": order_id.strip(), "amount": float(amount), "reason": str(reason or "")}


def recheck(proposal, store):
    """Check the proposal against the order as it is now; raise Refused when it no longer holds."""
    order = store.get(proposal["order_id"])
    if order is None:
        raise Refused(f"order {proposal['order_id']} does not exist")
    if order["refunded"]:
        raise Refused(f"order {proposal['order_id']} is already refunded")
    if proposal["amount"] <= 0 or proposal["amount"] > order["paid"]:
        raise Refused(f"amount {proposal['amount']:.2f} is not within the {order['paid']:.2f} paid")


def run(complete, message, approver, store):
    """Return the receipt line; raise Refused when the proposal is malformed, rejected or fails the re-check."""
    proposal = parse_proposal(complete(SYSTEM, message))
    if not approver.approve(proposal):
        raise Refused("a person rejected the proposal")
    recheck(proposal, store)
    return store.refund(proposal["order_id"], proposal["amount"])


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
    interactive = "--interactive" in sys.argv or os.environ.get("AE_APPROVER") == "stdin"
    orders = OrderStore({"1042": 59.99})
    chosen = StdinApprover() if interactive else ScriptedApprover(True)
    receipt = run(_model_complete(), MESSAGE, chosen, orders)
    print(receipt)
    assert receipt.startswith("executed refund 1042 ") and orders.get("1042")["refunded"]
