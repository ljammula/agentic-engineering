#!/usr/bin/env python3
"""Build docs/ from data/aag and src/. `--check` exits 1 naming stale files."""
import html
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PURPOSE = (
    "Agent design patterns, each tested on the same tasks with and without the pattern. "
    "Refresh the concept, quiz yourself, then see what the pattern did to the numbers."
)
STATE_LABEL = {"concept": "concept", "implemented": "built", "measured": "measured"}
VERDICT_LABEL = {"win": "win", "tie": "tie", "loss": "no gain"}


def esc(text):
    return html.escape(str(text), quote=True)


def load(root, data_dir="data/aag"):
    base = Path(root) / data_dir
    bundle = json.loads((base / "bundle.json").read_text(encoding="utf-8"))
    manifest = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
    return bundle, manifest


def content_paths(bundle):
    return [p for p in sorted(bundle["paths"], key=lambda p: p["order"]) if p["units"]]


def question_count(bundle):
    checks = sum(len(u["checks"]) for u in bundle["units"])
    scenarios = sum(len(p.get("scenarios", [])) for p in bundle["paths"])
    return checks + scenarios


def measured(bundle):
    return [u for u in bundle["units"] if u["result"]]


def ordered_units(bundle):
    by_id = {u["id"]: u for u in bundle["units"]}
    return [by_id[i] for p in content_paths(bundle) for i in p["units"]]


def render_stats(bundle):
    items = [
        (len(bundle["units"]), "patterns"),
        (len(measured(bundle)), "measured with and without"),
        (question_count(bundle), "quiz questions"),
    ]
    return "".join(f"<li><b>{n}</b> {esc(label)}</li>" for n, label in items)


AAG_REPO = "https://github.com/ljammula/agent-approval-gate"


def render_source(manifest):
    commit = manifest["commit"]
    href = AAG_REPO + "/tree/" + commit
    return (
        esc("Patterns, results and questions exported from ")
        + '<a href="' + esc(href) + '">' + esc("agent-approval-gate @ " + commit[:7]) + "</a>"
    )


def bar_width(result, key):
    scale = result["n"] if result["decided_by"] == "passes" or "passes" in result["metric"] else max(
        result["with"], result["without"], 1
    )
    return round(100 * result[key] / scale) if scale else 0


def verdict_badge(result):
    v = result["verdict"]
    return f'<span class="badge verdict-{v}">{VERDICT_LABEL[v]}</span>'


def render_ledger(bundle):
    rows = []
    for u in ordered_units(bundle):
        r = u["result"]
        if not r:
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
        counts[u["result"]["verdict"]] += 1
    return f'{counts["win"]} wins, {counts["tie"]} tie, {counts["loss"]} with no gain.'


def render_card(u):
    badges = f'<span class="badge state-{u["state"]}">{STATE_LABEL[u["state"]]}</span>'
    if u["result"]:
        badges += verdict_badge(u["result"])
    return (
        f'<li><a class="card" data-state="{esc(u["state"])}" href="#u-{esc(u["id"])}">'
        f'<span class="card-title">{esc(u["title"])}</span>'
        f'<span class="badges">{badges}</span>'
        f'<span class="card-problem">{esc(u["problem"])}</span></a></li>'
    )


def render_map(bundle):
    by_id = {u["id"]: u for u in bundle["units"]}
    out = []
    for p in content_paths(bundle):
        cards = "".join(render_card(by_id[i]) for i in p["units"])
        out.append(
            f'<section class="path" id="path-{esc(p["id"])}" aria-labelledby="h-{esc(p["id"])}">'
            f'<h3 id="h-{esc(p["id"])}">{esc(p["title"])}</h3><p>{esc(p["summary"])}</p>'
            f'<ul class="cards">{cards}</ul></section>'
        )
    return "".join(out)


def render_unit_shells(bundle):
    # Server-rendered containers: app.js fills them, so every u-<id> anchor exists without JS.
    return "".join(
        f'<article class="unit" id="u-{esc(u["id"])}" data-unit="{esc(u["id"])}" hidden></article>'
        for u in ordered_units(bundle)
    )


def render_filters(bundle):
    opts = ['<option value="all">All paths</option>']
    for p in content_paths(bundle):
        opts.append(f'<option value="{esc(p["id"])}">{esc(p["title"])}</option>')
    choosing = [p for p in bundle["paths"] if p.get("scenarios")]
    for p in choosing:
        opts.append(f'<option value="{esc(p["id"])}">{esc(p["title"])}</option>')
    return "".join(opts)


def client_data(bundle, manifest):
    """The bundle data the page script reads, as JSON safe inside a script element."""
    data = {
        "paths": bundle["paths"],
        "units": bundle["units"],
        "trace_sources": bundle["trace_sources"],
        "commit": manifest["commit"],
        "repo": AAG_REPO,
    }
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def traced_units(bundle):
    return [u for u in ordered_units(bundle) if u.get("traces")]


def video_minutes(seconds):
    minutes = max(1, round(seconds / 60))
    return f"about {minutes} minute" + ("" if minutes == 1 else "s")


def render_trace_links(bundle):
    items = []
    for u in traced_units(bundle):
        label = bundle["trace_sources"][u["traces"]["with"]["source"]]
        items.append(
            f'<li><a href="#u-{esc(u["id"])}">{esc(u["title"])}</a> <span class="muted">{esc(label)}</span></li>'
        )
    return "".join(items)


def render_video(video):
    return (
        '<figure class="demo">'
        f'<video controls preload="none" src="{esc(video["file"])}">'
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


def render_page(template, bundle, manifest):
    choosing = next((p for p in bundle["paths"] if p.get("scenarios")), None) or {
        "title": "Choosing",
        "summary": "",
    }
    values = {
        "PURPOSE": esc(PURPOSE),
        "STATS": render_stats(bundle),
        "SOURCE": render_source(manifest),
        "LEDGER": render_ledger(bundle),
        "VERDICT_TALLY": esc(verdict_tally(bundle)),
        "MAP": render_map(bundle),
        "UNITS": render_unit_shells(bundle),
        "RUNS": render_runs(bundle, manifest),
        "CHOOSING_TITLE": esc(choosing["title"]),
        "CHOOSING_SUMMARY": esc(choosing["summary"]),
        "FILTERS": render_filters(bundle),
        "DATA": client_data(bundle, manifest),
    }
    return re.sub(r"\{\{(\w+)\}\}", lambda m: values[m.group(1)], template)


def build_files(root=ROOT, data_dir="data/aag"):
    """Return {relative docs path: bytes} for everything docs/ should hold."""
    root = Path(root)
    bundle, manifest = load(root, data_dir)
    src = root / "src"
    template = (src / "page.html").read_text(encoding="utf-8")
    files = {
        "index.html": render_page(template, bundle, manifest).encode("utf-8"),
        "app.js": (src / "app.js").read_bytes(),
        "quiz.js": classic_script((src / "quiz.js").read_text(encoding="utf-8"), "Quiz").encode("utf-8"),
        "review.js": classic_script((src / "review.js").read_text(encoding="utf-8"), "Review").encode("utf-8"),
        "style.css": (src / "style.css").read_bytes(),
        ".nojekyll": b"",
    }
    files.update(video_files(root, data_dir, manifest))
    return files


def video_files(root, data_dir, manifest):
    """The demo video and its captions, copied as bytes, when the export has them."""
    video = manifest.get("video")
    if not video:
        return {}
    base = Path(root) / data_dir
    return {
        Path(video[key]).as_posix(): (base / video[key]).read_bytes() for key in ("file", "captions")
    }


def write(root=ROOT, data_dir="data/aag"):
    docs = Path(root) / "docs"
    docs.mkdir(exist_ok=True)
    files = build_files(root, data_dir)
    for name, content in files.items():
        (docs / name).parent.mkdir(parents=True, exist_ok=True)
        (docs / name).write_bytes(content)
    return sorted(files)


def stale(root=ROOT, data_dir="data/aag"):
    docs = Path(root) / "docs"
    out = []
    for name, content in build_files(root, data_dir).items():
        path = docs / name
        if not path.exists() or path.read_bytes() != content:
            out.append(name)
    return out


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
