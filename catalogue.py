"""Normalise the page's sources into Entries: hub patterns (with AAG evidence) and practices."""
import json
from pathlib import Path

REPO_BLOB = "https://github.com/ljammula/agentic-engineering/blob/main/"
CONCEPT_FIELDS = (
    "id", "title", "aliases", "problem", "flow", "not_for", "cost",
    "confused_with", "requires", "path", "checks", "pitch",
)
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


def placed_ids(paths):
    """Pattern ids in page order: paths by `order`, units as each path lists them."""
    return [i for p in sorted(paths, key=lambda p: p["order"]) for i in p["units"]]


def pattern_entry(pattern_dir, evidence_unit=None):
    """An Entry for patterns/<id>/pattern.json; the AAG unit of the same id, if any, becomes evidence."""
    pattern_dir = Path(pattern_dir)
    pattern = _read_json(pattern_dir / "pattern.json")
    entry = {key: pattern.get(key) if key == "pitch" else pattern[key] for key in CONCEPT_FIELDS}
    entry.update(
        canonical=pattern["canonical"], summary=pattern["summary"], use_when=pattern["use_when"],
        requires_tools=pattern["requires_tools"], references=pattern["references"],
        example=_example(pattern_dir, pattern),
        evidence=_evidence(evidence_unit) if evidence_unit else None,
    )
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


def load_entries(root, aag_dir="data/aag", patterns_dir="patterns"):
    """One Entry per patterns/<id>/pattern.json, in paths.json order (unplaced ones last, by id).
    An AAG unit of the same id supplies the evidence; an AAG unit with no pattern is ignored here."""
    base = Path(root, patterns_dir)
    folders = {f.parent.name: f.parent for f in sorted(base.glob("*/pattern.json"))} if base.is_dir() else {}
    evidence = {u["id"]: u for u in _aag_units(root, aag_dir)}
    placed = [i for i in dict.fromkeys(placed_ids(load_paths(root))) if i in folders]
    order = placed + [i for i in folders if i not in placed]
    return [pattern_entry(folders[i], evidence.get(i)) for i in order]


def load_practices(root, data_dir="data/configs"):
    """The agent-configs concepts and their manifest; (empty, None) when the folder is absent."""
    base = Path(root) / data_dir
    if not (base / "bundle.json").is_file():
        return [], None
    bundle = _read_json(base / "bundle.json")
    manifest = _read_json(base / "manifest.json")
    return sorted(bundle["concepts"], key=lambda c: c["id"]), manifest


def load_catalogue(root):
    """The catalogue.json pattern list (written and planned); empty when the file is absent."""
    path = Path(root) / "catalogue.json"
    return _read_json(path)["patterns"] if path.is_file() else []
