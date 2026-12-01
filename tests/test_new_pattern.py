import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import new_pattern  # noqa: E402
import verify  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
CATALOGUE = {"patterns": [
    {"id": "planned_one", "title": "Planned one", "status": "planned",
     "reference": {"title": "A book", "url": "https://example.org/b", "kind": "book", "year": 2025}},
]}


class NewPatternTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        shutil.copytree(REPO / "templates", self.root / "templates")
        (self.root / "patterns").mkdir()
        (self.root / "catalogue.json").write_text(json.dumps(CATALOGUE, indent=1) + "\n")

    def tearDown(self):
        self._tmp.cleanup()

    def catalogue(self):
        return json.loads((self.root / "catalogue.json").read_text())["patterns"]

    def test_planned_id_becomes_written_and_keeps_its_reference(self):
        target = new_pattern.create(self.root, "planned_one")
        self.assertEqual(sorted(p.name for p in target.iterdir()),
                         ["__init__.py", "example.py", "pattern.json", "test_example.py"])
        item = self.catalogue()[0]
        self.assertEqual(item["status"], "written")
        self.assertEqual(item["reference"]["title"], "A book")
        self.assertEqual(len(self.catalogue()), 1)

    def test_unknown_id_is_added_as_written_with_an_empty_reference(self):
        new_pattern.create(self.root, "brand_new")
        self.assertEqual(self.catalogue()[1], {"id": "brand_new", "title": "", "status": "written", "reference": {}})

    def test_files_name_the_pattern_and_verify_fails_until_filled(self):
        target = new_pattern.create(self.root, "planned_one")
        pattern = json.loads((target / "pattern.json").read_text())
        self.assertEqual(pattern["id"], "planned_one")
        self.assertNotIn("reviewed", pattern)
        self.assertIn("patterns.planned_one", (target / "test_example.py").read_text())
        self.assertNotIn("__ID__", "".join(p.read_text() for p in target.iterdir()))
        problems = verify.check_patterns(self.root)
        self.assertIn("pattern planned_one: empty title", problems)
        self.assertIn("pattern planned_one: example has no expect pattern", problems)
        self.assertIn("pattern planned_one: not reviewed (needs reviewed.by and reviewed.date)", problems)

    def test_bad_ids_and_existing_patterns_are_refused_and_change_nothing(self):
        new_pattern.create(self.root, "planned_one")
        before = (self.root / "catalogue.json").read_text()
        for bad in ("planned_one", "Upper", "1abc", "has-dash", "", "a b", "../x"):
            with self.assertRaises(new_pattern.NewPatternError, msg=bad):
                new_pattern.create(self.root, bad)
        self.assertEqual((self.root / "catalogue.json").read_text(), before)
        self.assertEqual([p.name for p in (self.root / "patterns").iterdir()], ["planned_one"])


if __name__ == "__main__":
    unittest.main()
