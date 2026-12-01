"""Load notes/<id>.md lessons (small front matter plus plain text blocks) and their optional checks."""
import datetime
import json
import re
from pathlib import Path

NOTE_ID = re.compile(r"[a-z0-9][a-z0-9-]*\Z")
KEYS = {"title", "date", "related", "ref"}


def note_files(root):
    return sorted((Path(root) / "notes").glob("*.md"))


def checks_path(md_path):
    return md_path.with_name(md_path.stem + ".checks.json")


def _split(text):
    """(front-matter lines, body lines); ValueError when the --- block is missing or unclosed."""
    lines = text.splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError("must start with a --- front matter line")
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            return lines[1:i], lines[i + 1:]
    raise ValueError("front matter is not closed by a second --- line")


def _front(lines):
    """{key: [values]} from `key: value` lines; unknown keys and lines without a colon are errors."""
    out = {}
    for line in lines:
        if not line.strip():
            continue
        key, sep, value = line.partition(":")
        key = key.strip()
        if not sep or key not in KEYS:
            raise ValueError(f"unknown front matter line {line!r}")
        out.setdefault(key, []).append(value.strip())
    return out


def _single(front, key):
    values = front.get(key, [])
    if len(values) != 1 or not values[0]:
        raise ValueError(f"{key} is required exactly once and must not be empty")
    return values[0]


def _date(text):
    try:
        datetime.date.fromisoformat(text)
    except ValueError:
        raise ValueError(f"date {text!r} is not a valid YYYY-MM-DD date") from None
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        raise ValueError(f"date {text!r} is not a valid YYYY-MM-DD date")
    return text


def _ref(text):
    title, sep, url = (part.strip() for part in text.partition("|"))
    if not sep or not title:
        raise ValueError(f"ref {text!r} must be '<title> | <https url>'")
    if not url.startswith("https://") or " " in url:
        raise ValueError(f"ref url {url!r} must start with https://")
    return {"title": title, "url": url}


def _related(front):
    ids = [i.strip() for v in front.get("related", []) for i in v.split(",") if i.strip()]
    return list(dict.fromkeys(ids))


def _blocks(lines):
    """Paragraphs split on blank lines; a run of `- ` lines is a bullet list; the rest is plain text."""
    blocks, para, items = [], [], []

    def flush():
        if para:
            blocks.append({"kind": "p", "text": " ".join(para)})
        if items:
            blocks.append({"kind": "ul", "items": list(items)})
        para.clear()
        items.clear()

    for line in lines:
        text = line.strip()
        if not text:
            flush()
        elif text.startswith("- "):
            if para:
                flush()
            items.append(text[2:].strip())
        else:
            if items:
                flush()
            para.append(text)
    flush()
    return blocks


def _checks(path):
    cp = checks_path(path)
    if not cp.is_file():
        return []
    try:
        data = json.loads(cp.read_text(encoding="utf-8"))
    except ValueError as err:
        raise ValueError(f"{cp.name}: not valid JSON ({err})") from None
    if not isinstance(data, list) or not all(isinstance(c, dict) for c in data):
        raise ValueError(f"{cp.name}: must be a JSON list of checks")
    return data


def parse_note(path):
    """One note dict; ValueError naming the file for any problem."""
    path = Path(path)
    try:
        return _parse(path)
    except ValueError as err:
        raise ValueError(f"{path.name}: {err}") from None


def _parse(path):
    if not NOTE_ID.match(path.stem):
        raise ValueError("file name must be <id>.md with id [a-z0-9][a-z0-9-]*")
    front_lines, body = _split(path.read_text(encoding="utf-8"))
    front = _front(front_lines)
    return {
        "id": path.stem,
        "title": _single(front, "title"),
        "date": _date(_single(front, "date")),
        "related": _related(front),
        "refs": [_ref(r) for r in front.get("ref", [])],
        "blocks": _blocks(body),
        "checks": _checks(path),
    }


def load_notes(root):
    """Every note, newest date first, then id. Raises ValueError on the first bad file."""
    notes = [parse_note(p) for p in note_files(root)]
    return sorted(notes, key=lambda n: (_neg_date(n["date"]), n["id"]))


def _neg_date(text):
    return -datetime.date.fromisoformat(text).toordinal()
