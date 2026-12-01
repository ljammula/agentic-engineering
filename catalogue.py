"""Normalise the page's sources into Entries: native patterns, AAG units and practices."""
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


def aag_entry(unit):
    """An Entry for a unit that exists only in the AAG export."""
    entry = {key: unit[key] for key in CONCEPT_FIELDS}
    entry.update(
        canonical=unit["title"], summary="", use_when="", requires_tools=False,
        references=[], example=None, sources=unit.get("sources") or {},
        origin="aag", evidence=_evidence(unit),
    )
    return entry


def native_entry(pattern_dir, evidence_unit=None):
    """An Entry for patterns/<id>/pattern.json; the AAG unit of the same id, if any, becomes evidence."""
    pattern_dir = Path(pattern_dir)
    pattern = _read_json(pattern_dir / "pattern.json")
    spec = pattern["example"]
    code = (pattern_dir / spec["file"]).read_text(encoding="utf-8")
    entry = {key: pattern.get(key) if key == "pitch" else pattern[key] for key in CONCEPT_FIELDS}
    entry.update(
        canonical=pattern["canonical"], summary=pattern["summary"], use_when=pattern["use_when"],
        requires_tools=pattern["requires_tools"], references=pattern["references"],
        example={
            "file": spec["file"], "run": spec["run"], "code": code,
            "href": f'{REPO_BLOB}patterns/{pattern["id"]}/{spec["file"]}',
        },
        sources={}, origin="native",
        evidence=_evidence(evidence_unit) if evidence_unit else None,
    )
    return entry


def load_entries(root, aag_dir="data/aag", patterns_dir="patterns"):
    """AAG units in export order with native patterns replacing same-id units, then native-only ones."""
    units = _aag_units(root, aag_dir)
    folders = sorted(Path(root, patterns_dir).glob("*/pattern.json")) if Path(root, patterns_dir).is_dir() else []
    native = {f.parent.name: f.parent for f in folders}
    entries = [
        native_entry(native[u["id"]], u) if u["id"] in native else aag_entry(u) for u in units
    ]
    known = {u["id"] for u in units}
    entries += [native_entry(d) for name, d in native.items() if name not in known]
    return entries


def load_practices(root, data_dir="data/configs"):
    """The agent-configs concepts and their manifest; (empty, None) when the folder is absent."""
    base = Path(root) / data_dir
    if not (base / "bundle.json").is_file():
        return [], None
    bundle = _read_json(base / "bundle.json")
    manifest = _read_json(base / "manifest.json")
    return sorted(bundle["concepts"], key=lambda c: c["id"]), manifest
