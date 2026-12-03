"""Capstone: refund desk. One request crosses six seams, each a pattern, and every seam writes a line to the ledger.

    1. routing              the model labels the message refund, stuck_order or invoice; anything but refund goes to a human queue
    2. retrieval            code picks the policy clause by keyword from POLICY; its id travels with the proposal
    3. structured outputs   the model proposes {order_id, amount, clause_id, reason}; code validates the types, one retry, then stop
    4. guardrails           code checks the order exists, the amount is within what was paid, and the clause is the retrieved one
    5. reflection           a critic answers PASS or FAIL against the clause text; FAIL gives one revision (3 and 4 again), then escalates
    6. human in the loop    above APPROVAL_OVER an injected `approve` decides; at or below it code records the refund

`run` takes any `complete(system, prompt) -> str` and an `approve(order_id, amount, reason) -> bool`.
"""
import json
import math
import os
import re
import sys

APPROVAL_OVER = 50.00
LABELS = ("refund", "stuck_order", "invoice")
POLICY = {
    "R1": "Goods damaged on arrival: refund up to the full amount paid for the order.",
    "R2": "Late delivery: refund the delivery fee only, never more than the amount paid.",
    "R3": "Wrong item sent: refund up to the full amount paid once the item is returned.",
}
KEYWORDS = {
    "R1": ("broken", "cracked", "damaged"),
    "R2": ("late", "delayed", "delay"),
    "R3": ("wrong item", "different item", "not what i ordered"),
}
MESSAGE = "Order O-1042 arrived with a cracked screen. I paid 89.90 for it, please refund the full amount."
ROUTE_SYSTEM = f"Label the customer message with exactly one word: {', '.join(LABELS)}. Reply with the label only."
PROPOSE_SYSTEM = (
    "You propose a refund. Reply with JSON only, shaped exactly as "
    '{"order_id": "O-<digits>", "amount": <number>, "clause_id": <the policy clause id given>, "reason": <one sentence>}.'
)
CRITIC_SYSTEM = (
    "You check a refund proposal against one policy clause. Reply PASS if the proposal follows the clause, "
    "otherwise FAIL followed by a colon and one sentence why."
)
KEYS = {"order_id", "amount", "clause_id", "reason"}


class Stop(ValueError):
    """The request ended at a seam; the message is the final line."""


class OrderStore:
    """The orders and the refunds recorded on them. The in-memory version is enough for the example."""

    def __init__(self, paid_by_order):
        self.paid = dict(paid_by_order)
        self.refunds = []

    def paid_total(self, order_id):
        return self.paid.get(order_id)

    def record_refund(self, order_id, amount):
        self.refunds.append((order_id, amount))


def route(complete, message, ledger):
    """Seam 1: the model's label, or a Stop into the human queue."""
    words = complete(ROUTE_SYSTEM, message).strip().lower().split()
    label = words[0].strip(".,:;\"'") if words else ""
    ledger.append(f"1 routing: {label or 'no label'}")
    if label != "refund":
        raise Stop(f"HUMAN_QUEUE {label if label in LABELS else 'unrecognised'}")


def retrieve(message, ledger):
    """Seam 2: the clause id whose keyword is in the message as whole words, or a Stop into the human queue."""
    text = message.lower()
    for clause_id, words in KEYWORDS.items():
        if any(re.search(rf"\b{re.escape(w)}\b", text) for w in words):  # "late" must not match "chocolate"
            ledger.append(f"2 retrieval: clause {clause_id}")
            return clause_id
    ledger.append("2 retrieval: no clause matched")
    raise Stop("HUMAN_QUEUE no policy clause")


def parse_proposal(reply):
    """Seam 3: the validated proposal dict, or ValueError naming what is wrong."""
    start, end = reply.find("{"), reply.rfind("}")
    if start < 0 or end < start:
        raise ValueError("no JSON object in the reply")
    try:
        proposal = json.loads(reply[start:end + 1])
    except json.JSONDecodeError as err:
        raise ValueError(f"not JSON: {err}") from err
    if not isinstance(proposal, dict) or set(proposal) != KEYS:
        raise ValueError(f"keys must be exactly {sorted(KEYS)}")
    amount = proposal["amount"]
    if isinstance(amount, bool) or not isinstance(amount, (int, float)) or not math.isfinite(amount) or amount <= 0:
        raise ValueError("amount must be a finite positive number")
    if any(not isinstance(proposal[k], str) or not proposal[k].strip() for k in ("order_id", "clause_id", "reason")):
        raise ValueError("order_id, clause_id and reason must be non-empty text")
    return {**proposal, "amount": round(float(amount), 2)}


def propose(complete, prompt, ledger):
    """Seam 3: one model call and one retry carrying the validation error, then a Stop."""
    error = ""
    for attempt in (1, 2):
        retry = f"\nYour last reply was refused: {error}. Reply again." if error else ""
        try:
            proposal = parse_proposal(complete(PROPOSE_SYSTEM, prompt + retry))
        except ValueError as err:
            error = str(err)
            ledger.append(f"3 structured outputs: attempt {attempt} refused: {error}")
            continue
        ledger.append(f"3 structured outputs: {proposal['order_id']} {proposal['amount']:.2f} {proposal['clause_id']}")
        return proposal
    raise Stop(f"STOPPED invalid proposal: {error}")


def guard(proposal, orders, clause_id, ledger):
    """Seam 4: a Stop unless the order exists, the amount is within what was paid and the clause is the retrieved one."""
    paid = orders.paid_total(proposal["order_id"])
    if paid is None:
        problem = f"unknown order {proposal['order_id']}"
    elif proposal["amount"] > paid:
        problem = f"amount {proposal['amount']:.2f} is over the {paid:.2f} paid"
    elif proposal["clause_id"] != clause_id or clause_id not in POLICY:
        problem = f"clause {proposal['clause_id']} is not the retrieved {clause_id}"
    else:
        ledger.append("4 guardrails: allowed")
        return
    ledger.append(f"4 guardrails: refused: {problem}")
    raise Stop(f"REFUSED {problem}")


def critique(complete, proposal, clause_id, ledger):
    """Seam 5: (passed, reason) from the critic reading the clause text and the proposal."""
    prompt = f"Clause {clause_id}: {POLICY[clause_id]}\nProposal: {json.dumps(proposal)}"
    reply = complete(CRITIC_SYSTEM, prompt).strip()
    passed = reply.upper().startswith("PASS")
    reason = reply.split(":", 1)[1].strip() if ":" in reply else reply
    ledger.append("5 reflection: PASS" if passed else f"5 reflection: FAIL: {reason}")
    return passed, reason


def checked_proposal(complete, message, clause_id, orders, ledger):
    """Seams 3 to 5: a proposal that passed the guard and the critic; a revision after one FAIL, then escalate."""
    prompt = f"Message: {message}\nPolicy clause {clause_id}: {POLICY[clause_id]}"
    for revision in (False, True):
        proposal = propose(complete, prompt, ledger)
        guard(proposal, orders, clause_id, ledger)
        passed, reason = critique(complete, proposal, clause_id, ledger)
        if passed:
            return proposal
        prompt += f"\nThe critic rejected the last proposal: {reason}"
    raise Stop(f"ESCALATED critic failed twice: {reason}")


def release(proposal, orders, approve, ledger):
    """Seam 6: record the refund at or below the threshold, above it only when `approve` says yes."""
    order_id, amount = proposal["order_id"], proposal["amount"]
    if amount > APPROVAL_OVER and not approve(order_id, amount, proposal["reason"]):
        ledger.append(f"6 human in the loop: no approval for {amount:.2f}")
        return f"NEEDS_APPROVAL refund {order_id} {amount:.2f}"
    orders.record_refund(order_id, amount)
    ledger.append("6 human in the loop: " + ("approved" if amount > APPROVAL_OVER else "under the threshold"))
    return f"REFUNDED refund {order_id} {amount:.2f}"


def run(complete, message, orders, approve, ledger):
    """The final line for one request; every seam appends to `ledger`."""
    try:
        route(complete, message, ledger)
        clause_id = retrieve(message, ledger)
        proposal = checked_proposal(complete, message, clause_id, orders, ledger)
        return release(proposal, orders, approve, ledger)
    except Stop as stop:
        return str(stop)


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
    store, log = OrderStore({"O-1042": 89.90, "O-2001": 19.99}), []
    final = run(_model_complete(), sys.argv[1] if len(sys.argv) > 1 else MESSAGE, store, lambda *_: False, log)
    print("\n".join(log))
    print(final)
    assert all(amount <= APPROVAL_OVER for _, amount in store.refunds), "a refund above the threshold was recorded without approval"
