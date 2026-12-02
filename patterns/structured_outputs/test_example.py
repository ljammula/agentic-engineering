import unittest

from patterns.structured_outputs import example

GOOD = '{"title": "Soldering Basics", "date": "2027-03-14", "seats": 24, "online": false}'
EXPECTED = {"title": "Soldering Basics", "date": "2027-03-14", "seats": 24, "online": False}


class FakeComplete:
    def __init__(self, replies):
        self.replies = list(replies)
        self.calls = []

    def __call__(self, system, prompt):
        self.calls.append((system, prompt))
        return self.replies.pop(0)


class StructuredOutputsTest(unittest.TestCase):
    def test_happy_path_accepts_fenced_json(self):
        fake = FakeComplete(["Here you go:\n```json\n" + GOOD + "\n```"])
        self.assertEqual(example.run(fake, "text"), EXPECTED)
        self.assertEqual(len(fake.calls), 1)

    def test_reask_carries_the_exact_errors_and_then_passes(self):
        bad = '{"title": "Soldering Basics", "date": "14 March 2027", "seats": "24", "online": false}'
        fake = FakeComplete([bad, GOOD])
        self.assertEqual(example.run(fake, "text"), EXPECTED)
        self.assertIn("- date must look like YYYY-MM-DD", fake.calls[1][1])
        self.assertIn("- seats must be int", fake.calls[1][1])

    def test_second_failure_raises(self):
        fake = FakeComplete(["no json at all", '{"title": "x"}'])
        with self.assertRaises(example.GuardError) as ctx:
            example.run(fake, "text")
        self.assertIn("missing key: date", str(ctx.exception))
        self.assertEqual(len(fake.calls), 2)

    def test_validate_each_rule(self):
        base = dict(EXPECTED)
        self.assertEqual(example.validate(base), [])
        self.assertEqual(example.validate({**base, "extra": 1}), ["unexpected key: extra"])
        self.assertEqual(example.validate({**base, "seats": True}), ["seats must be int"])
        self.assertEqual(example.validate({**base, "online": "no"}), ["online must be bool"])
        self.assertEqual(example.validate({**base, "date": "2027-13-01"}), ["date must look like YYYY-MM-DD"])
        self.assertEqual(example.validate(None), ["reply contained no JSON object"])


if __name__ == "__main__":
    unittest.main()
