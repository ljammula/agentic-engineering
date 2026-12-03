import unittest

from patterns.evaluation import example


class FakeComplete:
    """Answers by ticket text from a dict of canned replies; records calls."""

    def __init__(self, by_ticket, default='{"label": "other"}'):
        self.by_ticket = by_ticket
        self.default = default
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.by_ticket.get(prompt, self.default)


def perfect():
    return {c["ticket"]: '{"label": "%s"}' % c["expected"] for c in example.CASES}


class EvaluationTest(unittest.TestCase):
    def test_case_set_has_eight_cases_with_unique_ids_and_valid_labels(self):
        self.assertEqual(len(example.CASES), 8)
        self.assertEqual(len({c["id"] for c in example.CASES}), 8)
        self.assertTrue(all(c["expected"] in example.LABELS for c in example.CASES))

    def test_perfect_agent_scores_all(self):
        report = example.evaluate(FakeComplete(perfect()))
        self.assertEqual((report["passed"], report["failed"], report["errors"]), (8, 0, 0))
        self.assertEqual(example.report_lines(report), ["pass rate: 8/8"])

    def test_scoring_is_exact_label(self):
        case = {"expected": "refund"}
        self.assertTrue(example.score("refund", case))
        self.assertFalse(example.score("Refund", case))
        self.assertFalse(example.score("refund please", case))

    def test_wrong_label_is_a_failure_listed_with_expected_and_got(self):
        replies = perfect()
        replies[example.CASES[5]["ticket"]] = '{"label": "refund"}'
        report = example.evaluate(FakeComplete(replies))
        self.assertEqual((report["passed"], report["failed"]), (7, 1))
        self.assertEqual(example.report_lines(report), ["pass rate: 7/8", "fail c6: expected shipping, got refund"])

    def test_malformed_reply_is_an_error_not_a_pass_and_the_run_continues(self):
        replies = perfect()
        replies[example.CASES[0]["ticket"]] = "I think refund."
        replies[example.CASES[1]["ticket"]] = '{"label": "weather"}'
        fake = FakeComplete(replies)
        report = example.evaluate(fake)
        self.assertEqual((report["passed"], report["failed"], report["errors"]), (6, 0, 2))
        self.assertEqual(len(fake.calls), 8)
        self.assertEqual([r["status"] for r in report["results"][:2]], ["error", "error"])
        self.assertTrue(example.report_lines(report)[1].startswith("error c1: expected refund"))

    def test_a_failed_model_call_is_that_cases_error_and_the_run_continues(self):
        replies = perfect()

        def complete(system, prompt):
            if example.CASES[2]["ticket"] in prompt:
                raise RuntimeError("model timed out")
            return FakeComplete(replies)(system, prompt)

        report = example.evaluate(complete)
        self.assertEqual((report["passed"], report["failed"], report["errors"], report["total"]), (7, 0, 1, 8))
        self.assertEqual(report["results"][2]["got"], "RuntimeError: model timed out")

    def test_each_ticket_is_sent_to_the_agent(self):
        fake = FakeComplete(perfect())
        example.evaluate(fake)
        self.assertEqual([c[1] for c in fake.calls], [c["ticket"] for c in example.CASES])


if __name__ == "__main__":
    unittest.main()
