"""Prompt caching and batching: a byte-stable shared prefix, and many small questions in one call.

    1. prefix  the shared instructions and reference data come first, byte-identical in every call,
               so a provider's prefix cache can reuse them; only the questions at the end vary
    2. batch   all questions go out in one call that must return a JSON array of {"id", "answer"}
    3. check   code accepts an item only if its id was asked, is not repeated, and its answer is a short
               non-empty string or number; missing or invalid items are re-asked one at a time

`complete(system, prompt)` has no cache control, so this shows the two parts code decides: what stays stable
and how many calls are made. Real cache breakpoints and batch APIs are provider features (see references).
`run` takes any `complete(system, prompt) -> str`.
"""
import json
import os
import sys

SYSTEM = (
    "Answer from the reference only. Each answer is the bare value (a year, a number or a name), "
    "never a sentence. Reply with JSON only."
)
PREFIX = (
    "Reference: release history of the Larkspur product line.\n"
    "Aster launched in 2020 and costs 40 dollars. Birch launched in 2021 and costs 55 dollars.\n"
    "Cedar launched in 2022 and costs 70 dollars. Dahlia launched in 2023 and costs 35 dollars.\n"
    "Elm launched in 2024 and costs 90 dollars.\n\n"
)
QUESTIONS = [
    ("q1", "In which year did Birch launch?"),
    ("q2", "How many dollars does Elm cost?"),
    ("q3", "Which product launched in 2023?"),
    ("q4", "Which product is the cheapest?"),
]
MAX_ANSWER_CHARS = 40


class BatchError(ValueError):
    """A question still has no valid answer after its individual retry."""


def first_json(raw, opener, closer):
    """Parse the first opener...closer block in a reply; None if there is none or it does not parse."""
    start, end = raw.find(opener), raw.rfind(closer)
    if start < 0 or end < start:
        return None
    try:
        return json.loads(raw[start:end + 1])
    except json.JSONDecodeError:
        return None


def valid_answer(item, asked):
    """Return (id, answer text) for a well-formed item whose id is in `asked`, else None."""
    if not isinstance(item, dict) or item.get("id") not in asked:
        return None
    answer = item.get("answer")
    if isinstance(answer, bool) or not isinstance(answer, (str, int, float)):
        return None
    text = str(answer).strip()
    return (item["id"], text) if text and len(text) <= MAX_ANSWER_CHARS else None


def accept_batch(raw, asked):
    """The valid answers in a batched reply, by id; a repeated id is dropped entirely."""
    items = first_json(raw, "[", "]")
    found, seen = {}, set()
    for item in items if isinstance(items, list) else []:
        pair = valid_answer(item, asked)
        if pair and pair[0] in seen:
            found.pop(pair[0], None)
        elif pair:
            seen.add(pair[0])
            found[pair[0]] = pair[1]
    return found


def run(complete, questions=QUESTIONS):
    """Return (calls, {id: answer}). One batched call, then one call per question it did not answer."""
    asked = {qid for qid, _ in questions}
    listing = json.dumps([{"id": qid, "question": text} for qid, text in questions])
    batch = 'Questions:\n' + listing + '\nReply with a JSON array of {"id": ..., "answer": ...}, one per question.'
    answers = accept_batch(complete(SYSTEM, PREFIX + batch), asked)
    calls = 1
    for qid, text in questions:
        if qid in answers:
            continue
        reply = complete(SYSTEM, PREFIX + f'Question {qid}: {text}\nReply with one JSON object {{"id": "{qid}", "answer": ...}}.')
        calls += 1
        pair = valid_answer(first_json(reply, "{", "}"), {qid})
        if not pair:
            raise BatchError(f"no valid answer for {qid} after an individual retry")
        answers[qid] = pair[1]
    return calls, answers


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
    used, found = run(_model_complete())
    print(f"calls={used} (one call per question would be {len(QUESTIONS)})")
    for qid, _ in QUESTIONS:
        print(f"{qid}: {found[qid]}")
