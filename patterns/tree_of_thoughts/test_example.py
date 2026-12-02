import unittest
from fractions import Fraction

from patterns.tree_of_thoughts import example

F = Fraction


class FakeComplete:
    """Answers by prompt: PROPOSE replies come from a dict keyed by the 'Current numbers' text."""

    def __init__(self, proposals, verdicts=None):
        self.proposals, self.verdicts, self.calls = proposals, verdicts or {}, []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        if system == example.PROPOSE_SYSTEM:
            return self.proposals.get(prompt, "")
        return self.verdicts.get(prompt, "likely")


PROPOSALS = {
    "Current numbers: 4 9 10 13": "13 - 9 = 4\n9 + 4 = 14\nnot a step\n10 * 4 = 41\n7 + 7 = 14",
    "Current numbers: 4 4 10": "10 - 4 = 6\n4 + 4 = 8",
    "Current numbers: 4 6": "4 * 6 = 24",
    "Current numbers: 4 14 10": "14 - 10 = 4",
}
VERDICTS = {"Numbers: 4 4 10": "sure", "Numbers: 4 10 14": "impossible", "Numbers: 4 6": "Sure, 4*6 is 24.",
            "Numbers: 4 8": "impossible"}


class TreeOfThoughtsTest(unittest.TestCase):
    def test_finds_and_replays_the_known_solution(self):
        steps, calls = example.run(FakeComplete(PROPOSALS, VERDICTS), [4, 9, 10, 13])
        self.assertEqual(steps, ["13 - 9 = 4", "10 - 4 = 6", "4 * 6 = 24"])
        self.assertTrue(example.verify_path([4, 9, 10, 13], steps))
        self.assertGreater(calls, 3)

    def test_apply_step_rejects_wrong_arithmetic_and_unavailable_numbers(self):
        rem = (F(4), F(9), F(10), F(13))
        self.assertEqual(example.apply_step(rem, "13 - 9 = 4")[1], "13 - 9 = 4")
        self.assertIsNone(example.apply_step(rem, "10 * 4 = 41"))   # wrong result
        self.assertIsNone(example.apply_step(rem, "7 + 7 = 14"))    # 7 is not available
        self.assertIsNone(example.apply_step(rem, "4 + 4 = 8"))     # 4 is available once only
        self.assertIsNone(example.apply_step(rem, "9 / 0 = 0"))     # division by zero
        self.assertIsNone(example.apply_step(rem, "prose"))
        self.assertEqual(example.apply_step((F(1), F(3)), "1 / 3 = 1/3")[0], (F(1, 3),))

    def test_verify_path_rejects_a_path_that_does_not_end_at_24(self):
        self.assertFalse(example.verify_path([4, 9, 10, 13], ["13 - 9 = 4", "10 - 4 = 6"]))
        self.assertFalse(example.verify_path([4, 9, 10, 13], ["13 - 9 = 5"]))

    def test_impossible_and_unreadable_scores_are_dropped(self):
        fake = FakeComplete({}, {"Numbers: 4 8": "impossible", "Numbers: 4 9": "maybe?"})
        self.assertEqual(example.score(fake, ((F(4), F(8)), ())), 0)
        self.assertEqual(example.score(fake, ((F(4), F(9)), ())), 0)
        self.assertEqual(example.score(fake, ((F(24),), ())), 3)
        self.assertEqual(example.score(fake, ((F(23),), ())), 0)

    def test_no_path_raises(self):
        with self.assertRaises(example.GuardError):
            example.run(FakeComplete({}, {}), [4, 9, 10, 13])

    def test_beam_keeps_at_most_three_states(self):
        proposals = {"Current numbers: 1 2 3 4": "1 + 2 = 3\n1 + 3 = 4\n1 + 4 = 5\n2 + 3 = 5"}
        fake = FakeComplete(proposals)
        with self.assertRaises(example.GuardError):
            example.run(fake, [1, 2, 3, 4])
        level2 = [c for c in fake.calls if c[0] == example.PROPOSE_SYSTEM and c[1] != "Current numbers: 1 2 3 4"]
        self.assertEqual(len(level2), 3)


class ScoreTest(unittest.TestCase):
    def test_the_last_verdict_word_counts_after_the_working(self):
        reply = "4 + 4 + 10 = 18, impossible that way. (10 - 4) * 4 = 24.\nsure"
        self.assertEqual(example.score(lambda system, prompt: reply, ((Fraction(4), Fraction(4), Fraction(10)), ())), 2)


if __name__ == "__main__":
    unittest.main()
