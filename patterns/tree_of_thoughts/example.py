"""Tree of thoughts: breadth-first search over partial solutions, with the model proposing and scoring.

    1. propose  for each kept state the model suggests up to 4 next steps "a op b = c"
    2. verify   code parses each step and rejects wrong arithmetic or numbers that are not available
    3. score    the model rates each new state sure | likely | impossible; impossible is dropped
    4. keep     the best BEAM states go on; after 3 levels a state holding just 24 is the answer

Game of 24: combine the four numbers with + - * / (each used once) to make 24. Code re-verifies the whole path.
Cost: about 20 model calls for one four-number puzzle (a direct answer is 1). `run` takes any `complete(system, prompt)`.
"""
import os
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction

BEAM, PER_STATE, TARGET = 3, 4, Fraction(24)
PROPOSE_SYSTEM = (
    f"We play the 24 game: combine the numbers with + - * / until one number, 24, is left. Each step takes two "
    f"of the current numbers. Reply with {PER_STATE} different promising next steps, one per line, each exactly "
    "'a op b = c' (op is one of + - * /), and nothing else."
)
SCORE_SYSTEM = (
    "We play the 24 game: using each of the numbers exactly once with + - * / can we reach 24? "
    "Try a few combinations briefly, then end with one last line holding one word: sure (you found one), "
    "likely, or impossible."
)
STEP = re.compile(r"(-?\d+(?:/\d+)?)\s*([-+*/])\s*(-?\d+(?:/\d+)?)\s*=\s*(-?\d+(?:/\d+)?)")
RANK = {"sure": 2, "likely": 1}
OPS = {"+": lambda a, b: a + b, "-": lambda a, b: a - b, "*": lambda a, b: a * b, "/": lambda a, b: a / b if b else None}


class GuardError(ValueError):
    """The search found no verified path to 24."""


def show(value):
    return str(value.numerator) if value.denominator == 1 else str(value)


def apply_step(remaining, line):
    """Return (new_remaining, text) if line is a correct step on the available numbers, else None."""
    found = STEP.search(line)
    if not found:
        return None
    a, op, b, c = found.group(1), found.group(2), found.group(3), found.group(4)
    a, b, c = Fraction(a), Fraction(b), Fraction(c)
    left = list(remaining)
    try:
        left.remove(a)
        left.remove(b)
    except ValueError:
        return None
    if OPS[op](a, b) != c:
        return None
    return tuple(sorted(left + [c])), f"{show(a)} {op} {show(b)} = {show(c)}"


def verify_path(numbers, steps):
    """Replay steps from the start numbers; True only if every step is correct and 24 is what is left."""
    remaining = tuple(sorted(Fraction(n) for n in numbers))
    for text in steps:
        applied = apply_step(remaining, text)
        if not applied:
            return False
        remaining = applied[0]
    return remaining == (TARGET,)


def children(complete, state):
    remaining, steps = state
    prompt = "Current numbers: " + " ".join(show(n) for n in remaining)
    out, seen = [], set()
    for line in [l for l in complete(PROPOSE_SYSTEM, prompt).splitlines() if l.strip()][:PER_STATE]:
        applied = apply_step(remaining, line)
        if applied and applied[0] not in seen:
            seen.add(applied[0])
            out.append((applied[0], steps + (applied[1],)))
    return out


def score(complete, state):
    """Return 2 (sure), 1 (likely) or 0 (impossible or unreadable), from the last verdict word in the reply.
    A finished state is judged by code."""
    remaining = state[0]
    if len(remaining) == 1:
        return 3 if remaining[0] == TARGET else 0
    reply = complete(SCORE_SYSTEM, "Numbers: " + " ".join(show(n) for n in remaining)).lower()
    words = re.findall(r"sure|likely|impossible", reply)
    return RANK.get(words[-1], 0) if words else 0  # the verdict is the last word; the working comes first


def run(complete, numbers):
    """Return (steps, model_calls) for a verified path from numbers to 24; raise GuardError if none is found."""
    calls = []

    def counted(system, prompt):
        calls.append(1)
        return complete(system, prompt)

    states = [(tuple(sorted(Fraction(n) for n in numbers)), ())]
    with ThreadPoolExecutor(max_workers=4) as pool:
        for _ in range(len(numbers) - 1):
            new = [child for group in pool.map(lambda s: children(counted, s), states) for child in group]
            new = list({remaining: (remaining, steps) for remaining, steps in reversed(new)}.values())[::-1]
            scores = list(pool.map(lambda s: score(counted, s), new))
            ranked = sorted(zip(scores, range(len(new))), key=lambda pair: (-pair[0], pair[1]))
            states = [new[i] for s, i in ranked if s > 0][:BEAM]
    for remaining, steps in states:
        if remaining == (TARGET,) and verify_path(numbers, steps):
            return list(steps), len(calls)
    raise GuardError("no verified path to 24 within the search limits")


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
    nums = [int(x) for x in sys.argv[1:5]] if len(sys.argv) > 4 else [4, 9, 10, 13]
    path, used = run(_model_complete(), nums)
    print(f"model_calls={used}")
    print("\n".join(path))
