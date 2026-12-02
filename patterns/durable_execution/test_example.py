import json
import os
import tempfile
import unittest

from patterns.durable_execution import example

TASKS = [{"task": "send budget", "due": "2026-12-03"}, {"task": "book venue", "due": "2026-12-15"}]
UNSORTED = [TASKS[1], TASKS[0]]
REPLIES = [json.dumps(UNSORTED), "```json\n" + json.dumps(TASKS) + "\n```", " Two tasks\nare open. "]


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


class DurableExecutionTest(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        self.path = os.path.join(self.dir.name, "journal.json")

    def test_happy_path_makes_three_calls(self):
        pipe = example.Pipeline(FakeComplete(REPLIES), self.path)
        ordered, summary = pipe.run("notes")
        self.assertEqual((ordered, summary, pipe.calls), (TASKS, "Two tasks are open.", 3))

    def test_resume_after_crash_makes_only_the_remaining_call(self):
        crashing = example.Pipeline(FakeComplete(REPLIES), self.path, crash_after="reorder")
        with self.assertRaises(example.SimulatedCrash):
            crashing.run("notes")
        self.assertEqual(crashing.calls, 2)
        fake = FakeComplete(REPLIES[2:])
        resumed = example.Pipeline(fake, self.path)
        ordered, summary = resumed.run("notes")
        self.assertEqual((resumed.calls, len(fake.calls), ordered[0]["task"]), (1, 1, "send budget"))
        self.assertEqual(summary, "Two tasks are open.")

    def test_changed_input_is_not_replayed(self):
        example.Pipeline(FakeComplete(REPLIES), self.path).run("notes")
        again = example.Pipeline(FakeComplete(REPLIES), self.path)
        again.run("different notes")
        # extract reruns (new input hash); its output is unchanged, so the later steps still replay
        self.assertEqual(again.calls, 1)
        changed = example.Pipeline(FakeComplete([json.dumps([TASKS[0]]), json.dumps([TASKS[0]]), "One."]), self.path)
        changed.run("other notes")
        self.assertEqual(changed.calls, 3)

    def test_journal_is_replaced_atomically_and_leaves_no_temp_file(self):
        example.Pipeline(FakeComplete(REPLIES), self.path).run("notes")
        self.assertEqual(os.listdir(self.dir.name), ["journal.json"])
        with open(self.path) as handle:
            self.assertEqual(len(json.load(handle)), 3)

    def test_rejected_output_is_not_journalled(self):
        pipe = example.Pipeline(FakeComplete(["not json"]), self.path)
        with self.assertRaises(example.RejectedOutput):
            pipe.run("notes")
        self.assertFalse(os.path.exists(self.path))

    def test_guards_reject_bad_outputs(self):
        with self.assertRaises(example.RejectedOutput):
            example.parse_tasks('[{"task": "x", "due": "soon"}]')
        with self.assertRaises(example.RejectedOutput):
            example.parse_order(json.dumps(UNSORTED), TASKS)
        with self.assertRaises(example.RejectedOutput):
            example.parse_order(json.dumps(TASKS[:1]), TASKS)
        with self.assertRaises(example.RejectedOutput):
            example.parse_summary("  ")


if __name__ == "__main__":
    unittest.main()
