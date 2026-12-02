"""Keep shared prompt bytes stable and batch independent questions into one call."""
import json
import os
import re
import sys

SHARED = ("Answer only from this fixed reference.\n"
          "Aster launched in 2020. Birch launched in 2021. Cedar launched in 2022.\n")
QUESTIONS = [("a", "When did Aster launch?"), ("b", "When did Birch launch?"), ("c", "When did Cedar launch?")]
EXPECTED = {"a": "2020", "b": "2021", "c": "2022"}


class BatchError(ValueError):
    """A batched response could not be repaired by an individual retry."""


def json_value(raw):
    match = re.search(r"\[.*\]", raw, re.S)
    if not match:
        raise ValueError("expected a JSON array")
    return json.loads(match.group(0))


def run(complete):
    batched = json.dumps([{"id": key, "question": question} for key, question in QUESTIONS])
    prompt = SHARED + "\nQuestions (answer in a JSON array of {id, answer}, same id order):\n" + batched
    calls = 0

    def ask(text):
        nonlocal calls
        calls += 1
        return complete("Answer the supplied questions.", text)

    try:
        items = json_value(ask(prompt))
        if not isinstance(items, list) or len(items) != len(QUESTIONS):
            items = []
    except (ValueError, json.JSONDecodeError):
        items = []
    answers = {}
    if len(items) == len(QUESTIONS):
        for index, item in enumerate(items):
            if not isinstance(item, dict) or set(item) != {"id", "answer"}:
                continue
            key, answer = item["id"], item["answer"]
            expected_key = QUESTIONS[index][0]
            if isinstance(key, str) and key == expected_key and key not in answers and answer == EXPECTED[key]:
                answers[key] = answer

    for key, question in QUESTIONS:
        if key not in answers:
            retry = ask(SHARED + "\nQuestion id " + key + ": " + question +
                        "\nReturn JSON only: " + json.dumps({"id": key, "answer": "<year>"}))
            try:
                item = json_value("[" + retry + "]")[0]
            except (ValueError, json.JSONDecodeError, IndexError) as err:
                raise BatchError("invalid individual answer for " + key) from err
            if (not isinstance(item, dict) or set(item) != {"id", "answer"} or
                    item["id"] != key or item["answer"] != EXPECTED[key]):
                raise BatchError("invalid individual answer for " + key)
            answers[key] = item["answer"]
    ordered = [answers[key] for key, _ in QUESTIONS]
    return calls, ordered


def _model_complete():
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in (here, os.path.join(here, "harness"), os.path.join(here, "..", "..", "harness")):
        if os.path.isfile(os.path.join(candidate, "model.py")):
            sys.path.insert(0, candidate)
            break
    from model import Request, model_from_env
    model = model_from_env()
    return lambda system, prompt: model.complete(Request(system=system, prompt=prompt)).text


if __name__ == "__main__":
    calls, answers = run(_model_complete())
    print("calls=" + str(calls))
    print("answers=" + ", ".join(answer for answer in answers))
