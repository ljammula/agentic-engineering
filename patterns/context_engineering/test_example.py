import unittest

from patterns.context_engineering import example

GOOD = "The Heron project has deadline 2027-03-14 and budget 48000."
NO_DEADLINE = "A project called Heron has a budget of 48000."


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


class CompactionTest(unittest.TestCase):
    def setUp(self):
        self.turns = example.build_history()

    def test_history_is_over_budget_and_has_the_facts_early(self):
        self.assertEqual(len(self.turns), 40)
        self.assertGreater(example.size(example.SYSTEM, self.turns), example.BUDGET_CHARS)
        early = example.render(self.turns[:6])
        for value in example.FACTS.values():
            self.assertIn(value, early)

    def test_happy_path_shrinks_context_and_answers(self):
        fake = FakeComplete([GOOD, "2027-03-14"])
        before, after, answer = example.run(fake, "deadline?", self.turns)
        self.assertGreater(before, example.BUDGET_CHARS)
        self.assertLessEqual(after, example.BUDGET_CHARS)
        self.assertEqual(answer, "2027-03-14")
        self.assertEqual(len(fake.calls), 2)
        context = fake.calls[1][1]
        self.assertIn(GOOD, context)
        self.assertIn("turn 40", context)
        self.assertIn("turn 35", context)
        self.assertNotIn("turn 34)", context)

    def test_summary_missing_a_fact_is_retried_once(self):
        fake = FakeComplete([NO_DEADLINE, GOOD, "ok"])
        example.run(fake, "q", self.turns)
        self.assertEqual(len(fake.calls), 3)
        self.assertIn(GOOD, fake.calls[2][1])

    def test_two_bad_summaries_fall_back_to_the_code_built_note(self):
        fake = FakeComplete([NO_DEADLINE, "", "ok"])
        example.run(fake, "q", self.turns)
        self.assertIn("deadline is 2027-03-14", fake.calls[2][1])
        self.assertIn("code name is Heron", fake.calls[2][1])

    def test_oversized_summary_is_replaced_by_the_note(self):
        fake = FakeComplete([GOOD + " " + "x" * 3000, "ok"])
        _, after, _ = example.run(fake, "q", self.turns)
        self.assertLessEqual(after, example.BUDGET_CHARS)
        self.assertIn("Key facts:", fake.calls[1][1])

    def test_history_within_budget_is_left_alone(self):
        short = self.turns[:4]
        fake = FakeComplete(["ok"])
        before, after, _ = example.run(fake, "q", short)
        self.assertEqual((before, len(fake.calls)), (after, 1))


if __name__ == "__main__":
    unittest.main()
