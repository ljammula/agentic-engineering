"""Durable execution: journal each finished model step so a crashed run resumes instead of starting over.

    1. extract  the model lists tasks and due dates from meeting notes
    2. reorder  the model puts them in due-date order
    3. summary  the model writes a one-line summary
    After every step code validates the output and writes it to a JSON journal (temp file, then os.replace).
    A rerun finds finished steps in the journal, keyed by step name and a hash of the step's input, and
    replays them without calling the model.

A teaching version of what a workflow engine such as Temporal does with its event history. Steps here are
recorded, not re-run, so they need not be deterministic. `run` takes any `complete(system, prompt) -> str`.
"""
import hashlib
import json
import os
import re
import sys
import tempfile

DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
TASKS_SYSTEM = (
    'List every action item a named person must do, each with the date it is due, as a JSON array of '
    '{"task": "...", "due": "YYYY-MM-DD"}. The meeting itself is not a task. Reply with JSON only.'
)
ORDER_SYSTEM = "Sort this JSON array of tasks by due date, earliest first. Reply with the same JSON array only."
SUMMARY_SYSTEM = "Summarise these tasks in one sentence. Reply with the sentence only."
NOTES = (
    "Standup 1 Dec. Priya will review the launch checklist by 2026-12-09. "
    "Marc has to send the budget to finance by 2026-12-03. Lena will book the venue by 2026-12-15."
)


class SimulatedCrash(RuntimeError):
    """The process died after a step was journalled."""


class RejectedOutput(ValueError):
    """A model output did not match what code allows."""


def parse_json(raw):
    starts = [i for i in (raw.find("["), raw.find("{")) if i >= 0]
    end = max(raw.rfind("]"), raw.rfind("}"))
    if not starts or end < min(starts):
        raise RejectedOutput(f"no JSON in {raw[:60]!r}")
    try:
        return json.loads(raw[min(starts):end + 1])
    except json.JSONDecodeError as err:
        raise RejectedOutput(str(err)) from err


def parse_tasks(raw):
    tasks = parse_json(raw)
    if not isinstance(tasks, list) or not 1 <= len(tasks) <= 20:
        raise RejectedOutput("expected a short list of tasks")
    for item in tasks:
        if not (isinstance(item, dict) and isinstance(item.get("task"), str) and DATE.fullmatch(str(item.get("due")))):
            raise RejectedOutput(f"bad task {item!r}")
    return [{"task": item["task"], "due": item["due"]} for item in tasks]


def parse_order(raw, tasks):
    ordered = parse_tasks(raw)
    key = lambda item: (item["due"], item["task"])  # noqa: E731
    if sorted(ordered, key=key) != sorted(tasks, key=key) or [t["due"] for t in ordered] != sorted(t["due"] for t in tasks):
        raise RejectedOutput("not the same tasks in due-date order")
    return ordered


def parse_summary(raw):
    text = " ".join(raw.split())
    if not text or len(text) > 300:
        raise RejectedOutput("summary empty or too long")
    return text


class Journal:
    """Finished step results in a JSON file; every write replaces the file atomically."""

    def __init__(self, path):
        self.path = path
        self.done = {}
        if os.path.exists(path):
            with open(path, encoding="utf-8") as handle:
                self.done = json.load(handle)

    def save(self, key, value):
        self.done[key] = value
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as handle:
            json.dump(self.done, handle)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, self.path)


class Pipeline:
    def __init__(self, complete, journal_path, crash_after=None):
        self.complete, self.journal, self.crash_after, self.calls = complete, Journal(journal_path), crash_after, 0

    def step(self, name, system, prompt, parse):
        """Replay `name` from the journal if this exact input finished before; otherwise call the model."""
        key = f"{name}:{hashlib.sha256(prompt.encode()).hexdigest()[:16]}"
        if key in self.journal.done:
            return self.journal.done[key]
        self.calls += 1
        value = parse(self.complete(system, prompt))
        self.journal.save(key, value)
        if name == self.crash_after:
            raise SimulatedCrash(name)
        return value

    def run(self, notes):
        tasks = self.step("extract", TASKS_SYSTEM, notes, parse_tasks)
        ordered = self.step("reorder", ORDER_SYSTEM, json.dumps(tasks), lambda raw: parse_order(raw, tasks))
        summary = self.step("summary", SUMMARY_SYSTEM, json.dumps(ordered), parse_summary)
        return ordered, summary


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
    path = sys.argv[1] if len(sys.argv) > 1 else os.path.join(tempfile.mkdtemp(), "journal.json")
    complete = _model_complete()
    crashing = Pipeline(complete, path, crash_after="reorder")
    try:
        crashing.run(NOTES)
    except SimulatedCrash as crash:
        print(f"run 1: crashed after {crash}, calls={crashing.calls}")
    resumed = Pipeline(complete, path)
    ordered, summary = resumed.run(NOTES)
    print(f"run 2: resumed, calls={resumed.calls}")
    print(f"first={ordered[0]['task']} ({ordered[0]['due']})")
    print(f"summary={summary}")
