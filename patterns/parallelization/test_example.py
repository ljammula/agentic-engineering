import threading
import unittest

from patterns.parallelization import example


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


class Barrier(example.Reads):
    """Reads that only finish if all three run at once: each waits at a 3-party barrier instead of sleeping."""

    def __init__(self):
        super().__init__(sleep=lambda _s: self.gate.wait(timeout=2))
        self.gate = threading.Barrier(3)


class FailingTimeline(example.Reads):
    def __init__(self):
        super().__init__(sleep=lambda _s: None)

    def timeline(self, order_id):
        raise TimeoutError("carrier api timed out")


class ParallelizationTest(unittest.TestCase):
    def test_reads_run_at_the_same_time(self):
        fake = FakeComplete(["  Misrouted.  "])
        result = example.run(fake, Barrier(), "1042")  # a barrier of 3 times out unless all three overlap
        self.assertEqual(result["diagnosis"], "Misrouted.")
        self.assertEqual(set(result["evidence"]), {"order", "timeline", "carrier_candidates"})

    def test_evidence_reaches_the_prompt(self):
        fake = FakeComplete(["ok"])
        example.run(fake, example.Reads(sleep=lambda _s: None), "1042")
        prompt = fake.calls[0][1]
        for part in ("order 1042", "timeline 1042", "carrier candidates 1042"):
            self.assertIn(part, prompt)

    def test_failing_read_raises_and_model_is_never_called(self):
        fake = FakeComplete(["never"])
        with self.assertRaises(example.ReadError) as ctx:
            example.run(fake, FailingTimeline(), "1042")
        self.assertIn("timeline", str(ctx.exception))
        self.assertEqual(fake.calls, [])

    def test_elapsed_time_comes_from_the_injected_clock(self):
        ticks = iter([10.0, 10.3])
        result = example.run(FakeComplete(["ok"]), example.Reads(sleep=lambda _s: None), "1", clock=lambda: next(ticks))
        self.assertAlmostEqual(result["seconds"], 0.3)


if __name__ == "__main__":
    unittest.main()
