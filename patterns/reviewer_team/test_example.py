import json
import threading
import unittest

from patterns.reviewer_team import example


def findings(*items):
    return json.dumps({"findings": [dict(zip(("severity", "confidence", "issue"), i)) for i in items]})


class ByRole:
    """Answers by the focus in the system prompt, so concurrent calls get the right reply in any order."""

    def __init__(self, replies):
        self.replies = replies
        self.calls = []
        self.lock = threading.Lock()

    def __call__(self, system, prompt):
        role = next(r for r, focus in example.ROLES.items() if focus in system)
        with self.lock:
            self.calls.append((role, system, prompt))
        return self.replies[role]


CLEAN = {role: '{"findings": []}' for role in example.ROLES}


class ReviewerTeamTest(unittest.TestCase):
    def test_a_high_finding_blocks_and_is_tagged_with_its_role(self):
        replies = dict(CLEAN, security=findings(("high", 95, "SQL built from user input"), ("low", 90, "nit")))
        verdict, found, unread = example.run(ByRole(replies))
        self.assertEqual((verdict, unread), ("block", []))
        self.assertEqual(found[0], {"role": "security", "severity": "high", "issue": "SQL built from user input"})

    def test_low_confidence_and_malformed_findings_are_dropped(self):
        replies = dict(CLEAN, correctness=findings(("high", 79, "maybe"), ("urgent", 99, "x"), ("medium", "90", "y")))
        self.assertEqual(example.run(ByRole(replies)), ("pass", [], []))

    def test_an_unreadable_reviewer_is_reported_not_counted_as_a_pass(self):
        verdict, _, unread = example.run(ByRole(dict(CLEAN, accessibility="Looks fine to me.")))
        self.assertEqual((verdict, unread), ("review", ["accessibility"]))

    def test_each_reviewer_gets_one_role_and_the_same_change(self):
        fake = ByRole(CLEAN)
        example.run(fake)
        self.assertEqual(sorted(r for r, _, _ in fake.calls), sorted(example.ROLES))
        self.assertEqual({p for _, _, p in fake.calls}, {f"Change:\n{example.CHANGE}"})
        for role, system, _ in fake.calls:
            others = [focus for r, focus in example.ROLES.items() if r != role]
            self.assertTrue(all(o not in system for o in others))

    def test_a_suggested_patch_changes_nothing(self):
        reply = json.dumps({"findings": [], "patch": "rewrite signup.py"})
        verdict, found, _ = example.run(ByRole(dict(CLEAN, security=reply)))
        self.assertEqual((verdict, found), ("pass", []))


if __name__ == "__main__":
    unittest.main()
