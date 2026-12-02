"""agent_skills: progressive disclosure. Only skill names and one-line descriptions sit in context; a skill's full
instructions load only after the agent picks it.

    1. choose  the model sees names + descriptions and replies with one skill name (unknown name = error)
    2. load    code puts that skill's full instructions into the system prompt; the model does the task
    3. check   code validates the reply against the output format the skill's instructions promise

`run` takes any `complete(system, prompt) -> str`.
"""
import os
import re
import sys

SKILLS = {
    "unit_convert": {
        "description": "Convert a quantity between units of length or mass.",
        "instructions": (
            "Conversion factors: 1 mile = 1.609344 km; 1 km = 0.621371 miles; 1 kg = 2.204623 lb; 1 lb = 0.453592 kg. "
            "Multiply the quantity by the factor, round to 1 decimal place. "
            "Reply with exactly one line: RESULT: <number> <unit>, for example RESULT: 3.2 km."
        ),
        "format": r"RESULT: -?\d+\.\d [a-z]+",
    },
    "date_math": {
        "description": "Add or subtract days from a calendar date.",
        "instructions": "Count days on the calendar, carrying across months and years. Reply with exactly one line: DATE: YYYY-MM-DD.",
        "format": r"DATE: \d{4}-\d{2}-\d{2}",
    },
    "csv_summary": {
        "description": "Count the rows and columns of pasted CSV data.",
        "instructions": "Count data rows (not the header) and columns. Reply with exactly one line: ROWS: <n> COLUMNS: <n>.",
        "format": r"ROWS: \d+ COLUMNS: \d+",
    },
    "haiku_writer": {
        "description": "Write a haiku about a given subject.",
        "instructions": "Write a haiku of exactly three lines, one thought, no title and no extra text.",
        "format": r"[^\n]+\n[^\n]+\n[^\n]+",
    },
}
TASK = "How many kilometres is a 26.2 mile marathon?"
CHOOSE = "Pick the one skill that fits the task. Reply with the skill name only.\nSkills:\n"
BASE = "You are a careful assistant. Follow the skill instructions exactly.\n\nSkill instructions:\n"


class GuardError(ValueError):
    """The model's output is not something the code will act on."""


def listing(skills):
    return "\n".join(f"- {name}: {skill['description']}" for name, skill in skills.items())


def choose(complete, task, skills):
    name = complete(CHOOSE + listing(skills), task).strip().strip(".`*'\"")
    if name not in skills:
        raise GuardError(f"unknown skill {name[:40]!r}")
    return name


def run(complete, task, skills=SKILLS):
    """Return (skill name, result, characters saved by not loading every skill's instructions)."""
    name = choose(complete, task, skills)
    result = complete(BASE + skills[name]["instructions"], task).strip()
    if not re.fullmatch(skills[name]["format"], result):
        raise GuardError(f"{name} reply does not match its output format: {result[:60]!r}")
    saved = sum(len(s["instructions"]) for n, s in skills.items() if n != name)
    return name, result, saved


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
    skill, text, saved = run(_model_complete(), sys.argv[1] if len(sys.argv) > 1 else TASK)
    print(f"skill={skill}\nresult={text}\ncontext_saved={saved} characters (instructions not loaded)")
