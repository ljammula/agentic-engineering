import io
import unittest
from contextlib import redirect_stdout

from patterns.human_in_the_loop import example


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


def reply(order_id="1042", amount=19.99):
    return f'{{"order_id": "{order_id}", "amount": {amount}, "reason": "cracked"}}'


def run(replies, decision=True, orders=None):
    store = example.OrderStore(orders or {"1042": 59.99})
    approver = example.ScriptedApprover(decision)
    fake = FakeComplete(replies)
    with redirect_stdout(io.StringIO()):
        try:
            result = example.run(fake, "msg", approver, store)
        except example.Refused as err:
            result = err
    return result, store, approver, fake


class HumanInTheLoopTest(unittest.TestCase):
    def test_happy_path_executes_and_returns_a_receipt(self):
        result, store, approver, fake = run([reply()])
        self.assertEqual(result, "executed refund 1042 19.99")
        self.assertTrue(store.get("1042")["refunded"])
        self.assertEqual(approver.seen[0]["amount"], 19.99)
        self.assertEqual(fake.calls[0][1], "msg")

    def test_rejection_executes_nothing(self):
        result, store, _, _ = run([reply()], decision=False)
        self.assertIsInstance(result, example.Refused)
        self.assertFalse(store.get("1042")["refunded"])

    def test_recheck_refuses_an_approved_amount_over_the_total(self):
        result, store, approver, _ = run([reply(amount=100)])
        self.assertEqual(len(approver.seen), 1)  # the person did approve
        self.assertIn("not within the 59.99 paid", str(result))
        self.assertFalse(store.get("1042")["refunded"])

    def test_recheck_refuses_unknown_order_zero_amount_and_double_refund(self):
        self.assertIn("does not exist", str(run([reply("9999")])[0]))
        self.assertIn("not within", str(run([reply(amount=0)])[0]))
        store = example.OrderStore({"1042": 59.99})
        store.refund("1042", 1)
        with self.assertRaises(example.Refused) as ctx:
            example.recheck({"order_id": "1042", "amount": 5.0, "reason": ""}, store)
        self.assertIn("already refunded", str(ctx.exception))

    def test_malformed_proposal_is_refused_before_the_person_sees_it(self):
        for bad in ["sure, refunded!", '{"order_id": "1042"}', '{"order_id": "", "amount": 5}', '{"order_id": "1", "amount": "5"}',
                    '{"order_id": "1042", "amount": NaN}', '{"order_id": "1042", "amount": Infinity}']:
            result, store, approver, _ = run([bad])
            self.assertIsInstance(result, example.Refused, bad)
            self.assertEqual(approver.seen, [], bad)
            self.assertFalse(store.get("1042")["refunded"])

    def test_reply_in_a_fence_is_parsed(self):
        result, _, _, _ = run(["```json\n" + reply() + "\n```"])
        self.assertEqual(result, "executed refund 1042 19.99")


if __name__ == "__main__":
    unittest.main()
