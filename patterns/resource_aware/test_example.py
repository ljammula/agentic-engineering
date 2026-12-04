import unittest

from patterns.resource_aware import example


class FakeComplete:
    def __init__(self, reply):
        self.reply = reply
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.reply


def tiers(small="s" * 40, large="l" * 40):
    return {"small": FakeComplete(small), "large": FakeComplete(large)}


class ResourceAwareTest(unittest.TestCase):
    def test_estimate_is_chars_over_four_rounded_up(self):
        self.assertEqual(example.estimate_tokens("a" * 8), 2)
        self.assertEqual(example.estimate_tokens("a" * 9), 3)
        self.assertEqual(example.estimate_tokens(""), 1)

    def test_each_step_uses_the_tier_the_spec_names(self):
        t = tiers()
        out = example.run(t, "ticket", cap=10 ** 6)
        self.assertEqual([(e["kind"], e["tier"]) for e in out["log"]], [("extract", "small"), ("decide", "large"), ("draft", "small")])
        self.assertEqual(len(t["small"].calls), 2)
        self.assertEqual(len(t["large"].calls), 1)
        self.assertEqual(out["status"], "done")

    def test_tokens_are_added_up_per_step(self):
        out = example.run(tiers(), "t" * 4, cap=10 ** 6)
        extract_system, decide_system, draft_system = (s for _, s, _ in example.STEPS)
        first = example.estimate_tokens(extract_system, "t" * 4, "s" * 40)
        second = example.estimate_tokens(decide_system, "s" * 40, "l" * 40)
        self.assertEqual(out["log"][0]["tokens"], first)
        self.assertEqual(out["log"][1]["spent"], first + second)
        self.assertEqual(out["spent"], sum(e["tokens"] for e in out["log"]))

    def test_stops_for_a_person_when_the_cap_is_spent_and_does_not_ask_the_next_step(self):
        t = tiers()
        extract_system = example.STEPS[0][1]
        first = example.estimate_tokens(extract_system, "ticket", "s" * 40)
        out = example.run(t, "ticket", cap=first)  # spent == cap after step one
        self.assertEqual(out["status"], "stop")
        self.assertEqual(out["stopped_before"], "decide")
        self.assertEqual(out["fault"], "token_cap")
        self.assertIsNone(out["output"])
        self.assertEqual(len(t["large"].calls), 0)
        self.assertEqual([e["kind"] for e in out["log"]], ["extract"])

    def test_one_below_the_cap_goes_on(self):
        extract_system = example.STEPS[0][1]
        first = example.estimate_tokens(extract_system, "ticket", "s" * 40)
        out = example.run(tiers(), "ticket", cap=first + 1)
        self.assertEqual(out["log"][1]["kind"], "decide")

    def test_the_first_step_always_runs_even_over_the_cap(self):
        out = example.run(tiers(), "ticket", cap=1)
        self.assertEqual([e["kind"] for e in out["log"]], ["extract"])
        self.assertEqual(out["stopped_before"], "decide")

    def test_stop_can_come_after_a_later_step(self):
        t = tiers()
        extract_system, decide_system, _ = (s for _, s, _ in example.STEPS)
        first = example.estimate_tokens(extract_system, "ticket", "s" * 40)
        second = example.estimate_tokens(decide_system, "s" * 40, "l" * 40)
        out = example.run(t, "ticket", cap=first + second)
        self.assertEqual(out["stopped_before"], "draft")
        self.assertEqual(len(t["large"].calls), 1)

    def test_unknown_step_kind_is_an_error_not_a_guess(self):
        with self.assertRaises(KeyError):
            example.run(tiers(), "t", steps=[("summarise", "s", "{ticket}")])

    def test_previous_reply_feeds_the_next_step(self):
        t = tiers(small="facts")
        example.run(t, "ticket", cap=10 ** 6)
        self.assertEqual(t["large"].calls[0][1], "facts")


if __name__ == "__main__":
    unittest.main()
