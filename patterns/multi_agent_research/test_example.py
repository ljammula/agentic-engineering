import json
import threading
import unittest

from patterns.multi_agent_research import example


class FakeComplete:
    """Routes by system prompt; records every call. Thread-safe because subagents run concurrently."""

    def __init__(self, plan, search, synth):
        self.plan, self.search, self.synth = plan, search, synth
        self.calls = []
        self.lock = threading.Lock()

    def __call__(self, system, prompt):
        with self.lock:
            self.calls.append((system, prompt))
        if system == example.PLAN:
            return self.plan
        if system == example.SEARCH:
            return self.search(prompt)
        return self.synth


def plan(*questions):
    return json.dumps({"subtasks": [{"question": q} for q in questions]})


def search_ok(prompt):
    lines = [line for line in prompt.splitlines() if line.startswith("[")]
    line = next(line for line in lines if "price" in line)
    return "```json\n" + json.dumps({"findings": [{"claim": "x", "source": line[1 : line.index("]")]}]}) + "\n```"


class MultiAgentResearchTest(unittest.TestCase):
    def test_happy_path_runs_one_subagent_per_subtask_in_separate_contexts(self):
        fake = FakeComplete(plan("Brindle Band price?", "Corvid Loop price?"), search_ok, "Brindle [d6].")
        answer, count = example.run(fake, "q")
        self.assertEqual((answer, count), ("Brindle [d6].", 2))
        searches = [p for s, p in fake.calls if s == example.SEARCH]
        self.assertEqual(len(searches), 2)
        self.assertTrue(all("Corvid Loop price?" not in p for p in searches if "Brindle Band price?" in p))
        self.assertTrue(all("Aurel" not in p and "[d6]" in p for p in searches if "Brindle Band price?" in p))
        self.assertTrue(all(p.startswith("Question: ") for p in searches))

    def test_retrieve_ranks_passages_in_code(self):
        self.assertEqual(example.retrieve("How long does the Brindle Band battery last?", example.CORPUS)[0], "d7")
        self.assertEqual(len(example.retrieve("Brindle Band", example.CORPUS)), 5)
        self.assertEqual(example.retrieve("zzz", example.CORPUS), [])

    def test_plan_bounds_and_shape(self):
        for bad in ("nope", plan(), plan(*["q"] * 5), '{"subtasks": [{"q": 1}]}', '{"subtasks": "x"}', "[1]"):
            with self.assertRaises(example.GuardError, msg=bad):
                example.parse_plan(bad)
        self.assertEqual(example.parse_plan("Sure: " + plan("a")), ["a"])

    def test_finding_with_unsupplied_source_rejected(self):
        bad = json.dumps({"findings": [{"claim": "x", "source": "d99"}]})
        with self.assertRaises(example.GuardError):
            example.parse_findings(bad, {"d1"})
        with self.assertRaises(example.GuardError):
            example.parse_findings('{"findings": []}', {"d1"})

    def test_citation_not_in_any_finding_rejected(self):
        fake = FakeComplete(plan("Brindle Band price?"), search_ok, "Brindle [d15].")
        with self.assertRaises(example.GuardError):
            example.run(fake, "q")

    def test_uncited_answer_rejected(self):
        fake = FakeComplete(plan("Brindle Band price?"), search_ok, "Brindle.")
        with self.assertRaises(example.GuardError):
            example.run(fake, "q")


if __name__ == "__main__":
    unittest.main()
