"""Reflection (evaluator-optimizer): generate, evaluate, regenerate with feedback.

    1. generate  the model writes a draft
    2. evaluate  the model returns {"pass": bool, "feedback": str}; code adds its own hard checks
    3. repeat    the draft passes only when both agree; otherwise regenerate with the feedback

After MAX_ROUNDS the last draft is returned marked as not passing.
`run` takes any `complete(system, prompt) -> str`, so it works with any model.
"""
import json
import os
import sys

MAX_ROUNDS = 3
MAX_WORDS = 8
REQUIRED_WORD = "solar"
GENERATE_SYSTEM = (
    f"Write a product tagline of {MAX_WORDS - 2} words or fewer (a hard limit of {MAX_WORDS}) that contains the word '{REQUIRED_WORD}'. "
    "Reply with the tagline only. If feedback is given, fix what it names."
)
EVALUATE_SYSTEM = (
    "You review product taglines. Pass one that is clear, on topic and makes no false promise; fail it only "
    "for a concrete flaw, and do not ask for perfection. Reply with JSON only, shaped exactly as "
    '{"pass": <true|false>, "feedback": <one sentence on what to improve>}.'
)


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


def hard_checks(draft):
    """Return the problems code finds itself; empty means the draft passes."""
    problems = []
    if len(draft.split()) > MAX_WORDS:
        problems.append(f"must be at most {MAX_WORDS} words")
    if REQUIRED_WORD not in draft.lower():
        problems.append(f"must contain the word '{REQUIRED_WORD}'")
    return problems


def evaluate(complete, draft):
    """Return (passed, feedback). An unreadable evaluator reply counts as not passing."""
    verdict = extract_json(complete(EVALUATE_SYSTEM, draft))
    model_pass = bool(verdict) and verdict.get("pass") is True
    feedback = "evaluator reply was not valid JSON" if not verdict else str(verdict.get("feedback", ""))
    feedback = "" if model_pass else feedback
    problems = hard_checks(draft)
    return model_pass and not problems, "; ".join([feedback] + problems if feedback else problems)


def run(complete, brief):
    """Return (passed, rounds, draft)."""
    prompt = brief
    for rounds in range(1, MAX_ROUNDS + 1):
        draft = complete(GENERATE_SYSTEM, prompt).strip().strip('"')
        passed, feedback = evaluate(complete, draft)
        if passed:
            return True, rounds, draft
        prompt = f"{brief}\nPrevious draft: {draft}\nFeedback: {feedback}"
    return False, MAX_ROUNDS, draft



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
    topic = sys.argv[1] if len(sys.argv) > 1 else "A rooftop panel kit that cuts a household's power bill."
    ok, used, text = run(_model_complete(), topic)
    print(f"passed={str(ok).lower()} rounds={used}")
    print(text)
