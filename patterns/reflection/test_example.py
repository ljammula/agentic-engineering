import unittest

from patterns.reflection import example

GOOD = '{"pass": true, "feedback": "fine"}'
BAD = '{"pass": false, "feedback": "too dull"}'


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


class ReflectionTest(unittest.TestCase):
    def test_happy_path_first_round(self):
        fake = FakeComplete(['"Solar power for every roof"', GOOD])
        self.assertEqual(example.run(fake, "brief"), (True, 1, "Solar power for every roof"))
        self.assertEqual(len(fake.calls), 2)

    def test_feedback_is_fed_back_and_second_round_passes(self):
        fake = FakeComplete(["Power for every roof", GOOD, "Solar power for every roof", '```json\n' + GOOD + '\n```'])
        self.assertEqual(example.run(fake, "brief"), (True, 2, "Solar power for every roof"))
        self.assertIn("Previous draft: Power for every roof", fake.calls[2][1])
        self.assertIn("must contain the word 'solar'", fake.calls[2][1])

    def test_code_overrules_an_evaluator_that_says_pass(self):
        long_draft = "solar " * 9
        fake = FakeComplete([long_draft, GOOD, "solar ok", GOOD])
        self.assertEqual(example.run(fake, "b"), (True, 2, "solar ok"))
        self.assertIn("at most 8 words", fake.calls[2][1])

    def test_cap_returns_last_draft_not_passing(self):
        fake = FakeComplete(["Solar one", BAD, "Solar two", BAD, "Solar three", BAD])
        self.assertEqual(example.run(fake, "b"), (False, 3, "Solar three"))
        self.assertEqual(len(fake.calls), 6)

    def test_unreadable_evaluator_reply_is_not_a_pass(self):
        for reply in ["looks great!", "{not json}", "[1]", '{"pass": "true", "feedback": "x"}']:
            passed, _ = example.evaluate(FakeComplete([reply]), "Solar power")
            self.assertFalse(passed, reply)

    def test_extract_json_from_prose(self):
        self.assertEqual(example.extract_json('Sure: {"pass": true} done'), {"pass": True})


if __name__ == "__main__":
    unittest.main()
