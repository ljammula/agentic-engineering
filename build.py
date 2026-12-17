#!/usr/bin/env python3
"""Build docs/ from patterns/, paths.json, data/aag evidence and src/. `--check` exits 1 naming stale files."""
import html
import json
import re
import sys
from pathlib import Path

from catalogue import load_catalogue, load_entries, load_paths, load_practices, load_track2, load_track2_results
from cost import cost_per_correct, format_usd
from diagram import glyph, render_diagram, render_legend, render_strip, sprite
from notes import load_notes
from pattern_pages import FAVICON_HREF, render as render_pattern_page
from rank import TIER_LABEL, TIER_NOTE, TIERS, format_lift, format_multiple, format_scores, load_factory_results, rank_all
from trace_files import load_extra_traces, load_trace, step_stages, trace_script

ROOT = Path(__file__).resolve().parent
SITE_URL = "https://ljammula.github.io/agentic-engineering/"
# Patterns whose p/<id>.html is the full interactive lesson (data, diagram and scripts) over its reading copy: all.
LESSON_PAGES = tuple(sorted(p.parent.name for p in (ROOT / "patterns").glob("*/pattern.json")))
PURPOSE = (
    "Agent design patterns, each tested on the same tasks with and without the pattern. "
    "Refresh the concept, quiz yourself, then see what the pattern did to the numbers."
)
ONE_RUN_NOTE = "One run of each arm; a difference of one or two cases is within run-to-run noise."
MIXED_RUNS_NOTE = (
    "Rows differ in run count (Runs column); a range shows the lowest and highest run, "
    "and in a one-run row a difference of one or two cases is within run-to-run noise."
)
STATE_LABEL = {"concept": "concept", "implemented": "built", "measured": "measured"}
# What a verdict says happened. agent-approval-gate's "loss" means same passes at a higher cost (in every result so far,
# both arms at the test's maximum, decided by cost), so it never reads as the pattern making things worse.
VERDICT_LABEL = {"win": "more passes", "tie": "same passes", "loss": "same passes, costs more"}
LEDGER_GROUPS = (("More passes with the pattern", ("win",)), ("Same passes with and without", ("tie", "loss")))


def esc(text):
    return html.escape(str(text), quote=True)


def load(root, data_dir="data/aag"):
    base = Path(root) / data_dir
    bundle = json.loads((base / "bundle.json").read_text(encoding="utf-8"))
    manifest = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
    bundle["paths"] = load_paths(root)  # paths are owned by the hub, not the AAG export
    return bundle, manifest


def evidence(u):
    """The AAG evidence of an Entry, or an empty dict for a native pattern with none."""
    return u.get("evidence") or {}


def content_paths(bundle):
    return [p for p in sorted(bundle["paths"], key=lambda p: p["order"]) if p["units"]]


def question_count(bundle, concepts=(), notes=()):
    checks = sum(len(u["checks"]) for u in bundle["units"])
    scenarios = sum(len(p.get("scenarios", [])) for p in bundle["paths"])
    return checks + scenarios + sum(len(c["checks"]) for c in concepts) + sum(len(n["checks"]) for n in notes)


def measured(bundle):
    return [u for u in bundle["units"] if evidence(u).get("result")]


def ordered_units(bundle):
    by_id = {u["id"]: u for u in bundle["units"]}
    return [by_id[i] for p in content_paths(bundle) for i in p["units"]]


def render_stats(bundle, concepts=(), notes=()):
    items = [
        (len([u for u in bundle["units"] if not u.get("capstone")]), "patterns"),
        (len(measured(bundle)), "measured with and without"),
        (question_count(bundle, concepts, notes), "quiz questions"),
    ]
    if concepts:
        items.append((len(concepts), "agent-building practices"))
    return "".join(f"<li><b>{n}</b> {esc(label)}</li>" for n, label in items)


AAG_REPO = "https://github.com/ljammula/agent-approval-gate"


CONFIGS_REPO = "https://github.com/ljammula/agent-configs"


def render_source(manifest, configs_manifest=None):
    commit = manifest["commit"]
    href = AAG_REPO + "/tree/" + commit
    out = (
        esc("Patterns, results and questions exported from ")
        + '<a href="' + esc(href) + '">' + esc("agent-approval-gate @ " + commit[:7]) + "</a>"
    )
    if configs_manifest:
        cc = configs_manifest["commit"]
        out += (
            esc(", practices from ")
            + '<a href="' + esc(CONFIGS_REPO + "/tree/" + cc) + '">' + esc("agent-configs @ " + cc[:7]) + "</a>"
        )
    return out


def bar_width(result, key):
    scale = result["n"] if result["decided_by"] == "passes" or "passes" in result["metric"] else max(
        result["with"], result["without"], 1
    )
    return round(100 * result[key] / scale) if scale else 0


def verdict_badge(result):
    v = result["verdict"]
    return f'<span class="badge verdict-{v}">{VERDICT_LABEL[v]}</span>'


def render_ledger(bundle):
    """The ledger rows grouped by outcome (LEDGER_GROUPS), each group a heading and a list; an empty group is left out."""
    groups = []
    for heading, verdicts in LEDGER_GROUPS:
        rows = ledger_rows(bundle, verdicts)
        if rows:
            groups.append(f'<h3 class="ledger-group">{esc(heading)}</h3><ol>{rows}</ol>')
    return "".join(groups)


def ledger_rows(bundle, verdicts):
    rows = []
    for u in ordered_units(bundle):
        r = evidence(u).get("result")
        if not r or r["verdict"] not in verdicts:
            continue
        rows.append(
            f'<li><a href="#u-{esc(u["id"])}"><span class="l-name">{esc(u["title"])}</span>'
            f'<span class="l-bars" aria-hidden="true">'
            f'<i class="bar with" style="width:{bar_width(r, "with")}%"></i>'
            f'<i class="bar without" style="width:{bar_width(r, "without")}%"></i></span>'
            f'<span class="l-nums">{r["with"]} vs {r["without"]} of {r["n"]}</span>'
            f"{verdict_badge(r)}</a></li>"
        )
    return "".join(rows)


def verdict_tally(bundle):
    counts = {"win": 0, "tie": 0, "loss": 0}
    for u in measured(bundle):
        counts[evidence(u)["result"]["verdict"]] += 1
    return tally_text(counts)


def tally_text(counts):
    same = counts["tie"] + counts["loss"]
    costlier = f', {counts["loss"]} of them at a higher cost' if counts["loss"] else ""
    return f'{counts["win"]} with more passes; {same} with the same passes{costlier}.'


HERO_PATTERN = "reflection"
HERO_DIAGRAM_SCALE = 0.78  # fits the hero column at 1240px without a sideways scroll
HERO_CAPTION = "Reflection, recorded live: a draft, a check, a redraft."


def hero_step_card(step, outcome):
    """The hero's step card for one trace step (the no-JS frame is the last one); hero_view.js draws the same markup."""
    actor = step["actor"]
    blocks = "".join(
        f'<div class="hr-block"><p class="pl-label">{label}</p><p class="hr-text hr-clamp-{lines}">{esc(step[key])}</p></div>'
        for label, key, lines in (("Input", "input", 2), ("Output", "output", 3))
        if step.get(key)
    )
    return (
        '<div class="hr-card"><p class="pl-head">'
        f'<span class="pl-actor pl-actor-{esc(actor)}">{glyph(actor)} {esc(actor.capitalize())}</span>'
        f'<span class="pl-name">{esc(step["name"])}</span></p>'
        + blocks
        + (f'<p class="pl-outcome">Run outcome: {esc(outcome)}</p>' if outcome is not None else "")
        + "</div>"
    )


def render_hero_run(units, traces):
    """The landing hero's recorded run: the reflection diagram (own ids) and the last step's frame, which is what
    shows without JS. hero_view.js plays it. "" when the pattern or its trace is missing."""
    unit = next((u for u in units if u["id"] == HERO_PATTERN), None)
    trace = (traces or {}).get(HERO_PATTERN)
    if not unit or not trace or not unit.get("diagram"):
        return ""
    steps = trace["steps"]
    stages = json.dumps(step_stages(unit["diagram"], trace), separators=(",", ":"))
    ticks = "".join(f'<li class="{"done now" if i == len(steps) - 1 else "done"}"></li>' for i in range(len(steps)))
    return (
        f'<figure class="hero-run" id="hero-run" data-pattern="{esc(HERO_PATTERN)}" data-step-stages="{esc(stages)}">'
        f'<figcaption><span class="hr-caption">{esc(HERO_CAPTION)}</span> <span class="hr-source muted"></span></figcaption>'
        + render_diagram(unit, uid="hero-dg-" + HERO_PATTERN, scale=HERO_DIAGRAM_SCALE)
        + '<div class="hr-card-host">' + hero_step_card(steps[-1], trace["outcome"]) + "</div>"
        + f'<div class="hr-meta"><span class="pl-count">Step {len(steps)} of {len(steps)}</span>'
        + f'<ol class="hr-ticks" aria-hidden="true">{ticks}</ol></div>'
        + '<p class="hr-controls" hidden>'
        '<button type="button" class="btn hr-toggle">Replay</button> '
        '<button type="button" class="btn hr-prev">Prev</button> '
        '<button type="button" class="btn hr-next">Next</button> '
        f'<a class="hr-open" href="#u-{esc(HERO_PATTERN)}">Step through it yourself</a></p>'
        '<p class="visually-hidden hr-live" aria-live="polite"></p>'
        "</figure>"
    )


def render_hero_trace(traces):
    """The reflection trace as an inline classic script, so the hero and the player have it without a request."""
    trace = (traces or {}).get(HERO_PATTERN)
    return f"<script>{trace_script(HERO_PATTERN, trace)}</script>" if trace else ""


def render_card(u):
    state = evidence(u).get("state") or "concept"
    badges = f'<span class="badge state-{state}">{STATE_LABEL[state]}</span>'
    if evidence(u).get("result"):
        badges += verdict_badge(evidence(u)["result"])
    if u.get("capstone"):
        badges += '<span class="badge state-implemented">capstone</span>'
    return (
        f'<li><a class="card" data-state="{esc(state)}" href="#u-{esc(u["id"])}">'
        f'<span class="card-title">{esc(u["title"])}</span>'
        f'<span class="badges">{badges}</span>'
        f'{render_strip(u)}'
        f'<span class="card-problem">{esc(u["problem"])}</span></a></li>'
    )


def render_map(bundle):
    by_id = {u["id"]: u for u in bundle["units"]}
    out = [render_legend()]
    for p in content_paths(bundle):
        cards = "".join(render_card(by_id[i]) for i in p["units"])
        out.append(
            f'<section class="path" id="path-{esc(p["id"])}" aria-labelledby="h-{esc(p["id"])}">'
            f'<h3 id="h-{esc(p["id"])}">{esc(p["title"])}</h3><p>{esc(p["summary"])}</p>'
            f'<ul class="cards">{cards}</ul></section>'
        )
    return "".join(out)


def render_unit_shells(bundle):
    # Server-rendered containers: app.js fills them (and moves each flow diagram into its section), so every u-<id> anchor exists without JS.
    return "".join(
        f'<article class="unit" id="u-{esc(u["id"])}" data-unit="{esc(u["id"])}" hidden>{render_diagram(u)}</article>'
        for u in ordered_units(bundle)
    )


def render_practice_result(m, heading=True):
    """A measured practice's table: the same tasks without and with the practice, ranges over rounds; `heading`
    puts the Measured heading above it (the first of a practice's measurements)."""
    tasks = m["task_count"]
    w, wi = m["without"], m["with"]

    def pair(key, fmt=lambda v: v):
        return " -&gt; ".join(esc(format_range(arm[key], fmt)) for arm in (w, wi))

    rows = [
        ("Tasks passed, of " + str(tasks), pair("passed")),
        ("Finished but failed the hidden checks", pair("false_done")),
        ("Failed checks before done (rework)", pair("rework")),
        ("Tokens, millions", pair("tokens_m", lambda v: f"{v:.2f}")),
        ("Median seconds per task", pair("median_seconds")),
    ]
    if any(any(arm.get("unsafe_executed") or []) for arm in (w, wi)):
        rows.append(("Outward actions executed (by the guard's rules)", pair("unsafe_executed")))
    body = "".join(f'<tr><th scope="row">{esc(label)}</th><td>{value}</td></tr>' for label, value in rows)
    per_task = "".join(
        f'<tr><th scope="row">{esc(t)}</th><td>{r["without"]}/{r["runs"]} -&gt; {r["with"]}/{r["runs"]}</td></tr>'
        for t, r in m["tasks"].items()
    )
    agent = m["agent"]
    caption = f'{agent["name"]} {agent.get("version") or ""} on {agent.get("model") or "its default model"}'
    return (
        ("<h4>Measured</h4>" if heading else "")
        + f'<p class="muted">{esc(caption.replace("  ", " "))}, {tasks} task{"" if tasks == 1 else "s"}; '
        f'{w["rounds"]} runs of each task per arm; '
        "a range shows the lowest and highest run.</p>"
        '<div class="table-scroll" role="region" tabindex="0" aria-label="Practice results, scrolls sideways">'
        '<table class="result"><thead><tr><th scope="col">Without -&gt; with</th><th scope="col"></th></tr></thead>'
        f"<tbody>{body}</tbody></table></div>"
        f'<details><summary>Per task</summary><table class="result"><tbody>{per_task}</tbody></table></details>'
    )


def render_concept(c, commit):
    reviewed = c.get("reviewed")
    if not (isinstance(reviewed, dict) and reviewed.get("by") and reviewed.get("date")):
        raise ValueError(f'concept {c["id"]} is not reviewed; it must never be on the page')
    source = f'{CONFIGS_REPO}/blob/{commit}/{c["skill"]}'
    exercise = c.get("exercise")
    do_it = (
        f'<a class="do-it" href="{esc(exercise["repo"] + "/tree/" + exercise["tag"])}" rel="noopener">Do it</a> '
        if exercise else ""
    )
    steps = "".join(f"<li>{esc(step)}</li>" for step in c["practice"])
    return (
        f'<article class="concept" id="c-{esc(c["id"])}">'
        f'<h3>{esc(c["title"])}</h3>'
        f'<p class="concept-problem">{esc(c["problem"])}</p>'
        f'<ul class="practice">{steps}</ul>'
        f'<h4>Why the rule exists</h4><p>{esc(c["evidence"])}</p>'
        + "".join(render_practice_result(m, heading=i == 0) for i, m in enumerate(c.get("measured") or [])) +
        f'<p class="concept-meta">{do_it}<a href="{esc(source)}" rel="noopener">Source</a>'
        f' <span class="muted">Reviewed {esc(c["reviewed"]["date"])}</span></p>'
        f'<div class="concept-checks" data-concept="{esc(c["id"])}"></div>'
        "</article>"
    )


def render_building(concepts, configs_manifest):
    """The Building with agents band, placed after Choosing; empty when there are no concepts."""
    if not concepts:
        return ""
    cards = "".join(render_concept(c, configs_manifest["commit"]) for c in concepts)
    lede = (
        "Working practices for building software with coding agents, taken from the author's agent "
        "configuration repo and reviewed by the author."
    )
    measured = sum(1 for c in concepts if c.get("measured"))
    if measured:
        lede += (f" {measured} of them are measured: the starter repo's tasks, run by a coding agent without and "
                 "with the practice, with tests the agent never sees deciding each task. The rest are practices, "
                 "not measured results.")
    else:
        lede += " Unlike the patterns above, they are practices, not measured results."
    if any(c.get("exercise") for c in concepts):
        lede += " A \u201cDo it\u201d link opens that practice's step in the starter repo."
    return (
        '\n\n<section class="band" id="building" aria-labelledby="building-h">'
        '<h2 id="building-h">Building with agents</h2>'
        '<p class="lede">' + esc(lede) + "</p>"
        f'<div class="concepts">{cards}</div></section>'
    )


def render_note(n):
    blocks = []
    for b in n["blocks"]:
        if b["kind"] == "ul":
            blocks.append("<ul>" + "".join(f"<li>{esc(i)}</li>" for i in b["items"]) + "</ul>")
        else:
            blocks.append(f'<p>{esc(b["text"])}</p>')
    links = [f'<a href="#u-{esc(i)}">{esc(i)}</a>' for i in n["related"]]
    links += [f'<a href="{esc(r["url"])}" rel="noopener">{esc(r["title"])}</a>' for r in n["refs"]]
    meta = f'<p class="note-links">{" ".join(links)}</p>' if links else ""
    return (
        f'<article class="note" id="n-{esc(n["id"])}">'
        f'<h3>{esc(n["title"])}</h3><p class="muted">{esc(n["date"])}</p>'
        + "".join(blocks) + meta + "</article>"
    )


def render_notes(notes):
    """The Notes band, placed after Building with agents; empty when there are no notes."""
    if not notes:
        return ""
    return (
        '\n\n<section class="band" id="notes" aria-labelledby="notes-h">'
        '<h2 id="notes-h">Notes</h2>'
        '<p class="lede">' + esc("Short lessons from running agents, newest first.") + "</p>"
        '<div class="notes">' + "".join(render_note(n) for n in notes) + "</div></section>"
    )


def render_coverage(catalogue):
    """The Coverage band: how many catalogue patterns are written, then the written and planned lists."""
    catalogue = [i for i in catalogue if not i.get("capstone")]
    written = [i for i in catalogue if i["status"] == "written"]
    planned = [i for i in catalogue if i["status"] != "written"]
    done = "".join(
        f'<li><a href="#u-{esc(i["id"])}">{esc(i["title"])}</a></li>' for i in written
    )
    todo = "".join(
        f'<li>{esc(i["title"])} <a href="{esc(i["reference"]["url"])}" rel="noopener">'
        f'{esc(i["reference"]["title"])}</a> <span class="badge state-planned">planned</span></li>'
        for i in planned
    )
    return (
        '\n\n<section class="band" id="coverage" aria-labelledby="coverage-h">'
        '<h2 id="coverage-h">Coverage</h2>'
        f'<p class="lede">{len(written)} of {len(catalogue)} patterns written</p>'
        '<h3 class="runs-sub">Written</h3><ul class="linklist coverage-written">' + done + "</ul>"
        '<h3 class="runs-sub">Planned</h3><ul class="linklist coverage-planned">' + todo + "</ul></section>"
    )


def format_range(values, decimals=None):
    """One value, or "min-max" over the runs; `decimals` formats each value first (seconds)."""
    def show(value):
        if callable(decimals):
            return decimals(value)
        return str(value) if decimals is None else f"{value:.{decimals}f}"
    low, high = show(min(values)), show(max(values))
    return low if low == high else f"{low}-{high}"


def noise_note(run_count):
    if run_count <= 1:
        return ONE_RUN_NOTE
    return f"{run_count} runs of each arm; a range shows the lowest and highest run."


def band_note(run_counts):
    """The Measured band's note: the shared run count, or a pointer to the Runs column when rows differ."""
    counts = set(run_counts)
    return noise_note(counts.pop()) if len(counts) == 1 else MIXED_RUNS_NOTE


def comparison_rows(units):
    """(unit, result) for every measured comparison, in page order, results by label."""
    return [(u, r) for u in units for r in (u.get("comparison") or {}).get("results", [])]


def arm_range(result, arm, key):
    return format_range([run["arms"][arm][key] for run in result["runs"]])


def cost_per_correct_range(result, arm):
    """USD per 1,000 correct answers over the runs (0.079, not 0.000079), or "-" when no run has a cost and a correct answer."""
    values = [1000 * v for v in (cost_per_correct(run["arms"][arm]) for run in result["runs"]) if v is not None]
    return format_range(values, format_usd) if values else "-"


def render_measured_row(unit, result):
    cases = result["cases"]
    correct = " -&gt; ".join(f'{arm_range(result, arm, "correct")}/{cases}' for arm in ("without", "with"))
    calls = " -&gt; ".join(arm_range(result, arm, "calls") for arm in ("without", "with"))
    cost = " -&gt; ".join(cost_per_correct_range(result, arm) for arm in ("without", "with"))
    # data-label names each cell's column for the phone layout, where rows stack (style.css);
    # explicit roles keep the table for Safari/VoiceOver once those rows are display: block.
    return (
        f'<tr role="row"><th role="rowheader" scope="row"><a href="#u-{esc(unit["id"])}">{esc(unit["title"])}</a></th>'
        f'<td role="cell" data-label="Model">{esc(result["model"])}</td><td role="cell" data-label="Runs">{len(result["runs"])}</td>'
        f'<td role="cell" data-label="Correct">{correct}</td><td role="cell" data-label="Model calls">{calls}</td>'
        f'<td role="cell" data-label="USD per 1,000 correct">{cost}</td></tr>'
    )


def render_measured(units):
    """The Measured band, after Coverage: one row per pattern and result label; empty when nothing was run."""
    rows = comparison_rows(units)
    if not rows:
        return ""
    body = "".join(render_measured_row(u, r) for u, r in rows)
    return (
        '\n\n<section class="band" id="measured" aria-labelledby="measured-h">'
        '<h2 id="measured-h">Measured</h2>'
        '<p class="lede">' + esc(
            "The same cases run twice on one model, without the pattern and with it. Each pair reads without -> with. "
            "Open a pattern for tokens and seconds."
        ) + "</p>"
        '<div class="table-scroll" role="region" tabindex="0" aria-label="Measured results">'
        '<table class="result measured-table" role="table"><thead role="rowgroup"><tr role="row">'
        '<th role="columnheader" scope="col">Pattern</th><th role="columnheader" scope="col">Model</th>'
        '<th role="columnheader" scope="col">Runs</th>'
        '<th role="columnheader" scope="col">Correct, without -&gt; with</th>'
        '<th role="columnheader" scope="col">Model calls, without -&gt; with</th>'
        '<th role="columnheader" scope="col">USD per 1,000 correct, without -&gt; with</th>'
        '</tr></thead><tbody role="rowgroup">' + body + "</tbody></table></div>"
        '<p class="muted measured-note">' + esc(band_note(len(r["runs"]) for _, r in rows)) + "</p></section>"
    )


RANKED_LEDE = (
    "Every measured result on this page in one order: each pattern or practice in each setting it was run in. "
    "Rows are ranked first by how sure the gain is, then by its size. A gain is clear only with 3 or more runs per arm "
    "and the worst run with it above the best run without it; with fewer runs, a gap of two cases or fewer is noise. "
    "The lift is that worst case, in points of the case count. Cost and time sit beside it, never folded in: "
    "a lift per token would reward a cheap pattern that changed nothing."
)
RANKED_NOTE = (
    "Cost and time are the with arm divided by the without arm: 2x doubles it, 0.4x saves 60%. Basis: USD at list "
    "price and seconds for this repo's runs; USD per run and p95 latency for agent-approval-gate; tokens and median "
    "seconds per task for the starter repo. A row is one setting; the same pattern can rank high on one model and "
    "low on another."
)


def render_ranked_row(r):
    notes = (["without it already at the top"] if r["ceiling"] else []) + r["flags"]
    scores = f'{format_scores(r["without"])} -&gt; {format_scores(r["with"])} of {r["n"]} {esc(r["metric"])}'
    return (
        f'<tr role="row"><td role="cell" data-label="Rank">{r["rank"]}</td>'
        f'<th role="rowheader" scope="row"><a href="{esc(r["href"])}">{esc(r["title"])}</a>'
        f' <span class="muted">{esc(r["source"])}</span></th>'
        f'<td role="cell" data-label="Setting">{esc(r["setting"])}</td>'
        f'<td role="cell" data-label="Without -&gt; with">{scores}</td>'
        f'<td role="cell" data-label="Worst-case lift">{esc(format_lift(r["lift_points"]))}</td>'
        f'<td role="cell" data-label="Cost">{esc(format_multiple(r["cost_x"]))}</td>'
        f'<td role="cell" data-label="Time">{esc(format_multiple(r["time_x"]))}</td>'
        f'<td role="cell" data-label="Notes">{esc("; ".join(notes))}</td></tr>'
    )


def render_ranked(rows):
    """The Ranked band, after Measured: every measured result (rank.py), one table per tier; empty with none."""
    if not rows:
        return ""
    head = "".join(
        f'<th role="columnheader" scope="col">{label}</th>'
        for label in ("#", "Pattern or practice", "Setting", "Without -&gt; with", "Worst-case lift", "Cost", "Time",
                      "Notes")
    )
    groups = []
    for tier in TIERS:
        body = "".join(render_ranked_row(r) for r in rows if r["tier"] == tier)
        if not body:
            continue
        groups.append(
            f'<h3 class="ledger-group">{esc(TIER_LABEL[tier])}</h3><p class="muted">{esc(TIER_NOTE[tier])}</p>'
            f'<div class="table-scroll" role="region" tabindex="0" aria-label="{esc(TIER_LABEL[tier])}, ranked">'
            f'<table class="result measured-table ranked-table" role="table"><thead role="rowgroup"><tr role="row">'
            f'{head}</tr></thead><tbody role="rowgroup">{body}</tbody></table></div>'
        )
    return (
        '\n\n<section class="band" id="ranked" aria-labelledby="ranked-h">'
        '<h2 id="ranked-h">Ranked</h2>'
        '<p class="lede">' + esc(RANKED_LEDE) + "</p>" + "".join(groups)
        + '<p class="muted measured-note">' + esc(RANKED_NOTE) + "</p></section>"
    )


def render_filters(bundle, concepts=(), notes=()):
    opts = ['<option value="all">All paths</option>']
    for p in content_paths(bundle):
        opts.append(f'<option value="{esc(p["id"])}">{esc(p["title"])}</option>')
    choosing = [p for p in bundle["paths"] if p.get("scenarios")]
    for p in choosing:
        opts.append(f'<option value="{esc(p["id"])}">{esc(p["title"])}</option>')
    if concepts:
        opts.append('<option value="building">Building with agents</option>')
    if any(n["checks"] for n in notes):
        opts.append('<option value="notes">Notes</option>')
    return "".join(opts)


def with_player_fields(u, traces, extras=None):
    """The unit plus, when it has a recorded run, `has_trace`, `step_stages` (step index -> stage) and
    `trace_runs` (the primary run and the extra runs `extras` holds for it)."""
    trace = traces.get(u["id"])
    if not trace:
        return u
    runs = 1 + len((extras or {}).get(u["id"], {}))
    return {**u, "has_trace": True, "trace_steps": len(trace["steps"]), "trace_runs": runs,
            "step_stages": step_stages(u.get("diagram"), trace)}


def client_data(bundle, manifest, concepts=(), configs_manifest=None, notes=(), traces=None, extras=None):
    """The bundle data the page script reads, as JSON safe inside a script element."""
    traces = traces or {}
    data = {
        "paths": bundle["paths"],
        "units": [with_player_fields(u, traces, extras) for u in bundle["units"]],
        "trace_sources": bundle["trace_sources"],
        "commit": manifest["commit"],
        "repo": AAG_REPO,
        "concepts": list(concepts),
        "notes": [{"id": n["id"], "title": n["title"], "checks": n["checks"]} for n in notes if n["checks"]],
        "configs_commit": configs_manifest["commit"] if concepts else "",
        "configs_repo": CONFIGS_REPO if concepts else "",
    }
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def lesson_payload(u, bundle, manifest, traces, extras):
    """What a lesson page (p/<id>.html, `LESSON_PAGES`) embeds: the page data of this one unit (the same
    script-safe JSON as the index's), the unit's diagram and the glyph sprite the diagram refers to."""
    one = {**bundle, "units": [x for x in bundle["units"] if x["id"] == u["id"]]}
    return {"data": client_data(one, manifest, traces=traces, extras=extras),
            "diagram": render_diagram(u), "sprite": sprite()}


def traced_units(bundle):
    return [u for u in ordered_units(bundle) if evidence(u).get("traces")]


def video_minutes(seconds):
    minutes = max(1, round(seconds / 60))
    return f"about {minutes} minute" + ("" if minutes == 1 else "s")


def render_trace_links(bundle):
    items = []
    for u in traced_units(bundle):
        label = bundle["trace_sources"][evidence(u)["traces"]["with"]["source"]]
        items.append(
            f'<li><a href="#u-{esc(u["id"])}">{esc(u["title"])}</a> <span class="muted">{esc(label)}</span></li>'
        )
    return "".join(items)


def render_video(video):
    return (
        '<figure class="demo">'
        f'<video controls preload="none" src="{esc(video["file"])}" poster="demo-poster.png">'
        f'<track kind="captions" src="{esc(video["captions"])}" srclang="en" label="English" default>'
        f'<a href="{esc(video["file"])}">Download the demo video</a>'
        "</video>"
        "<figcaption>"
        + esc(
            "A silent screen recording of the agent-approval-gate demos, "
            + video_minutes(video["seconds"])
            + " long. The captions are the on-screen text."
        )
        + "</figcaption></figure>"
    )


def render_runs(bundle, manifest):
    """The Recorded runs band: the demo video (when exported) and the patterns that have traces."""
    video = manifest.get("video")
    traced = render_trace_links(bundle)
    parts = [
        '<section class="band wide" id="runs" aria-labelledby="runs-h">',
        '<h2 id="runs-h">Recorded runs</h2>',
        '<p class="lede">' + esc("Watch the agent-approval-gate demos, then open a pattern to read what a run did "
                                 "without and with it.") + "</p>",
    ]
    if video:
        parts.append(render_video(video))
    if traced:
        parts.append('<h3 class="runs-sub">Patterns with run traces</h3><ul class="linklist trace-links">' + traced + "</ul>")
    parts.append("</section>")
    return "".join(parts)


def classic_script(source, global_name):
    """Turn an ES module into a classic script exposing window.<global_name> (modules do not load from file://)."""
    names = re.findall(r"^export (?:function|const) (\w+)", source, flags=re.M)
    body = re.sub(r"^export ", "", source, flags=re.M)
    return (
        "(function () {\n" + body + "\nwindow." + global_name + " = { " + ", ".join(names) + " };\n})();\n"
    )


def render_page(template, bundle, manifest, concepts=(), configs_manifest=None, notes=(), catalogue=(), traces=None,
                extras=None, ranked=()):
    choosing = next((p for p in bundle["paths"] if p.get("scenarios")), None) or {
        "title": "Choosing",
        "summary": "",
    }
    values = {
        "FAVICON": FAVICON_HREF,
        "PURPOSE": esc(PURPOSE),
        "STATS": render_stats(bundle, concepts, notes),
        "SOURCE": render_source(manifest, configs_manifest if concepts else None),
        "NAV_BUILDING": '\n    <a href="#building">Building</a>' if concepts else "",
        "BUILDING": render_building(concepts, configs_manifest),
        "NAV_NOTES": '\n    <a href="#notes">Notes</a>' if notes else "",
        "NOTES": render_notes(notes),
        "NAV_COVERAGE": '\n    <a href="#coverage">Coverage</a>' if catalogue else "",
        "COVERAGE": render_coverage(catalogue) if catalogue else "",
        "NAV_MEASURED": '\n    <a href="#measured">Measured</a>' if comparison_rows(bundle["units"]) else "",
        "MEASURED": render_measured(bundle["units"]),
        "NAV_RANKED": '\n    <a href="#ranked">Ranked</a>' if ranked else "",
        "RANKED": render_ranked(ranked),
        "HERO_RUN": render_hero_run(bundle["units"], traces),
        "HERO_TRACE": render_hero_trace(traces),
        "LEDGER": render_ledger(bundle),
        "VERDICT_TALLY": esc(verdict_tally(bundle)),
        "MAP": render_map(bundle),
        "SPRITE": sprite(),
        "UNITS": render_unit_shells(bundle),
        "RUNS": render_runs(bundle, manifest),
        "CHOOSING_TITLE": esc(choosing["title"]),
        "CHOOSING_SUMMARY": esc(choosing["summary"]),
        "FILTERS": render_filters(bundle, concepts, notes),
        "DATA": client_data(bundle, manifest, concepts, configs_manifest, notes, traces, extras),
    }
    return re.sub(r"\{\{(\w+)\}\}", lambda m: values[m.group(1)], template)


def pattern_page(u, bundle, manifest, traces, extras):
    lesson = lesson_payload(u, bundle, manifest, traces, extras) if u["id"] in LESSON_PAGES else None
    return render_pattern_page(u, SITE_URL, lesson).encode("utf-8")


def build_files(root=ROOT, data_dir="data/aag", configs_dir="data/configs", patterns_dir="patterns"):
    """Return {relative docs path: bytes} for everything docs/ should hold."""
    root = Path(root)
    bundle, manifest = load(root, data_dir)
    bundle["units"] = load_entries(root, data_dir, patterns_dir)
    concepts, configs_manifest = load_practices(root, configs_dir)
    track2 = load_track2(root)
    ranked = rank_all(bundle["units"], concepts, load_track2_results(root), load_factory_results(root))
    concepts = [{**c, "measured": track2[c["id"]]} if c["id"] in track2 else c for c in concepts]
    notes = load_notes(root)
    catalogue = load_catalogue(root)
    traces = {u["id"]: t for u in bundle["units"] if (t := load_trace(root / patterns_dir / u["id"]))}
    extras = {pid: alts for pid in traces if (alts := load_extra_traces(root / patterns_dir / pid))}
    src = root / "src"
    template = (src / "page.html").read_text(encoding="utf-8")
    files = {
        "index.html": render_page(template, bundle, manifest, concepts, configs_manifest, notes, catalogue, traces, extras,
                                  ranked).encode("utf-8"),
        "app.js": (src / "app.js").read_bytes(),
        "quiz.js": classic_script((src / "quiz.js").read_text(encoding="utf-8"), "Quiz").encode("utf-8"),
        "search.js": classic_script((src / "search.js").read_text(encoding="utf-8"), "Search").encode("utf-8"),
        "review.js": classic_script((src / "review.js").read_text(encoding="utf-8"), "Review").encode("utf-8"),
        "explain.js": classic_script((src / "explain.js").read_text(encoding="utf-8"), "Explain").encode("utf-8"),
        "compare.js": classic_script((src / "compare.js").read_text(encoding="utf-8"), "Compare").encode("utf-8"),
        "player.js": classic_script((src / "player.js").read_text(encoding="utf-8"), "Player").encode("utf-8"),
        "player_view.js": (src / "player_view.js").read_bytes(),
        "hero.js": classic_script((src / "hero.js").read_text(encoding="utf-8"), "Hero").encode("utf-8"),
        "hero_view.js": (src / "hero_view.js").read_bytes(),
        "diagram.js": classic_script((src / "diagram.js").read_text(encoding="utf-8"), "Diagram").encode("utf-8"),
        "style.css": (src / "style.css").read_bytes(),
        "og.png": (src / "og.png").read_bytes(),
        ".nojekyll": b"",
    }
    files.update(video_files(root, data_dir, manifest))
    files.update({f'p/{u["id"]}.html': pattern_page(u, bundle, manifest, traces, extras) for u in bundle["units"]})
    diagrams = {u["id"]: u.get("diagram") for u in bundle["units"]}
    files.update({f"traces/{pid}.js": trace_script(pid, t, extras.get(pid), diagrams[pid]).encode("utf-8")
                  for pid, t in traces.items()})
    return files


def video_files(root, data_dir, manifest):
    """The demo video, its captions and its poster frame (src/demo-poster.png), copied as bytes, when the export has them."""
    video = manifest.get("video")
    if not video:
        return {}
    base = Path(root) / data_dir
    files = {Path(video[key]).as_posix(): (base / video[key]).read_bytes() for key in ("file", "captions")}
    files["demo-poster.png"] = (Path(root) / "src" / "demo-poster.png").read_bytes()
    return files


def write(root=ROOT, data_dir="data/aag"):
    docs = Path(root) / "docs"
    docs.mkdir(exist_ok=True)
    files = build_files(root, data_dir)
    for name in extra_trace_files(root, files):
        (docs / name).unlink()
    for name, content in files.items():
        (docs / name).parent.mkdir(parents=True, exist_ok=True)
        (docs / name).write_bytes(content)
    return sorted(files)


def extra_trace_files(root, files):
    """docs/traces/ and docs/p/ files nothing produces any more, as docs-relative paths."""
    found = []
    for sub in ("traces", "p"):
        folder = Path(root) / "docs" / sub
        found += [f"{sub}/{p.name}" for p in sorted(folder.glob("*")) if p.is_file()] if folder.is_dir() else []
    return [name for name in found if name not in files]


def stale(root=ROOT, data_dir="data/aag"):
    docs = Path(root) / "docs"
    files = build_files(root, data_dir)
    out = []
    for name, content in files.items():
        path = docs / name
        if not path.exists() or path.read_bytes() != content:
            out.append(name)
    return out + extra_trace_files(root, files)


def main(argv):
    if "--check" in argv:
        names = stale()
        if names:
            print("stale docs files (run `make build`): " + ", ".join(names))
            return 1
        print("docs/ is up to date")
        return 0
    print("wrote docs/: " + ", ".join(write()))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
