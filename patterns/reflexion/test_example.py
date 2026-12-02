import unittest

from patterns.reflexion import example


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


class ReflexionTest(unittest.TestCase):
    def test_judge_each_constraint(self):
        self.assertEqual(example.judge(["abridge"] * 5)[0], "need exactly 5 different words, got 5")
        self.assertEqual(example.judge(["blouse", "bridge", "bishop", "bounty", "branch"]), ["words are not in alphabetical order"])
        out = example.judge(["bishop", "blouse", "bounty", "branch", "bridge"])
        self.assertEqual(out, [])
        out = example.judge(["bishop", "blouse", "bounty", "bubble", "cobweb"])
        self.assertIn("'bubble' repeats a letter", out)
        self.assertIn("'cobweb' does not start with b", out)
        self.assertIn("'cobweb' repeats a letter", out)
        self.assertIn("'bo' has 2 letters, not 6", example.judge(["bo", "bishop", "blouse", "bounty", "branch"]))

    def test_parse_uses_last_line_only(self):
        self.assertEqual(example.parse_words("Let me think.\nBishop, Blouse"), ["bishop", "blouse"])
        self.assertEqual(example.parse_words(""), [])

    def test_solved_first_trial_makes_no_reflection_call(self):
        fake = FakeComplete(["Bishop, blouse, bounty, branch, bridge."])
        self.assertEqual(example.run(fake, "task"), (True, 1, ["bishop", "blouse", "bounty", "branch", "bridge"], []))
        self.assertEqual(len(fake.calls), 1)

    def test_lesson_not_transcript_goes_to_next_attempt(self):
        fake = FakeComplete(["bridge, blouse, bishop, bounty, branch", "Sort the words A to Z.\nExtra line.",
                             "bishop, blouse, bounty, branch, bridge"])
        solved, trials, _, lessons = example.run(fake, "task")
        self.assertEqual((solved, trials, lessons), (True, 2, ["Sort the words A to Z."]))
        second_attempt = fake.calls[2][1]
        self.assertIn("- Sort the words A to Z.", second_attempt)
        self.assertNotIn("Extra line", second_attempt)
        self.assertNotIn("bridge, blouse", second_attempt)
        self.assertIn("words are not in alphabetical order", fake.calls[1][1])

    def test_cap_returns_unsolved(self):
        fake = FakeComplete(["one, two"] + ["lesson"] + ["one, two"] + ["lesson"] + ["one, two"] + ["lesson"] + ["one, two"])
        solved, trials, words, lessons = example.run(fake, "task")
        self.assertEqual((solved, trials, words, len(lessons)), (False, 4, ["one", "two"], 3))
        self.assertEqual(len(fake.calls), 7)

    def test_empty_reflection_falls_back_to_code_report(self):
        fake = FakeComplete(["x", "  \n", "bishop, blouse, bounty, branch, bridge"])
        _, _, _, lessons = example.run(fake, "task")
        self.assertTrue(lessons[0].startswith("Avoid: need exactly 5"))


if __name__ == "__main__":
    unittest.main()
