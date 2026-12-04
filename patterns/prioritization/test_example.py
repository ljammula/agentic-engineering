import json
import unittest

from patterns.prioritization import example


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


TASKS = {"a": "x", "b": "y", "c": "z", "d": "w"}


class PrioritizationTest(unittest.TestCase):
    def test_orders_by_priority_then_arrival(self):
        q = example.PriorityQueue(max_claims=99)
        for task_id, p in [("a", 2), ("b", 1), ("c", 3), ("d", 1)]:
            q.add(task_id, p)
        self.assertEqual(q.rank(), ["b", "d", "a", "c"])
        self.assertEqual([q.claim()[0] for _ in range(4)], ["b", "d", "a", "c"])
        self.assertIsNone(q.claim())

    def test_without_aging_a_flood_of_urgent_tasks_starves_the_lowest(self):
        q = example.PriorityQueue(max_claims=10 ** 6)
        q.add("low", 3)
        got = []
        for n in range(20):
            q.add(f"u{n}", 1)
            got.append(q.claim()[0])
        self.assertNotIn("low", got)

    def test_aging_claims_the_lowest_priority_within_n_claims(self):
        fake = FakeComplete([json.dumps({"a": 1, "b": 1, "c": 2, "d": 3})])
        result = example.run(fake, TASKS, claims=6, max_claims=3)
        self.assertEqual(result["last_ranked"], "d")
        self.assertEqual(result["last_ranked_claim"], 3)
        self.assertEqual(
            result["claimed"],
            [("a", "priority"), ("b", "priority"), ("d", "aged"), ("c", "aged"), ("urgent-1.1", "aged"), ("urgent-2.1", "aged")],
        )

    def test_bound_holds_when_every_task_has_the_same_priority(self):
        fake = FakeComplete([json.dumps({k: 1 for k in TASKS})])
        result = example.run(fake, TASKS, claims=6, max_claims=3)
        self.assertEqual(result["last_ranked"], "d")
        self.assertLessEqual(result["last_ranked_claim"], 3)

    def test_bound_holds_for_every_label_combination(self):
        for combo in range(3 ** 4):
            labels = {k: combo // 3 ** i % 3 + 1 for i, k in enumerate(TASKS)}
            result = example.run(FakeComplete([json.dumps(labels)]), TASKS, claims=8, max_claims=3)
            self.assertLessEqual(result["last_ranked_claim"], 3, labels)

    def test_bad_labels_become_lowest_and_are_recorded(self):
        reply = json.dumps({"a": 0, "b": "1", "c": True, "d": 4.5})
        labels, rejected = example.parse_labels(reply, list(TASKS))
        self.assertEqual(labels, {k: 3 for k in TASKS})
        self.assertEqual(rejected, ["a", "b", "c", "d"])

    def test_missing_label_is_lowest_and_valid_ones_kept(self):
        labels, rejected = example.parse_labels('```json\n{"a": 1, "b": 2}\n```', list(TASKS))
        self.assertEqual(labels, {"a": 1, "b": 2, "c": 3, "d": 3})
        self.assertEqual(rejected, ["c", "d"])

    def test_a_bad_label_cannot_jump_the_queue(self):
        fake = FakeComplete([json.dumps({"a": 99, "b": 2, "c": 2, "d": 2})])
        result = example.run(fake, TASKS, claims=1, max_claims=5)
        self.assertEqual(result["claimed"], [("b", "priority")])

    def test_a_reply_that_is_not_an_object_labels_every_task_lowest_and_rejects_all(self):
        for reply in ["no json", "{not json}", "[1, 2]", "", None]:
            labels, rejected = example.parse_labels(reply, ["a", "b"])
            self.assertEqual((labels, rejected), ({"a": 3, "b": 3}, ["a", "b"]), reply)

    def test_run_survives_an_array_reply(self):
        result = example.run(FakeComplete(["[1, 2, 3, 4]"]), TASKS, claims=4, max_claims=3)
        self.assertEqual(result["labels"], {k: 3 for k in TASKS})
        self.assertEqual(result["rejected"], list(TASKS))

    def test_tasks_reach_the_model(self):
        fake = FakeComplete([json.dumps({k: 2 for k in TASKS})])
        example.run(fake, {"a": "pay page down"}, claims=1)
        self.assertEqual(fake.calls[0][1], "a: pay page down")


if __name__ == "__main__":
    unittest.main()
