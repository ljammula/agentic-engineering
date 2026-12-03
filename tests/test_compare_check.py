import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import compare_check  # noqa: E402
from helpers import edit_json, make_site  # noqa: E402

RESULT = "patterns/one/results/fixture-model.json"


class CompareCheckTest(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = make_site(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def problems(self):
        return compare_check.check_comparisons(self.root)

    def edit_result(self, mutate):
        edit_json(self.root / RESULT, mutate)

    def edit_compare(self, old, new):
        path = self.root / "patterns/one/compare.py"
        path.write_text(path.read_text().replace(old, new))

    def test_the_fixture_is_valid(self):
        self.assertEqual(self.problems(), [])

    def test_compare_must_import(self):
        self.edit_compare("CASES = [", "CASES = (1 +")
        self.assertEqual(len(self.problems()), 1)
        self.assertIn("compare one: not importable (SyntaxError", self.problems()[0])

    def test_compare_must_have_every_attribute(self):
        self.edit_compare("def correct", "def right")
        self.assertEqual(self.problems(), ["compare one: missing correct"])

    def test_descriptions_must_be_text(self):
        self.edit_compare('WITH = "Ask, check in code, then ask again."', "WITH = ''")
        self.assertEqual(self.problems(), ["compare one: WITH must be a non-empty string"])

    def test_case_ids_must_be_unique(self):
        self.edit_compare('{"id": "c2"', '{"id": "c1"')
        self.assertEqual(self.problems(), ["compare one: duplicate case id c1", "result one/fixture-model.json runs[0]: per_case ids must equal the compare.py case ids, in order"])

    def test_cases_must_not_be_empty(self):
        self.edit_compare("CASES = [", "CASES = [] and [")
        self.assertEqual(self.problems(), ["compare one: CASES must be a non-empty list"])

    def test_result_without_compare_is_flagged(self):
        (self.root / "patterns/one/compare.py").unlink()
        self.assertEqual(self.problems(), ["result one/fixture-model.json: the pattern has no compare.py"])

    def test_label_must_equal_the_file_stem(self):
        self.edit_result(lambda r: r.update(label="other"))
        self.assertEqual(self.problems(), ["result one/fixture-model.json: label must be 'fixture-model'"])

    def test_adapter_and_date_and_model(self):
        self.edit_result(lambda r: r.update(adapter="local", date="Dec 1", model=""))
        self.assertEqual(len(self.problems()), 3)

    def test_per_case_ids_must_match_in_order(self):
        self.edit_result(lambda r: r["runs"][0]["per_case"].reverse())
        self.assertEqual(self.problems(), ["result one/fixture-model.json runs[0]: per_case ids must equal the compare.py case ids, in order"])

    def test_cases_must_equal_the_row_count(self):
        self.edit_result(lambda r: r.update(cases=3))
        self.assertIn("runs[0]: cases must equal the number of per_case rows", self.problems()[0])

    def test_counts_must_be_non_negative_integers(self):
        self.edit_result(lambda r: r["runs"][0]["arms"]["with"].update(calls=-1, input_tokens=1.5))
        self.assertEqual(len(self.problems()), 2)

    def test_correct_cannot_exceed_cases(self):
        self.edit_result(lambda r: r["runs"][0]["arms"]["without"].update(correct=3))
        self.assertEqual(self.problems(), ["result one/fixture-model.json runs[0] arms.without: correct + errors exceeds cases"])

    def test_arm_totals_must_equal_the_per_case_sums(self):
        self.edit_result(lambda r: r["runs"][0]["arms"]["without"].update(correct=2))
        self.assertEqual(self.problems(), ["result one/fixture-model.json runs[0] arms.without.correct: 2 but per_case sums to 1"])
        self.edit_result(lambda r: r["runs"][0]["arms"]["without"].update(correct=1, calls=9))
        self.assertEqual(self.problems(), ["result one/fixture-model.json runs[0] arms.without.calls: 9 but per_case sums to 2"])

    def test_errors_are_counted_from_per_case(self):
        def mutate(r):
            r["runs"][0]["per_case"][1]["without"].update(error="ModelError")
            r["runs"][0]["arms"]["without"]["errors"] = 1
        self.edit_result(mutate)
        self.assertEqual(self.problems(), [])
        self.edit_result(lambda r: r["runs"][0]["arms"]["without"].update(errors=0))
        self.assertEqual(len(self.problems()), 1)

    def test_a_correct_run_cannot_carry_an_error(self):
        self.edit_result(lambda r: r["runs"][0]["per_case"][0]["with"].update(error="X"))
        self.assertEqual(self.problems(), ["result one/fixture-model.json runs[0] per_case[0].with: a correct run cannot have an error"])

    def test_unreadable_and_non_object_files(self):
        (self.root / RESULT).write_text("{nope")
        self.assertEqual(self.problems(), ["result one/fixture-model.json: unreadable (JSONDecodeError)"])
        (self.root / RESULT).write_text("[]")
        self.assertEqual(self.problems(), ["result one/fixture-model.json: must be a JSON object"])

    def add_run(self):
        self.edit_result(lambda r: r["runs"].append(copy.deepcopy(r["runs"][0])))

    def test_several_runs_are_each_valid(self):
        self.add_run()
        self.assertEqual(self.problems(), [])

    def test_a_problem_names_its_run_index(self):
        self.add_run()
        self.edit_result(lambda r: r["runs"][1]["arms"]["with"].update(calls=9))
        self.assertEqual(self.problems(), ["result one/fixture-model.json runs[1] arms.with.calls: 9 but per_case sums to 5"])

    def test_every_run_must_have_cases_rows(self):
        self.add_run()
        self.edit_result(lambda r: r["runs"][1]["per_case"].pop())
        self.assertIn("result one/fixture-model.json runs[1]: cases must equal the number of per_case rows", self.problems())

    def test_runs_must_be_a_non_empty_list(self):
        for bad in ([], {}, None):
            self.edit_result(lambda r: r.update(runs=bad))
            self.assertEqual(self.problems(), ["result one/fixture-model.json: runs must be a non-empty list"])

    def test_the_old_shape_is_an_error(self):
        def old(r):
            run = r.pop("runs")[0]
            r.update(run)
        self.edit_result(old)
        problems = self.problems()
        self.assertIn("result one/fixture-model.json: keys must be exactly pattern, label, adapter, model, date, cases, runs", problems)
        self.assertIn("result one/fixture-model.json: runs must be a non-empty list", problems)

    def test_a_run_needs_exactly_arms_and_per_case(self):
        self.edit_result(lambda r: r["runs"][0].update(extra=1))
        self.assertEqual(self.problems(), ["result one/fixture-model.json runs[0]: keys must be arms, per_case"])

    def edit_prices(self, mutate):
        edit_json(self.root / "prices.json", mutate)

    def test_a_label_without_a_price_is_flagged(self):
        self.edit_prices(lambda p: p.clear())
        self.assertEqual(self.problems(), ["result one/fixture-model.json: no price for label fixture-model in prices.json"])

    def test_a_price_source_must_be_https(self):
        self.edit_prices(lambda p: p["fixture-model"].update(source="http://x"))
        self.assertEqual(self.problems(), ["prices.json fixture-model: source must start with https://"])

    def test_a_price_cannot_be_a_bool_or_negative(self):
        self.edit_prices(lambda p: p["fixture-model"].update(input=True, output=-1))
        self.assertEqual(self.problems(), ["prices.json fixture-model: input must be a number >= 0",
                                           "prices.json fixture-model: output must be a number >= 0"])

    def test_a_price_must_be_finite(self):
        self.edit_prices(lambda p: p["fixture-model"].update(input=float("inf")))
        self.assertEqual(self.problems(), ["prices.json fixture-model: input must be a number >= 0"])

    def test_a_price_entry_has_no_extra_keys_and_a_date(self):
        self.edit_prices(lambda p: p["fixture-model"].update(extra=1, checked="soon"))
        problems = self.problems()
        self.assertIn("prices.json fixture-model: keys must be exactly model, input, cached_input, output, source, checked", problems)
        self.assertIn("prices.json fixture-model: checked must be YYYY-MM-DD", problems)

    def test_prices_must_be_an_object(self):
        self.edit_prices(lambda p: None)
        (self.root / "prices.json").write_text("[]")
        self.assertEqual(self.problems(), ["prices.json: must be a JSON object"])

    def test_a_missing_prices_file_flags_each_result(self):
        (self.root / "prices.json").unlink()
        self.assertEqual(len(self.problems()), 1)

    def test_the_real_repo_passes(self):
        self.assertEqual(compare_check.check_comparisons(Path(__file__).resolve().parent.parent), [])


if __name__ == "__main__":
    unittest.main()
