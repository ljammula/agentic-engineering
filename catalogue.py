"""Normalise the page's sources into Entries: hub patterns (with AAG evidence) and practices."""
import ast
import json
from pathlib import Path

from cost import load_prices, priced
from explain import explain_fields

REPO_BLOB = "https://github.com/ljammula/agentic-engineering/blob/main/"
CONCEPT_FIELDS = (
    "id", "title", "aliases", "problem", "flow", "not_for", "cost",
    "confused_with", "requires", "path", "checks", "pitch",
)
RESULT_FIELDS = ("label", "adapter", "model", "date", "cases", "runs")
EVIDENCE_FIELDS = ("state", "result", "traces", "code_label", "scenario", "out_of_scope", "loss")


def _read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _aag_units(root, aag_dir):
    path = Path(root) / aag_dir / "bundle.json"
    return _read_json(path)["units"] if path.is_file() else []


def _evidence(unit):
    return {key: unit.get(key) for key in EVIDENCE_FIELDS}


def load_paths(root):
    """The hub-owned content paths from paths.json; empty when the file is absent."""
    path = Path(root) / "paths.json"
    return _read_json(path)["paths"] if path.is_file() else []


def load_practice_order(root):
    """Concept ids in band order from paths.json `practices`; empty when the file or key is absent."""
    path = Path(root) / "paths.json"
    return _read_json(path).get("practices", []) if path.is_file() else []


def placed_ids(paths):
    """Pattern ids in page order: paths by `order`, units as each path lists them."""
    return [i for p in sorted(paths, key=lambda p: p["order"]) for i in p["units"]]


def pattern_entry(pattern_dir, evidence_unit=None, prices=None):
    """An Entry for patterns/<id>/pattern.json; the AAG unit of the same id, if any, becomes evidence."""
    pattern_dir = Path(pattern_dir)
    pattern = _read_json(pattern_dir / "pattern.json")
    entry = {key: pattern.get(key) if key == "pitch" else pattern[key] for key in CONCEPT_FIELDS}
    entry.update(
        canonical=pattern["canonical"], summary=pattern["summary"], use_when=pattern["use_when"],
        requires_tools=pattern["requires_tools"], capstone=bool(pattern.get("capstone")), diagram=pattern.get("diagram"), references=pattern["references"],
        example=_example(pattern_dir, pattern),
        comparison=load_comparison(pattern_dir, prices),
        evidence=_evidence(evidence_unit) if evidence_unit else None,
    )
    entry.update(explain_fields(entry))
    return entry


def _example(pattern_dir, pattern):
    spec = pattern.get("example")
    if not spec:
        return None
    return {
        "file": spec["file"], "run": spec["run"],
        "code": (pattern_dir / spec["file"]).read_text(encoding="utf-8"),
        "href": f'{REPO_BLOB}patterns/{pattern["id"]}/{spec["file"]}',
    }


def _arm_descriptions(source):
    """WITHOUT and WITH, read as literals from compare.py's source without running it."""
    found = {}
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and getattr(node.targets[0], "id", "") in ("WITHOUT", "WITH"):
            found[node.targets[0].id] = ast.literal_eval(node.value)
    return found


def load_comparison(pattern_dir, prices=None):
    """{without, with, results} from patterns/<id>/compare.py and results/*.json (by label); None without compare.py.
    Each result carries its `price` from `prices` (by label, else None) and each arm a `cost_usd`."""
    pattern_dir = Path(pattern_dir)
    path = pattern_dir / "compare.py"
    if not path.is_file():
        return None
    arms = _arm_descriptions(path.read_text(encoding="utf-8"))
    results = [_read_json(f) for f in sorted((pattern_dir / "results").glob("*.json"))]
    prices = prices or {}
    return {
        "without": arms.get("WITHOUT", ""), "with": arms.get("WITH", ""),
        "results": [priced({key: r[key] for key in RESULT_FIELDS}, prices.get(r["label"])) for r in results],
    }


def load_entries(root, aag_dir="data/aag", patterns_dir="patterns"):
    """One Entry per patterns/<id>/pattern.json, in paths.json order (unplaced ones last, by id).
    An AAG unit of the same id supplies the evidence; an AAG unit with no pattern is ignored here."""
    base = Path(root, patterns_dir)
    folders = {f.parent.name: f.parent for f in sorted(base.glob("*/pattern.json"))} if base.is_dir() else {}
    prices = load_prices(root)
    evidence = {u["id"]: u for u in _aag_units(root, aag_dir)}
    placed = [i for i in dict.fromkeys(placed_ids(load_paths(root))) if i in folders]
    order = placed + [i for i in folders if i not in placed]
    return [pattern_entry(folders[i], evidence.get(i), prices) for i in order]


def load_practices(root, data_dir="data/configs"):
    """The agent-configs concepts and their manifest, in paths.json `practices` order (unlisted ones last,
    by id); (empty, None) when the folder is absent."""
    base = Path(root) / data_dir
    if not (base / "bundle.json").is_file():
        return [], None
    bundle = _read_json(base / "bundle.json")
    manifest = _read_json(base / "manifest.json")
    rank = {cid: i for i, cid in enumerate(load_practice_order(root))}
    key = lambda c: (0, rank[c["id"]], "") if c["id"] in rank else (1, 0, c["id"])  # noqa: E731
    return sorted(bundle["concepts"], key=key), manifest


def load_track2(root, data_dir="data/track2"):
    """{concept id: [measured practice, ...]} from the starter repo's export; a practice can be measured more than once,
    under different labels, and its measurements come widest first (most tasks; ties in export order); {} when the
    folder is absent."""
    out = {}
    for p in load_track2_results(root, data_dir):
        out.setdefault(p["id"], []).append(p)
    return {pid: sorted(ms, key=lambda m: -m["task_count"]) for pid, ms in out.items()}


def load_track2_results(root, data_dir="data/track2"):
    """Every measured practice in the starter repo's export, in export order (a practice may be measured more than
    once, under different labels); [] when the folder is absent."""
    base = Path(root) / data_dir
    if not (base / "bundle.json").is_file():
        return []
    return list(_read_json(base / "bundle.json")["practices"])


def load_catalogue(root):
    """The catalogue.json pattern list (written and planned); empty when the file is absent."""
    path = Path(root) / "catalogue.json"
    return _read_json(path)["patterns"] if path.is_file() else []
