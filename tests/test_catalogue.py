import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import catalogue  # noqa: E402
from helpers import FIXTURE, REPO, edit_json  # noqa: E402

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

    def add_paths(self):
        shutil.copy(FIXTURE.parent / "paths.json", self.root / "paths.json")

    def test_entry_carries_the_walkthrough_and_learn_prompt(self):
        self.add_patterns("one")
        entry = catalogue.load_entries(self.root)[0]
        self.assertEqual(entry["explain"]["steps"][0]["title"], "Read the problem and the summary")
        self.assertEqual(entry["explain"]["minutes"], sum(s["minutes"] for s in entry["explain"]["steps"]))
        self.assertIn("Native one canonical", entry["learn_prompt"])
        self.assertIn("https://example.org/one", entry["learn_prompt"])

    def test_comparison_reads_descriptions_and_results_without_running_compare_py(self):
        self.add_patterns("one")
        (self.root / "patterns/one/compare.py").write_text(
            'raise SystemExit("never run")\nWITHOUT = "plain arm"\nWITH = "pattern " "arm"\n')
        results = self.root / "patterns/one/results"
        shutil.rmtree(results)
        results.mkdir()
        for label in ("b-run", "a-run"):
            (results / f"{label}.json").write_text(json.dumps({
                "label": label, "adapter": "openai", "model": "m", "date": "2026-12-01", "cases": 1,
                "runs": [{"arms": {}, "per_case": [{"id": "x"}]}]}))
        comparison = catalogue.load_entries(self.root)[0]["comparison"]
        self.assertEqual(comparison["without"], "plain arm")
        self.assertEqual(comparison["with"], "pattern arm")
        self.assertEqual([r["label"] for r in comparison["results"]], ["a-run", "b-run"])
        self.assertEqual(set(comparison["results"][0]), {*catalogue.RESULT_FIELDS, "price"})
        self.assertNotIn("per_case", comparison["results"][0])

    def test_comparison_results_carry_price_and_arm_cost(self):
        self.add_patterns("one")
        shutil.copy(FIXTURE.parent / "prices.json", self.root / "prices.json")
        result = catalogue.load_entries(self.root)[0]["comparison"]["results"][0]
        self.assertEqual(result["price"]["model"], "fixture-model-1")
        # without arm: 100 input * 2.0 + 40 cached * 0.5 + 20 output * 10.0 = 420 per million tokens
        self.assertAlmostEqual(result["runs"][0]["arms"]["without"]["cost_usd"], 420 / 1_000_000)
        # with arm: 250 * 2.0 + 90 * 0.5 + 50 * 10.0 = 1045
        self.assertAlmostEqual(result["runs"][0]["arms"]["with"]["cost_usd"], 1045 / 1_000_000)

    def test_comparison_without_a_price_has_none(self):
        self.add_patterns("one")
        result = catalogue.load_entries(self.root)[0]["comparison"]["results"][0]
        self.assertIsNone(result["price"])
        self.assertIsNone(result["runs"][0]["arms"]["with"]["cost_usd"])

    def test_pattern_without_compare_py_has_no_comparison(self):
        self.add_patterns("solo")
        self.assertIsNone(catalogue.load_entries(self.root)[0]["comparison"])

    def test_pattern_alone_has_no_evidence_and_keeps_its_example(self):
        self.add_patterns("solo")
        entries = catalogue.load_entries(self.root)
        self.assertEqual([e["id"] for e in entries], ["solo"])
        e = entries[0]
        self.assertIsNone(e["evidence"])
        self.assertEqual(e["canonical"], "Solo native canonical")
        self.assertEqual(e["example"]["code"], 'print("example of solo")\n')
        self.assertEqual(
            e["example"]["href"],
            "https://github.com/ljammula/agentic-engineering/blob/main/patterns/solo/example.py",
        )
        self.assertEqual(e["example"]["run"], "python3 patterns/solo/example.py")
        self.assertNotIn("sources", e)
        self.assertEqual(e["references"][0]["url"], "https://example.org/one")

    def test_aag_unit_of_the_same_id_becomes_evidence(self):
        self.add_aag()
        self.add_patterns("one")
        entries = {e["id"]: e for e in catalogue.load_entries(self.root)}
        self.assertEqual(sorted(entries), ["one"])
        one = entries["one"]
        self.assertEqual(one["title"], "Native one")
        self.assertEqual(one["problem"], "Native problem of one.")
        self.assertEqual(one["evidence"]["state"], "measured")
        self.assertEqual(one["evidence"]["result"]["with"], 9)
        self.assertEqual(sorted(one["evidence"]["traces"]), ["with", "without"])
        self.assertEqual(one["evidence"]["code_label"], "x/one.py")

    def test_aag_unit_without_a_pattern_is_ignored(self):
        self.add_aag()
        self.add_patterns("one")
        self.assertEqual([e["id"] for e in catalogue.load_entries(self.root)], ["one"])

    def test_pattern_without_example_has_example_none(self):
        self.add_patterns("two")
        self.assertIsNone(catalogue.load_entries(self.root)[0]["example"])

    def test_entries_follow_paths_json_order(self):
        self.add_paths()
        self.add_patterns("one", "two")
        self.assertEqual([e["id"] for e in catalogue.load_entries(self.root)], ["one", "two"])
        edit_json(self.root / "paths.json", lambda d: d["paths"][0].update(order=9))
        self.assertEqual([e["id"] for e in catalogue.load_entries(self.root)], ["two", "one"])

    def test_pattern_without_an_aag_unit_is_placed_where_its_path_lists_it(self):
        self.add_aag()
        self.add_paths()
        self.add_patterns("one", "two", "solo")
        edit_json(self.root / "paths.json", lambda d: d["paths"][0]["units"].insert(0, "solo"))
        entries = catalogue.load_entries(self.root)
        self.assertEqual([e["id"] for e in entries], ["solo", "one", "two"])
        self.assertIsNone(entries[0]["evidence"])
        self.assertEqual(entries[1]["evidence"]["state"], "measured")

    def test_unplaced_patterns_follow_placed_ones(self):
        self.add_paths()
        self.add_patterns("solo", "two", "one")
        self.assertEqual([e["id"] for e in catalogue.load_entries(self.root)], ["one", "two", "solo"])

    def test_practices_absent_folder_is_empty(self):
        self.assertEqual(catalogue.load_practices(self.root), ([], None))

    def add_concepts(self, *ids):
        configs = self.root / "data" / "configs"
        configs.mkdir(parents=True)
        bundle = {"schema": 1, "source": "agent-configs", "concepts": [{"id": i} for i in ids]}
        (configs / "bundle.json").write_text(json.dumps(bundle))
        (configs / "manifest.json").write_text("{}")

    def test_practices_follow_paths_json_list_then_unlisted_by_id(self):
        self.add_paths()
        self.add_concepts("c", "a", "z", "b")
        edit_json(self.root / "paths.json", lambda d: d.update(practices=["z", "b"]))
        concepts, _ = catalogue.load_practices(self.root)
        self.assertEqual([c["id"] for c in concepts], ["z", "b", "a", "c"])

    def test_practices_without_a_list_sort_by_id(self):
        self.add_paths()
        self.add_concepts("b", "a")
        concepts, _ = catalogue.load_practices(self.root)
        self.assertEqual([c["id"] for c in concepts], ["a", "b"])


if __name__ == "__main__":
    unittest.main()
