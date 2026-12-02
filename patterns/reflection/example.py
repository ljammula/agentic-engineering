"""Reflection (evaluator-optimizer): generate, evaluate, regenerate with feedback.

    1. generate  the model writes a draft
    2. evaluate  the model returns {"pass": bool, "feedback": str}; code adds its own hard checks
    3. repeat    the draft passes only when both agree; otherwise regenerate with the feedback

After MAX_ROUNDS the last draft is returned marked as not passing.
`run` takes any `complete(system, prompt) -> str`, so it works with any model.
"""
import json
import os
import re
import sys

MAX_ROUNDS = 3
MAX_WORDS = 8
REQUIRED_WORD = "solar"


def generate_system(max_words, required, banned):
    """The generator's instructions for one set of hard checks."""
    words = " and ".join(f"'{w}'" for w in required)
    rule = f"Write a product tagline of {max_words - 2} words or fewer (a hard limit of {max_words}) that contains the word{'s' if len(required) > 1 else ''} {words}."
    if banned:
        rule += f" It must not contain: {', '.join(repr(b) for b in banned)}."
    return rule + " Reply with the tagline only. If feedback is given, fix what it names."


GENERATE_SYSTEM = generate_system(MAX_WORDS, (REQUIRED_WORD,), ())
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


def hard_checks(draft, max_words=MAX_WORDS, required=(REQUIRED_WORD,), banned=()):
    """Return the problems code finds itself; empty means the draft passes.
    A banned item of one character is a letter (found anywhere); a longer one is a whole word."""
    problems = []
    text = draft.lower()
    if len(draft.split()) > max_words:
        problems.append(f"must be at most {max_words} words")
    problems += [f"must contain the word '{w}'" for w in required if w not in text]
    for item in banned:
        found = item in text if len(item) == 1 else re.search(rf"\b{re.escape(item)}\b", text)
        if found:
            problems.append(f"must not contain '{item}'")
    return problems


def evaluate(complete, draft, checks=()):
    """Return (passed, feedback). An unreadable evaluator reply counts as not passing."""
    verdict = extract_json(complete(EVALUATE_SYSTEM, draft))
    model_pass = bool(verdict) and verdict.get("pass") is True
    feedback = "evaluator reply was not valid JSON" if not verdict else str(verdict.get("feedback", ""))
    feedback = "" if model_pass else feedback
    problems = hard_checks(draft, *checks)
    return model_pass and not problems, "; ".join([feedback] + problems if feedback else problems)


def run(complete, brief, max_words=MAX_WORDS, required=(REQUIRED_WORD,), banned=()):
    """Return (passed, rounds, draft). The word limit, required words and banned items are the hard checks."""
    system = generate_system(max_words, required, banned)
    prompt = brief
    for rounds in range(1, MAX_ROUNDS + 1):
        draft = complete(system, prompt).strip().strip('"')
        passed, feedback = evaluate(complete, draft, (max_words, required, banned))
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
