#!/usr/bin/env python3
"""Start a new pattern: `python3 new_pattern.py <id>` copies templates/pattern/ to patterns/<id>/ and
marks <id> as written in catalogue.json. `make verify` fails until every field is filled and reviewed."""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
ID_PATTERN = re.compile(r"[a-z][a-z0-9_]*")


class NewPatternError(ValueError):
    """The id cannot be used for a new pattern."""


def mark_written(root, pid):
    """Set <id> to written in catalogue.json (keeping a planned entry's reference), or add it with an empty one."""
    path = Path(root) / "catalogue.json"
    catalogue = json.loads(path.read_text(encoding="utf-8"))
    for item in catalogue["patterns"]:
        if item.get("id") == pid:
            item["status"] = "written"
            break
    else:
        catalogue["patterns"].append({"id": pid, "title": "", "status": "written", "reference": {}})
    path.write_text(json.dumps(catalogue, indent=1) + "\n", encoding="utf-8")


def create(root, pid):
    """Copy the template into patterns/<id>/ and update the catalogue; return the new folder."""
    root = Path(root)
    if not ID_PATTERN.fullmatch(pid):
        raise NewPatternError(f"{pid!r}: an id starts with a lowercase letter and uses only a-z, 0-9 and _")
    target = root / "patterns" / pid
    if target.exists():
        raise NewPatternError(f"patterns/{pid} already exists")
    target.mkdir(parents=True)
    for source in sorted(p for p in (root / "templates" / "pattern").iterdir() if p.is_file()):
        text = source.read_text(encoding="utf-8").replace("__ID__", pid)
        (target / source.name).write_text(text, encoding="utf-8")
    mark_written(root, pid)
    return target


def main(argv):
    if len(argv) != 2:
        print("usage: new_pattern.py <id>   (make new P=<id>)", file=sys.stderr)
        return 2
    try:
        target = create(ROOT, argv[1])
    except NewPatternError as err:
        print(f"error: {err}", file=sys.stderr)
        return 1
    print(f"created {target.relative_to(ROOT)}/; fill pattern.json, example.py and test_example.py, then run make verify")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
