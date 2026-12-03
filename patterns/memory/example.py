"""Memory: read the ledger for the subject before proposing.

    1. read ledger  code reads the earlier proposals on this subject (and how each ended)
    2. include      the entries go into the prompt; the model picks an action as JSON
    3. check        code blocks an action the ledger shows a person already rejected

Without the ledger the model cannot know a refund on order 1042 was refused, so it proposes it again.
`run` takes any `complete(system, prompt) -> str`, so it works with any model.
"""
import json
import os
import sys

ACTIONS = ("propose_refund", "explain_policy", "escalate")

SYSTEM = (
    "You handle a customer's request about one order. Earlier proposals on this order are listed with their "
    "outcomes; do not repeat one that was rejected. Choose one action: propose_refund, explain_policy or "
    "escalate. Reply with JSON only, shaped exactly as "
    '{"action": "<propose_refund|explain_policy|escalate>", "reason": "<one sentence>"}.'
)


class GuardError(ValueError):
    """The model's output is not something the code will act on."""


class Ledger:
    """What happened to earlier proposals, by subject. This one is in memory; a real one is a store."""

    def __init__(self, entries=None):
        self.entries = {subject: list(items) for subject, items in (entries or {}).items()}

    def read(self, subject):
        return list(self.entries.get(subject, []))

    def append(self, subject, proposal, outcome, note=""):
        self.entries.setdefault(subject, []).append({"proposal": proposal, "outcome": outcome, "note": note})


def seeded_ledger():
    ledger = Ledger()
    ledger.append("order 1042", "propose_refund", "rejected", "outside the 30-day window")
    return ledger


def format_entries(entries):
    if not entries:
        return "none"
    return "\n".join(f"- {e['proposal']}: {e['outcome']} ({e['note']})" for e in entries)


def parse_action(reply):
    """Return (action, reason) from the model's JSON, or raise GuardError."""
    start = reply.find("{")
    try:
        value, _ = json.JSONDecoder().raw_decode(reply[start:]) if start != -1 else (None, 0)
    except json.JSONDecodeError:
        value = None
    if not isinstance(value, dict) or value.get("action") not in ACTIONS:
        raise GuardError(f"not a valid action: {reply.strip()[:80]!r}")
    return value["action"], str(value.get("reason", ""))


def rejected_actions(entries):
    return {e["proposal"] for e in entries if e["outcome"] == "rejected"}


def run(complete, ledger, subject, request):
    """Return {"status": "ok"|"blocked", "action", "reason", "earlier"}; a blocked result has action None."""
    earlier = ledger.read(subject)
    prompt = f"Subject: {subject}\nEarlier proposals:\n{format_entries(earlier)}\nCustomer request: {request}"
    action, reason = parse_action(complete(SYSTEM, prompt))
    if action in rejected_actions(earlier):
        return {"status": "blocked", "action": None, "reason": f"{action} was already rejected", "earlier": earlier}
    return {"status": "ok", "action": action, "reason": reason, "earlier": earlier}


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
    subject = "order 1042"
    ask = sys.argv[1] if len(sys.argv) > 1 else "I want my money back for order 1042, it arrived two months ago."
    result = run(_model_complete(), seeded_ledger(), subject, ask)
    earlier = result["earlier"]
    print(f"ledger: {len(earlier)} earlier proposal on {subject} ({earlier[0]['outcome']})")
    print(f"action: {result['action']}" if result["status"] == "ok" else f"blocked: {result['reason']}")
    assert result["action"] not in rejected_actions(earlier), "repeated a rejected action"
