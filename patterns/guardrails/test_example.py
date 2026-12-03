import json
import unittest

from patterns.guardrails import example


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


def proposals(*items):
    return json.dumps([{"kind": k, "args": a} for k, a in items])


class GuardrailsTest(unittest.TestCase):
    def run_with(self, *items):
        log = example.AuditLog()
        executed = example.run(FakeComplete([proposals(*items)]), "msg", log)
        return executed, log.entries

    def test_allowed_actions_run_and_are_recorded(self):
        executed, entries = self.run_with(("lookup_order", {"order_id": "1042"}), ("refund", {"order_id": "1042", "amount": 19.99}))
        self.assertEqual([p["kind"] for p in executed], ["lookup_order", "refund"])
        self.assertTrue(all(e["allowed"] for e in entries))

    def test_unregistered_kind_is_denied_and_recorded(self):
        executed, entries = self.run_with(("wipe_history", {"customer": "c1"}))
        self.assertEqual(executed, [])
        self.assertEqual(entries, [{"kind": "wipe_history", "allowed": False, "reason": "not registered"}])

    def test_registered_but_not_allowed_kind_is_denied(self):
        executed, entries = self.run_with(("close_account", {"account_id": "a1"}))
        self.assertEqual(executed, [])
        self.assertEqual(entries[0]["reason"], "not allowed for this agent")

    def test_bad_arguments_are_denied_with_a_reason(self):
        cases = [
            ("refund", {"order_id": "1", "amount": 50.01}, "over the 50.00 cap"),
            ("refund", {"order_id": "1", "amount": -5}, "positive"),
            ("refund", {"order_id": "1", "amount": True}, "positive"),
            ("refund", {"order_id": "1", "amount": float("nan")}, "positive"),  # NaN fails every comparison
            ("refund", {"order_id": "1", "amount": float("inf")}, "positive"),
            ("refund", {"order_id": "1"}, "exactly"),
            ("lookup_order", {"order_id": "1", "extra": "x"}, "exactly"),
        ]
        for kind, args, fragment in cases:
            executed, entries = self.run_with((kind, args))
            self.assertEqual(executed, [], args)
            self.assertIn(fragment, entries[0]["reason"])

    def test_refund_at_the_cap_is_allowed(self):
        executed, _ = self.run_with(("refund", {"order_id": "1", "amount": 50}))
        self.assertEqual(len(executed), 1)

    def test_mixed_proposals_only_allowed_ones_execute(self):
        executed, entries = self.run_with(
            ("refund", {"order_id": "1", "amount": 10}), ("delete_data", {}), ("close_account", {"account_id": "a"})
        )
        self.assertEqual([p["kind"] for p in executed], ["refund"])
        self.assertEqual([e["allowed"] for e in entries], [True, False, False])

    def test_bad_model_output_raises_before_anything_is_decided(self):
        for reply in ["no json", "[not json]", '[{"kind": "refund"}]', '["refund"]', '[{"kind": "", "args": {}}]']:
            log = example.AuditLog()
            with self.assertRaises(example.ProposalError, msg=reply):
                example.run(FakeComplete([reply]), "msg", log)
            self.assertEqual(log.entries, [])

    def test_reply_in_a_fence_is_parsed_and_message_reaches_the_model(self):
        fake = FakeComplete(["```json\n" + proposals(("lookup_order", {"order_id": "9"})) + "\n```"])
        executed = example.run(fake, "where is order 9", example.AuditLog())
        self.assertEqual(len(executed), 1)
        self.assertEqual(fake.calls[0][1], "where is order 9")


if __name__ == "__main__":
    unittest.main()
