import json
import unittest

from patterns.exception_handling import example

GOOD = json.dumps({"cause": "no courier", "next_step": "assign one"})


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply


def read_ok(task_id):
    return {"order_id": "9"}


def read_timeout(task_id):
    raise TimeoutError("slow")


class ExceptionHandlingTest(unittest.TestCase):
    def setUp(self):
        self.board = example.Board()

    def run_task(self, complete, read=read_ok):
        outcome = example.run_task(complete, read, self.board, "T")
        return outcome

    def test_healthy_task_is_done_and_released(self):
        self.assertEqual(self.run_task(FakeComplete([GOOD])), "done")
        self.assertEqual(self.board.findings["T"], {"cause": "no courier", "next_step": "assign one"})
        self.assertEqual(self.board.escalations, [])
        self.assertEqual(self.board.claimed, set())

    def test_read_timeout_escalates_without_calling_the_model(self):
        fake = FakeComplete([])
        self.assertEqual(self.run_task(fake, read_timeout), "escalated timeout")
        self.assertEqual(fake.calls, [])
        self.assertEqual(self.board.escalations, [{"task": "T", "fault": "timeout", "detail": "slow"}])
        self.assertEqual(self.board.claimed, set())

    def test_an_array_reply_is_bad_json_even_when_it_holds_a_finding(self):
        with self.assertRaises(example.ReplyError):
            example.parse_finding("[" + GOOD + "]")
        self.assertEqual(self.run_task(FakeComplete(["[" + GOOD + "]"])), "escalated bad JSON")
        self.assertEqual(self.board.findings, {})
        self.assertEqual(example.parse_finding("Here: " + GOOD), {"cause": "no courier", "next_step": "assign one"})

    def test_bad_json_replies_escalate_as_bad_json(self):
        for reply in ["no json", "{not json}", '{"cause": "x"}', '{"cause": "", "next_step": "y"}', "{}", '{"cause": 1, "next_step": "y"}']:
            board = example.Board()
            outcome = example.run_task(FakeComplete([reply]), read_ok, board, "T")
            self.assertEqual(outcome, "escalated bad JSON", reply)
            self.assertEqual(board.claimed, set(), reply)
            self.assertEqual(board.findings, {}, reply)

    def test_model_error_escalates_as_model_error(self):
        self.assertEqual(self.run_task(FakeComplete([RuntimeError("503")])), "escalated model error")
        self.assertEqual(self.board.escalations[0]["detail"], "503")
        self.assertEqual(self.board.claimed, set())

    def test_unexpected_error_still_escalates_and_releases(self):
        def read_broken(task_id):
            raise KeyError(task_id)

        self.assertEqual(self.run_task(FakeComplete([]), read_broken), "escalated unclassified")
        self.assertEqual(self.board.claimed, set())

    def test_no_retry_one_model_call_per_task(self):
        fake = FakeComplete(["garbage", GOOD])
        self.run_task(fake)
        self.assertEqual(len(fake.calls), 1)

    def test_claim_is_held_while_the_task_runs(self):
        seen = []

        def read(task_id):
            seen.append(set(self.board.claimed))
            return {}

        self.run_task(FakeComplete([GOOD]), read)
        self.assertEqual(seen, [{"T"}])

    def test_one_fault_does_not_stop_the_next_task(self):
        outcomes = example.run(FakeComplete([GOOD]), example.read_order, self.board, ["T2", "T1"])
        self.assertEqual(outcomes, {"T2": "escalated timeout", "T1": "done"})
        self.assertEqual(self.board.claimed, set())

    def test_classify(self):
        self.assertEqual(example.classify(TimeoutError()), "timeout")
        self.assertEqual(example.classify(example.ReplyError("x")), "bad JSON")
        self.assertEqual(example.classify(example.ModelError("x")), "model error")
        self.assertEqual(example.classify(ValueError("x")), "unclassified")


if __name__ == "__main__":
    unittest.main()
