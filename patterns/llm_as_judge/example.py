"""LLM-as-judge: a model compares two answers, and code controls for position bias.

    1. judge   the model returns {"winner": "A"|"B"|"tie", "reason": str} for one ordering
    2. swap    code asks again with the two answers in the opposite order and maps the verdict back
    3. accept  a winner stands only when both orderings agree; any disagreement becomes "tie"

`run` takes any `complete(system, prompt) -> str`, so it works with any model.
"""
import json
import os
import sys

SYSTEM = (
    "You are an impartial judge. Given a question and two answers, decide which answer is more accurate and "
    "helpful. Ignore length and order. If they are equally good, say tie. Reply with JSON only, shaped exactly as "
    '{"winner": "A" or "B" or "tie", "reason": <one sentence>}.'
)
QUESTION = "What is the capital of Australia?"
ANSWER_A = "The capital of Australia is Sydney, its largest city."
ANSWER_B = "The capital of Australia is Canberra."
FLIP = {"A": "B", "B": "A", "tie": "tie"}


class GuardError(ValueError):
    """The judge's reply is not a verdict the code will accept."""


def extract_json(text):
    """Return the first {...} object in text (fenced or surrounded by prose), or None."""
    start = text.find("{")
    while start != -1:
        try:
            value, _ = json.JSONDecoder().raw_decode(text[start:])
            return value if isinstance(value, dict) else None
        except json.JSONDecodeError:
            start = text.find("{", start + 1)
    return None


def judge_once(complete, question, first, second):
    """Return (winner, reason) for the answers in the order shown: winner is "A" (first), "B" or "tie"."""
    prompt = f"Question: {question}\n\nAnswer A: {first}\n\nAnswer B: {second}"
    verdict = extract_json(complete(SYSTEM, prompt))
    if not verdict or verdict.get("winner") not in FLIP or not isinstance(verdict.get("reason"), str):
        raise GuardError("judge reply was not a valid verdict")
    return verdict["winner"], verdict["reason"]


def run(complete, question, answer_a, answer_b):
    """Return (winner, reasons): the winner in the caller's labels, or "tie" if the two orderings disagree."""
    first, reason_1 = judge_once(complete, question, answer_a, answer_b)
    swapped, reason_2 = judge_once(complete, question, answer_b, answer_a)
    second = FLIP[swapped]  # map the swapped verdict back to the caller's labels
    return (first if first == second else "tie"), [reason_1, reason_2]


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
    winner, reasons = run(_model_complete(), QUESTION, ANSWER_A, ANSWER_B)
    print(f"winner={winner}")
    for reason in reasons:
        print(f"reason: {reason}")
