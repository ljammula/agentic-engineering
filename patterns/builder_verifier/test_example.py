import unittest

from patterns.builder_verifier import example

CASES = ('{"cases": [{"w": 1, "expect": 500}, {"w": 1000, "expect": 500}, {"w": 1001, "expect": 600}, '
         '{"w": 1500, "expect": 600}, {"w": 1501, "expect": 700}, {"w": 2600, "expect": 900}]}')
RIGHT = "500 + 100 * max(0, -((1000 - w) // 500))"
FLOOR_BUG = "500 + 100 * max(0, (w - 1000) // 500)"


class Role:
    """One role's model: canned replies in order, and every prompt it was sent."""

    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


class BuilderVerifierTest(unittest.TestCase):
    def test_right_build_passes_first_round(self):
        builder, verifier = Role([RIGHT]), Role([CASES])
        self.assertEqual(example.run(builder, verifier), (True, 1, RIGHT, []))

    def test_failing_cases_go_back_and_the_fix_passes(self):
        builder, verifier = Role([FLOOR_BUG, RIGHT]), Role([CASES])
        self.assertEqual(example.run(builder, verifier)[:2], (True, 2))
        feedback = builder.calls[1][1]
        self.assertIn("w=1001: expected 600, got 500", feedback)
        self.assertNotIn("w=1: expected", feedback)  # passing cases stay with the verifier

    def test_verifier_sees_only_the_spec_and_writes_cases_before_any_build(self):
        builder, verifier = Role([RIGHT]), Role([CASES])
        example.run(builder, verifier)
        self.assertEqual(verifier.calls, [(example.VERIFY_SYSTEM, f"Spec: {example.SPEC}")])

    def test_builder_claim_is_not_a_pass(self):
        claim = FLOOR_BUG + "  # tested, all cases pass"
        builder, verifier = Role([claim] * 3), Role([CASES])
        passed, rounds, _, problems = example.run(builder, verifier)
        self.assertEqual((passed, rounds), (False, 3))
        self.assertTrue(problems)

    def test_no_readable_cases_is_never_a_pass(self):
        for reply in ["looks fine", '{"cases": []}', '{"cases": [{"w": "1", "expect": 500}]}']:
            with self.assertRaises(ValueError):
                example.run(Role([RIGHT]), Role([reply]))

    def test_evaluate_runs_arithmetic_only(self):
        self.assertEqual(example.evaluate(RIGHT, 1501), 700)
        for bad in ["__import__('os').system('true')", "w.real", "open('x')", "w ** 2", "1.5 * w", "max(w, key=abs)"]:
            with self.assertRaises(example.UnsafeExpression, msg=bad):
                example.evaluate(bad, 3)

    def test_an_unrunnable_build_is_a_failure_not_a_crash(self):
        self.assertEqual(example.failures("w //", [{"w": 1, "expect": 0}]), ["could not run: not an expression: invalid syntax"])
        self.assertEqual(example.failures("w // 0", [{"w": 1, "expect": 0}]),
                         ["could not run: integer division or modulo by zero"])


if __name__ == "__main__":
    unittest.main()
