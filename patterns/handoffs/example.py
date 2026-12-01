"""Handoffs: the active agent either answers or passes the conversation to another agent.

    1. ask       the active agent replies with JSON: {"answer": ...} or {"handoff": <agent>, "reason": ...}
    2. validate  code accepts a handoff only to a known agent other than the active one
    3. carry     the next agent gets the user message plus the notes of the agents before it
    4. cap       more than MAX_HANDOFFS handoffs is an error, so two agents cannot pass it back and forth

Control moves with the conversation: the agent that receives it owns the answer.
`run` takes any `complete(system, prompt) -> str`, so it works with any model.
"""
import json
import os
import sys

MAX_HANDOFFS = 3
START = "triage"
PROTOCOL = (
    ' Reply with JSON only: {"answer": "<your reply>"} if you can answer, or '
    '{"handoff": "<agent name>", "reason": "<one sentence>"} to pass the conversation to: '
)
AGENTS = {
    "triage": "You are the front desk. You answer nothing yourself: pass every question to the right specialist.",
    "cooking": "You are a cooking specialist. Answer food and cooking questions in two sentences.",
    "travel": "You are a travel specialist. Answer travel and trip-planning questions in two sentences.",
}


class HandoffError(RuntimeError):
    """The agents passed the conversation too often, or an agent replied with something unusable."""


def parse_json(text):
    """The first {...} object in the text (models wrap JSON in fences or a sentence), or None."""
    start = text.find("{")
    if start < 0:
        return None
    try:
        value, _ = json.JSONDecoder().raw_decode(text[start:])
    except ValueError:
        return None
    return value if isinstance(value, dict) else None


def system_for(name):
    others = ", ".join(n for n in AGENTS if n != name)
    return AGENTS[name] + PROTOCOL + others + "."


def prompt_for(message, notes):
    lines = [f"User message: {message}"] + [f"Note from {who}: {why}" for who, why in notes]
    return "\n".join(lines)


def next_step(reply, active):
    """Validate one reply; return ("answer", text) or ("handoff", target, reason)."""
    data = parse_json(reply)
    if data is None:
        raise HandoffError(f"{active} did not reply with a JSON object: {reply[:80]!r}")
    answer, target = data.get("answer"), data.get("handoff")
    if isinstance(answer, str) and answer.strip() and target is None:
        return ("answer", answer.strip())
    if isinstance(target, str) and target in AGENTS and target != active and answer is None:
        return ("handoff", target, str(data.get("reason", "")).strip())
    raise HandoffError(f"{active} sent an unusable reply: {data!r}")


def run(complete, message):
    """Return (path, answer); path lists the agents that held the conversation, e.g. ["triage", "cooking"]."""
    active, path, notes = START, [START], []
    for _ in range(MAX_HANDOFFS + 1):
        step = next_step(complete(system_for(active), prompt_for(message, notes)), active)
        if step[0] == "answer":
            return path, step[1]
        _, active, reason = step
        notes.append((path[-1], reason))
        path.append(active)
    raise HandoffError(f"more than {MAX_HANDOFFS} handoffs: {' -> '.join(path)}")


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
    text = sys.argv[1] if len(sys.argv) > 1 else "How long should I boil an egg for a soft yolk?"
    chain, reply = run(_model_complete(), text)
    print("path=" + "->".join(chain))
    print(reply)
