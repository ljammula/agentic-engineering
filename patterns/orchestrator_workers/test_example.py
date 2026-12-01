import json
import threading
import unittest

from patterns.orchestrator_workers import example


class FakeComplete:
    """Replies by system prompt; records every call (thread-safe, workers run concurrently)."""

    def __init__(self, plan, synth="Final answer."):
        self.plan, self.synth = plan, synth
        self.calls = []
        self.lock = threading.Lock()

    def __call__(self, system, prompt):
        with self.lock:
            self.calls.append((system, prompt))
        if system == example.PLAN_SYSTEM:
            return self.plan
        if system == example.WORKER_SYSTEM:
            return f"finding for {prompt}"
        return self.synth


class OrchestratorWorkersTest(unittest.TestCase):
    def test_happy_path_runs_one_worker_per_subtask_and_combines_in_order(self):
        plan = 'Here you go:\n```json\n{"subtasks": ["look at A", "look at B", "look at C"]}\n```'
        fake = FakeComplete(plan, synth="A, B and C compared.")
        out = example.run(fake, "compare A B C", must_name=("a", "C"))
        self.assertEqual(out, "A, B and C compared.")
        workers = [p for s, p in fake.calls if s == example.WORKER_SYSTEM]
        self.assertEqual(sorted(workers), ["look at A", "look at B", "look at C"])
        self.assertEqual(len(fake.calls), 5)
        synth_prompt = fake.calls[-1][1]
        self.assertEqual(
            synth_prompt,
            "Task: compare A B C\n\nFindings:\n1. look at A\n   finding for look at A\n"
            "2. look at B\n   finding for look at B\n3. look at C\n   finding for look at C",
        )

    def test_bad_plans_are_rejected_before_any_worker_runs(self):
        bad = [
            "no json here",
            '{"subtasks": []}',
            '{"subtasks": ["a", "b", "c", "d", "e"]}',
            '{"subtasks": ["a", ""]}',
            '{"subtasks": ["a", 2]}',
            '{"tasks": ["a"]}',
            json.dumps(["a"]),
        ]
        for plan in bad:
            fake = FakeComplete(plan)
            with self.assertRaises(example.PlanError, msg=plan):
                example.run(fake, "task")
            self.assertEqual(len(fake.calls), 1, plan)

    def test_answer_that_omits_a_named_item_is_rejected(self):
        fake = FakeComplete('{"subtasks": ["x"]}', synth="Only Redis is discussed.")
        with self.assertRaises(example.AnswerError) as ctx:
            example.run(fake, "task", must_name=("Redis", "SQLite"))
        self.assertIn("SQLite", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()
