"""Lanes: parallel agents, each owning its own files, so no two ever edit the same one.

    1. split    code assigns every file to exactly one lane (frontend, backend, docs); a file in two lanes,
                or in none, stops the run before any agent starts
    2. brief    each lane gets the shared contract, the task and only its own files
    3. work     the lanes run at once; each returns new contents for files it owns
    4. merge    code keeps the edits inside each lane and drops (and reports) any edit to another lane's file

The contract (names every lane must agree on) is decided before the split, because parallel agents that each
pick their own names build parts that do not fit. `run` takes any `complete(system, prompt) -> str`.
"""
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

REPO = {
    "app/settings.js": "export const defaults = { theme: 'light' };\n",
    "api/settings.py": "DEFAULTS = {'theme': 'light'}\n",
    "docs/settings.md": "# Settings\n\n- theme: light or dark\n",
}
LANES = {"frontend": ("app/",), "backend": ("api/",), "docs": ("docs/",)}
TASK = "Add a setting that turns off animations, off by default."
CONTRACT = "The setting is named reduce_motion, a boolean, default false, in every file."
SYSTEM = (
    "You are one of several agents working at the same time. Change only the files you are given. Follow the "
    "contract exactly. Reply with JSON only: {\"files\": {\"<path>\": \"<full new content>\"}}."
)


class LaneConflict(ValueError):
    """The split gives a file to two lanes, or to none; nothing runs."""


def split(repo=REPO, lanes=LANES):
    """{lane: [paths]}, every path in exactly one lane, or LaneConflict naming the file."""
    owned = {lane: [] for lane in lanes}
    for path in repo:
        owners = [lane for lane, prefixes in lanes.items() if path.startswith(prefixes)]
        if len(owners) != 1:
            raise LaneConflict(f"{path} is in {len(owners)} lanes: {', '.join(owners) or 'none'}")
        owned[owners[0]].append(path)
    return owned


def extract_files(text):
    """The {"files": {path: str}} map in a reply, or {} when there is none."""
    start = text.find("{")
    while start != -1:
        try:
            found, _ = json.JSONDecoder().raw_decode(text[start:])
            files = found.get("files") if isinstance(found, dict) else None
            return {p: c for p, c in files.items() if isinstance(c, str)} if isinstance(files, dict) else {}
        except json.JSONDecodeError:
            start = text.find("{", start + 1)
    return {}


def brief(lane, paths, repo, task, contract):
    shown = "\n\n".join(f"--- {p}\n{repo[p]}" for p in paths)
    return f"Lane: {lane}\nTask: {task}\nContract: {contract}\nYour files:\n\n{shown}"


def merge(repo, owned, replies):
    """(new repo, kept paths, dropped edits). An edit to a file outside its lane is dropped, never applied."""
    merged, kept, dropped = dict(repo), [], []
    for lane, reply in replies.items():
        for path, content in extract_files(reply).items():
            if path in owned[lane]:
                merged[path] = content
                kept.append(path)
            else:
                dropped.append(f"{lane} -> {path}")
    return merged, sorted(kept), dropped


def run(complete, task=TASK, contract=CONTRACT, repo=REPO, lanes=LANES, workers=None):
    """Return (repo after the merge, kept paths, dropped edits)."""
    owned = split(repo, lanes)
    names = [lane for lane in owned if owned[lane]]
    with ThreadPoolExecutor(max_workers=workers or len(names)) as pool:
        texts = pool.map(lambda lane: complete(SYSTEM, brief(lane, owned[lane], repo, task, contract)), names)
        replies = dict(zip(names, texts))
    return merge(repo, owned, replies)


def _model_complete():
    """Adapt the repo's model layer (harness/model.py, or model.py beside this file) to complete()."""
    here = os.path.dirname(os.path.abspath(__file__))
    for candidate in (here, os.path.join(here, "harness"), os.path.join(here, "..", "..", "harness")):
        if os.path.isfile(os.path.join(candidate, "model.py")):
            sys.path.insert(0, candidate)
            break
    from model import Request, model_from_env

    model = model_from_env()
    return lambda system, prompt: model.complete(Request(system=system, prompt=prompt)).text


if __name__ == "__main__":
    # A scripted model answers in call order, so it gets the lanes one at a time.
    scripted = os.environ.get("AE_MODEL", "").startswith("scripted:")
    files, kept, dropped = run(_model_complete(), workers=1 if scripted else None)
    print(f"changed={','.join(kept)} dropped={len(dropped)}")
    for line in dropped:
        print(f"dropped: {line}")
    agree = all("reduce_motion" in files[p] for p in kept)
    print(f"contract={'kept' if agree and len(kept) == len(REPO) else 'broken'}")
