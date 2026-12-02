#!/usr/bin/env python3
"""Run one pattern's with/without comparison on the model AE_MODEL names and write patterns/<id>/results/<label>.json.

    make compare P=<pattern id> LABEL=<label> [JOBS=4] [REPEATS=3] [CASES=<n, a quick slice>]

The whole comparison repeats REPEATS times (default 3), one repeat after another; the file keeps every repeat under `runs`.
Each case runs twice on the same model: `without` and `with_pattern` from patterns/<id>/compare.py. Every model call
is counted (calls, input and output tokens) and timed; `seconds` is the summed wall time of the arm's runs. A run
that raises counts as wrong and is recorded by exception class only, so no message, URL or setting reaches the file."""
import json
import os
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "harness"))
from compare_load import load_compare  # noqa: E402
from model import ModelError, Request, model_from_env  # noqa: E402

ADAPTERS = ("claude-cli", "codex-cli", "openai")
LABEL = re.compile(r"[a-z0-9-]+")
ARMS = ("without", "with")
TOTALS = ("calls", "retries", "input_tokens", "cached_input_tokens", "output_tokens", "seconds")


@dataclass(frozen=True)
class Job:
    """What one run records and how it runs."""

    pattern: str
    label: str
    adapter: str
    jobs: int = 4
    repeats: int = 3
    limit: int = 0  # 0 = every case


class SystemClock:
    """The real clock: a monotonic reading for durations and today's date for the file."""

    def monotonic(self):
        return time.monotonic()

    def today(self):
        return date.today().isoformat()


class Meter:
    """Wraps a model as `complete(system, prompt)` and counts what passes through it (thread-safe)."""

    def __init__(self, model):
        self._model = model
        self._lock = threading.Lock()
        self.calls = self.retries = self.input_tokens = self.cached_input_tokens = self.output_tokens = 0
        self.model_name = None

    def complete(self, system, prompt):
        """One call; a ModelError is retried once (the retry is a call too), a second one propagates."""
        try:
            reply = self._call(system, prompt)
        except ModelError:
            with self._lock:
                self.retries += 1
            reply = self._call(system, prompt)
        with self._lock:
            self.input_tokens += reply.input_tokens
            self.cached_input_tokens += reply.cached_input_tokens
            self.output_tokens += reply.output_tokens
            self.model_name = self.model_name or reply.model
        return reply.text

    def _call(self, system, prompt):
        with self._lock:
            self.calls += 1  # an attempt counts, even when the model then fails
        return self._model.complete(Request(system=system, prompt=prompt))


def run_arm(arm, model, clock, case, judge):
    """One arm on one case: its outcome and what it cost."""
    meter = Meter(model)
    started = clock.monotonic()
    error, right = None, False
    try:
        right = bool(judge(arm(meter.complete, case), case))
    except Exception as exc:  # a failed run is a result, not a crash; only the class name is kept
        error = type(exc).__name__
    return {"correct": right, "error": error, "calls": meter.calls, "retries": meter.retries,
            "input_tokens": meter.input_tokens, "cached_input_tokens": meter.cached_input_tokens,
            "output_tokens": meter.output_tokens, "seconds": clock.monotonic() - started,
            "model": meter.model_name}


def run_case(module, model, clock, case):
    return {"without": run_arm(module.without, model, clock, case, module.correct),
            "with": run_arm(module.with_pattern, model, clock, case, module.correct)}


def arm_totals(runs):
    """The arm's row: the sums over its per-case runs."""
    totals = {key: sum(r[key] for r in runs) for key in TOTALS}
    totals["seconds"] = round(totals["seconds"], 1)
    return {"correct": sum(r["correct"] for r in runs), "errors": sum(r["error"] is not None for r in runs), **totals}


def first_model(runs):
    return next((r["model"] for pair in runs for r in pair.values() if r["model"]), None)


def run_once(module, model, clock, job, cases):
    """One repeat: every case on both arms (cases concurrently). Returns ({arms, per_case}, model name)."""
    with ThreadPoolExecutor(max_workers=max(1, job.jobs)) as pool:
        runs = list(pool.map(lambda case: run_case(module, model, clock, case), cases))
    per_case = [
        {"id": case["id"], **{arm: {k: pair[arm][k] for k in ("correct", "error", "calls")} for arm in ARMS}}
        for case, pair in zip(cases, runs)
    ]
    arms = {arm: arm_totals([pair[arm] for pair in runs]) for arm in ARMS}
    return {"arms": arms, "per_case": per_case}, first_model(runs)


def run_comparison(module, model, clock, job, progress=None):
    """Run job.repeats repeats of the comparison, one after another, and return the result document.
    `progress(done, total)` is called after each repeat."""
    cases = module.CASES[: job.limit] if job.limit else list(module.CASES)
    runs, names = [], []
    for done in range(1, max(1, job.repeats) + 1):
        run, name = run_once(module, model, clock, job, cases)
        runs.append(run)
        names.append(name)
        if progress:
            progress(done, max(1, job.repeats))
    return {
        "pattern": job.pattern, "label": job.label, "adapter": job.adapter,
        "model": next((n for n in names if n), None), "date": clock.today(), "cases": len(cases),
        "runs": runs,
    }


def result_path(root, pattern_id, label):
    return Path(root) / "patterns" / pattern_id / "results" / f"{label}.json"


def write_result(root, pattern_id, result):
    path = result_path(root, pattern_id, result["label"])
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    return path


def summary(result):
    lines = []
    for number, run in enumerate(result["runs"], 1):
        for arm in ARMS:
            a = run["arms"][arm]
            lines.append(
                f"run {number} {arm:>7}: correct {a['correct']}/{result['cases']}  errors {a['errors']}  "
                f"calls {a['calls']}  retries {a['retries']}  "
                f"tokens {a['input_tokens']} in + {a['cached_input_tokens']} cached / {a['output_tokens']} out  {a['seconds']} s"
            )
    return "\n".join(lines)


def report_progress(done, total):
    print(f"run {done}/{total} done", file=sys.stderr)


def adapter_of(setting):
    """The AE_MODEL adapter name only (never its model or any other value)."""
    adapter = setting.partition(":")[0]
    if adapter not in ADAPTERS:
        raise ValueError(f"AE_MODEL must use one of {', '.join(ADAPTERS)} to record a comparison")
    return adapter


def main(argv, environ=os.environ):
    if len(argv) != 2 or not LABEL.fullmatch(argv[1]):
        print("usage: compare_run.py <pattern id> <label matching [a-z0-9-]+>", file=sys.stderr)
        return 2
    pattern_id, label = argv
    adapter = adapter_of(environ.get("AE_MODEL", ""))
    module = load_compare(ROOT, pattern_id)
    job = Job(pattern_id, label, adapter, int(environ.get("JOBS") or 4), int(environ.get("REPEATS") or 3),
              int(environ.get("CASES") or 0))
    result = run_comparison(module, model_from_env(environ), SystemClock(), job, report_progress)
    path = write_result(ROOT, pattern_id, result)
    print(summary(result))
    print(f"wrote {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
