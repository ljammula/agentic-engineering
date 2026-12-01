#!/usr/bin/env python3
"""Run every pattern example against a real model and check its stdout against `example.expect`.

An integration target, not part of `make verify`. The model comes from the caller's environment (AE_MODEL, ...).
    python3 live.py [<pattern id>]        LIVE_LOG=<path> also writes each run's output to that file
Prints PASS, FAIL or SKIP per pattern; exit 1 if any FAIL. A tool pattern that prints `SKIP:` is skipped."""
import json
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TIMEOUT_S = 600
SHOWN_CHARS = 400


@dataclass(frozen=True)
class Outcome:
    stdout: str
    stderr: str
    returncode: int


def subprocess_runner(argv, timeout_s):
    """The real runner: argv in a child process with the caller's environment."""
    try:
        done = subprocess.run(argv, capture_output=True, text=True, timeout=timeout_s, cwd=ROOT)
    except subprocess.TimeoutExpired:
        return Outcome("", f"timed out after {timeout_s} s", 124)
    return Outcome(done.stdout, done.stderr, done.returncode)


def examples(root, only=None):
    """(id, example file, expect, requires_tools) for each pattern with an example, by id."""
    found = []
    for path in sorted((Path(root) / "patterns").glob("*/pattern.json")):
        pattern = json.loads(path.read_text(encoding="utf-8"))
        spec = pattern.get("example")
        if spec and (only is None or pattern["id"] == only):
            found.append((pattern["id"], path.parent / spec["file"], spec.get("expect", ""), bool(pattern.get("requires_tools"))))
    return found


def judge(outcome, expect, requires_tools):
    """PASS, FAIL or SKIP for one run."""
    if requires_tools and outcome.stdout.startswith("SKIP:"):
        return "SKIP"
    if outcome.returncode == 0 and re.search(expect, outcome.stdout, re.IGNORECASE):
        return "PASS"
    return "FAIL"


def run_one(runner, file, expect, requires_tools):
    started = time.monotonic()
    outcome = runner([sys.executable, str(file)], TIMEOUT_S)
    return judge(outcome, expect, requires_tools), time.monotonic() - started, outcome


def report(verdict, pid, seconds, outcome, out):
    print(f"{verdict} {pid} ({seconds:.0f}s)", file=out)
    if verdict == "FAIL":
        print(f"    exit {outcome.returncode} stdout: {outcome.stdout[:SHOWN_CHARS]!r}", file=out)
        print(f"    stderr: {outcome.stderr[:SHOWN_CHARS]!r}", file=out)


def log_run(log_path, pid, verdict, outcome):
    if log_path:
        with open(log_path, "a", encoding="utf-8") as log:
            log.write(f"=== {pid} {verdict}\n--- stdout\n{outcome.stdout}\n--- stderr\n{outcome.stderr}\n")


def run_all(root, runner, only=None, out=sys.stdout, log_path=None):
    """Run the examples; return 1 if any FAILed (or `only` names no example), else 0."""
    found = examples(root, only)
    if not found:
        print(f"no example to run{' for ' + only if only else ''}", file=out)
        return 1
    failed = 0
    for pid, file, expect, requires_tools in found:
        verdict, seconds, outcome = run_one(runner, file, expect, requires_tools)
        report(verdict, pid, seconds, outcome, out)
        log_run(log_path, pid, verdict, outcome)
        failed += verdict == "FAIL"
    return 1 if failed else 0


if __name__ == "__main__":
    only = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else None
    sys.exit(run_all(ROOT, subprocess_runner, only, log_path=os.environ.get("LIVE_LOG") or None))
