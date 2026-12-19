import copy
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import published_evidence as pe  # noqa: E402
from helpers import REPO  # noqa: E402


def load():
    return json.loads((REPO / "data" / "published" / "evidence.json").read_text())


class PublishedEvidenceTest(unittest.TestCase):
    def test_repo_data_is_valid_and_covers_every_pattern_and_practice(self):
        patterns, practices = pe.ids_known(REPO)
        self.assertEqual(pe.problems(load(), patterns, practices), [])

    def test_page_is_current(self):
        text = pe.render(load(), pe.titles(REPO))
        self.assertEqual((REPO / "EVIDENCE.md").read_text(), text)

    def test_bad_entries_are_named(self):
        patterns, practices = pe.ids_known(REPO)
        doc = copy.deepcopy(load())
        doc["entries"][0]["sources"][0]["url"] = "http://example.com"
        doc["entries"][1]["evidence"] = "vibes"
        doc["entries"].append(copy.deepcopy(doc["entries"][2]))
        doc["entries"].append(dict(doc["entries"][3], id="nope"))
        found = "\n".join(pe.problems(doc, patterns, practices))
        for words in ("https url", "evidence must be", "duplicate id", "not a known"):
            self.assertIn(words, found)

    def test_missing_entry_is_reported(self):
        patterns, practices = pe.ids_known(REPO)
        doc = copy.deepcopy(load())
        dropped = doc["entries"].pop()["id"]
        self.assertTrue(any(dropped in p for p in pe.problems(doc, patterns, practices)))


if __name__ == "__main__":
    unittest.main()
