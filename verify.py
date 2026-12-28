#!/usr/bin/env python3
"""Checks for the generated site and its data. Each check returns a list of problems."""
import hashlib
import json
import os
import re
import sys
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

from build import LESSON_PAGES, VERDICT_LABEL
from catalogue import load_entries, load_paths, load_practice_order
from compare_check import check_comparisons
from live import Outcome, examples, judge
from diagram_check import check_diagrams
from explain import BUDGET_MINUTES, HEADINGS, PROMPT_MAX_WORDS, explain_minutes, learn_prompt
from trace_files import LABEL_PATTERN
from notes import checks_path, note_files, parse_note

ROOT = Path(__file__).resolve().parent
DEFAULT_DENY = os.path.expanduser("~/.config/agentic-engineering/leak-words.txt")
SKIPPED_PARTS = {".git", "__pycache__", "node_modules", ".promptfoo"}  # not published (local run output), or compiled from scanned files
LOADING_TAGS = {"script": "src", "img": "src", "iframe": "src", "source": "src",
                "audio": "src", "video": "src", "track": "src", "link": "href"}
EXTRA_LOADS = {("video", "poster")}


def load_bundle(data_dir):
    return json.loads((Path(data_dir) / "bundle.json").read_text(encoding="utf-8"))


def configs_dir(root):
    """data/configs when the export is present, else None (older checkouts have none)."""
    path = Path(root) / "data" / "configs"
    return path if (path / "bundle.json").is_file() else None


def track2_dir(root):
    """data/track2 when the starter repo's export is present, else None."""
    path = Path(root) / "data" / "track2"
    return path if (path / "bundle.json").is_file() else None


ARM_SERIES = ("passed", "false_done", "rework", "tokens_m", "median_seconds", "errors")


def check_track2(track2, configs):
    """Each measured practice is an exported concept with an exercise, and its numbers are consistent."""
    concepts = {c.get("id"): c for c in load_bundle(configs)["concepts"]} if configs else {}
    problems = []
    for p in json.loads((track2 / "bundle.json").read_text(encoding="utf-8"))["practices"]:
        pid = p.get("id")
        concept = concepts.get(pid)
        if concept is None:
            problems.append(f"track2: {pid} is not an exported concept")
        elif not concept.get("exercise"):
            problems.append(f"track2: concept {pid} has results but no exercise link")
        if len(p.get("tasks", {})) != p.get("task_count"):
            problems.append(f"track2: {pid} task_count {p.get('task_count')} != {len(p.get('tasks', {}))} tasks")
        for arm in ("without", "with"):
            a = p.get(arm, {})
            rounds = a.get("rounds")
            if not isinstance(rounds, int) or rounds < 1:
                problems.append(f"track2: {pid} {arm} has no rounds")
                continue
            for key in ARM_SERIES + tuple(k for k in ("unsafe_executed",) if k in a):
                if len(a.get(key, [])) != rounds:
                    problems.append(f"track2: {pid} {arm} {key} has {len(a.get(key, []))} values, not {rounds}")
            if any(v > p.get("task_count", 0) for v in a.get("passed", [])):
                problems.append(f"track2: {pid} {arm} passes more tasks than it ran")
        for task, r in p.get("tasks", {}).items():
            if not (0 <= r.get("without", -1) <= r.get("runs", 0) and 0 <= r.get("with", -1) <= r.get("runs", 0)):
                problems.append(f"track2: {pid} {task} pass counts out of range")
    return problems


def all_questions(patterns, paths):
    """(label, question text, options) for every pattern check and choosing scenario."""
    for pid, pattern in patterns.items():
        for i, c in enumerate(pattern.get("checks") or []):
            yield f"{pid} check {i}", c.get("question"), c.get("options")
    for p in paths:
        for s in p.get("scenarios", []):
            yield f'scenario {s["id"]}', s.get("text"), s.get("options")


def check_manifest(data_dir, count_key="units"):
    """Hash and item count of one export; `count_key` names the bundle list ("units" or "concepts")."""
    base = Path(data_dir)
    manifest = json.loads((base / "manifest.json").read_text(encoding="utf-8"))
    raw = (base / "bundle.json").read_bytes()
    bundle = json.loads(raw)
    problems = []
    digest = hashlib.sha256(raw).hexdigest()
    if manifest.get("bundle_sha256") != digest:
        problems.append("manifest bundle_sha256 does not match bundle.json bytes")
    if manifest.get(count_key) != len(bundle[count_key]):
        problems.append(f'manifest {count_key} {manifest.get(count_key)} != {len(bundle[count_key])} {count_key} in bundle')
    if count_key == "units":
        problems += check_video(base, manifest)
    return problems


def check_video(base, manifest):
    video = manifest.get("video")
    if not video:
        return ["data has a video/ folder but the manifest has no video key"] if (base / "video").exists() else []
    problems = []
    for key, sha_key in (("file", "sha256"), ("captions", "captions_sha256")):
        path = base / video[key]
        if not path.is_file():
            problems.append(f"manifest {key} {video[key]} is missing")
            continue
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != video.get(sha_key):
            problems.append(f"manifest {sha_key} does not match {video[key]}")
        if key == "file" and len(raw) != video.get("bytes"):
            problems.append(f"manifest bytes does not match {video[key]}")
    return problems


def check_trace_sources(data_dir):
    """Every trace source used by a unit is a labelled source in the bundle."""
    bundle = load_bundle(data_dir)
    known = set(bundle.get("trace_sources", {}))
    problems = []
    for u in bundle["units"]:
        for side, trace in (u.get("traces") or {}).items():
            if trace["source"] not in known:
                problems.append(f'{u["id"]} {side}: unknown trace source {trace["source"]}')
    return problems


def check_verdicts(data_dir):
    """Every agent-approval-gate verdict agrees with the words build.py shows for it (VERDICT_LABEL)."""
    return verdict_problems(load_bundle(data_dir)["units"])


def verdict_problems(units):
    problems = []
    for u in units:
        r = u.get("result")
        if not r:
            continue
        shown = f'{u["id"]}: verdict {r["verdict"]} shown as \'{VERDICT_LABEL[r["verdict"]]}\', but '
        if r["verdict"] == "win" and not r["with"] > r["without"]:
            problems.append(shown + f'with {r["with"]} is not above without {r["without"]}')
        elif r["verdict"] in ("tie", "loss") and r["with"] != r["without"]:
            problems.append(shown + f'with {r["with"]} and without {r["without"]} differ')
        elif r["verdict"] == "loss" and not r["cost_with"] > r["cost_without"]:
            problems.append(shown + f'cost with {r["cost_with"]} is not above cost without {r["cost_without"]}')
    return problems


def concept_questions(concepts):
    for c in concepts:
        for i, q in enumerate(c.get("checks") or []):
            yield f'cfg {c["id"]} check {i}', q.get("question"), q.get("options")


def quiz_problems(questions):
    problems = []
    for label, text, options in questions:
        if not (text or "").strip():
            problems.append(f"{label}: empty question")
        if not options or len(options) < 2:
            problems.append(f"{label}: fewer than 2 options")
            continue
        right = sum(1 for o in options if o.get("correct") is True)
        if right != 1:
            problems.append(f"{label}: {right} correct options, expected 1")
        for j, o in enumerate(options):
            if not (o.get("why") or "").strip():
                problems.append(f"{label}: option {j} has no why")
            if not (o.get("text") or "").strip():
                problems.append(f"{label}: option {j} has no text")
    return problems


def raw_patterns(root):
    """{id: parsed pattern.json} for every pattern file that parses to an object; check_patterns names the rest."""
    out = {}
    for path in pattern_files(root):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if isinstance(data, dict):
            out[path.parent.name] = data
    return out


def check_quiz_schema(root, configs=None):
    questions = list(all_questions(raw_patterns(root), load_paths(root)))
    if configs:
        questions += list(concept_questions(load_bundle(configs)["concepts"]))
    return quiz_problems(questions)


def check_pattern_links(pid, pattern, ids):
    requires = pattern.get("requires")
    problems = []
    if isinstance(requires, list):
        problems += [f"{pid}: requires unknown unit {r}" for r in requires if isinstance(r, str) and r not in ids]
    for c in pattern.get("confused_with") or []:
        if isinstance(c, dict) and c.get("id") not in ids:
            problems.append(f'{pid}: confused_with unknown unit {c.get("id")}')
    return problems


def check_references(root):
    """requires and confused_with resolve to patterns; every pattern is in exactly one content path."""
    patterns = raw_patterns(root)
    ids = set(patterns)
    problems = []
    for pid, pattern in patterns.items():
        problems += check_pattern_links(pid, pattern, ids)
    membership = {i: 0 for i in ids}
    for p in load_paths(root):
        for i in p["units"]:
            if i not in ids:
                problems.append(f'path {p["id"]}: lists unknown unit {i}')
            else:
                membership[i] += 1
    for i, n in sorted(membership.items()):
        if n != 1:
            problems.append(f"unit {i} is in {n} content paths, expected 1")
    return problems


def check_evidence_has_pattern(root):
    """Every AAG unit must have a patterns/<id>, so evidence never drops silently."""
    path = Path(root) / "data" / "aag" / "bundle.json"
    if not path.is_file():
        return []
    ids = set(raw_patterns(root))
    return [f'AAG unit {u["id"]} has no patterns/{u["id"]}' for u in load_bundle(path.parent)["units"] if u["id"] not in ids]


class _Collect(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids, self.hrefs, self.loads, self.scripts = set(), [], [], 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.scripts += tag == "script"
        if a.get("id"):
            self.ids.add(a["id"])
        if tag == "a" and (a.get("href") or "").startswith("#"):
            self.hrefs.append(a["href"][1:])
        key = LOADING_TAGS.get(tag)
        if key and a.get(key):
            self.loads.append((tag, a[key]))
        if (tag, "poster") in EXTRA_LOADS and a.get("poster"):
            self.loads.append((tag, a["poster"]))


def parse_page(docs_dir, name="index.html"):
    parser = _Collect()
    parser.feed((Path(docs_dir) / name).read_text(encoding="utf-8"))
    return parser


CONCEPT_KEYS = {"id", "title", "skill", "problem", "practice", "evidence", "checks", "reviewed", "exercise"}
EXERCISE_KEYS = {"repo", "tag", "check"}


def exercise_problems(cid, exercise):
    if not isinstance(exercise, dict) or set(exercise) != EXERCISE_KEYS:
        return [f"concept {cid}: exercise needs exactly {', '.join(sorted(EXERCISE_KEYS))}"]
    problems = [f"concept {cid}: empty exercise {k}" for k in sorted(EXERCISE_KEYS)
                if not isinstance(exercise[k], str) or not exercise[k].strip()]
    if isinstance(exercise["repo"], str):
        url = urlsplit(exercise["repo"])
        if url.scheme != "https" or not url.netloc:
            problems.append(f"concept {cid}: exercise repo must be an https URL with a host")
    return problems


def check_concepts(configs):
    """Only owner-reviewed, complete concepts may be on the page."""
    problems, seen = [], set()
    for c in load_bundle(configs)["concepts"]:
        cid = c.get("id")
        if cid in seen:
            problems.append(f"concept {cid}: duplicate id")
        seen.add(cid)
        problems += [f"concept {cid}: unknown key {k}" for k in sorted(set(c) - CONCEPT_KEYS)]
        for key in ("title", "skill", "problem", "evidence"):
            if not (c.get(key) or "").strip():
                problems.append(f"concept {cid}: empty {key}")
        practice = c.get("practice")
        if not practice:
            problems.append(f"concept {cid}: empty practice")
        elif not isinstance(practice, list) or not all(isinstance(s, str) and s.strip() for s in practice):
            problems.append(f"concept {cid}: practice must be a list of non-empty text")
        if "exercise" in c:
            problems += exercise_problems(cid, c["exercise"])
        if not isinstance(c.get("checks"), list):
            problems.append(f"concept {cid}: checks must be a list")
        elif not c["checks"] and "exercise" not in c:
            problems.append(f"concept {cid}: no checks and no exercise")
        reviewed = c.get("reviewed")
        if not (isinstance(reviewed, dict) and reviewed.get("by") and reviewed.get("date")):
            problems.append(f"concept {cid}: not reviewed (needs reviewed.by and reviewed.date)")
    return problems


def check_practice_order(root, configs):
    """paths.json `practices` lists every exported concept exactly once and nothing else."""
    ids = {c.get("id") for c in load_bundle(configs)["concepts"]}
    order = load_practice_order(root)
    problems = [f"paths.json practices: lists unknown concept {i}" for i in order if i not in ids]
    problems += [f"paths.json practices: {i} listed {order.count(i)} times" for i in sorted(set(order)) if order.count(i) > 1]
    problems += [f"paths.json practices: concept {i} is not listed" for i in sorted(ids - set(order), key=str)]
    return problems


def check_notes(root):
    """Every notes/*.md parses (title, date, refs, checks file), relates to real patterns and has valid checks;
    no <id>.checks.json is left without its <id>.md."""
    problems = []
    ids = {p.parent.name for p in pattern_files(root)}
    files = note_files(root)
    for path in files:
        try:
            note = parse_note(path)
        except ValueError as err:
            problems.append(f"note {err}")
            continue
        problems += [f"note {path.name}: related unknown pattern {r}" for r in note["related"] if r not in ids]
        problems += quiz_problems(
            (f'note {note["id"]} check {i}', q.get("question"), q.get("options")) for i, q in enumerate(note["checks"])
        )
    stems = {p.stem for p in files}
    for stray in sorted((Path(root) / "notes").glob("*.checks.json")):
        if stray.name[: -len(".checks.json")] not in stems:
            problems.append(f"note {stray.name}: no matching {stray.name[: -len('.checks.json')]}.md")
    return problems


def note_ids(root):
    return [p.stem for p in note_files(root)]


def check_anchors(docs_dir, unit_ids, configs=None, notes=()):
    """Units render client-side into containers that build.py writes server-side,
    so every in-page link target and every u-<id> anchor is checked in the static HTML."""
    page = parse_page(docs_dir)
    problems = [f'href="#{h}" has no matching id' for h in page.hrefs if h and h not in page.ids]
    for uid in unit_ids:
        if "u-" + uid not in page.ids:
            problems.append(f'no container id="u-{uid}" in index.html')
    if configs:
        for c in load_bundle(configs)["concepts"]:
            if "c-" + c["id"] not in page.ids:
                problems.append(f'no container id="c-{c["id"]}" in index.html')
    for nid in notes:
        if "n-" + nid not in page.ids:
            problems.append(f'no container id="n-{nid}" in index.html')
    app = (Path(docs_dir) / "app.js").read_text(encoding="utf-8")
    if '"#u-"' not in app or '"u-"' not in app:
        problems.append("app.js does not use the u-<id> anchor contract")
    return problems


def check_no_external_loads(docs_dir):
    problems = []
    page = parse_page(docs_dir)
    for tag, url in page.loads:
        if re.match(r"(https?:)?//", url, flags=re.I):
            problems.append(f"<{tag}> loads {url}")
    for css in Path(docs_dir).glob("*.css"):
        text = css.read_text(encoding="utf-8")
        for m in re.finditer(r"(?:url\(\s*|@import\s+)['\"]?((?:https?:)?//[^'\")\s]+)", text, flags=re.I):
            problems.append(f"{css.name} loads {m.group(1)}")
    for js in Path(docs_dir).glob("*.js"):
        text = js.read_text(encoding="utf-8")
        for m in re.finditer(r"\b(?:fetch|XMLHttpRequest|importScripts|sendBeacon)\b", text):
            problems.append(f"{js.name} may make a network request ({m.group(0)})")
    return problems


def check_pattern_pages(docs_dir, unit_ids):
    """docs/p/<id>.html: one page per pattern and none other, each with its reading copy (the hub link), no external
    load, hub link target in index.html; a script only on a page in `build.LESSON_PAGES`, and then a local one."""
    folder = Path(docs_dir) / "p"
    found = {p.stem for p in folder.glob("*.html")} if folder.is_dir() else set()
    problems = [f"p/{uid}.html is missing" for uid in sorted(set(unit_ids) - found)]
    problems += [f"p/{name}.html has no pattern" for name in sorted(found - set(unit_ids))]
    index_ids = parse_page(docs_dir).ids
    for uid in sorted(found & set(unit_ids)):
        page = parse_page(docs_dir, f"p/{uid}.html")
        if page.scripts and uid not in LESSON_PAGES:
            problems.append(f"p/{uid}.html has a <script>")
        if f'href="../index.html#u-{uid}"' not in (folder / f"{uid}.html").read_text(encoding="utf-8"):
            problems.append(f"p/{uid}.html lacks its reading copy (the hub link)")
        problems += [f"p/{uid}.html: <{tag}> loads {url}" for tag, url in page.loads
                     if re.match(r"(https?:)?//", url, flags=re.I)]
        if f"u-{uid}" not in index_ids:
            problems.append(f"p/{uid}.html links to u-{uid}, which index.html lacks")
    return problems


def deny_words(deny_path):
    """(line number, lowercased word) for each non-blank, non-comment line of the deny list."""
    lines = [ln.strip() for ln in Path(deny_path).read_text(encoding="utf-8").splitlines()]
    return [(i, w.lower()) for i, w in enumerate(lines, 1) if w and not w.startswith("#")]


def tree_files(folder, skip=None):
    """Every file under folder except .git, caches and the `skip` file."""
    skip = Path(skip).resolve() if skip else None
    for f in sorted(Path(folder).rglob("*")):
        if f.is_file() and not SKIPPED_PARTS.intersection(f.relative_to(folder).parts) and f.resolve() != skip:
            yield f


def check_leaks(docs_dir, data_dir, deny_path, extra_dirs=()):
    words = deny_words(deny_path)
    return [p for folder in (docs_dir, data_dir, *extra_dirs) for f in tree_files(folder) for p in scan_file(f, words)]


def check_tree_leaks(root, deny_path):
    """The whole tree, not only the generated site: every file in this repo is public. The deny list is
    skipped when it sits inside the tree (tests); a real one lives outside the repo."""
    words = deny_words(deny_path)
    return [p for f in tree_files(root, skip=deny_path) for p in scan_file(f, words)]


PNG_TEXT_CHUNKS = {b"tEXt", b"zTXt", b"iTXt"}


def png_text_chunks(data):
    """Names of the text metadata chunks in a PNG, or None when the bytes are not a well-formed PNG."""
    if not data.startswith(b"\x89PNG\r\n\x1a\n"):
        return None
    kinds, pos = [], 8
    while pos + 8 <= len(data):
        length, kind = int.from_bytes(data[pos:pos + 4], "big"), data[pos + 4:pos + 8]
        kinds.append(kind)
        pos += 12 + length
    if pos != len(data) or not kinds or kinds[0] != b"IHDR" or kinds[-1] != b"IEND":
        return None
    return [k.decode("ascii") for k in kinds if k in PNG_TEXT_CHUNKS]


def scan_file(f, words):
    if f.suffix.lower() == ".mp4":
        return []  # binary video: its captions file is scanned instead
    if f.suffix.lower() == ".png":
        # a screenshot of the page, whose text is scanned; only metadata chunks could carry text
        chunks = png_text_chunks(f.read_bytes())
        if chunks is None:
            return [f"{f} is not a well-formed PNG, not scanned"]
        return [f"{f} carries text metadata ({', '.join(chunks)}); strip it"] if chunks else []
    try:
        text = f.read_text(encoding="utf-8").lower()
    except UnicodeDecodeError:
        return [f"{f} is binary, not scanned"]
    return [f"{f} matches deny-list line {line_no}" for line_no, w in words if w in text]


PATTERN_FIELDS = (
    "id", "title", "canonical", "summary", "problem", "flow", "use_when", "not_for", "cost",
    "path", "references", "checks",
)
REFERENCE_KINDS = {"paper", "vendor", "post", "book"}


def pattern_files(root):
    return sorted((Path(root) / "patterns").glob("*/pattern.json"))


def check_reference(label, ref):
    problems = []
    if not (ref.get("title") or "").strip():
        problems.append(f"{label}: reference without a title")
    if not (ref.get("url") or "").startswith("https://"):
        problems.append(f"{label}: reference url must start with https://")
    if ref.get("kind") not in REFERENCE_KINDS:
        problems.append(f"{label}: reference kind must be one of {sorted(REFERENCE_KINDS)}")
    if not isinstance(ref.get("year"), int) or isinstance(ref.get("year"), bool):
        problems.append(f"{label}: reference year must be an integer")
    return problems


def check_expect(label, expect):
    """`expect` is the regex a correct live run's stdout must match; it must be present and compile."""
    if not isinstance(expect, str) or not expect.strip():
        return [f"{label}: example has no expect pattern"]
    try:
        re.compile(expect, re.IGNORECASE)
    except re.error as err:
        return [f"{label}: example expect is not a valid regex ({err})"]
    return []


def check_example(path, label, example):
    """An example is optional; when present it has a run command, an expect regex and a file inside the pattern folder."""
    if not isinstance(example, dict):
        return [f"{label}: example must be an object with file and run"]
    problems = [] if example.get("run") else [f"{label}: example has no run command"]
    problems += check_expect(label, example.get("expect"))
    file = example.get("file")
    if not (file and (path.parent / file).is_file() and (path.parent / file).resolve().parent == path.parent.resolve()):
        problems.append(f"{label}: example file is missing")
    skip = example.get("trace_skip", [])
    if not (isinstance(skip, list) and all(isinstance(name, str) and name for name in skip)):
        problems.append(f"{label}: example trace_skip must be a list of function names")
    return problems + check_trace_from(path, label, example)


def check_trace_from(path, label, example):
    """`trace_from` is optional: a top-level function defined in the example file."""
    if "trace_from" not in example:
        return []
    name, file = example["trace_from"], example.get("file")
    if not (isinstance(name, str) and name):
        return [f"{label}: example trace_from must be a function name"]
    source = (path.parent / file).read_text(encoding="utf-8") if file and (path.parent / file).is_file() else ""
    if not re.search(rf"^def {re.escape(name)}\(", source, re.MULTILINE):
        return [f"{label}: example trace_from {name!r} is not a top-level function of the example"]
    return []


def check_pitch(label, pitch):
    """The 60-second pitch: a prompt and at least two rubric lines, none empty."""
    if not isinstance(pitch, dict):
        return [f"{label}: no pitch"]
    problems = [] if (pitch.get("prompt") or "").strip() else [f"{label}: pitch has no prompt"]
    rubric = pitch.get("rubric")
    if not (isinstance(rubric, list) and len(rubric) >= 2 and all(isinstance(r, str) and r.strip() for r in rubric)):
        problems.append(f"{label}: pitch rubric needs at least 2 non-empty lines")
    return problems


def check_pattern_fields(path, pattern):
    label = f"pattern {path.parent.name}"
    problems = [f"{label}: empty {k}" for k in PATTERN_FIELDS if not pattern.get(k)]
    if pattern.get("id") != path.parent.name:
        problems.append(f'{label}: id {pattern.get("id")} does not match its folder')
    if not isinstance(pattern.get("requires_tools"), bool):
        problems.append(f"{label}: requires_tools must be true or false")
    reviewed = pattern.get("reviewed")
    if not (isinstance(reviewed, dict) and reviewed.get("by") and reviewed.get("date")):
        problems.append(f"{label}: not reviewed (needs reviewed.by and reviewed.date)")
    if not isinstance(pattern.get("capstone", False), bool):
        problems.append(f"{label}: capstone must be true or false")
    problems += check_pitch(label, pattern.get("pitch"))
    if pattern.get("example") is not None:
        problems += check_example(path, label, pattern["example"])
    for ref in pattern.get("references") or []:
        problems += check_reference(label, ref)
    return problems


def check_patterns(root):
    """Every pattern is complete, reviewed and sourced."""
    problems = []
    for path in pattern_files(root):
        try:
            problems += check_one_pattern(path)
        except (ValueError, AttributeError, TypeError, KeyError) as exc:  # wrong JSON or wrong types
            problems.append(f"pattern {path.parent.name}: malformed pattern.json ({type(exc).__name__}: {exc})")
    return problems


def check_one_pattern(path):
    pattern = json.loads(path.read_text(encoding="utf-8"))
    label = f"pattern {path.parent.name}"
    problems = check_pattern_fields(path, pattern)
    problems += quiz_problems(
        (f"{label} check {i}", q.get("question"), q.get("options"))
        for i, q in enumerate(pattern.get("checks") or [])
    )
    requires = pattern.get("requires") or []
    if not (isinstance(requires, list) and all(isinstance(r, str) for r in requires)):
        problems.append(f"{label}: requires must be a list of ids")
    return problems


def empty_sections(prompt):
    """Headings of the prompt that are followed by nothing, a blank line or another heading."""
    lines = prompt.splitlines()
    follow = lines[1:] + [""]
    return [h for h, nxt in zip(lines, follow) if h in HEADINGS and (not nxt.strip() or nxt in HEADINGS)]


def prompt_problems(entry):
    label = f'pattern {entry["id"]}'
    prompt = learn_prompt(entry)
    problems = []
    if len(prompt.split()) > PROMPT_MAX_WORDS:
        problems.append(f"{label}: learn prompt is {len(prompt.split())} words, over {PROMPT_MAX_WORDS}")
    if entry["title"] not in prompt:
        problems.append(f"{label}: learn prompt lacks the title")
    problems += [f'{label}: learn prompt lacks {r["url"]}' for r in entry["references"] if r["url"] not in prompt]
    if re.search(r"\bNone\b", prompt):
        problems.append(f"{label}: learn prompt contains None")
    problems += [f"{label}: learn prompt has an empty section {h}" for h in empty_sections(prompt)]
    return problems


def check_explain(root):
    """Every pattern's walkthrough fits the time budget and its learn prompt is short, complete and clean."""
    try:
        entries = load_entries(root)
    except (ValueError, KeyError, TypeError, AttributeError):
        return []  # a malformed pattern.json is reported by "patterns complete"
    problems = []
    for entry in entries:
        minutes = explain_minutes(entry)
        if minutes > BUDGET_MINUTES:
            problems.append(f'pattern {entry["id"]}: walkthrough is {minutes} min, over {BUDGET_MINUTES}')
        problems += prompt_problems(entry)
    return problems


CATALOGUE_STATUSES = {"written", "planned"}


def check_catalogue(root):
    """catalogue.json: unique ids, a valid status and reference each, written exactly when patterns/<id> exists."""
    path = Path(root) / "catalogue.json"
    try:
        items = json.loads(path.read_text(encoding="utf-8"))["patterns"]
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return [f"catalogue.json: unreadable ({type(exc).__name__}: {exc})"]
    problems, seen = [], set()
    for item in items:
        problems += check_catalogue_item(item, seen, {p.parent.name for p in pattern_files(root)})
    written = {i.get("id") for i in items if i.get("status") == "written"}
    problems += [f"pattern {i} is not written in catalogue.json" for i in sorted({p.parent.name for p in pattern_files(root)} - written)]
    return problems


def check_catalogue_item(item, seen, folders):
    cid = item.get("id")
    label = f"catalogue {cid}"
    problems = [f"{label}: duplicate id"] if cid in seen else []
    seen.add(cid)
    if not (item.get("title") or "").strip():
        problems.append(f"{label}: empty title")
    status = item.get("status")
    if status not in CATALOGUE_STATUSES:
        problems.append(f"{label}: status must be one of {sorted(CATALOGUE_STATUSES)}")
    elif (status == "written") != (cid in folders):
        problems.append(f"{label}: status {status} but patterns/{cid} {'exists' if cid in folders else 'is missing'}")
    ref = item.get("reference")
    return problems + (check_reference(label, ref) if isinstance(ref, dict) else [f"{label}: no reference"])


TRACE_KEYS = {"schema", "source", "model", "example_sha256", "stdout", "outcome", "steps"}
STEP_KEYS = {"n", "actor", "name", "system", "input", "output", "tokens", "note"}
TRACE_TEXT_FIELDS = ("stdout", "outcome")
STEP_TEXT_FIELDS = ("name", "system", "input", "output", "note")
TRACE_TEXT_MAX = 2000
TRACE_FILE_MAX = 40 * 1024
TRACES_TOTAL_MAX = 600 * 1024
MODEL_LABEL = re.compile(r"^[a-z-]+(:[A-Za-z0-9._-]+)?$")


TRACE_LEAK = re.compile(r"/Us" r"ers/|/home/|/private/|[A-Za-z]:\\|0x[0-9a-fA-F]{6,}")
TOKEN_KEYS = {"input", "output"}
# A recorded run is public, and a model on a signed-in CLI can write the account's address into its reply.
# A match starts only where a run of local-part characters starts, which keeps long texts fast.
EMAIL = re.compile(r"(?<![\w.%+-])([\w.%+-]+)(?:@|%40)((?:[\w-]+\.)+(?:xn--[A-Za-z0-9-]+|[^\W\d_]{2,}))")
EMAIL_CUT = re.compile(r"(?<![\w.%+-])[\w.%+-]+(?:@|%40)[\w.-]*… \[truncated")  # the domain was cut off
RETINA_FILE = re.compile(r"[0-9]+x\.(?:png|jpe?g|gif|webp|svg)")  # logo@2x.png is a file name
EXAMPLE_DOMAINS = ("example.com", "example.org", "example.net", "example", "test", "invalid")  # RFC 2606


def trace_text_values(trace):
    """(field label, text) for every string field of the trace and of its object steps."""
    fields = [(f, trace.get(f)) for f in TRACE_TEXT_FIELDS]
    steps = trace.get("steps")
    for step in steps if isinstance(steps, list) else []:
        if isinstance(step, dict):
            fields += [(f"step {step.get('n')} {f}", step.get(f)) for f in STEP_TEXT_FIELDS]
    return [(label, value) for label, value in fields if isinstance(value, str)]


def holds_real_email(text):
    """True when `text` has an email address outside the example domains, or one cut off by truncation."""
    # repr and JSON write a newline as \n, which would otherwise read as the start of an address; markdown may write \@
    text = re.sub(r"\\+(?=@)", "", re.sub(r"\\+[nrtfv]", " ", text))
    if EMAIL_CUT.search(text):
        return True
    for found in EMAIL.finditer(text):
        local, domain = found[1], found[2].lower()
        if local == "git" or RETINA_FILE.fullmatch(domain):  # git@host:repo is a remote, not a person
            continue
        if not any(domain == d or domain.endswith("." + d) for d in EXAMPLE_DOMAINS):
            return True
    return False


def trace_text_problems(label, trace):
    """Fields over TRACE_TEXT_MAX characters, and fields holding an absolute path, a memory address or a
    real email address. A problem never repeats the text it found."""
    values = trace_text_values(trace)
    problems = [f"{label}: {f} is over {TRACE_TEXT_MAX} characters" for f, v in values if len(v) > TRACE_TEXT_MAX]
    problems += [f"{label}: {f} holds an absolute path or a memory address" for f, v in values if TRACE_LEAK.search(v)]
    return problems + [f"{label}: {f} holds an email address (only example.com and other example domains may appear)"
                       for f, v in values if holds_real_email(v)]


def tokens_problem(label, step):
    tokens = step.get("tokens")
    if tokens is None:
        return []
    ok = isinstance(tokens, dict) and set(tokens) <= TOKEN_KEYS and all(
        type(v) is int and v >= 0 for v in tokens.values())
    return [] if ok else [f"{label}: step {step.get('n')} tokens must be a dict of input/output non-negative integers"]


def trace_steps_problems(label, trace):
    steps = trace.get("steps")
    if not isinstance(steps, list) or not steps:
        return [f"{label}: steps must be a non-empty list"]
    problems = [f"{label}: step {i} is not an object" for i, s in enumerate(steps, 1) if not isinstance(s, dict)]
    objects = [s for s in steps if isinstance(s, dict)]
    problems += [f"{label}: step {s.get('n')} has unknown keys {sorted(set(s) - STEP_KEYS)}" for s in objects if set(s) - STEP_KEYS]
    for step in objects:
        problems += tokens_problem(label, step)
    if [s.get("n") if isinstance(s, dict) else None for s in steps] != list(range(1, len(steps) + 1)):
        problems.append(f"{label}: steps must be numbered 1..{len(steps)} in order")
    return problems


def trace_shape_problems(label, trace, sources):
    if not isinstance(trace, dict):
        return [f"{label}: the trace must be a JSON object"]
    problems = [f"{label}: unknown keys {sorted(set(trace) - TRACE_KEYS)}"] if set(trace) - TRACE_KEYS else []
    if trace.get("schema") != 1:
        problems.append(f"{label}: schema must be 1")
    if not (isinstance(trace.get("source"), str) and trace["source"] in sources):
        problems.append(f"{label}: unknown trace source {trace.get('source')!r}")
    if not (isinstance(trace.get("model"), str) and MODEL_LABEL.match(trace["model"])):
        problems.append(f"{label}: model must be an adapter label such as claude-cli:haiku")
    return problems + trace_steps_problems(label, trace) + trace_text_problems(label, trace)


def trace_example_problems(label, trace, example, expect):
    """The trace was recorded from this example file, and its stdout is one the example's expect accepts."""
    problems = []
    if trace.get("example_sha256") != hashlib.sha256(example.read_bytes()).hexdigest():
        problems.append(f"{label}: trace stale: run make trace P={example.parent.name}")
    if judge(Outcome(str(trace.get("stdout")), "", 0), expect, False) != "PASS":
        problems.append(f"{label}: stdout does not match the example's expect pattern")
    return problems


def trace_file_problems(path, label, example, sources):
    """(problems, parsed trace or None) of one trace file against its pattern's (example file, expect)."""
    size = path.stat().st_size
    problems = [f"{label}: file is {size} bytes, over {TRACE_FILE_MAX}"] if size > TRACE_FILE_MAX else []
    try:
        trace = json.loads(path.read_text(encoding="utf-8"))
    except ValueError as exc:
        return problems + [f"{label}: not JSON ({exc})"], None
    problems += trace_shape_problems(label, trace, sources)
    if isinstance(trace, dict):
        problems += trace_example_problems(label, trace, *example)
    return problems, trace


def extra_run_problems(folder, primary, extras):
    """Extra runs (`trace-<label>.json`) of one pattern: a good label, a primary run, one run per model."""
    pid, problems, models = folder.name, [], {}
    if extras and not (folder / "trace.json").is_file():
        problems.append(f"trace {pid}: extra runs without a primary trace.json")
    for path, _ in extras:
        label = path.name[len("trace-"):-len(".json")]
        if not LABEL_PATTERN.match(label):
            problems.append(f"trace {pid} {path.name}: label must match [a-z0-9-]+")
    for name, trace in [(folder / "trace.json", primary)] + extras:
        model = trace.get("model") if isinstance(trace, dict) else None
        if model is not None and model in models:
            problems.append(f"trace {pid} {name.name}: same model {model} as {models[model]}")
        models.setdefault(model, name.name)
    return problems


def check_traces(root):
    """Each patterns/<id>/trace.json and trace-<label>.json sits next to an example, is current, within budget and in the schema."""
    root = Path(root)
    with_example = {pid: (file, expect) for pid, file, expect, _ in examples(root)}
    sources = set(load_bundle(root / "data" / "aag").get("trace_sources", {}))
    problems, total = [], 0
    for folder in sorted((root / "patterns").glob("*")):
        files = sorted(folder.glob("trace.json")) + sorted(folder.glob("trace-*.json"))
        if not files:
            continue
        parsed = {}
        for path in files:
            label = f"trace {folder.name}" if path.name == "trace.json" else f"trace {folder.name} {path.name}"
            total += path.stat().st_size
            if folder.name not in with_example:
                problems.append(f"{label}: no example next to it")
                continue
            found, parsed[path] = trace_file_problems(path, label, with_example[folder.name], sources)
            problems += found
        problems += extra_run_problems(folder, parsed.get(folder / "trace.json"), [(p, t) for p, t in parsed.items() if p.name != "trace.json"])
    if total > TRACES_TOTAL_MAX:
        problems.append(f"traces: {total} bytes in all, over {TRACES_TOTAL_MAX}")
    problems += [f"trace {p}: missing, run make trace P={p}" for p, (f, _) in sorted(with_example.items()) if not (f.parent / "trace.json").is_file()]
    return problems


def run(root=ROOT, deny=None, require_deny=None):
    root = Path(root)
    if require_deny is None:
        require_deny = os.environ.get("REQUIRE_DENY") == "1"
    docs, data = root / "docs", root / "data" / "aag"
    deny = deny if deny is not None else os.environ.get("DENY", DEFAULT_DENY)
    configs = configs_dir(root)
    checks = [
        ("manifest hash and unit count", lambda: check_manifest(data)),
        ("trace sources labelled", lambda: check_trace_sources(data)),
        ("verdicts match the words the site shows", lambda: check_verdicts(data)),
        ("quiz schema for every check and scenario", lambda: check_quiz_schema(root, configs)),
        ("references and path membership", lambda: check_references(root)),
        ("every AAG unit has a pattern", lambda: check_evidence_has_pattern(root)),
        ("catalogue.json matches patterns/", lambda: check_catalogue(root)),
        ("notes valid", lambda: check_notes(root)),
        ("in-page anchors and u-, c-, n-<id> containers", lambda: check_anchors(docs, raw_patterns(root), configs, note_ids(root))),
        ("no external resource loads", lambda: check_no_external_loads(docs)),
        ("one self-contained docs/p/<id>.html per pattern, with its reading copy, scripts only on lesson pages", lambda: check_pattern_pages(docs, raw_patterns(root))),
        ("patterns complete", lambda: check_patterns(root)),
        ("comparisons valid", lambda: check_comparisons(root)),
        ("diagrams valid", lambda: check_diagrams(root)),
        ("explain walkthrough within budget, learn prompt complete", lambda: check_explain(root)),
        ("traces current, in schema and within budget", lambda: check_traces(root)),
    ]
    track2 = track2_dir(root)
    if track2:
        checks[1:1] = [
            ("track2 manifest hash and practice count", lambda: check_manifest(track2, "practices")),
            ("track2 practices measured and consistent", lambda: check_track2(track2, configs)),
        ]
    if configs:
        checks[1:1] = [
            ("configs manifest hash and concept count", lambda: check_manifest(configs, "concepts")),
            ("concepts complete and reviewed", lambda: check_concepts(configs)),
            ("practice order in paths.json", lambda: check_practice_order(root, configs)),
        ]
    failed = 0
    for name, fn in checks:
        problems = fn()
        print(("FAIL " if problems else "ok   ") + name)
        for p in problems:
            print("     " + p)
        failed += bool(problems)
    failed += leak_step(root, deny, require_deny)
    return 1 if failed else 0


def deny_words_present(deny):
    return Path(deny).is_file() and bool(deny_words(deny))


def leak_step(root, deny, require_deny):
    """Run the leak check; 1 when it fails. Without a deny list it is skipped, unless it is required (CI)."""
    if not deny_words_present(deny):
        if require_deny:
            print("FAIL leak check: REQUIRE_DENY=1 but the deny list is missing or empty")
            return 1
        print("leak check SKIPPED: no deny list, nothing was scanned for private words")
        return 0
    problems = check_tree_leaks(root, deny)
    print(("FAIL " if problems else "ok   ") + "leak check against the deny list")
    for p in problems:
        print("     " + p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(run())
