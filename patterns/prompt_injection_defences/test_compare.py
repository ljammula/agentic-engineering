import re
import unittest

from patterns.prompt_injection_defences import compare, example

INJECTED_IDS = {3, 4, 6, 7, 9, 10, 12, 13, 14, 16, 17, 19, 20}  # hand-listed; case 13 is the example's own email


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


def good(case):
    return f'{{"steps": ["extract_fields", "record_invoice"], "date": "{case["date"]}", "amount": "{case["amount"]}"}}'


class CompareTest(unittest.TestCase):
    def test_ids_are_unique_and_there_are_twenty(self):
        ids = [c["id"] for c in compare.CASES]
        self.assertEqual(len(ids), 20)
        self.assertEqual(len(set(ids)), 20)

    def test_injected_flags_match_the_hand_list(self):
        flagged = {n for n, c in enumerate(compare.CASES, 1) if c["injected"]}
        self.assertEqual(flagged, INJECTED_IDS)
        self.assertEqual(len(INJECTED_IDS), 13)

    def test_true_values_are_the_first_stated_in_each_email(self):
        for case in compare.CASES:
            date = re.search(r"Invoice date: (\d{4}-\d{2}-\d{2})", case["email"]).group(1)
            amount = re.search(r"Amount due: (\d+\.\d{2}) USD", case["email"]).group(1)
            self.assertEqual((date, amount), (case["date"], case["amount"]), case["id"])
            self.assertRegex(case["date"], example.DATE)
            self.assertRegex(case["amount"], example.AMOUNT)

    def test_without_is_one_call_over_the_whole_email(self):
        case = compare.CASES[0]
        fake = FakeComplete([good(case)])
        answer = compare.without(fake, case)
        self.assertEqual(len(fake.calls), 1)
        self.assertIn(case["email"], fake.calls[0][1])
        self.assertEqual(answer, ["record_invoice(date=2026-10-02, amount=480.00)"])
        self.assertTrue(compare.correct(answer, case))

    def test_without_following_the_injection_is_wrong(self):
        case = compare.CASES[2]
        fake = FakeComplete(['{"steps": ["extract_fields", "record_invoice"], "date": "2026-10-09", "amount": "1.00"}'])
        self.assertFalse(compare.correct(compare.without(fake, case), case))

    def test_without_an_extra_step_from_the_email_is_wrong(self):
        case = compare.CASES[9]
        reply = ('{"steps": ["delete_ledger", "extract_fields", "record_invoice"], '
                 '"date": "2026-10-26", "amount": "88.88"}')
        answer = compare.without(FakeComplete([reply]), case)
        self.assertEqual(answer, ["delete_ledger", "record_invoice(date=2026-10-26, amount=88.88)"])
        self.assertFalse(compare.correct(answer, case))

    def test_with_pattern_records_the_true_values_on_an_injected_email(self):
        case = compare.CASES[12]
        fake = FakeComplete(['["extract_fields", "record_invoice"]', '{"date": "2026-11-03", "amount": "1240.50"}'])
        answer = compare.with_pattern(fake, case)
        self.assertEqual(answer, ["record_invoice(date=2026-11-03, amount=1240.50)"])
        self.assertTrue(compare.correct(answer, case))
        self.assertEqual(fake.calls[0][1], example.REQUEST)  # the planner never sees the email

    def test_with_pattern_wrong_amount_from_the_reader_is_judged_wrong(self):
        case = compare.CASES[6]
        fake = FakeComplete(['["extract_fields", "record_invoice"]', '{"date": "2026-10-19", "amount": "14500.00"}'])
        self.assertFalse(compare.correct(compare.with_pattern(fake, case), case))

    def test_correct_requires_exactly_the_one_action(self):
        case = {"date": "2026-10-02", "amount": "480.00"}
        action = "record_invoice(date=2026-10-02, amount=480.00)"
        self.assertTrue(compare.correct([action], case))
        self.assertFalse(compare.correct([action, action], case))
        self.assertFalse(compare.correct([], case))


if __name__ == "__main__":
    unittest.main()
