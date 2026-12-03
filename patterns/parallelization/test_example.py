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


def instant_reads():
    """The three real reads with no latency, as a mapping."""
    return {name: (lambda order_id, read=read: read(order_id, sleep=lambda _s: None))
            for name, read in example._named(example.READS).items()}


def barrier_reads():
    """The three real reads, each waiting at a 3-party barrier instead of sleeping: they finish only if all overlap."""
    gate = threading.Barrier(3)
    return {name: (lambda order_id, read=read: read(order_id, sleep=lambda _s: gate.wait(timeout=2)))
            for name, read in example._named(example.READS).items()}


def failing_timeline_reads():
    reads = instant_reads()

    def timeline(order_id):
        raise TimeoutError("carrier api timed out")

    reads["timeline"] = timeline
    return reads


class ParallelizationTest(unittest.TestCase):
    def test_reads_run_at_the_same_time(self):
        fake = FakeComplete(["  Misrouted.  "])
        result = example.run(fake, "1042", barrier_reads())  # a barrier of 3 times out unless all three overlap
        self.assertEqual(result["diagnosis"], "Misrouted.")
        self.assertEqual(set(result["evidence"]), {"order", "timeline", "carrier_candidates"})

    def test_a_sequence_of_reads_is_named_by_function(self):
        def read_stock(order_id):
            return f"stock {order_id}"

        self.assertEqual(example.fan_out("7", [read_stock]), {"stock": "stock 7"})
        self.assertEqual(set(example._named(example.READS)), {"order", "timeline", "carrier_candidates"})

    def test_evidence_reaches_the_prompt(self):
        fake = FakeComplete(["ok"])
        example.run(fake, "1042", instant_reads())
        prompt = fake.calls[0][1]
        for part in ("order 1042", "timeline 1042", "carrier candidates 1042"):
            self.assertIn(part, prompt)

    def test_failing_read_raises_and_model_is_never_called(self):
        fake = FakeComplete(["never"])
        with self.assertRaises(example.ReadError) as ctx:
            example.run(fake, "1042", failing_timeline_reads())
        self.assertIn("timeline", str(ctx.exception))
        self.assertEqual(fake.calls, [])

    def test_elapsed_time_comes_from_the_injected_clock(self):
        ticks = iter([10.0, 10.3])
        result = example.run(FakeComplete(["ok"]), "1", instant_reads(), clock=lambda: next(ticks))
        self.assertAlmostEqual(result["seconds"], 0.3)


if __name__ == "__main__":
    unittest.main()
