import re
import unittest

from patterns.builder_verifier import compare
from patterns.best_of_n.test_compare import RIGHT

CASES = '{"cases": [{"w": 0, "expect": 1}, {"w": 10, "expect": 1}, {"w": 11, "expect": 2}]}'


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


class BuilderVerifierCompareTest(unittest.TestCase):
    def test_twenty_cases_in_w_with_matching_outputs(self):
        self.assertEqual(len({c["id"] for c in compare.CASES}), 20)
        for case in compare.CASES:
            self.assertNotRegex(case["spec"], r"\bn\b", case["id"])
            self.assertEqual(len(case["inputs"]), len(case["answer"]), case["id"])

    def test_every_rule_has_an_expression_that_passes_its_key(self):
        for case in compare.CASES:
            expression = re.sub(r"\bn\b", "w", RIGHT["bn" + case["id"][2:]])
            self.assertTrue(compare.correct(expression, case), case["id"])
            self.assertFalse(compare.correct("w // 10", case), case["id"])

    def test_without_is_one_build_and_with_tests_first_then_rebuilds(self):
        case = compare.CASES[0]
        fake = FakeComplete(["w // 10"])
        self.assertEqual(compare.without(fake, case), "w // 10")
        fake = FakeComplete([CASES, "w // 10", "max(1, -(-w // 10))"])
        answer = compare.with_pattern(fake, case)
        self.assertTrue(compare.correct(answer, case))
        self.assertEqual(len(fake.calls), 3)

    def test_an_unsafe_answer_is_wrong_not_an_error(self):
        self.assertFalse(compare.correct("__import__('os')", compare.CASES[0]))


if __name__ == "__main__":
    unittest.main()
