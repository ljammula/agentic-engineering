import json
import unittest

from patterns.llm_as_judge import compare, example

# Hand-written winner slots, independent of the case literals (cases 4, 8, 14, 19 are ties).
EXPECTED_WINNERS = "B A B tie B A B tie B A A A A tie B B B A tie A".split()


def verdict(winner):
    return json.dumps({"winner": winner, "reason": "because"})


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


class CompareTest(unittest.TestCase):
    def test_ids_are_unique_and_there_are_twenty(self):
        ids = [c["id"] for c in compare.CASES]
        self.assertEqual(len(ids), 20)
        self.assertEqual(len(set(ids)), 20)

    def test_winners_match_the_hand_written_list(self):
        self.assertEqual([c["winner"] for c in compare.CASES], EXPECTED_WINNERS)

    def test_both_slots_and_ties_are_represented(self):
        counts = {w: EXPECTED_WINNERS.count(w) for w in ("A", "B", "tie")}
        self.assertEqual(counts, {"A": 8, "B": 8, "tie": 4})

    def test_some_arithmetic_cases_hold_up(self):
        by_id = {c["id"]: c for c in compare.CASES}
        self.assertEqual(240 * 15 // 100, 36)
        self.assertIn("36", by_id["lj02"]["a"])
        self.assertEqual(40 * 75 // 100, 30)
        self.assertIn("$30", by_id["lj13"]["a"])
        self.assertEqual(int(2.5 * 60), 150)
        self.assertIn("150", by_id["lj18"]["a"])
        self.assertEqual(12 * 12, 144)

    def test_without_is_one_call_in_the_case_order(self):
        fake = FakeComplete([verdict("B")])
        case = compare.CASES[0]
        self.assertEqual(compare.without(fake, case), "B")
        self.assertEqual(len(fake.calls), 1)
        system, prompt = fake.calls[0]
        self.assertEqual(system, example.SYSTEM)
        self.assertLess(prompt.index(case["a"]), prompt.index(case["b"]))

    def test_without_position_biased_verdict_is_wrong(self):
        fake = FakeComplete([verdict("A")])  # favours slot A although B is right
        self.assertFalse(compare.correct(compare.without(fake, compare.CASES[0]), compare.CASES[0]))

    def test_with_pattern_agreement_is_correct(self):
        # case 1: B is right; ordering 1 says B, the swapped ordering says A (the same answer)
        fake = FakeComplete([verdict("B"), verdict("A")])
        answer = compare.with_pattern(fake, compare.CASES[0])
        self.assertEqual(len(fake.calls), 2)
        self.assertEqual(answer, "B")
        self.assertTrue(compare.correct(answer, compare.CASES[0]))

    def test_with_pattern_disagreement_becomes_tie_which_is_wrong_for_a_decided_case(self):
        fake = FakeComplete([verdict("A"), verdict("A")])  # always slot A
        answer = compare.with_pattern(fake, compare.CASES[0])
        self.assertEqual(answer, "tie")
        self.assertFalse(compare.correct(answer, compare.CASES[0]))

    def test_tie_cases_accept_only_tie(self):
        case = compare.CASES[3]
        self.assertTrue(compare.correct("tie", case))
        self.assertFalse(compare.correct("A", case))


if __name__ == "__main__":
    unittest.main()
