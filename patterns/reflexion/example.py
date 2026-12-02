"""Reflexion: after a failed attempt judged by code, the model writes a one-sentence lesson for the next try.

    1. attempt   the model answers, given the task and the lessons so far (never the old attempts)
    2. judge     code checks every constraint and reports exactly which failed (the external signal)
    3. reflect   on failure the model writes one sentence on what to do differently; it is stored in memory
    4. repeat    up to MAX_TRIALS; the result says whether any trial solved the task

The memory holds lessons only, not transcripts. Code checks the constraints, not that a word exists.
`run` takes any `complete(system, prompt) -> str`, so it works with any model.
"""
import os
import re
import sys

MAX_TRIALS = 4
MAX_LESSON_CHARS = 300
TASK = (
    "List exactly 5 different English words. Each word must have exactly 6 letters, start with the letter b, "
    "and use no letter twice. List them in alphabetical order."
)
ATTEMPT_SYSTEM = "Solve the task. Reply with one line only: the 5 words separated by commas, no other text. Apply any lessons given."
REFLECT_SYSTEM = (
    "You are reviewing a failed attempt. Write ONE sentence, a lesson for the next attempt that says what to do "
    "differently. No apology, no list, no repeat of the words."
)


def parse_words(reply):
    """Words on the last non-empty line, so a sentence of thinking before the list is ignored."""
    lines = [line for line in reply.splitlines() if line.strip()]
    return [w.lower() for w in re.findall(r"[A-Za-z']+", lines[-1])] if lines else []


def judge(words):
    """Return the list of failed constraints; empty means solved."""
    failed = []
    if len(words) != 5 or len(set(words)) != 5:
        failed.append(f"need exactly 5 different words, got {len(words)}")
    for word in words:
        if len(word) != 6:
            failed.append(f"'{word}' has {len(word)} letters, not 6")
        if not word.startswith("b"):
            failed.append(f"'{word}' does not start with b")
        if len(set(word)) != len(word):
            failed.append(f"'{word}' repeats a letter")
    if words != sorted(words):
        failed.append("words are not in alphabetical order")
    return failed


def reflect(complete, words, failed):
    """Return a one-line lesson; fall back to the code's own report if the model returns nothing usable."""
    prompt = f"Task: {TASK}\nAttempt: {', '.join(words)}\nFailed checks: {'; '.join(failed)}"
    lines = [line.strip() for line in complete(REFLECT_SYSTEM, prompt).splitlines() if line.strip()]
    return (lines[0] if lines else "Avoid: " + "; ".join(failed))[:MAX_LESSON_CHARS]


def run(complete, task):
    """Return (solved, trials, words, lessons)."""
    lessons = []
    for trial in range(1, MAX_TRIALS + 1):
        notes = "".join(f"\n- {lesson}" for lesson in lessons)
        words = parse_words(complete(ATTEMPT_SYSTEM, task + (f"\nLessons from earlier trials:{notes}" if notes else "")))
        failed = judge(words)
        if not failed:
            return True, trial, words, lessons
        if trial < MAX_TRIALS:
            lessons.append(reflect(complete, words, failed))
    return False, MAX_TRIALS, words, lessons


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
    ok, used, found, notes = run(_model_complete(), sys.argv[1] if len(sys.argv) > 1 else TASK)
    print(f"solved={str(ok).lower()} trials={used} lessons={len(notes)}")
    print(", ".join(found))
