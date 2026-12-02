import unittest

from patterns.routing import compare, example

# Independent of the case literals: the hand-written count of each category in the case list.
EXPECTED_COUNTS = {"billing": 6, "technical": 7, "general": 7}


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


class CompareTest(unittest.TestCase):
    def test_ids_are_unique_and_there_are_twenty(self):
        ids = [c["id"] for c in compare.CASES]
        self.assertEqual(len(ids), 20)
        self.assertEqual(len(set(ids)), 20)

    def test_every_category_is_a_known_specialist_and_counts_match(self):
        counts = {}
        for case in compare.CASES:
            self.assertIn(case["category"], example.SPECIALISTS)
            counts[case["category"]] = counts.get(case["category"], 0) + 1
        self.assertEqual(counts, EXPECTED_COUNTS)

    def test_without_is_one_call_naming_all_specialists(self):
        fake = FakeComplete(["category: billing\nWe will refund you."])
        case = compare.CASES[0]
        self.assertEqual(compare.without(fake, case), "category: billing\nWe will refund you.")
        self.assertEqual(len(fake.calls), 1)
        system, prompt = fake.calls[0]
        self.assertEqual(prompt, case["message"])
        for specialist in example.SPECIALISTS.values():
            self.assertIn(specialist, system)

    def test_with_pattern_is_two_calls_and_reports_the_validated_label(self):
        fake = FakeComplete(["Technical", "Restart it."])
        answer = compare.with_pattern(fake, compare.CASES[6])
        self.assertEqual(len(fake.calls), 2)
        self.assertEqual(answer, "category: technical\nRestart it.")
        self.assertTrue(compare.correct(answer, compare.CASES[6]))

    def test_with_pattern_falls_back_to_general_on_a_bad_label(self):
        fake = FakeComplete(["billing or technical", "Ask the right team."])
        answer = compare.with_pattern(fake, compare.CASES[0])
        self.assertEqual(answer, "category: general\nAsk the right team.")
        self.assertFalse(compare.correct(answer, compare.CASES[0]))

    def test_correct_reads_the_first_line_only(self):
        case = {"category": "billing"}
        self.assertTrue(compare.correct("Category: Billing\nbody", case))
        self.assertTrue(compare.correct("category: `billing`\nbody", case))
        self.assertFalse(compare.correct("category: technical\ncategory: billing", case))
        self.assertFalse(compare.correct("billing\nbody", case))
        self.assertFalse(compare.correct("", case))


if __name__ == "__main__":
    unittest.main()
