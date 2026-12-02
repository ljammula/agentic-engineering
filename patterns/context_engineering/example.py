"""Context engineering, one technique: compaction of a long history into a fixed character budget.

    1. measure  code counts the characters of system prompt + history
    2. compact  over budget: keep the system prompt and the last N turns verbatim, have the model summarise the rest
    3. check    code confirms the summary still holds every value that must survive; retry once, else a code-built note
    4. answer   the model answers a question from the compacted context

The model writes the summary; code decides whether it is good enough. `run` takes any `complete(system, prompt) -> str`.
"""
import os
import sys

SYSTEM = "You are a project assistant. Answer from the conversation so far, briefly."
SUMMARY_SYSTEM = (
    "Summarise the earlier part of a conversation for later use. Keep every name, date and number exactly as written. "
    "Reply with the summary only."
)
FACTS = {"code name": "Heron", "deadline": "2027-03-14", "budget": "48000"}
PLANTED = [
    "For the record, the project code name is Heron.",
    "The deadline is 2027-03-14, and it will not move.",
    "Our budget is 48000 dollars in total.",
]
SMALL_TALK = [
    "The weather has been strange this week.", "I tried a new coffee place near the station.",
    "My train was late again this morning.", "Did you watch the match last night?",
    "I am thinking of repainting the kitchen.", "The office plants are doing surprisingly well.",
    "Lunch options around here are limited.", "I need to renew my gym membership soon.",
]
BUDGET_CHARS = 1500
KEEP_LAST = 6


def build_history(count=40):
    """`count` turns: the planted facts first (turns 1, 3 and 5), small talk everywhere else."""
    turns, planted = [], iter(PLANTED)
    for i in range(count):
        who = "user" if i % 2 == 0 else "assistant"
        text = next(planted, None) if who == "user" and i < 6 else None
        turns.append((who, text or f"{SMALL_TALK[i % len(SMALL_TALK)]} (turn {i + 1})"))
    return turns


def render(turns):
    return "\n".join(f"{who}: {text}" for who, text in turns)


def size(system, turns):
    return len(system) + len(render(turns))


def fact_note(facts):
    return "Key facts: " + "; ".join(f"{name} is {value}" for name, value in facts.items())


def summarise(complete, old_turns, facts):
    """Model summary of `old_turns`; one retry if a fact value is missing; else the code-built note."""
    for _ in range(2):
        summary = " ".join(complete(SUMMARY_SYSTEM, render(old_turns)).split())
        if summary and all(value.lower() in summary.lower() for value in facts.values()):
            return summary
    return fact_note(facts)


def compact(complete, system, turns, facts, budget=BUDGET_CHARS, keep=KEEP_LAST):
    """Return turns that fit `budget` (or the input unchanged if it already fits)."""
    if size(system, turns) <= budget:
        return turns
    summary = summarise(complete, turns[:-keep], facts)
    compacted = [("system", f"Summary of the earlier conversation: {summary}")] + turns[-keep:]
    if size(system, compacted) > budget:
        compacted[0] = ("system", fact_note(facts))
    return compacted


def run(complete, question, turns, facts=FACTS):
    """Compact the history, answer `question` from it; return (chars before, chars after, answer)."""
    before = size(SYSTEM, turns)
    compacted = compact(complete, SYSTEM, turns, facts)
    answer = complete(SYSTEM, render(compacted) + f"\nuser: {question}").strip()
    return before, size(SYSTEM, compacted), answer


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
    asked = sys.argv[1] if len(sys.argv) > 1 else "What is the project deadline? Reply with the date only."
    chars_before, chars_after, reply = run(_model_complete(), asked, build_history())
    print(f"context before={chars_before} chars, after={chars_after} chars, budget={BUDGET_CHARS}")
    print(f"answer={reply}")
