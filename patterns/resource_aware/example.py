"""Resource-aware optimization: code picks each step's model tier from a spec and stops at a token cap.

    1. pick tier   code looks the step kind up in TIERS; the model never chooses its own tier
    2. check cap   before each step, code compares the tokens spent so far with the cap: at or over it,
                   the task stops for a person and the step is not asked

Steps run in order (extract, decide, draft). The first step always runs, and one step can overshoot the cap.
`complete` returns text only, so tokens are estimated in code as characters / 4 over system, prompt and
reply. `run` takes a `completes` dict mapping each tier to any `complete(system, prompt) -> str`.
"""
import os
import sys

TOKEN_CAP = 600
TIERS = {"extract": "small", "decide": "large", "draft": "small"}  # the spec: step kind -> tier
STEPS = [
    ("extract", "List the order id, the item and the complaint from this message, one per line.", "{ticket}"),
    ("decide", "Reply approve or deny, then one sentence why, for a refund within 30 days of delivery.", "{previous}"),
    ("draft", "Write a two-sentence reply to the customer stating this decision.", "{previous}"),
]
TICKET = "Order 1042 arrived with a cracked screen, delivered 12 days ago. Please refund the 479.99."


def estimate_tokens(*texts):
    """Rough tokens for the given texts: one per four characters, at least one per text."""
    return sum(max(1, -(-len(t) // 4)) for t in texts)


def pick_tier(kind):
    """The tier the spec names for this step kind; an unknown kind is an error, never a guess."""
    if kind not in TIERS:
        raise KeyError(f"no tier in the spec for step kind {kind!r}")
    return TIERS[kind]


def run(completes, ticket, cap=TOKEN_CAP, steps=STEPS):
    """Run the steps in order. Returns {"status": "done" | "stop", "spent", "log", "output", "stopped_before", "fault"}.

    A stop carries the fault "token_cap", so the person sees why the task was escalated.

    `log` has one {"kind", "tier", "tokens", "spent"} per step that ran.
    """
    spent, log, previous, stopped_before = 0, [], ticket, None
    for index, (kind, system, template) in enumerate(steps):
        if index > 0 and spent >= cap:
            stopped_before = kind
            break
        tier = pick_tier(kind)
        prompt = template.format(ticket=ticket, previous=previous)
        reply = completes[tier](system, prompt)
        tokens = estimate_tokens(system, prompt, reply)
        spent += tokens
        log.append({"kind": kind, "tier": tier, "tokens": tokens, "spent": spent})
        previous = reply
    return {
        "status": "stop" if stopped_before else "done",
        "spent": spent,
        "log": log,
        "output": None if stopped_before else previous,
        "stopped_before": stopped_before,
        "fault": "token_cap" if stopped_before else None,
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
    model = _model_complete()  # the adapter takes no model name, so both tiers use the model in AE_MODEL
    outcome = run({"small": model, "large": model}, sys.argv[1] if len(sys.argv) > 1 else TICKET)
    for entry in outcome["log"]:
        print(f"step {entry['kind']} tier={entry['tier']} tokens={entry['tokens']} spent={entry['spent']}")
    if outcome["status"] == "stop":
        print(f"stop: person before {outcome['stopped_before']}, fault {outcome['fault']} (spent {outcome['spent']} of {TOKEN_CAP})")
    else:
        print(f"done: spent {outcome['spent']} of {TOKEN_CAP}")
    assert all(e["tier"] == TIERS[e["kind"]] for e in outcome["log"])
    assert outcome["status"] == "done" or outcome["spent"] >= TOKEN_CAP
