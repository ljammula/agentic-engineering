#!/usr/bin/env python3
"""Write .promptfoo/<id>/promptfooconfig.yaml for `make promptfoo`.

    promptfoo_config.py <pattern id> [limit]

One test per case of patterns/<id>/compare.py (the first `limit` when limit > 0), each run on two providers
(`without`, `with`) and judged by the pattern's own `correct`. JSON text is valid YAML, so no YAML library is needed.
`file://` paths in the config resolve against the config file's folder."""
import json
import sys
from pathlib import Path

from compare_load import load_compare

ROOT = Path(__file__).resolve().parent
BRIDGE = "file://../../promptfoo_bridge.py"
ARMS = ("without", "with")


def build_config(pattern_id, case_ids):
    return {
        "description": f"{pattern_id}: with and without the pattern (a viewer; `make compare` makes the gain claims)",
        "prompts": ["{{case}}"],
        "providers": [{"id": BRIDGE, "label": arm, "config": {"arm": arm}} for arm in ARMS],
        "defaultTest": {"assert": [{"type": "python", "value": BRIDGE + ":assert_correct"}]},
        "tests": [{"description": case_id, "vars": {"pattern": pattern_id, "case": case_id}} for case_id in case_ids],
    }


def write_config(root, pattern_id, limit=0):
    """Write the config and return its path; raises FileNotFoundError for a pattern without compare.py."""
    if not (Path(root) / "patterns" / pattern_id / "compare.py").is_file():
        raise FileNotFoundError(pattern_id)
    cases = load_compare(root, pattern_id).CASES
    ids = [case["id"] for case in (cases[:limit] if limit > 0 else cases)]
    path = Path(root) / ".promptfoo" / pattern_id / "promptfooconfig.yaml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(build_config(pattern_id, ids), indent=2) + "\n", encoding="utf-8")
    return path


def main(argv):
    if len(argv) not in (1, 2) or not (len(argv) == 1 or argv[1].isdigit()):
        print("usage: promptfoo_config.py <pattern id> [limit]", file=sys.stderr)
        return 2
    try:
        path = write_config(ROOT, argv[0], int(argv[1]) if len(argv) == 2 else 0)
    except FileNotFoundError:
        print(f"no comparison for pattern {argv[0]!r}: patterns/<id>/compare.py is missing", file=sys.stderr)
        return 2
    print(path.relative_to(ROOT))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
