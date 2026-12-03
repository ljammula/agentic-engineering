import json
import unittest

from patterns.planning import example


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


class PlanningTest(unittest.TestCase):
    def test_happy_path_runs_reads_in_plan_order_with_the_bound_id(self):
        reads = example.OrderReads()
        fake = FakeComplete(['["read_timeline", "read_order"]', " Stuck at pickup. "])
        plan, finding = example.run(fake, "task", "1042", reads)
        self.assertEqual(plan, ["read_timeline", "read_order"])
        self.assertEqual(reads.calls, [("read_timeline", "1042"), ("read_order", "1042")])
        self.assertEqual(finding, "Stuck at pickup.")

    def test_finding_prompt_carries_the_evidence(self):
        fake = FakeComplete(['["read_carrier_status"]', "ok"])
        example.run(fake, "task", "7", example.OrderReads())
        self.assertIn("order 7: carrier has no scan", fake.calls[1][1])
        self.assertIn("task", fake.calls[1][1])

    def test_one_bad_name_refuses_the_whole_plan_and_runs_zero_reads(self):
        bad_plans = [
            '["read_order", "cancel_order"]',
            '["read_order", "read_timeline", "propose_refund"]',
            '["cancel_order", "read_order"]',
            '["read_order", "read_invoice"]',
        ]
        for bad in bad_plans:
            reads = example.OrderReads()
            fake = FakeComplete([bad])
            with self.assertRaises(example.PlanRefused, msg=bad):
                example.run(fake, "task", "1042", reads)
            self.assertEqual(reads.calls, [], bad)
            self.assertEqual(len(fake.calls), 1, bad)  # no finding call either

    def test_empty_duplicate_and_overlong_plans_are_refused_before_any_read(self):
        for bad in ["[]", '["read_order", "read_order"]', json.dumps(list(example.READ_NAMES) * 2)]:
            reads = example.OrderReads()
            with self.assertRaises(example.PlanRefused, msg=bad):
                example.run(FakeComplete([bad]), "task", "1042", reads)
            self.assertEqual(reads.calls, [])

    def test_step_limit(self):
        names = list(example.READ_NAMES)
        example.validate_plan(names, allowed=names + ["a"], max_steps=3)
        with self.assertRaises(example.PlanRefused):
            example.validate_plan(names + ["a"], allowed=names + ["a"], max_steps=3)

    def test_plan_items_with_arguments_or_bad_json_are_refused(self):
        for bad in ['[{"name": "read_order", "args": {"order_id": "9"}}]', "read_order", '["read_order", 3]', "[read_order]"]:
            reads = example.OrderReads()
            with self.assertRaises(example.PlanRefused, msg=bad):
                example.run(FakeComplete([bad]), "task", "1042", reads)
            self.assertEqual(reads.calls, [])

    def test_plan_in_a_fence_is_parsed(self):
        self.assertEqual(example.parse_plan('```json\n["read_order"]\n```'), ["read_order"])


if __name__ == "__main__":
    unittest.main()
