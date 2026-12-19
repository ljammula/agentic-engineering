import threading
import unittest

from patterns.best_of_n import compare

# Each rule's right answer as an expression the example's evaluator accepts, checked against the case's outputs.
RIGHT = {
    "bn01": "max(1, -(-n // 10))", "bn02": "-(-n // 6)", "bn03": "150 * -(-max(0, n - 30) // 60)",
    "bn04": "n % 25 % 10", "bn05": "1200 * (n - n // 5)", "bn06": "15 * max(1, -(-n // 15))",
    "bn07": "(n + 2) % 7", "bn08": "-(-n // 8) + min(1, n)", "bn09": "20 * min(n, 40) + 30 * max(0, n - 40)",
    "bn10": "(min(max(n - 10000, 0), 30000) * 10 + max(n - 40000, 0) * 20) // 100",
    "bn11": "1 - min(1, n % 4) - (1 - min(1, n % 100)) + (1 - min(1, n % 400))",
    "bn12": "(n + 11) % 12 + 1", "bn13": "n + min(1, n // 13)", "bn14": "500 * n - 50 * n * min(1, n // 10)",
    "bn15": "n // 3 + n // 5 - n // 15", "bn16": "n * (n - 1) // 2", "bn17": "(n + 2) // 5 * 5",
    "bn18": "-(-n // 7)", "bn19": "min(30, 10 + 2 * n)", "bn20": "n * (n + 1) // 2",
}
# A plausible slip per rule family: floor where the rule needs ceiling.
WRONG = "n // 10"


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.lock = threading.Lock()
        self.calls = 0

    def __call__(self, system, prompt):
        with self.lock:
            self.calls += 1
            return self.replies.pop(0)


class BestOfNCompareTest(unittest.TestCase):
    def test_twenty_cases_with_unique_ids_and_matching_outputs(self):
        self.assertEqual(len(compare.CASES), 20)
        self.assertEqual(len({c["id"] for c in compare.CASES}), 20)
        for case in compare.CASES:
            self.assertEqual(len(case["inputs"]), len(case["answer"]), case["id"])

    def test_every_rule_has_an_expression_that_passes_its_tests(self):
        for case in compare.CASES:
            self.assertTrue(compare.correct(RIGHT[case["id"]], case), case["id"])
            self.assertFalse(compare.correct(WRONG, case), case["id"])

    def test_without_makes_one_call_and_with_makes_four(self):
        case = compare.CASES[0]
        fake = FakeComplete([WRONG])
        self.assertEqual(compare.without(fake, case), WRONG)
        self.assertEqual(fake.calls, 1)
        fake = FakeComplete([WRONG, WRONG, RIGHT["bn01"], WRONG])
        self.assertTrue(compare.correct(compare.with_pattern(fake, case), case))
        self.assertEqual(fake.calls, 4)


if __name__ == "__main__":
    unittest.main()
