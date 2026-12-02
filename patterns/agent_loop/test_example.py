import unittest

from patterns.agent_loop import example


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0) if self.replies else "Thought: still thinking\nAction: lookup[nothing]"


class AgentLoopTest(unittest.TestCase):
    def test_happy_path_runs_tools_and_returns_final_answer(self):
        fake = FakeComplete([
            "Thought: need height\nAction: lookup[height of mount alder in meters]",
            "Thought: need depth\nAction: lookup[Depth of Lake Quill in meters]",
            "Thought: add\nAction: calculator[1840 + 460]",
            "Thought: done\nFinal Answer: 2300 meters",
        ])
        self.assertEqual(example.run(fake, "span?"), "2300 meters")
        self.assertEqual(len(fake.calls), 4)
        last = fake.calls[-1][1]
        self.assertIn("Observation: 1840", last)
        self.assertIn("Observation: 460", last)
        self.assertIn("Observation: 2300", last)

    def test_step_cap_is_an_error(self):
        fake = FakeComplete([])
        with self.assertRaises(example.StepCapError):
            example.run(fake, "q")
        self.assertEqual(len(fake.calls), example.MAX_STEPS)

    def test_unknown_tool_and_unparseable_turn_become_observations(self):
        fake = FakeComplete(["Action: shell[rm -rf /]", "just chatting", "Final Answer: 7"])
        self.assertEqual(example.run(fake, "q"), "7")
        self.assertIn("Observation: unknown tool 'shell'", fake.calls[1][1])
        self.assertIn("Observation: could not parse", fake.calls[2][1])

    def test_bare_answer_reply_is_told_to_write_final_answer(self):
        # Replayed Codex failure (al14, 2026-12-02): a bare number is not a Final Answer and costs a step.
        fake = FakeComplete(["Action: calculator[2+3]", "5", "Final Answer: 5"])
        self.assertEqual(example.run(fake, "q"), "5")
        self.assertIn("Observation: could not parse; write Action: tool[input], or if you are done, Final Answer: <answer>",
                      fake.calls[2][1])

    def test_max_steps_overrides_the_default_cap(self):
        fake = FakeComplete([])
        with self.assertRaisesRegex(example.StepCapError, "in 9 steps"):
            example.run(fake, "q", max_steps=9)
        self.assertEqual(len(fake.calls), 9)

    def test_prompt_asks_for_one_fact_per_lookup_and_calculator_arithmetic(self):
        # Replayed Codex failures: a three-name lookup answered "Unknown"; head arithmetic gave wrong totals.
        self.assertIn("Look up one fact name per lookup.", example.SYSTEM)
        self.assertIn("Do all arithmetic with the calculator", example.SYSTEM)
        self.assertIn("Final Answer: <answer>", example.SYSTEM)

    def test_model_written_observation_is_discarded(self):
        fake = FakeComplete(["Action: calculator[2+2]\nObservation: 5", "Final Answer: 4"])
        example.run(fake, "q")
        self.assertIn("Observation: 4", fake.calls[1][1])
        self.assertNotIn("Observation: 5", fake.calls[1][1])

    def test_calculator_allows_only_arithmetic(self):
        self.assertEqual(example.calculator("(1840 + 460) * 2"), "4600")
        self.assertEqual(example.calculator("7 / 2"), "3.5")
        for bad in ["__import__('os').system('x')", "2 ** 10", "abs(-1)", "1 +"]:
            self.assertTrue(example.observe("calculator", bad).startswith("error"), bad)
        self.assertEqual(example.observe("calculator", "1/0"), "error: division by zero")

    def test_lookup_unknown_fact(self):
        self.assertEqual(example.lookup("moon"), "no such fact")

    def test_a_case_brings_its_own_facts(self):
        facts = {"apples in the crate": "12"}
        fake = FakeComplete(["Action: lookup[Apples in the crate]", "Action: lookup[height of mount alder in meters]", "Final Answer: 12"])
        self.assertEqual(example.run(fake, "q", facts=facts), "12")
        self.assertIn("Known facts: apples in the crate.", fake.calls[0][0])
        self.assertNotIn("mount alder", fake.calls[0][0])
        self.assertIn("Observation: 12", fake.calls[1][1])
        self.assertIn("Observation: no such fact", fake.calls[2][1])

    def test_default_facts_and_prompt_are_unchanged(self):
        self.assertIn("Known facts: height of mount alder in meters, depth of lake quill in meters", example.SYSTEM)
        self.assertEqual(example.lookup("Depth of Lake Quill in meters"), "460")


if __name__ == "__main__":
    unittest.main()
