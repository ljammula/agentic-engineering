import math
import unittest

from patterns.capstone_refund_desk import example

DAMAGED = "Order O-1042 arrived cracked. I paid 89.90, please refund it."
SMALL = "Order O-2001 arrived broken. Please refund the 19.99."


def proposal(order_id="O-1042", amount=89.90, clause_id="R1"):
    return (f'{{"order_id": "{order_id}", "amount": {amount}, "clause_id": "{clause_id}", "reason": "damaged"}}')


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


class Desk:
    """One run on canned replies; exposes the final line, ledger, store and fake."""

    def __init__(self, replies, message=DAMAGED, approve=False):
        self.store = example.OrderStore({"O-1042": 89.90, "O-2001": 19.99})
        self.ledger, self.fake = [], FakeComplete(replies)
        self.final = example.run(self.fake, message, self.store, lambda *_: approve, self.ledger)


class SeamTest(unittest.TestCase):
    def test_unknown_route_goes_to_human_queue(self):
        desk = Desk(["weather"])
        self.assertEqual(desk.final, "HUMAN_QUEUE unrecognised")
        self.assertEqual(len(desk.fake.calls), 1)

    def test_other_known_route_goes_to_human_queue(self):
        self.assertEqual(Desk(["invoice"]).final, "HUMAN_QUEUE invoice")

    def test_no_clause_goes_to_human_queue(self):
        desk = Desk(["refund"], message="Please refund order O-1042.")
        self.assertEqual(desk.final, "HUMAN_QUEUE no policy clause")

    def test_keywords_match_whole_words_only(self):
        # "late" is inside "chocolate"; a substring match would pick the late-delivery clause R2
        ledger = []
        self.assertEqual(example.retrieve("My chocolate bar is the wrong item.", ledger), "R3")
        self.assertEqual(ledger, ["2 retrieval: clause R3"])

    def test_retrieved_clause_is_given_to_the_proposer(self):
        desk = Desk(["refund", proposal(), "PASS"])
        self.assertIn(example.POLICY["R1"], desk.fake.calls[1][1])

    def test_malformed_json_twice_stops(self):
        desk = Desk(["refund", "not json", "{broken"])
        self.assertTrue(desk.final.startswith("STOPPED invalid proposal"))
        self.assertIn("refused:", desk.fake.calls[2][1])
        self.assertEqual(desk.store.refunds, [])

    def test_retry_carries_the_validation_error_and_can_recover(self):
        desk = Desk(["refund", "not json", proposal(), "PASS"])
        self.assertTrue(desk.final.startswith("NEEDS_APPROVAL"))
        self.assertIn("no JSON object", desk.fake.calls[2][1])

    def test_nan_and_infinity_amounts_are_refused(self):
        for bad in ("NaN", "Infinity", "-5", "0", '"12"'):
            reply = proposal().replace("89.9", bad)
            with self.assertRaises(ValueError, msg=bad):
                example.parse_proposal(reply)
        self.assertTrue(math.isnan(float("nan")))  # json accepts NaN, so the guard must be explicit

    def test_nan_amount_stops_the_run(self):
        reply = proposal().replace("89.9", "NaN")
        self.assertTrue(Desk(["refund", reply, reply]).final.startswith("STOPPED"))

    def test_amount_over_total_is_refused(self):
        desk = Desk(["refund", proposal(amount=120.00)])
        self.assertEqual(desk.final, "REFUSED amount 120.00 is over the 89.90 paid")
        self.assertEqual(len(desk.fake.calls), 2)

    def test_unknown_order_is_refused(self):
        self.assertEqual(Desk(["refund", proposal(order_id="O-9")]).final, "REFUSED unknown order O-9")

    def test_clause_mismatch_is_refused(self):
        desk = Desk(["refund", proposal(clause_id="R2")])
        self.assertEqual(desk.final, "REFUSED clause R2 is not the retrieved R1")

    def test_critic_fail_twice_escalates(self):
        desk = Desk(["refund", proposal(), "FAIL: too much", proposal(), "FAIL: still too much"])
        self.assertEqual(desk.final, "ESCALATED critic failed twice: still too much")
        self.assertIn("too much", desk.fake.calls[3][1])
        self.assertEqual(desk.store.refunds, [])

    def test_critic_fail_then_pass_revises(self):
        desk = Desk(["refund", proposal(), "FAIL: too much", proposal(amount=40.0), "PASS"])
        self.assertEqual(desk.final, "REFUNDED refund O-1042 40.00")

    def test_above_threshold_without_approval_records_nothing(self):
        desk = Desk(["refund", proposal(), "PASS"])
        self.assertEqual(desk.final, "NEEDS_APPROVAL refund O-1042 89.90")
        self.assertEqual(desk.store.refunds, [])
        self.assertEqual(len(desk.fake.calls), 3)

    def test_above_threshold_with_approval_refunds(self):
        desk = Desk(["refund", proposal(), "PASS"], approve=True)
        self.assertEqual(desk.final, "REFUNDED refund O-1042 89.90")
        self.assertEqual(desk.store.refunds, [("O-1042", 89.90)])

    def test_below_threshold_refunds_without_asking(self):
        desk = Desk(["refund", proposal("O-2001", 19.99), "PASS"], message=SMALL)
        self.assertEqual(desk.final, "REFUNDED refund O-2001 19.99")
        self.assertEqual(desk.store.refunds, [("O-2001", 19.99)])

    def test_every_seam_writes_a_ledger_line(self):
        desk = Desk(["refund", proposal(), "PASS"])
        self.assertEqual([line[0] for line in desk.ledger], list("123456"))


if __name__ == "__main__":
    unittest.main()
