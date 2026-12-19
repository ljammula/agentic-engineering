"""Published evidence per pattern and practice: check data/published/evidence.json and render EVIDENCE.md.

python3 published_evidence.py           write EVIDENCE.md
python3 published_evidence.py --check   exit 1 if the data is invalid or EVIDENCE.md is stale
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "published" / "evidence.json"
PAGE = ROOT / "EVIDENCE.md"

KINDS = ("practice", "pattern")
EVIDENCE = {
    "controlled": "Controlled",
    "benchmark": "Benchmark of skill",
    "vendor": "Vendor report",
    "anecdote": "Anecdote",
    "opinion": "Opinion",
    "none": "No with-vs-without test",
}
GROUPS = {
    "practices": "Coding practices",
    "workflows": "Workflows and reasoning",
    "retrieval-tools": "Retrieval, memory and tools",
    "multi-agent": "Multi-agent, review and judging",
    "safety-ops": "Safety and operations",
}
KEYS = {"id", "kind", "group", "evidence", "benchmark", "finding", "ours", "sources"}

INTRO = """# Published evidence

What papers, benchmarks and vendor reports say about each pattern and practice, beside our own result. Generated
from `data/published/evidence.json` by `published_evidence.py`; edit the JSON, then run `make evidence`.

In short: the large published gains (chain of thought, Tree of Thoughts, Reflexion, voting) come from 2022-2023 papers
on weaker models, and 2025-2026 follow-ups find them smaller on current models. The gains that last need an outside
check: tests, a verifier or a vote. That matches our Ranked band: our gains show up where the bare model is weak, and
most "no gain" rows started at the ceiling.

Evidence: **Controlled** = the paper ran with and without; **Benchmark of skill** = scores models, not the pattern;
**Vendor report** = internal numbers with little method; **No with-vs-without test** = nothing measures the pattern
itself. "Ours" is the Ranked band (`make rank`) as of the checked date.
"""


def ids_known(root=ROOT):
    """Pattern ids from catalogue.json and practice ids from paths.json."""
    patterns = {p["id"] for p in json.loads((root / "catalogue.json").read_text())["patterns"]}
    practices = set(json.loads((root / "paths.json").read_text()).get("practices", []))
    return patterns, practices


def problems(doc, patterns, practices):
    """Every problem in the evidence data, as text; empty when valid."""
    out = []
    if not isinstance(doc.get("checked"), str) or len(doc["checked"]) != 10:
        out.append("checked: an ISO date is required")
    seen = set()
    for i, entry in enumerate(doc.get("entries", [])):
        where = f"entries[{i}] {entry.get('id', '?')}"
        if set(entry) != KEYS:
            out.append(f"{where}: keys must be {sorted(KEYS)}")
            continue
        if entry["id"] in seen:
            out.append(f"{where}: duplicate id")
        seen.add(entry["id"])
        if entry["kind"] not in KINDS:
            out.append(f"{where}: kind must be one of {KINDS}")
        known = practices if entry["kind"] == "practice" else patterns
        if entry["id"] not in known:
            out.append(f"{where}: not a known {entry['kind']} id")
        if entry["group"] not in GROUPS:
            out.append(f"{where}: group must be one of {sorted(GROUPS)}")
        if entry["evidence"] not in EVIDENCE:
            out.append(f"{where}: evidence must be one of {sorted(EVIDENCE)}")
        for field in ("finding", "ours"):
            if not entry[field].strip() or "|" in entry[field]:
                out.append(f"{where}: {field} must be non-empty text without '|'")
        if "|" in entry["benchmark"]:
            out.append(f"{where}: benchmark must not contain '|'")
        if not entry["sources"]:
            out.append(f"{where}: at least one source")
        for s in entry["sources"]:
            if set(s) != {"title", "url"} or not s["url"].startswith("https://") or "|" in s["title"]:
                out.append(f"{where}: source needs a title without '|' and an https url")
    missing = (patterns | practices) - seen
    if missing:
        out.append(f"no entry for: {', '.join(sorted(missing))}")
    return out


def render(doc, titles):
    """EVIDENCE.md text: one table per group, entries in file order."""
    lines = [INTRO.rstrip(), "", f"Checked: {doc['checked']}.", ""]
    for group, heading in GROUPS.items():
        rows = [e for e in doc["entries"] if e["group"] == group]
        if not rows:
            continue
        lines += [f"## {heading}", "", "| Name | Published benchmark and finding | Evidence | Ours | Sources |",
                  "|---|---|---|---|---|"]
        for e in rows:
            bench = f"*{e['benchmark']}.* " if e["benchmark"] else ""
            links = "; ".join(f"[{s['title']}]({s['url']})" for s in e["sources"])
            name = titles.get(e["id"], e["id"])
            lines.append(f"| {name} (`{e['id']}`) | {bench}{e['finding']} | {EVIDENCE[e['evidence']]} | {e['ours']} | {links} |")
        lines.append("")
    return "\n".join(lines)


def titles(root=ROOT):
    """Display titles: patterns from catalogue.json, practices from data/configs when present (else by id)."""
    out = {p["id"]: p["title"] for p in json.loads((root / "catalogue.json").read_text())["patterns"]}
    configs = root / "data" / "configs" / "bundle.json"
    if configs.exists():
        out.update({c["id"]: c["title"] for c in json.loads(configs.read_text()).get("concepts", [])})
    return out


def main(argv):
    doc = json.loads(DATA.read_text())
    patterns, practices = ids_known()
    found = problems(doc, patterns, practices)
    if found:
        print("\n".join(found))
        return 1
    text = render(doc, titles())
    if "--check" in argv:
        if not PAGE.exists() or PAGE.read_text() != text:
            print("EVIDENCE.md is stale: run make evidence")
            return 1
        return 0
    PAGE.write_text(text)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
