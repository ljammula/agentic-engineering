"""Reasoning: ask the same decision three times at once; code accepts it only when all three agree.

    1. sample  three answers to one refund decision, asked at once; each is JSON {"action", "amount"}
    2. compare code normalises each answer (action lower-cased and checked, amount rounded to cents);
               all three equal is an agreement, anything else (a different answer or an unreadable
               one) is a split, which goes to a person: no majority, no re-ask, no guess

Unlike self_consistency, which votes and returns the winner, this keeps no winner on a split: the
disagreement itself is the output. `run` takes any `complete(system, prompt) -> str`.
"""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

SAMPLES = 3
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


def normalise(reply):
    """Return (action, cents) for a reply, or None when it is not a readable decision."""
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
    if isinstance(amount, bool) or not isinstance(amount, (int, float)) or amount != amount or amount < 0:
        return None
    return action.strip().lower(), round(amount * 100)


def compare(answers):
    """Return {"status": "agree", "decision": (action, cents)} or {"status": "split", "decision": None}."""
    first = answers[0]
    if first is not None and all(a == first for a in answers):
        return {"status": "agree", "decision": first}
    return {"status": "split", "decision": None}


def run(complete, task):
    """Ask `task` SAMPLES times at once; return {"status", "decision", "answers"} (answers normalised, None if unreadable)."""
    # The harness has no temperature control, so each sample gets a slightly different prompt.
    prompts = [f"{task}\n(Attempt {k} of {SAMPLES})" for k in range(1, SAMPLES + 1)]
    with ThreadPoolExecutor(max_workers=SAMPLES) as pool:
        replies = list(pool.map(lambda prompt: complete(SYSTEM, prompt), prompts))
    answers = [normalise(reply) for reply in replies]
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
    print(f"agree: {_show(outcome['decision'])}" if outcome["status"] == "agree" else "split: person")
    # An agreement is three equal readable answers; a split carries no decision at all.
    assert (outcome["status"] == "agree") == (len(set(outcome["answers"])) == 1 and outcome["answers"][0] is not None)
    assert (outcome["decision"] is None) == (outcome["status"] == "split")
