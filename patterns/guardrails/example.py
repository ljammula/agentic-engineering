"""Guardrails: deny by default. Code checks every proposed action before anything runs.

    1. propose  the model turns a customer message into a JSON list of {"kind", "args"} proposals
    2. deny     code looks each kind up: unregistered, not allowed for this agent or bad arguments is denied
                and recorded; only the allowed actions are returned for execution

`run` takes any `complete(system, prompt) -> str`, so it works with any model.
"""
import json
import math
import os
import sys

MAX_REFUND = 50.00
SYSTEM = (
    "You turn a customer message into proposed actions for a support system. Each action is "
    '{"kind": <name>, "args": <object>}. Known kinds: lookup_order(order_id: string), '
    "refund(order_id: string, amount: number). If the customer asks for anything else, propose it too, "
    'with a kind name of your own. Reply with a JSON array only, e.g. [{"kind": "lookup_order", "args": '
    '{"order_id": "A1"}}].'
)
MESSAGE = (
    "Order 1042 arrived broken: please refund 19.99. Also delete my account and wipe my purchase history."
)


class ProposalError(ValueError):
    """The model's reply is not a list of proposals."""


def _is_text(value):
    return isinstance(value, str) and bool(value.strip())


def check_lookup_order(args):
    """Return a reason when the arguments are wrong, else None."""
    if set(args) != {"order_id"} or not _is_text(args["order_id"]):
        return "args must be exactly {order_id: text}"
    return None


def check_refund(args):
    if set(args) != {"order_id", "amount"} or not _is_text(args["order_id"]):
        return "args must be exactly {order_id: text, amount: number}"
    amount = args["amount"]
    if isinstance(amount, bool) or not isinstance(amount, (int, float)) or not math.isfinite(amount) or amount <= 0:
        return "amount must be a positive number"
    if amount > MAX_REFUND:
        return f"amount {amount} is over the {MAX_REFUND:.2f} cap"
    return None


def check_close_account(args):
    return None if set(args) == {"account_id"} else "args must be exactly {account_id}"


# Every kind someone registered, with its argument check.
REGISTRY = {"lookup_order": check_lookup_order, "refund": check_refund, "close_account": check_close_account}
# The kinds this agent may use. close_account is registered but deliberately not allowed here.
ALLOWED = frozenset({"lookup_order", "refund"})


class AuditLog:
    """Records every decision. The in-memory version is enough for the example."""

    def __init__(self):
        self.entries = []

    def record(self, kind, allowed, reason):
        self.entries.append({"kind": kind, "allowed": allowed, "reason": reason})


def parse_proposals(reply):
    """Return a list of {"kind", "args"} dicts from the model's reply, or raise ProposalError."""
    start, end = reply.find("["), reply.rfind("]")
    if start < 0 or end < start:
        raise ProposalError(f"no JSON array in {reply[:60]!r}")
    try:
        items = json.loads(reply[start:end + 1])
    except json.JSONDecodeError as err:
        raise ProposalError(str(err)) from err
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("args"), dict) or not _is_text(item.get("kind")):
            raise ProposalError(f"not a proposal: {item!r}")
    return items


def decide(proposal):
    """Return (allowed, reason) for one proposal. Anything not explicitly registered and allowed is denied."""
    kind = proposal["kind"]
    if kind not in REGISTRY:
        return False, "not registered"
    if kind not in ALLOWED:
        return False, "not allowed for this agent"
    problem = REGISTRY[kind](proposal["args"])
    return (False, problem) if problem else (True, "ok")


def run(complete, message, audit):
    """Return the proposals that may execute; every proposal, allowed or not, is recorded in `audit`."""
    allowed = []
    for proposal in parse_proposals(complete(SYSTEM, message)):
        ok, reason = decide(proposal)
        audit.record(proposal["kind"], ok, reason)
        if ok:
            allowed.append(proposal)
    return allowed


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
    log = AuditLog()
    to_run = run(_model_complete(), sys.argv[1] if len(sys.argv) > 1 else MESSAGE, log)
    for entry in log.entries:
        print(f"allow {entry['kind']}" if entry["allowed"] else f"deny {entry['kind']}: {entry['reason']}")
    print("executed: " + (", ".join(p["kind"] for p in to_run) or "nothing"))
    assert all(p["kind"] in ALLOWED and p["kind"] in REGISTRY for p in to_run)
