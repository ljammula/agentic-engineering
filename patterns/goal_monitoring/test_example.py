import json
import unittest

from patterns.goal_monitoring import example


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


def actions(*items):
    return json.dumps([{"kind": k, "order_id": o} for k, o in items])


class GoalMonitoringTest(unittest.TestCase):
    def setUp(self):
        self.clock = example.Clock(1000)
        self.outcomes = []
        self.store = example.OrderStore({"1": {}, "2": {}, "3": {}}, dispatch_down={"2"})

    def start(self, *items):
        return example.run(FakeComplete([actions(*items)]), "msg", self.store, self.clock, self.outcomes)

    def test_goal_gets_deadline_from_the_clock_at_execution(self):
        goals = self.start(("assign_courier", "1"))
        self.assertEqual(goals, [{"kind": "assign_courier", "order_id": "1", "due": 1600}])
        self.assertEqual(self.outcomes, [])

    def test_met_and_missed_are_recorded_at_the_deadline(self):
        goals = self.start(("assign_courier", "1"), ("assign_courier", "2"))
        self.clock.advance(600)
        self.assertEqual(example.sweep(goals, self.store, self.clock, self.outcomes), [])
        self.assertEqual(
            self.outcomes,
            [{"kind": "assign_courier", "order_id": "1", "outcome": "met"},
             {"kind": "assign_courier", "order_id": "2", "outcome": "missed"}],
        )

    def test_nothing_is_recorded_or_read_before_the_deadline(self):
        goals = self.start(("assign_courier", "1"))
        self.clock.advance(599)
        self.assertEqual(example.sweep(goals, self.store, self.clock, self.outcomes), goals)
        self.assertEqual(self.outcomes, [])

    def test_late_sweep_still_records(self):
        goals = self.start(("assign_courier", "1"))
        self.clock.advance(5000)
        example.sweep(goals, self.store, self.clock, self.outcomes)
        self.assertEqual(self.outcomes[0]["outcome"], "met")

    def test_action_without_a_goal_is_recorded_as_no_goal_at_once(self):
        goals = self.start(("cancel_order", "3"))
        self.assertEqual(goals, [])
        self.assertEqual(self.outcomes, [{"kind": "cancel_order", "order_id": "3", "outcome": "no_goal"}])
        self.assertEqual(self.store.read_order("3")["status"], "cancelled")

    def test_goal_is_checked_on_a_fresh_read_not_on_the_proposal(self):
        goals = self.start(("assign_courier", "2"))
        self.store.orders["2"]["courier"] = "late-courier"  # fixed by hand before the deadline
        self.clock.advance(600)
        example.sweep(goals, self.store, self.clock, self.outcomes)
        self.assertEqual(self.outcomes[0]["outcome"], "met")

    def test_every_executed_action_ends_with_one_outcome(self):
        goals = self.start(("assign_courier", "1"), ("assign_courier", "2"), ("cancel_order", "3"))
        self.clock.advance(600)
        example.sweep(goals, self.store, self.clock, self.outcomes)
        self.assertEqual(sorted((o["order_id"], o["outcome"]) for o in self.outcomes), [("1", "met"), ("2", "missed"), ("3", "no_goal")])

    def test_bad_replies_raise_before_anything_executes(self):
        for reply in ["no json", "[not json]", '[{"kind": "refund", "order_id": "1"}]', '[{"kind": "assign_courier"}]',
                      '["assign_courier"]', '[{"kind": "assign_courier", "order_id": ""}]']:
            store = example.OrderStore({"1": {}})
            with self.assertRaises(example.ProposalError, msg=reply):
                example.run(FakeComplete([reply]), "msg", store, self.clock, [])
            self.assertIsNone(store.orders["1"]["courier"])


if __name__ == "__main__":
    unittest.main()
