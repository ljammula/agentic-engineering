import unittest

from patterns.agent_skills import example


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


class AgentSkillsTest(unittest.TestCase):
    def test_happy_path_loads_only_the_chosen_skill(self):
        fake = FakeComplete(["unit_convert", "RESULT: 42.2 km"])
        name, result, saved = example.run(fake, example.TASK)
        self.assertEqual((name, result), ("unit_convert", "RESULT: 42.2 km"))
        choose_system, work_system = fake.calls[0][0], fake.calls[1][0]
        self.assertIn("date_math: Add or subtract days", choose_system)
        self.assertNotIn("1.609344", choose_system)
        self.assertIn("1.609344", work_system)
        self.assertNotIn("YYYY-MM-DD", work_system)
        others = ("date_math", "csv_summary", "haiku_writer")
        self.assertEqual(saved, sum(len(example.SKILLS[n]["instructions"]) for n in others))

    def test_unknown_skill_is_an_error_and_nothing_loads(self):
        fake = FakeComplete(["physics_solver"])
        with self.assertRaises(example.GuardError):
            example.run(fake, "q")
        self.assertEqual(len(fake.calls), 1)

    def test_skill_name_is_tolerant_of_punctuation_only(self):
        self.assertEqual(example.choose(FakeComplete(["`date_math`."]), "q", example.SKILLS), "date_math")
        with self.assertRaises(example.GuardError):
            example.choose(FakeComplete(["I think date_math"]), "q", example.SKILLS)

    def test_reply_must_match_the_skills_format(self):
        for bad in ("42.2 km", "RESULT: 42 km", "RESULT: 42.2 km\nextra"):
            with self.assertRaises(example.GuardError, msg=bad):
                example.run(FakeComplete(["unit_convert", bad]), "q")

    def test_haiku_needs_three_lines(self):
        self.assertEqual(example.run(FakeComplete(["haiku_writer", "a\nb\nc"]), "q")[1], "a\nb\nc")
        with self.assertRaises(example.GuardError):
            example.run(FakeComplete(["haiku_writer", "a\nb"]), "q")


if __name__ == "__main__":
    unittest.main()
