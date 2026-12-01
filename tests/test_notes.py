import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import notes  # noqa: E402
from helpers import GOOD_CHECKS, add_note  # noqa: E402

FRONT = (
    "title: Harness cost\ndate: 2026-12-01\nrelated: one, two\n"
    "ref: Docs | https://example.org/docs\nref: More | https://example.org/more\n"
)
BODY = "First line\nsecond line.\n\n- item a\n- item b\nplain after list\n\nLast paragraph.\n"


class ParseNoteTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def parse(self, front, body="Text.\n", note_id="n1"):
        add_note(self.root, note_id, front, body)
        return notes.parse_note(self.root / "notes" / f"{note_id}.md")

    def fail(self, front, message, body="Text.\n", note_id="n1"):
        with self.assertRaises(ValueError) as ctx:
            self.parse(front, body, note_id)
        self.assertEqual(str(ctx.exception), message)

    def test_front_matter_and_blocks(self):
        note = self.parse(FRONT, BODY)
        self.assertEqual(note["id"], "n1")
        self.assertEqual(note["title"], "Harness cost")
        self.assertEqual(note["date"], "2026-12-01")
        self.assertEqual(note["related"], ["one", "two"])
        self.assertEqual(note["refs"], [
            {"title": "Docs", "url": "https://example.org/docs"},
            {"title": "More", "url": "https://example.org/more"},
        ])
        self.assertEqual(note["blocks"], [
            {"kind": "p", "text": "First line second line."},
            {"kind": "ul", "items": ["item a", "item b"]},
            {"kind": "p", "text": "plain after list"},
            {"kind": "p", "text": "Last paragraph."},
        ])
        self.assertEqual(note["checks"], [])

    def test_missing_title(self):
        self.fail("date: 2026-12-01\n", "n1.md: title is required exactly once and must not be empty")

    def test_bad_date(self):
        self.fail("title: T\ndate: 2026-13-01\n", "n1.md: date '2026-13-01' is not a valid YYYY-MM-DD date")
        self.fail("title: T\ndate: 20261201\n", "n1.md: date '20261201' is not a valid YYYY-MM-DD date")

    def test_missing_date(self):
        self.fail("title: T\n", "n1.md: date is required exactly once and must not be empty")

    def test_bad_ref_url_and_shape(self):
        self.fail("title: T\ndate: 2026-12-01\nref: X | http://example.org\n",
                  "n1.md: ref url 'http://example.org' must start with https://")
        self.fail("title: T\ndate: 2026-12-01\nref: https://example.org\n",
                  "n1.md: ref 'https://example.org' must be '<title> | <https url>'")

    def test_unknown_key(self):
        self.fail("title: T\ndate: 2026-12-01\ncolour: red\n", "n1.md: unknown front matter line 'colour: red'")

    def test_no_front_matter(self):
        path = self.root / "notes" / "bare.md"
        path.parent.mkdir()
        path.write_text("just text\n")
        with self.assertRaises(ValueError) as ctx:
            notes.parse_note(path)
        self.assertEqual(str(ctx.exception), "bare.md: must start with a --- front matter line")

    def test_bad_file_name(self):
        self.fail("title: T\ndate: 2026-12-01\n", "Bad_Name.md: file name must be <id>.md with id [a-z0-9][a-z0-9-]*",
                  note_id="Bad_Name")

    def test_checks_file_must_be_a_list(self):
        add_note(self.root, "n1", "title: T\ndate: 2026-12-01\n", checks={"a": 1})
        with self.assertRaises(ValueError) as ctx:
            notes.parse_note(self.root / "notes" / "n1.md")
        self.assertEqual(str(ctx.exception), "n1.md: n1.checks.json: must be a JSON list of checks")


class LoadNotesTest(unittest.TestCase):
    def test_newest_date_first_then_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            add_note(tmp, "b-note", "title: B\ndate: 2026-11-30\n")
            add_note(tmp, "z-note", "title: Z\ndate: 2026-12-01\n")
            add_note(tmp, "a-note", "title: A\ndate: 2026-12-01\n", checks=GOOD_CHECKS)
            loaded = notes.load_notes(tmp)
        self.assertEqual([n["id"] for n in loaded], ["a-note", "z-note", "b-note"])
        self.assertEqual(len(loaded[0]["checks"]), 1)

    def test_no_notes_folder_is_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(notes.load_notes(tmp), [])


if __name__ == "__main__":
    unittest.main()
