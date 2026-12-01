import json
import unittest

from patterns.handoffs import example


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


def handoff(name, reason="because"):
    return json.dumps({"handoff": name, "reason": reason})


def answer(text):
    return json.dumps({"answer": text})


class HandoffsTest(unittest.TestCase):
    def test_happy_path_hands_off_once_and_carries_the_note(self):
        fake = FakeComplete(["Sure:\n```json\n" + handoff("cooking", "food question") + "\n```", answer(" About 6 minutes. ")])
        path, reply = example.run(fake, "soft yolk?")
        self.assertEqual((path, reply), (["triage", "cooking"], "About 6 minutes."))
        self.assertTrue(fake.calls[0][0].startswith(example.AGENTS["triage"]))
        self.assertIn("cooking, travel", fake.calls[0][0])
        self.assertTrue(fake.calls[1][0].startswith(example.AGENTS["cooking"]))
        self.assertEqual(fake.calls[1][1], "User message: soft yolk?\nNote from triage: food question")

    def test_unknown_or_self_handoff_is_rejected(self):
        for bad in [handoff("lawyer"), handoff("triage"), handoff(42)]:
            with self.assertRaises(example.HandoffError, msg=bad):
                example.run(FakeComplete([bad]), "x")

    def test_unusable_replies_are_rejected(self):
        for bad in ["no json here", "[1, 2]", "{}", '{"answer": ""}', '{"answer": "a", "handoff": "travel"}']:
            with self.assertRaises(example.HandoffError, msg=bad):
                example.run(FakeComplete([bad]), "x")

    def test_handoff_cap_stops_a_loop(self):
        fake = FakeComplete([handoff("cooking"), handoff("travel"), handoff("cooking"), handoff("travel")])
        with self.assertRaises(example.HandoffError) as caught:
            example.run(fake, "x")
        self.assertIn("triage -> cooking -> travel -> cooking -> travel", str(caught.exception))
        self.assertEqual(len(fake.calls), 4)

    def test_exactly_the_cap_of_handoffs_may_still_answer(self):
        fake = FakeComplete([handoff("cooking"), handoff("travel"), handoff("cooking"), answer("ok")])
        path, reply = example.run(fake, "x")
        self.assertEqual((len(path) - 1, reply), (example.MAX_HANDOFFS, "ok"))


if __name__ == "__main__":
    unittest.main()
