import unittest

from patterns.memory import example


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


def reply(action):
    return '{"action": "%s", "reason": "because"}' % action


class MemoryTest(unittest.TestCase):
    def test_ledger_entries_reach_the_prompt(self):
        fake = FakeComplete([reply("explain_policy")])
        result = example.run(fake, example.seeded_ledger(), "order 1042", "refund please")
        self.assertEqual((result["status"], result["action"]), ("ok", "explain_policy"))
        prompt = fake.calls[0][1]
        self.assertIn("propose_refund: rejected (outside the 30-day window)", prompt)
        self.assertIn("refund please", prompt)

    def test_repeat_of_a_rejected_action_is_blocked(self):
        result = example.run(FakeComplete([reply("propose_refund")]), example.seeded_ledger(), "order 1042", "x")
        self.assertEqual(result["status"], "blocked")
        self.assertIsNone(result["action"])

    def test_empty_ledger_lets_a_first_proposal_through(self):
        fake = FakeComplete([reply("propose_refund")])
        result = example.run(fake, example.Ledger(), "order 7", "x")
        self.assertEqual((result["status"], result["action"]), ("ok", "propose_refund"))
        self.assertIn("Earlier proposals:\nnone", fake.calls[0][1])

    def test_rejection_is_per_subject(self):
        result = example.run(FakeComplete([reply("propose_refund")]), example.seeded_ledger(), "order 9", "x")
        self.assertEqual(result["status"], "ok")

    def test_only_rejected_outcomes_block(self):
        ledger = example.Ledger()
        ledger.append("o", "propose_refund", "approved", "paid")
        self.assertEqual(example.run(FakeComplete([reply("propose_refund")]), ledger, "o", "x")["status"], "ok")

    def test_invalid_reply_raises(self):
        for bad in ("no json", '{"action": "wipe_data"}', "[1]", '{"action": '):
            with self.assertRaises(example.GuardError):
                example.run(FakeComplete([bad]), example.Ledger(), "o", "x")

    def test_json_inside_prose_is_read(self):
        fake = FakeComplete(['Sure:\n```json\n' + reply("escalate") + '\n```'])
        self.assertEqual(example.run(fake, example.Ledger(), "o", "x")["action"], "escalate")


if __name__ == "__main__":
    unittest.main()
