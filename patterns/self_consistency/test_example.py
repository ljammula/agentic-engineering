import threading
import unittest

from patterns.self_consistency import example


class FakeComplete:
    """Returns canned replies in call order; thread-safe because run() calls it concurrently."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []
        self.lock = threading.Lock()

    def __call__(self, system, prompt):
        with self.lock:
            self.calls.append((system, prompt))
            return self.replies.pop(0)


def reply(value):
    return f"9 packs at 4 dollars is 36, so 50 - 36 is 14.\nAnswer: {value}"


class SelfConsistencyTest(unittest.TestCase):
    def test_majority_wins_and_one_wrong_sample_is_outvoted(self):
        fake = FakeComplete([reply("14"), reply("14"), reply("$14."), reply("12"), reply("14")])
        self.assertEqual(example.run(fake, "q"), ("14", 4, 5, 0))

    def test_each_sample_gets_a_distinct_prompt(self):
        fake = FakeComplete([reply("14")] * 3)
        example.run(fake, "q", samples=3)
        prompts = sorted(prompt for _, prompt in fake.calls)
        self.assertEqual(prompts, ["Attempt 1 of 3.\nq", "Attempt 2 of 3.\nq", "Attempt 3 of 3.\nq"])

    def test_unparseable_samples_are_dropped_and_counted(self):
        fake = FakeComplete([reply("14"), "no final line", reply("14"), "Answer: unknown", reply("14")])
        self.assertEqual(example.run(fake, "q"), ("14", 3, 5, 2))

    def test_fewer_than_half_valid_is_an_error(self):
        fake = FakeComplete([reply("14"), reply("14"), "x", "y", "z"])
        with self.assertRaisesRegex(example.GuardError, "only 2 of 5"):
            example.run(fake, "q")

    def test_tie_is_an_error(self):
        fake = FakeComplete([reply("14"), reply("12"), reply("14"), reply("12")])
        with self.assertRaisesRegex(example.GuardError, "tie"):
            example.run(fake, "q", samples=4)

    def test_extract_answer(self):
        cases = {
            "Answer: 14": "14",
            "work\n**Answer:** 1,200": "1200",
            "Answer: 2.50": "2.5",
            "Answer: -3": "-3",
            "Answer: 5\nAnswer: 7": "7",
            "Answer: none": None,
            "the answer is 14": None,
        }
        for text, want in cases.items():
            self.assertEqual(example.extract_answer(text), want, text)


if __name__ == "__main__":
    unittest.main()
