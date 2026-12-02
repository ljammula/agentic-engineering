import re
import unittest

from patterns.reflection import compare, example


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


class CompareTest(unittest.TestCase):
    def test_twenty_unique_cases_with_five_to_twelve_words_and_one_or_two_required_words(self):
        self.assertEqual(len({c["id"] for c in compare.CASES}), 20)
        for case in compare.CASES:
            self.assertTrue(5 <= case["max_words"] <= 12, case["id"])
            self.assertIn(len(case["required"]), (1, 2), case["id"])

    def test_about_half_the_cases_ban_a_word_or_a_letter(self):
        banning = [c for c in compare.CASES if c["banned"]]
        self.assertEqual(len(banning), 11)
        self.assertEqual(sum(1 for c in banning if len(c["banned"][0]) == 1), 8)

    def test_no_required_word_contains_a_banned_letter_or_is_banned(self):
        for case in compare.CASES:
            for item in case["banned"]:
                for word in case["required"]:
                    self.assertFalse(item in word if len(item) == 1 else item == word, case["id"])

    def test_every_case_has_a_passing_draft_that_the_checks_accept(self):
        for case in compare.CASES:
            self.assertTrue(compare.correct(case["answer"], case), case["id"])
            self.assertLessEqual(len(case["answer"].split()), case["max_words"], case["id"])

    def test_the_checks_reject_each_kind_of_failure(self):
        case = compare.CASES[3]  # 5 words, "spokes", no letter "l"
        self.assertFalse(compare.correct("Straight spokes, smooth rides all day long", case))
        self.assertFalse(compare.correct("Straight wheels, smooth rides", case))
        self.assertFalse(compare.correct("Spokes that last", case))
        banned_word = compare.CASES[17]  # no "car" or "cars"
        self.assertFalse(compare.correct("Ride past every car", banned_word))
        self.assertTrue(compare.correct("Ride the scarlet city", banned_word))

    def test_without_is_one_generation_with_the_case_prompt_and_quotes_removed(self):
        fake = FakeComplete(['"Solar power for every roof"'])
        case = compare.CASES[0]
        self.assertEqual(compare.without(fake, case), "Solar power for every roof")
        self.assertEqual(fake.calls, [(example.GENERATE_SYSTEM, case["brief"])])

    def test_the_prompt_states_the_cases_checks(self):
        fake = FakeComplete(["x"])
        compare.without(fake, compare.CASES[8])
        system = fake.calls[0][0]
        self.assertIn("6 words or fewer (a hard limit of 8)", system)
        self.assertIn("'trail'", system)
        self.assertIn("'fast', 'best'", system)
        self.assertTrue(re.search(r"must not contain", system))

    def test_with_pattern_regenerates_until_the_code_checks_pass(self):
        good = '{"pass": true, "feedback": ""}'
        fake = FakeComplete(["Smooth rides", good, "Straight spokes, smooth rides", good])
        case = compare.CASES[3]
        answer = compare.with_pattern(fake, case)
        self.assertEqual(answer, "Straight spokes, smooth rides")
        self.assertTrue(compare.correct(answer, case))
        self.assertIn("must contain the word 'spokes'", fake.calls[2][1])


if __name__ == "__main__":
    unittest.main()
