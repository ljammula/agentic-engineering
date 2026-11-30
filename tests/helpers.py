import json
import shutil
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
FIXTURE = REPO / "tests" / "fixtures" / "aag"


def make_site(tmp):
    """A throwaway repo: the real src/ and verify/build code, the tiny fixture bundle."""
    tmp = Path(tmp)
    shutil.copytree(REPO / "src", tmp / "src", ignore=shutil.ignore_patterns("*.test.js"))
    shutil.copytree(FIXTURE, tmp / "data" / "aag")
    return tmp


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
