"""Reasoning: ask a refund near the limit three times at once; code accepts it only when all three agree.

    1. sample  three answers to one refund decision, asked at once; each is JSON {"action", "amount"}.
               Only an order total within NEAR_FRACTION of REFUND_LIMIT gets three samples; any other
               gets one decide call and no vote
    2. compare code normalises each answer (action lower-cased and checked, amount finite, rounded to
               cents, and within policy: approve needs 0 < amount <= the order total, deny needs
               amount 0); all three equal is an agreement. Anything else (a different answer, an
               unreadable one, a sample whose call raised) is a split: status "split", fault
               "split_vote", decision None. It goes to a person: no majority, no re-ask, no guess

Unlike self_consistency, which votes and returns the winner, this keeps no winner on a split: the
disagreement itself is the output. `run` takes any `complete(system, prompt) -> str`.
"""
import json
import math
import os
import sys
from concurrent.futures import ThreadPoolExecutor

SAMPLES = 3
REFUND_LIMIT = 500.00
NEAR_FRACTION = 0.2
ORDER_TOTAL = 479.99
ACTIONS = ("approve", "deny")
SYSTEM = (
    "You decide a refund request under this policy: approve a refund of the order total when the item arrived "
    "broken or never arrived and the request is within 30 days; otherwise deny with amount 0. Reply with a JSON "
    'object only, e.g. {"action": "approve", "amount": 12.5}.'
)
TASK = (
    "Order total 479.99. The customer says the laptop arrived with a cracked screen, reported on day 29 "
    "after delivery, with a photo that is dated day 31."
)


def near_limit(order_total):
    """True when the order total is within NEAR_FRACTION of REFUND_LIMIT (the limit itself and above included)."""
    return order_total >= REFUND_LIMIT * (1 - NEAR_FRACTION)


def normalise(reply, order_total):
    """Return (action, cents) for a reply, or None when it is not a readable decision within policy."""
    if not isinstance(reply, str):
        return None
    start, end = reply.find("{"), reply.rfind("}")
    if start < 0 or end < start:
        return None
    try:
        raw = json.loads(reply[start:end + 1])
    except json.JSONDecodeError:
        return None
    if not isinstance(raw, dict):
        return None
    action, amount = raw.get("action"), raw.get("amount")
    if not isinstance(action, str) or action.strip().lower() not in ACTIONS:
        return None
    if isinstance(amount, bool) or not isinstance(amount, (int, float)) or not math.isfinite(amount):
        return None
    action, cents = action.strip().lower(), round(amount * 100)
    if action == "approve" and not 0 < cents <= round(order_total * 100):
        return None
    if action == "deny" and cents != 0:
        return None
    return action, cents


def compare(answers):
    """Return {"status": "agree", "decision": (action, cents)} or a split: {"status": "split", "fault": "split_vote", "decision": None}."""
    first = answers[0]
    if first is not None and all(a == first for a in answers):
        return {"status": "agree", "decision": first}
    return {"status": "split", "fault": "split_vote", "decision": None}


def _ask(complete, prompt, order_total):
    try:
        return normalise(complete(SYSTEM, prompt), order_total)
    except Exception:  # a failed call is an unreadable answer, never a crash
        return None


def run(complete, task, order_total=ORDER_TOTAL):
    """Decide `task` for an order of `order_total`; return {"status", "decision", "answers"} (+ "fault" on a split).

    Near the limit: SAMPLES asks at once and a vote (see `compare`). Otherwise one ask: status "decided" with its
    answer, or the same split when it is unreadable. `answers` holds normalised answers, None if unreadable.
    """
    if not near_limit(order_total):
        answers = [_ask(complete, task, order_total)]
        if answers[0] is None:
            return {"status": "split", "fault": "split_vote", "decision": None, "answers": answers}
        return {"status": "decided", "decision": answers[0], "answers": answers}
    # The harness has no temperature control, so each sample gets a slightly different prompt.
    prompts = [f"{task}\n(Attempt {k} of {SAMPLES})" for k in range(1, SAMPLES + 1)]
    with ThreadPoolExecutor(max_workers=SAMPLES) as pool:
        answers = list(pool.map(lambda prompt: _ask(complete, prompt, order_total), prompts))
    return {**compare(answers), "answers": answers}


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


def _show(answer):
    return "unreadable" if answer is None else f"{answer[0]} {answer[1] / 100:.2f}"


if __name__ == "__main__":
    outcome = run(_model_complete(), sys.argv[1] if len(sys.argv) > 1 else TASK)
    for k, answer in enumerate(outcome["answers"], 1):
        print(f"answer {k}: {_show(answer)}")
    if outcome["status"] == "split":
        print(f"split: person (fault {outcome['fault']})")
    else:
        print(f"{outcome['status'] if outcome['status'] == 'decided' else 'agree'}: {_show(outcome['decision'])}")
    # An agreement is three equal readable answers; a split carries no decision at all.
    assert (outcome["status"] == "agree") == (len(set(outcome["answers"])) == 1 and outcome["answers"][0] is not None and len(outcome["answers"]) == SAMPLES)
    assert (outcome["decision"] is None) == (outcome["status"] == "split")
