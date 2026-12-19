import threading
import unittest

from patterns.best_of_n import example

RIGHT = "max(1, -(-n // 10))"
NO_EMPTY_PAGE = "-(-n // 10)"
OFF_BY_ONE = "n // 10 + 1"


class FakeComplete:
    """Canned replies in call order; thread-safe because sample() calls it concurrently."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []
        self.lock = threading.Lock()

    def __call__(self, system, prompt):
        with self.lock:
            self.calls.append((system, prompt))
            return self.replies.pop(0)


class BestOfNTest(unittest.TestCase):
    def test_one_right_attempt_beats_three_that_agree_on_a_wrong_answer(self):
        fake = FakeComplete([OFF_BY_ONE, OFF_BY_ONE, OFF_BY_ONE, RIGHT])
        passed, winner, scores = example.run(fake, workers=1)
        self.assertEqual((passed, winner), (True, RIGHT))
        self.assertEqual(scores, [6, 6, 6, 8])

    def test_no_full_pass_returns_the_best_marked_not_passing(self):
        fake = FakeComplete([NO_EMPTY_PAGE, OFF_BY_ONE, "n", "oops"])
        passed, winner, scores = example.run(fake, workers=1)
        self.assertEqual((passed, winner), (False, NO_EMPTY_PAGE))
        self.assertEqual(scores, [7, 6, 1, 0])

    def test_tie_goes_to_the_shorter_attempt(self):
        longer = "max(1, (n + 9) // 10) + 0"
        self.assertEqual(example.pick([longer, RIGHT])[0], RIGHT)

    def test_each_attempt_gets_its_own_prompt_and_never_the_tests(self):
        fake = FakeComplete([RIGHT] * 4)
        example.run(fake)
        prompts = sorted(p for _, p in fake.calls)
        self.assertEqual(len(set(prompts)), 4)
        self.assertIn("Attempt 1 of 4", prompts[0])
        self.assertTrue(all("95" not in p for p in prompts))

    def test_unsafe_or_broken_attempts_score_zero(self):
        for bad in ["__import__('os')", "n ** 2", "n //", "n // 0"]:
            self.assertEqual(example.score(bad), 0, bad)


if __name__ == "__main__":
    unittest.main()
