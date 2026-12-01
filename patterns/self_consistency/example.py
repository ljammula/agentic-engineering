"""Self-consistency: sample several independent reasoning paths, then take a majority vote in code.

    1. sample  N chain-of-thought answers, run concurrently, each ending in an `Answer: <value>` line
    2. extract code parses the final value from each reply; unparseable samples are dropped and counted
    3. vote    code takes the majority value; too few valid samples or a tie is an error

The harness has no temperature control, so each sample gets a slightly different prompt ("Attempt k of N")
to keep the paths from being copies of one another. `run` takes any `complete(system, prompt) -> str`.
"""
import os
import re
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor

SYSTEM = (
    "Solve the problem. Think step by step, briefly. Finish with one last line in exactly this form: "
    "Answer: <number only>"
)
QUESTION = (
    "A shop sells pens in packs of 6 for 4 dollars a pack. Maya buys 9 packs and pays with a 50 dollar bill. "
    "How many dollars of change does she get?"
)
ANSWER_LINE = re.compile(r"^\s*\**Answer:\**\s*(.+?)\s*$", re.IGNORECASE | re.MULTILINE)
NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


class GuardError(ValueError):
    """The samples do not support a single answer."""


def extract_answer(reply):
    """Return the number on the last `Answer:` line as a normal string ("14", "2.5"), or None."""
    lines = ANSWER_LINE.findall(reply)
    found = NUMBER.search(lines[-1]) if lines else None
    if not found:
        return None
    value = float(found.group().replace(",", ""))
    return str(int(value)) if value == int(value) else str(value)


def vote(answers, samples):
    """Return (winner, votes) from the parsed answers (None = dropped); raise GuardError if unsafe."""
    valid = [a for a in answers if a is not None]
    if len(valid) * 2 < samples:
        raise GuardError(f"only {len(valid)} of {samples} samples gave a parseable answer")
    ranked = Counter(valid).most_common(2)
    if len(ranked) > 1 and ranked[0][1] == ranked[1][1]:
        raise GuardError(f"tie between {ranked[0][0]} and {ranked[1][0]} ({ranked[0][1]} votes each)")
    return ranked[0]


def run(complete, question, samples=5):
    """Return (answer, votes, samples, dropped)."""
    prompts = [f"Attempt {k} of {samples}.\n{question}" for k in range(1, samples + 1)]
    with ThreadPoolExecutor(max_workers=samples) as pool:
        replies = list(pool.map(lambda prompt: complete(SYSTEM, prompt), prompts))
    answers = [extract_answer(reply) for reply in replies]
    answer, votes = vote(answers, samples)
    return answer, votes, samples, answers.count(None)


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
    best, count, total, skipped = run(_model_complete(), sys.argv[1] if len(sys.argv) > 1 else QUESTION)
    print(f"answer={best} votes={count}/{total}")
    print(f"dropped={skipped}")
