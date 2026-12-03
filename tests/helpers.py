import json
import shutil
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FIXTURE = REPO / "tests" / "fixtures" / "aag"
CONFIGS_FIXTURE = REPO / "tests" / "fixtures" / "configs"


def make_site(tmp):
    """A throwaway repo: the real src/ and verify/build code, the tiny fixture bundle."""
    tmp = Path(tmp)
    shutil.copytree(REPO / "src", tmp / "src", ignore=shutil.ignore_patterns("*.test.js"))
    shutil.copytree(FIXTURE, tmp / "data" / "aag")
    for name in ("paths.json", "catalogue.json"):
        shutil.copy(FIXTURE.parent / name, tmp / name)
    shutil.copy(FIXTURE.parent / "prices.json", tmp / "prices.json")
    for pid in ("one", "two"):
        shutil.copytree(FIXTURE.parent / "patterns" / pid, tmp / "patterns" / pid)
    return tmp


def edit_json(path, mutate):
    """Load a JSON file, apply `mutate` to the parsed value, write it back."""
    path = Path(path)
    data = json.loads(path.read_text())
    mutate(data)
    path.write_text(json.dumps(data, indent=1))


def edit_bundle(tmp, mutate, rehash=True):
    import hashlib
    path = Path(tmp) / "data" / "aag" / "bundle.json"
    bundle = json.loads(path.read_text())
    mutate(bundle)
    raw = json.dumps(bundle, indent=1).encode()
    path.write_bytes(raw)
    if rehash:
        mpath = path.with_name("manifest.json")
        manifest = json.loads(mpath.read_text())
        manifest["bundle_sha256"] = hashlib.sha256(raw).hexdigest()
        mpath.write_text(json.dumps(manifest))


def add_configs(tmp):
    """Add the two-concept agent-configs fixture to a throwaway site."""
    shutil.copytree(CONFIGS_FIXTURE, Path(tmp) / "data" / "configs")


def edit_configs(tmp, mutate, rehash=True):
    import hashlib
    path = Path(tmp) / "data" / "configs" / "bundle.json"
    bundle = json.loads(path.read_text())
    mutate(bundle)
    raw = json.dumps(bundle, indent=1).encode()
    path.write_bytes(raw)
    if rehash:
        mpath = path.with_name("manifest.json")
        manifest = json.loads(mpath.read_text())
        manifest["bundle_sha256"] = hashlib.sha256(raw).hexdigest()
        mpath.write_text(json.dumps(manifest))


GOOD_CHECKS = [
    {"question": "q?", "options": [
        {"text": "right", "correct": True, "why": "because"},
        {"text": "wrong", "correct": False, "why": "no"},
    ]},
]


def add_note(tmp, note_id, front="title: A note\ndate: 2026-12-01\n", body="Body text.\n", checks=None):
    """Write notes/<id>.md (front matter text and body) and, when given, notes/<id>.checks.json."""
    folder = Path(tmp) / "notes"
    folder.mkdir(exist_ok=True)
    (folder / f"{note_id}.md").write_text(f"---\n{front}---\n{body}", encoding="utf-8")
    if checks is not None:
        (folder / f"{note_id}.checks.json").write_text(json.dumps(checks), encoding="utf-8")
