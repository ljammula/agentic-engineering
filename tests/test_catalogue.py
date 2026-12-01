import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalogue  # noqa: E402
from helpers import FIXTURE, REPO  # noqa: E402

PATTERNS = REPO / "tests" / "fixtures" / "patterns"


class CatalogueTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def add_patterns(self, *ids):
        for pid in ids:
            shutil.copytree(PATTERNS / pid, self.root / "patterns" / pid)

    def add_aag(self):
        shutil.copytree(FIXTURE, self.root / "data" / "aag")

    def test_native_only_without_aag_data(self):
        self.add_patterns("solo")
        entries = catalogue.load_entries(self.root)
        self.assertEqual([e["id"] for e in entries], ["solo"])
        e = entries[0]
        self.assertIsNone(e["evidence"])
        self.assertEqual(e["origin"], "native")
        self.assertEqual(e["canonical"], "Solo native canonical")
        self.assertEqual(e["example"]["code"], 'print("example of solo")\n')
        self.assertEqual(
            e["example"]["href"],
            "https://github.com/ljammula/agentic-engineering/blob/main/patterns/solo/example.py",
        )
        self.assertEqual(e["example"]["run"], "python3 patterns/solo/example.py")
        self.assertEqual(e["sources"], {})
        self.assertEqual(e["references"][0]["url"], "https://example.org/one")

    def test_native_wins_a_clash_and_aag_becomes_evidence(self):
        self.add_aag()
        self.add_patterns("one")
        entries = {e["id"]: e for e in catalogue.load_entries(self.root)}
        self.assertEqual(sorted(entries), ["one", "two"])
        one = entries["one"]
        self.assertEqual(one["origin"], "native")
        self.assertEqual(one["title"], "Native one")
        self.assertEqual(one["problem"], "Native problem of one.")
        self.assertEqual(one["evidence"]["state"], "measured")
        self.assertEqual(one["evidence"]["result"]["with"], 9)
        self.assertEqual(sorted(one["evidence"]["traces"]), ["with", "without"])
        self.assertEqual(one["evidence"]["code_label"], "x/one.py")

    def test_aag_only_unit_keeps_concept_fields_and_sources(self):
        self.add_aag()
        two = {e["id"]: e for e in catalogue.load_entries(self.root)}["two"]
        self.assertEqual(two["origin"], "aag")
        self.assertIsNone(two["example"])
        self.assertEqual(two["references"], [])
        self.assertEqual(two["canonical"], two["title"])
        self.assertEqual(two["evidence"]["state"], "concept")

    def test_native_only_entries_follow_aag_units(self):
        self.add_aag()
        self.add_patterns("solo")
        self.assertEqual([e["id"] for e in catalogue.load_entries(self.root)], ["one", "two", "solo"])

    def test_practices_absent_folder_is_empty(self):
        self.assertEqual(catalogue.load_practices(self.root), ([], None))


if __name__ == "__main__":
    unittest.main()
