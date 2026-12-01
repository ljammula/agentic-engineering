import unittest

from patterns.llm_as_judge import example


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


def verdict(winner, reason="because"):
    return f'{{"winner": "{winner}", "reason": "{reason}"}}'


class JudgeTest(unittest.TestCase):
    def test_agreeing_orders_give_a_winner(self):
        # order 1 shows (A, B): B wins. order 2 shows (B, A): the judge's "A" is the caller's B.
        fake = FakeComplete([verdict("B", "r1"), verdict("A", "r2")])
        self.assertEqual(example.run(fake, "q", "wrong", "right"), ("B", ["r1", "r2"]))

    def test_second_call_has_the_answers_swapped(self):
        fake = FakeComplete([verdict("B"), verdict("A")])
        example.run(fake, "q", "wrong", "right")
        self.assertIn("Answer A: wrong\n\nAnswer B: right", fake.calls[0][1])
        self.assertIn("Answer A: right\n\nAnswer B: wrong", fake.calls[1][1])

    def test_position_bias_becomes_a_tie(self):
        fake = FakeComplete([verdict("A"), verdict("A")])  # always picks the first slot
        self.assertEqual(example.run(fake, "q", "x", "y")[0], "tie")

    def test_tie_in_one_order_is_a_tie(self):
        fake = FakeComplete([verdict("B"), verdict("tie")])
        self.assertEqual(example.run(fake, "q", "x", "y")[0], "tie")

    def test_fenced_and_prose_wrapped_replies_parse(self):
        fake = FakeComplete(['```json\n' + verdict("A") + '\n```', "Verdict: " + verdict("B") + " done"])
        self.assertEqual(example.run(fake, "q", "x", "y")[0], "A")

    def test_invalid_verdicts_are_rejected(self):
        for bad in ["A is better", '{"winner": "C", "reason": "x"}', '{"winner": "A"}', '{"winner": "A", "reason": 3}', "[1]"]:
            with self.assertRaises(example.GuardError, msg=bad):
                example.run(FakeComplete([bad]), "q", "x", "y")


if __name__ == "__main__":
    unittest.main()
