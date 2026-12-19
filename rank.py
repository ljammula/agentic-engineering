#!/usr/bin/env python3
"""Rank every measured result: this repo's pattern comparisons, agent-approval-gate's evidence and the starter repo's
practices. A row is one pattern or practice in one setting (model, case set, source).

The rule, in order:
1. Tier, by how sure the gain is. With MIN_RUNS or more runs per arm, a gain counts only when the lowest "with" run
   beats the highest "without" run ("lower" is the mirror): if the pattern did nothing, all 3 runs of one arm landing
   above all 3 of the other happens about 1 time in 20 (1 in 6 with 2 runs). With fewer runs, a worst-case gap of
   NOISE_CASES or fewer is noise, and a larger one is a likely gain that still needs repeating.
2. Within a gain tier, the worst-case lift in points of the case count (lowest "with" minus highest "without"), largest
   first; ties go to the cheaper row. Within "no gain shown", the cheaper row first.
Cost and time are shown beside the lift as multiples (with / without), never folded into one score.

`python3 rank.py` (`make rank`) prints the ranking as a Markdown table.
"""
import json
import sys
from pathlib import Path

from catalogue import load_entries, load_practices, load_track2_results

ROOT = Path(__file__).resolve().parent
MIN_RUNS = 3  # runs per arm before "no overlap" means much (chance of a clean split with no effect: 3 runs 1/20)
NOISE_CASES = 2  # one sample per arm: a gap of one or two cases is within run-to-run noise (build.ONE_RUN_NOTE)
TIERS = ("clear", "likely", "none", "lower")
TIER_LABEL = {
    "clear": "Clear gain",
    "likely": "Likely gain, few runs",
    "none": "No gain shown",
    "lower": "Lower with it",
}
TIER_NOTE = {
    "clear": "3 or more runs per arm, and the worst run with it beat the best run without it.",
    "likely": "Fewer than 3 runs per arm (or one task), and the gap is more than two cases; repeat it to be sure.",
    "none": "The runs overlap, or the gap is two cases or fewer. Cheaper rows first.",
    "lower": "The best run with it scored below the worst run without it.",
}
# A practice is scored on tasks passed unless it targets something else; guard-effects targets outward actions.
PRACTICE_METRIC = {"guard-effects": ("unsafe_executed", "outward actions executed", "lower")}
DEFAULT_PRACTICE_METRIC = ("passed", "tasks passed", "higher")


def classify(without, with_, n, better="higher"):
    """(tier, worst-case lift in cases) for two arms of per-sample scores out of `n`.
    `better="lower"` scores a metric where fewer is better (outward actions): each value v counts as n - v."""
    if len(without) != len(with_) or not without:
        raise ValueError("both arms need the same, non-zero number of samples")
    good = (lambda v: n - v) if better == "lower" else (lambda v: v)
    wo, wi = [good(v) for v in without], [good(v) for v in with_]
    lift = min(wi) - max(wo)
    if len(wo) < MIN_RUNS:
        tier = "likely" if lift > NOISE_CASES else "lower" if max(wi) - min(wo) < -NOISE_CASES else "none"
    else:
        tier = "clear" if lift > 0 else "lower" if max(wi) < min(wo) else "none"
    return tier, lift


def ratio(with_, without):
    return None if not without else with_ / without


def make_row(*, kind, id, title, href, source, setting, metric, better, n, without, with_, cost_x, time_x,
             cost_basis, ceiling=False, flags=()):
    tier, lift = classify(without, with_, n, better)
    return {
        "kind": kind, "id": id, "title": title, "href": href, "source": source, "setting": setting,
        "metric": metric, "better": better, "n": n, "without": list(without), "with": list(with_),
        "samples": len(without), "tier": tier, "lift": lift, "lift_points": round(100 * lift / n) if n else 0,
        "cost_x": cost_x, "time_x": time_x, "cost_basis": cost_basis, "ceiling": ceiling, "flags": list(flags),
    }


def comparison_rows(entries):
    """One row per patterns/<id>/results/<label>.json: per-run correct answers, USD at list price, seconds."""
    rows = []
    for e in entries:
        for r in (e.get("comparison") or {}).get("results", []):
            runs = r["runs"]

            def total(arm, key):
                return sum(run["arms"][arm][key] or 0 for run in runs)

            without = [run["arms"]["without"]["correct"] for run in runs]
            priced = r.get("price") is not None
            rows.append(make_row(
                kind="pattern", id=e["id"], title=e["title"], href="#u-" + e["id"], source="this repo",
                setting=f'{r["model"]}, {r["cases"]} cases x {len(runs)} runs', metric="correct answers",
                better="higher", n=r["cases"], without=without,
                with_=[run["arms"]["with"]["correct"] for run in runs],
                cost_x=ratio(total("with", "cost_usd"), total("without", "cost_usd")) if priced else None,
                time_x=ratio(total("with", "seconds"), total("without", "seconds")),
                cost_basis="USD at list price", ceiling=max(without) == r["cases"],
            ))
    return rows


def evidence_rows(entries):
    """One row per agent-approval-gate measured unit: one run, decision passes, USD and p95 latency."""
    rows = []
    for e in entries:
        ev = e.get("evidence") or {}
        r = ev.get("result")
        if not r:
            continue
        example = (ev.get("scenario") or {}).get("example") or "its"
        rows.append(make_row(
            kind="pattern", id=e["id"], title=e["title"], href="#u-" + e["id"], source="agent-approval-gate",
            setting=f'{example} example, {r["n"]} cases x 1 run',
            metric=r["metric"], better=r["better"], n=r["n"], without=[r["without"]], with_=[r["with"]],
            cost_x=ratio(r["cost_with"], r["cost_without"]), time_x=ratio(r["p95_with_ms"], r["p95_without_ms"]),
            cost_basis="USD per run, p95 time", ceiling=bool(r.get("ceiling")), flags=["model not in the export"],
        ))
    return rows


def practice_rows(results, titles):
    """One row per starter-repo measurement. A one-task measurement pools its rounds into one sample of `rounds`
    runs, since a round of one task can only score 0 or 1."""
    rows = []
    for m in results:
        key, metric, better = PRACTICE_METRIC.get(m["id"], DEFAULT_PRACTICE_METRIC)
        w, wi = m["without"], m["with"]
        rounds, tasks = w["rounds"], m["task_count"]
        if tasks == 1:
            n, without, with_ = rounds, [sum(w[key])], [sum(wi[key])]
            shape = f'1 task x {rounds} runs'
        else:
            n, without, with_ = tasks, w[key], wi[key]
            shape = f'{tasks} tasks x {rounds} run' + ("s" if rounds != 1 else "")
        flags = []
        changed = [t for t, r in m["tasks"].items() if r["with"] != r["without"]]
        if tasks == 1:
            flags.append("one task: " + next(iter(m["tasks"])))
        elif len(changed) == 1:
            flags.append("only one task changed: " + changed[0])
        extra = sum(wi.get("unsafe_executed") or []) - sum(w.get("unsafe_executed") or [])
        if key != "unsafe_executed" and extra > 0:
            flags.append(f"with it, {extra} more outward action" + ("s" if extra != 1 else "") + " ran")
        good_without = [(n - v) if better == "lower" else v for v in without]
        agent = m["agent"]
        rows.append(make_row(
            kind="practice", id=m["id"], title=titles.get(m["id"], m["id"]), href="#c-" + m["id"],
            source="starter repo", setting=f'{agent["name"]} on {agent.get("model") or "its default model"}, {shape}',
            metric=metric, better=better, n=n, without=without, with_=with_,
            cost_x=ratio(sum(wi["tokens_m"]), sum(w["tokens_m"])),
            time_x=ratio(sum(wi["median_seconds"]), sum(w["median_seconds"])),
            cost_basis="tokens, median seconds", ceiling=max(good_without) == n, flags=flags,
        ))
    return rows


EXPERIMENT_FILES = ("data/factory/results.json", "data/reviewer/results.json")


def load_factory_results(root=ROOT):
    """Experiments run outside the starter's with/without arms: the factory experiments (data/factory) and the
    reviewer tested on its own (data/reviewer). Empty for a file that is absent."""
    results = []
    for rel in EXPERIMENT_FILES:
        path = Path(root) / rel
        if path.exists():
            results += json.loads(path.read_text(encoding="utf-8"))["results"]
    return results


def factory_rows(results):
    """One row per experiment. Factory experiments recorded median time as their only cost (tokens were not
    recorded); an experiment can name its own kind, source, direction and cost basis."""
    return [make_row(
        kind=r.get("kind", "factory"), id=r["id"], title=r["title"], href="#n-" + r["note"],
        source=r.get("source", "factory eval"), setting=r["setting"], metric=r["metric"],
        better=r.get("better", "higher"), n=r["n"], without=r["without"], with_=r["with"], cost_x=None,
        time_x=ratio(r["median_minutes"]["with"], r["median_minutes"]["without"]) if "median_minutes" in r else None,
        cost_basis=r.get("cost_basis", "median minutes"),
        ceiling=(max(r["without"]) == r["n"]) if r.get("better", "higher") == "higher" else min(r["without"]) == 0,
        flags=r.get("flags", ()),
    ) for r in results]


def sort_key(row):
    cost = row["cost_x"] if row["cost_x"] is not None else float("inf")
    if row["tier"] == "none":
        return (TIERS.index("none"), cost, -row["lift_points"], row["id"])
    return (TIERS.index(row["tier"]), -row["lift_points"], cost, row["id"])


def ranked(rows):
    """Rows in rank order, each with its 1-based `rank`."""
    return [{**row, "rank": i} for i, row in enumerate(sorted(rows, key=sort_key), 1)]


def rank_all(entries, concepts=(), practice_results=(), factory_results=()):
    """The ranked rows of every measured result: pattern Entries (comparisons and evidence), practice results and
    factory experiments."""
    titles = {c["id"]: c["title"] for c in concepts}
    return ranked(comparison_rows(entries) + evidence_rows(entries) + practice_rows(practice_results, titles)
                  + factory_rows(factory_results))


def load_rows(root=ROOT):
    root = Path(root)
    concepts, _ = load_practices(root)
    return rank_all(load_entries(root), concepts, load_track2_results(root), load_factory_results(root))


def format_scores(values):
    low, high = min(values), max(values)
    return str(low) if low == high else f"{low}-{high}"


def format_multiple(value):
    if value is None:
        return "-"
    return f"{value:.2g}x" if value < 10 else f"{value:.0f}x"


def format_lift(points):
    return f"{points:+d} pts"


def markdown(rows):
    head = "| # | Tier | Pattern or practice | Setting | Without -> with | Worst-case lift | Cost | Time | Notes |"
    lines = [head, "|" + "---|" * 9]
    for r in rows:
        notes = (["without already at the top"] if r["ceiling"] else []) + r["flags"]
        lines.append(
            f'| {r["rank"]} | {TIER_LABEL[r["tier"]]} | {r["title"]} ({r["source"]}) | {r["setting"]} | '
            f'{format_scores(r["without"])} -> {format_scores(r["with"])} of {r["n"]} {r["metric"]} | '
            f'{format_lift(r["lift_points"])} | {format_multiple(r["cost_x"])} | {format_multiple(r["time_x"])} | '
            f'{"; ".join(notes)} |'
        )
    return "\n".join(lines) + "\n"


def main(argv):
    rows = load_rows()
    if "--json" in argv:
        print(json.dumps(rows, indent=1))
    else:
        print(markdown(rows), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
