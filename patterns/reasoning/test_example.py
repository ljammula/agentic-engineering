import json
import threading
import unittest

from patterns.reasoning import example


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []
        self._lock = threading.Lock()

    def __call__(self, system, prompt):
        with self._lock:
            self.calls.append((system, prompt))
            return self.replies.pop(0)


def reply(action, amount):
    return json.dumps({"action": action, "amount": amount})


class ReasoningTest(unittest.TestCase):
    def test_three_equal_answers_agree(self):
        out = example.run(FakeComplete([reply("approve", 479.99)] * 3), "t")
        self.assertEqual(out["status"], "agree")
        self.assertEqual(out["decision"], ("approve", 47999))

    def test_equal_after_normalising_still_agree(self):
        replies = [reply("Approve", 100), '```json\n{"action": " approve ", "amount": 100.0}\n```', reply("APPROVE", 100.004)]
        out = example.run(FakeComplete(replies), "t")
        self.assertEqual(out["status"], "agree")
        self.assertEqual(out["decision"], ("approve", 10000))

    def test_two_of_three_is_a_split_with_no_decision(self):
        out = example.run(FakeComplete([reply("approve", 479.99), reply("approve", 479.99), reply("deny", 0)]), "t")
        self.assertEqual(out["status"], "split")
        self.assertIsNone(out["decision"])

    def test_same_action_different_amount_is_a_split(self):
        out = example.run(FakeComplete([reply("approve", 479.99), reply("approve", 479.99), reply("approve", 400)]), "t")
        self.assertEqual(out["status"], "split")

    def test_an_unreadable_answer_is_a_split(self):
        out = example.run(FakeComplete([reply("deny", 0), reply("deny", 0), "I cannot decide"]), "t")
        self.assertEqual(out["status"], "split")
        self.assertIn(None, out["answers"])

    def test_three_unreadable_answers_are_not_an_agreement(self):
        out = example.run(FakeComplete(["no", "no", "no"]), "t")
        self.assertEqual(out["status"], "split")

    def test_bad_answers_are_unreadable(self):
        for text in ["[]", '{"action": "refund", "amount": 5}', '{"action": "approve", "amount": -1}',
                     '{"action": "approve", "amount": true}', '{"action": "approve"}', '{"action": 3, "amount": 1}']:
            self.assertIsNone(example.normalise(text), text)

    def test_asks_exactly_three_times_with_distinct_prompts_and_never_again(self):
        fake = FakeComplete([reply("approve", 1), reply("deny", 0), reply("approve", 1)])
        example.run(fake, "the task")
        self.assertEqual(len(fake.calls), 3)
        self.assertEqual(len({prompt for _, prompt in fake.calls}), 3)
        self.assertTrue(all(prompt.startswith("the task") for _, prompt in fake.calls))


if __name__ == "__main__":
    unittest.main()
